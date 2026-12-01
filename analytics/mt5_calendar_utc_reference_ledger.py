"""Research-only MT5 UTC reference ledger; never a live/historical news provider."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from analytics import mt5_calendar_p003_final_verdict as gate
from analytics.historical_official_bls_probe import parse_bls_year, source_url
from analytics.mt5_calendar_quarterly import _clock
from analytics.mt5_calendar_utc_probe import verify_bls_snapshot

# Explicit source identities; not generic string aliases or global clock offsets.
BLS_MAP = {
    "840030018": ("average-hourly-earnings-mm", "Employment Situation for "),
    "840030015": ("unemployment-rate", "Employment Situation for "),
    "840030035": ("consumer-price-index", "Consumer Price Index for "),
    "840030006": ("consumer-price-index-ex-food-energy-mm", "Consumer Price Index for "),
    "840030034": ("consumer-price-index-ex-food-energy-nsa-mm", "Consumer Price Index for "),
    "840030007": ("consumer-price-index-yy", "Consumer Price Index for "),
    "840030021": ("jolts-job-openings", "Job Openings and Labor Turnover Survey for "),
}
PCE_MAP = {
    "840010001": "core-pce-price-index-mm",
    "840010002": "core-pce-price-index-yy",
}
BLS_HASHES = {
    2023: "2d270d7a69254aa6884a48f3fc92d5da5c4ead0bc34899f50657194790c648aa",
    2024: "12cc7630f721914af33fff1650f2d98bd4b2d8b0b4651c6068a20d99602ce869",
    2025: "06d24544c67e6e244455e47995672022201f515e77cdc55b85fdb1e2ca395be1",
    2026: "eb3610c58bbc1dedd252addf99f5d218c524be6330bc46daf6de72760640d19e",
}
DIRECT_KEYS = {
    "BLS": "official_utc", "FOMC": "official_utc",
    "ECB": "hypothetical_scheduled_utc", "BEA": "official_utc",
    "EUROSTAT": "official_scheduled_utc_not_actual",
}
START = datetime(2023, 1, 1, tzinfo=timezone.utc)
END = datetime(2026, 11, 1, tzinfo=timezone.utc)

def utc_stamp(value):
    if not isinstance(value, str):
        raise ValueError("missing official clock")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset().total_seconds() != 0 or not START <= dt < END:
        raise ValueError("invalid official UTC")
    return dt

def make_candidate(row, candidates, count):
    """Do not infer a UTC reference when identity/date/timing are ambiguous."""
    if row["time_mode_code"] != "0" or count != 1 or len(candidates) != 1:
        return None
    candidate = candidates[0]
    dt = utc_stamp(candidate["reference_utc"])
    server = _clock(row["server_time"])
    delta = int((server - dt.replace(tzinfo=None)).total_seconds())
    if server.date() != dt.date() or delta not in (0, 3600, 7200):
        return None
    return dict(candidate, observed_offset_seconds=delta)

def build_ledger(rows, source_reports, official_bls, direct):
    bls_by = defaultdict(list)
    for item in official_bls:
        dt = utc_stamp(item["time_utc"])
        for prefix in {entry[1] for entry in BLS_MAP.values()}:
            if item["title"].startswith(prefix):
                bls_by[(dt.date().isoformat(), prefix)].append({
                    "reference_utc": item["time_utc"],
                    "source": item["source"], "source_sha256": item["sha256"],
                    "reference_kind": "BLS_FAMILY_SCHEDULE_CANDIDATE",
                })
    pce_by = defaultdict(list)
    for item in source_reports["BEA"]:
        if item["product"] == "PCE" and item["status"] == "BEA_ACTUAL_PUBLICATION_CLOCK_MATCH":
            dt = utc_stamp(item["official_utc"])
            pce_by[dt.date().isoformat()].append({
                "reference_utc": item["official_utc"],
                "source": item["official_source"], "source_sha256": item["official_source_sha256"],
                "reference_kind": "BEA_FAMILY_RELEASE_CANDIDATE",
            })
    direct_rows = {}
    for family, observations in source_reports.items():
        for item in observations:
            ident = item.get("mt5_value_id")
            if direct.get(ident) != family:
                continue
            dt = utc_stamp(item[DIRECT_KEYS[family]])
            row = rows[ident]
            delta = int((_clock(row["server_time"]) - dt.replace(tzinfo=None)).total_seconds())
            direct_rows[ident] = {
                "reference_utc": dt.isoformat().replace("+00:00", "Z"),
                "source": item.get("official_source") or source_url(dt.year),
                "source_sha256": item.get("official_source_sha256") or item.get("official_html_sha256"),
                "reference_kind": "DIRECT_" + family + "_REFERENCE",
                "observed_offset_seconds": delta,
            }
    if set(direct_rows) != set(direct):
        raise ValueError("direct reference inventory mismatch")
    groups = Counter((r["source_currency"], r["event_id"], _clock(r["server_time"]).date().isoformat())
                     for r in rows.values())
    ledger = []
    for ident, row in sorted(rows.items(), key=lambda item: int(item[0])):
        day = _clock(row["server_time"]).date().isoformat()
        identity = row["event_id"]
        candidate = direct_rows.get(ident)
        if candidate is None and row["source_currency"] == "USD":
            if identity in BLS_MAP and row["event_code"] == BLS_MAP[identity][0]:
                candidate = make_candidate(row, bls_by[(day, BLS_MAP[identity][1])], groups[("USD", identity, day)])
            elif identity in PCE_MAP and row["event_code"] == PCE_MAP[identity]:
                candidate = make_candidate(row, pce_by[day], groups[("USD", identity, day)])
        entry = dict(row)
        entry.update({
            "reference_utc": None, "source": None, "source_sha256": None,
            "reference_kind": "UNKNOWN_NONEXACT" if row["time_mode_code"] != "0" else "UNKNOWN_UNMATCHED",
            "observed_offset_seconds": None,
            "actual_release_and_as_known_then_certified": False,
            "historical_news_filter_permitted": False,
        })
        if candidate is not None:
            entry.update(candidate)
        ledger.append(entry)
    return ledger

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "raw-manifest", "reports-dir", "bls-dir", "output-dir"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    rows = gate._original_rows(a.raw.read_bytes(), json.loads(a.raw_manifest.read_text()))
    reports = {family: gate._source_report(a.reports_dir, family) for family in gate.FAMILIES}
    direct, _ = gate._matched_proofs(rows, reports)
    gate._summarize(rows, direct)
    bls = []
    for year, digest in BLS_HASHES.items():
        raw = (a.bls_dir / f"bls-{year}.html").read_bytes()
        verify_bls_snapshot(raw, digest)
        events, _ = parse_bls_year(raw, year)
        for event in events:
            dt = datetime.fromisoformat(event["time_utc"].replace("Z", "+00:00"))
            if START <= dt < END:
                bls.append(dict(event, sha256=digest))
    ledger = build_ledger(rows, reports, bls, direct)
    counts = Counter(r["reference_kind"] for r in ledger)
    high = Counter(r["reference_kind"] for r in ledger if r["importance_code"] == "3")
    additional = Counter(r["event_code"] for r in ledger
                         if r["importance_code"] == "3" and r["reference_kind"].endswith("_CANDIDATE"))
    if len(ledger) != len(rows) or len({r["value_id"] for r in ledger}) != len(rows):
        raise ValueError("ledger lost original identities")
    a.output_dir.mkdir(parents=True, exist_ok=True)
    path = a.output_dir / "mt5-utc-reference-ledger.jsonl"
    with path.open("x", encoding="utf-8") as f:
        for row in ledger:
            f.write(json.dumps(row, sort_keys=True, ensure_ascii=True) + "\n")
    summary = {
        "schema": "ALGIN_MT5_UTC_REFERENCE_LEDGER_V1",
        "raw_sha256": gate.RAW_SHA, "ledger_sha256": sha256(path.read_bytes()).hexdigest(),
        "original_rows": len(ledger), "reference_kind_counts": dict(counts),
        "high_impact_reference_kind_counts": dict(high),
        "additional_high_impact_candidates_by_code": dict(additional),
        "historical_news_filter_permitted": False,
        "point_in_time_calendar_attested": False,
        "backtest_permitted": False,
    }
    with (a.output_dir / "summary.json").open("x", encoding="utf-8") as f:
        json.dump(summary, f, sort_keys=True, indent=2)
        f.write("\n")
    print(json.dumps(summary, sort_keys=True))

if __name__ == "__main__":
    main()
