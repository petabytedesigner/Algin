"""Extend the frozen V1 UTC reference ledger, research-only, never news clearance."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from html.parser import HTMLParser
import io
import json
from pathlib import Path
from zoneinfo import ZoneInfo

RAW_SHA = "a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9"
V1_SHA = "bb346cebbebf3c3ec1cf9cc593a6a0af7999f3e1a4f19f8c468c73b8a1f41178"
START = datetime(2023, 1, 1, tzinfo=timezone.utc)
END = datetime(2026, 11, 1, tzinfo=timezone.utc)
# Exact original identity (currency, MT5 event ID, event code).
FAMILIES = {
    ("USD", "840050018", "fomc-press-conference"):
        ("USD", "840050002", "fomc-meeting-statement", "DIRECT_FOMC_REFERENCE"),
    ("EUR", "999010003", "ecb-monetary-policy-press-conference"):
        ("EUR", "999010007", "ecb-interest-rate-decision", "DIRECT_ECB_REFERENCE"),
    ("USD", "840010018", "gdp-sales-qq"):
        ("USD", "840010007", "gross-domestic-product-qq", "DIRECT_BEA_REFERENCE"),
}
RULE_URL = {
    "FOMC_CONFERENCE_SCHEDULE_CANDIDATE":
        "https://www.federalreserve.gov/newsevents/pressreleases/monetary20130313a.htm",
    "ECB_CONFERENCE_SCHEDULE_CANDIDATE":
        "https://www.ecb.europa.eu/press/govcdec/otherdec/2022/html/ecb.gc220722~c3e7c3af1f.en.html",
    "BEA_GDP_FAMILY_RELEASE_CANDIDATE":
        "https://www.bea.gov/news/gdp-release-additional-information",
}

def digest(data):
    return sha256(data).hexdigest()

def clock(value):
    return datetime.strptime(value, "%Y.%m.%d %H:%M:%S")

def utc(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() != timedelta(0) or not START <= dt < END:
        raise ValueError("UTC reference outside frozen range")
    return dt

def key(row):
    return row["source_currency"], row["event_id"], row["event_code"]

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
    def handle_data(self, data):
        self.parts.append(data)

def flat(data):
    parser = Text()
    parser.feed(data.decode("utf-8", errors="strict"))
    return " ".join(" ".join(parser.parts).split()).lower()

def source_index(directory):
    output = {}
    for p in sorted(Path(directory).glob("snapshots/*")):
        if p.is_file() and p.suffix in (".html", ".htm"):
            data = p.read_bytes()
            if not 0 < len(data) <= 8_000_000:
                raise ValueError("source size invalid")
            output[digest(data)] = data
    return output

def validate_frozen(raw, ledger):
    if digest(raw) != RAW_SHA or digest(ledger) != V1_SHA:
        raise ValueError("frozen input SHA mismatch")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    originals = list(reader)
    rows = [json.loads(line) for line in ledger.splitlines()]
    by_id = {row["value_id"]: row for row in originals}
    if len(originals) != 26518 or len(by_id) != len(originals) or len(rows) != len(originals):
        raise ValueError("original count invalid")
    seen = set()
    for row in rows:
        ident = row["value_id"]
        if ident in seen or ident not in by_id or any(
            row.get(k) != v for k, v in by_id[ident].items()
        ):
            raise ValueError("original identity changed")
        if (row["historical_news_filter_permitted"] is not False
            or row["actual_release_and_as_known_then_certified"] is not False):
            raise ValueError("unexpected gate authorization")
        seen.add(ident)
    return rows

def candidate(row, anchor, source_bytes):
    if key(row) not in FAMILIES or row["reference_utc"] is not None:
        return None
    if row["time_mode_code"] != "0" or row["importance_code"] != "3":
        return None
    family = FAMILIES[key(row)]
    if (*key(anchor), anchor["reference_kind"]) != family:
        return None
    if (not source_bytes or digest(source_bytes) != anchor["source_sha256"]
        or anchor["time_mode_code"] != "0"):
        raise ValueError("anchor source hash or time mode invalid")
    t = utc(anchor["reference_utc"])
    day = clock(row["server_time"]).date()
    if t.date() != day:
        return None
    anchor_clock = clock(anchor["server_time"])
    if row["source_currency"] == "EUR":
        if "press conference starting at 14:45 cet today" not in flat(source_bytes):
            return None
        at = datetime(day.year, day.month, day.day, 14, 45,
                      tzinfo=ZoneInfo("Europe/Berlin")).astimezone(timezone.utc)
        if t + timedelta(minutes=30) != at:
            return None
        kind = "ECB_CONFERENCE_SCHEDULE_CANDIDATE"
    elif row["event_code"] == "fomc-press-conference":
        # Date-specific statement + documented Fed approximate 14:30 Eastern
        # policy. This is a schedule candidate, not actual start evidence.
        local = t.astimezone(ZoneInfo("America/New_York"))
        if (local.hour, local.minute, local.second) != (14, 0, 0):
            return None
        at = local.replace(minute=30).astimezone(timezone.utc)
        kind = "FOMC_CONFERENCE_SCHEDULE_CANDIDATE"
    else:
        # Same-release timing candidate only; GDP Sales is not certified
        # numerically identical to a BEA series. Require exact same MT5 clock.
        if clock(row["server_time"]) != anchor_clock:
            return None
        at = t
        kind = "BEA_GDP_FAMILY_RELEASE_CANDIDATE"
    observed = int((clock(row["server_time"]) - at.replace(tzinfo=None)).total_seconds())
    # A large/mismatched discrepancy stays unknown; never shift raw data.
    if observed not in (0, 3600, 7200):
        return None
    return dict(
        reference_kind=kind,
        reference_utc=at.isoformat().replace("+00:00", "Z"),
        source=anchor["source"],
        source_sha256=anchor["source_sha256"],
        observed_offset_seconds=observed,
        reference_anchor_value_id=anchor["value_id"],
        reference_rule_url=RULE_URL[kind],
        reference_rule_is_separate_from_snapshot=True,
        actual_release_and_as_known_then_certified=False,
        historical_news_filter_permitted=False,
    )

def extend(rows, sources):
    anchors = defaultdict(list)
    counts = Counter()
    for row in rows:
        day = clock(row["server_time"]).date()
        counts[(key(row), day)] += 1
        if row["reference_kind"].startswith("DIRECT_"):
            anchors[((*key(row), row["reference_kind"]), day)].append(row)
    output = []
    unresolved = []
    for original in rows:
        row = dict(original)
        if key(row) in FAMILIES and row["reference_utc"] is None and row["importance_code"] == "3":
            day = clock(row["server_time"]).date()
            matches = anchors[(FAMILIES[key(row)], day)]
            addition = None
            if len(matches) == 1 and counts[(key(row), day)] == 1:
                anchor = matches[0]
                addition = candidate(row, anchor, sources.get(anchor["source_sha256"]))
            if addition:
                row.update(addition)
            else:
                unresolved.append({k: row[k] for k in ("value_id", "event_id", "event_code", "server_time")})
        output.append(row)
    return output, unresolved

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("raw", "ledger", "ecb", "fed", "bea", "output"):
        p.add_argument("--"+arg, type=Path, required=True)
    a = p.parse_args()
    rows = validate_frozen(a.raw.read_bytes(), a.ledger.read_bytes())
    sources = {}
    for directory in (a.ecb, a.fed, a.bea):
        sources.update(source_index(directory))
    result, unresolved = extend(rows, sources)
    if len(result) != len(rows):
        raise ValueError("lost original rows")
    additions = Counter()
    for old, new in zip(rows, result):
        if old["reference_utc"] is not None and old != new:
            raise ValueError("prior reference changed")
        if new["reference_utc"] != old["reference_utc"]:
            additions[new["reference_kind"]] += 1
        for field in ("server_time", "value_id", "event_id", "event_code", "importance_code", "source_currency", "time_mode_code"):
            if old[field] != new[field]:
                raise ValueError("raw identity modified")
        if new["historical_news_filter_permitted"] or new["actual_release_and_as_known_then_certified"]:
            raise ValueError("gate changed")
    a.output.mkdir(parents=True, exist_ok=False)
    target = a.output / "mt5-utc-reference-ledger-v2.jsonl"
    with target.open("x", encoding="utf-8") as f:
        for row in result:
            f.write(json.dumps(row, sort_keys=True, ensure_ascii=True) + "\n")
    high = Counter(r["reference_kind"] for r in result if r["importance_code"] == "3")
    summary = dict(
        schema="ALGIN_MT5_UTC_REFERENCE_LEDGER_V2", research_only=True,
        raw_sha256=RAW_SHA, prior_ledger_sha256=V1_SHA,
        ledger_sha256=digest(target.read_bytes()), original_rows=len(result),
        additional_high_impact_reference_candidates=dict(additions),
        high_impact_reference_kind_counts=dict(high),
        high_impact_without_reference=sum(r["importance_code"] == "3" and r["reference_utc"] is None for r in result),
        targeted_unresolved=unresolved,
        point_in_time_calendar_attested=False,
        historical_news_filter_permitted=False, backtest_permitted=False,
    )
    (a.output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True)+"\n")
    print(json.dumps(summary, sort_keys=True))

if __name__ == "__main__":
    main()
