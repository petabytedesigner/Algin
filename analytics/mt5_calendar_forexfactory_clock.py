"""Read-only comparison of frozen MT5 V3 with two Forex Factory snapshots.

Independent reported-clock candidates only; never an execution/news authorization.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256, sha1
import argparse
import csv
import io
import json
from pathlib import Path
import re
import unicodedata

UTC = timezone.utc
START = datetime(2023, 1, 1, tzinfo=UTC)
END = datetime(2026, 11, 1, tzinfo=UTC)
V3_SHA = "cbe6bd13c44acd82eb049d47eb59bd1f560ab8ae001e2ff1dcdfa8ddf882800c"
HF_SHA = "f4e92bca4168cfe6e4598d3d2a69ac933dfd6c7c94550e056498a418e3efaf5e"
GH_BLOB = "420ac70aacb7ff2ea1106e6dc1a0929701ba336b"
HF_URL = "https://huggingface.co/datasets/Ehsanrs2/Forex_Factory_Calendar/resolve/5cf3d34732b7995b3bc455139495257e64b2e1b4/forex_factory_cache.csv"
GH_URL = "https://raw.githubusercontent.com/janickfarrell/forfac/6324d6b0400eb5cc960bb449910ad76e589e73bd/forexfactory_calendar.csv"

# Deliberately small explicit aliases; retain distinctions such as flash/final,
# country, monthly/yearly, headline/core, decision/statement/conference.
ALIASES = {
    ("USD", "initial-jobless-claims"): ("Unemployment Claims",),
    ("USD", "eia-crude-oil-stocks-change"): ("Crude Oil Inventories",),
    ("USD", "nonfarm-payrolls"): ("Non-Farm Employment Change",),
    ("USD", "jolts-job-openings"): ("JOLTS Job Openings",),
    ("USD", "average-hourly-earnings-mm"): ("Average Hourly Earnings m/m",),
    ("USD", "consumer-price-index-mm"): ("CPI m/m",),
    ("USD", "consumer-price-index-yy"): ("CPI y/y",),
    ("USD", "consumer-price-index-ex-food-energy-mm"): ("Core CPI m/m",),
    ("USD", "producer-price-index-mm"): ("PPI m/m",),
    ("USD", "core-pce-price-index-mm"): ("Core PCE Price Index m/m",),
    ("USD", "retail-sales-mm"): ("Retail Sales m/m",),
    ("USD", "retail-sales-ex-autos-mm"): ("Core Retail Sales m/m",),
    ("USD", "ism-manufacturing-pmi"): ("ISM Manufacturing PMI",),
    ("USD", "ism-non-manufacturing-pmi"): ("ISM Services PMI", "ISM Non-Manufacturing PMI"),
    ("USD", "ism-services-pmi"): ("ISM Services PMI", "ISM Non-Manufacturing PMI"),
    ("EUR", "ecb-president-lagarde-speech"): ("ECB President Lagarde Speaks",),
    ("EUR", "ecb-president-lagarde-speaks"): ("ECB President Lagarde Speaks",),
}
# V3 known exceptions: do not use a secondary calendar to silently resolve
# source conflicts, delayed releases or nonexact clocks.
EXCLUDED = {("USD", "eia-crude-oil-stocks-change", "2023-11-08")}

def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())

def clock(s):
    return datetime.strptime(s, "%Y.%m.%d %H:%M:%S").replace(tzinfo=UTC)

def sha(data):
    return sha256(data).hexdigest()

def blob_sha(data):
    return sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()

def stamp(dt):
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")

def parse_source(data, source):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    needed = {"DateTime", "Currency", "Event"} if source == "HF" else {"date", "time", "currency", "event"}
    if not needed.issubset(reader.fieldnames or []):
        raise ValueError("unexpected source schema")
    index = defaultdict(list)
    inventory = Counter()
    for row in reader:
        inventory["rows"] += 1
        if None in row or any(row.get(k) is None for k in needed):
            raise ValueError("malformed source row")
        currency, name = (row["Currency"], row["Event"]) if source == "HF" else (row["currency"], row["event"])
        if currency not in ("USD", "EUR") or not name.strip():
            continue
        try:
            if source == "HF":
                local = datetime.fromisoformat(row["DateTime"])
                if local.tzinfo is None:
                    raise ValueError("missing offset")
                # The snapshot lacks an explicit timed/untimed field.
                # Midnight and end-of-day are potential placeholder times.
                if local.hour == local.minute == local.second == 0 or (local.hour, local.minute, local.second) == (23, 59, 59):
                    inventory["placeholder_excluded"] += 1
                    continue
                dt = local.astimezone(UTC)
            else:
                day = datetime.strptime(row["date"], "%a %b %d %Y")
                if day.strftime("%a") != row["date"].split()[0]:
                    raise ValueError("weekday mismatch")
                if not re.fullmatch(r"\d{1,2}:\d{2}", row["time"]):
                    inventory["nonexact_excluded"] += 1
                    continue
                hour, minute = map(int, row["time"].split(":"))
                if hour == minute == 0:
                    inventory["placeholder_excluded"] += 1
                    continue
                dt = day.replace(hour=hour, minute=minute, tzinfo=UTC)
        except (ValueError, TypeError):
            inventory["invalid_clock"] += 1
            continue
        if START <= dt < END:
            index[(currency, norm(name), dt.date())].append(dt)
            inventory["usable_rows"] += 1
    if inventory["usable_rows"] == 0:
        raise ValueError("empty usable source")
    return index, dict(inventory)

def names(row):
    return {norm(row["event_name"]), *(norm(a) for a in ALIASES.get((row["source_currency"], row["event_code"]), ()))}

def find(row, index, groups):
    if row["time_mode_code"] != "0":
        return "NONEXACT_MT5", None
    server = clock(row["server_time"])
    key = (row["source_currency"], row["event_id"], server.date())
    if groups[key] != 1:
        return "DUPLICATE_MT5_IDENTITY_DAY", None
    if (row["source_currency"], row["event_code"], server.date().isoformat()) in EXCLUDED:
        return "KNOWN_CONFLICT", None
    same = []
    previous = []
    for name in names(row):
        same.extend(index.get((row["source_currency"], name, server.date()), ()))
        previous.extend(dt for dt in index.get((row["source_currency"], name, server.date()-timedelta(days=1)), ())
                        if 0 <= (server-dt).total_seconds() <= 7200)
    candidates = same + previous
    if len(candidates) != 1:
        return ("AMBIGUOUS_SOURCE" if candidates else "NO_MATCH"), None
    dt = candidates[0]
    return "UNIQUE_MATCH", dt

def source_for(day):
    # Fixed scope; leave the uncovered remainder of 2025 explicit.
    if day < datetime(2025, 4, 8, tzinfo=UTC).date():
        return "HF"
    if day.year == 2026:
        return "GH"
    return None

def compare(rows, indexes, hashes):
    groups = Counter((r["source_currency"], r["event_id"], clock(r["server_time"]).date()) for r in rows)
    anchors = defaultdict(Counter)
    reviewed = []
    for r in rows:
        if r["importance_code"] != "3":
            continue
        server = clock(r["server_time"])
        src = source_for(server.date())
        kind = r["reference_kind"]
        prior = r["reference_utc"]
        if src is None:
            status, dt = "SOURCE_GAP", None
        else:
            status, dt = find(r, indexes[src], groups)
        cohort = (src, server.year)
        if src and prior and (kind.startswith("DIRECT_") or kind == "DOL_EMBARGO_REFERENCE"):
            anchors[cohort]["eligible"] += 1
            if dt is not None:
                ref = datetime.fromisoformat(prior.replace("Z", "+00:00"))
                anchors[cohort]["matched"] += 1
                anchors[cohort]["agree" if dt == ref else "disagree"] += 1
        reviewed.append((r, src, cohort, status, dt, server))
    # A reported-clock candidate requires minimum anchor agreement for its
    # source-year. This is a conservative research screen, not certification.
    passes = {k: v["matched"] >= 5 and 10*v["agree"] >= 9*v["matched"] for k,v in anchors.items()}
    counts = Counter()
    families = defaultdict(Counter)
    refs = []
    for r, src, cohort, status, dt, server in reviewed:
        prior = r["reference_utc"]
        if prior:
            if dt is None:
                status = "PRIOR_RETAINED_NO_COMPARISON"
            elif dt == datetime.fromisoformat(prior.replace("Z", "+00:00")):
                status = "PRIOR_RETAINED_AGREEMENT"
            else:
                status = "PRIOR_RETAINED_DISAGREEMENT"
        elif dt is not None:
            delta = int((server-dt).total_seconds())
            if delta not in (0, 3600, 7200):
                status = "CLOCK_DISAGREEMENT"
            elif not passes.get(cohort, False):
                status = "SOURCE_YEAR_ANCHORS_INSUFFICIENT"
            else:
                status = "NEW_FF_CLOCK_CANDIDATE"
                refs.append(dict(value_id=r["value_id"], reference_utc=stamp(dt),
                                 observed_offset_seconds=delta, reference_kind=status,
                                 source=HF_URL if src=="HF" else GH_URL,
                                 source_sha256=hashes[src], research_only=True,
                                 actual_release_and_as_known_then_certified=False,
                                 historical_news_filter_permitted=False))
        scope = "prior" if prior else "unresolved"
        counts[(scope, status)] += 1
        if not prior:
            families[r["source_currency"]+":"+r["event_code"]][status] += 1
    return refs, {
        "high_impact_counts": {scope: {status:n for (s,status),n in counts.items() if s==scope}
                               for scope in ("prior","unresolved")},
        "unresolved_families": {k: dict(v) for k,v in sorted(families.items())},
        "anchor_screen": {f"{src}:{year}": dict(v, passed=passes[(src,year)])
                          for (src,year),v in sorted(anchors.items())},
        "new_candidate_offsets": dict(Counter(str(r["observed_offset_seconds"]) for r in refs)),
        "research_only": True, "historical_news_filter_permitted": False,
        "actual_release_and_as_known_then_certified": False, "backtest_permitted": False,
    }

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for x in ("v3","hf","gh","out"):
        p.add_argument("--"+x, required=True, type=Path)
    a=p.parse_args()
    v3,hf,gh=(x.read_bytes() for x in (a.v3,a.hf,a.gh))
    if sha(v3)!=V3_SHA or sha(hf)!=HF_SHA or blob_sha(gh)!=GH_BLOB:
        raise ValueError("frozen input digest mismatch")
    rows=[json.loads(line) for line in v3.splitlines()]
    if len(rows)!=26518 or len({r["value_id"] for r in rows})!=26518:
        raise ValueError("V3 inventory mismatch")
    high=[r for r in rows if r["importance_code"]=="3"]
    if len(high)!=2490 or sum(r["reference_utc"] is None for r in high)!=1267:
        raise ValueError("V3 high-impact inventory mismatch")
    if any(r["historical_news_filter_permitted"] is not False or r["actual_release_and_as_known_then_certified"] is not False for r in rows):
        raise ValueError("unexpected authorization")
    indexes, stats={},{}
    for source,data in (("HF",hf),("GH",gh)):
        indexes[source],stats[source]=parse_source(data,source)
    refs,summary=compare(rows,indexes,{"HF":sha(hf),"GH":sha(gh)})
    summary.update(v3_sha256=sha(v3),sources=stats,source_sha256={"HF":sha(hf),"GH":sha(gh)},
                   input_rows=len(rows),new_candidates=len(refs),remaining_without_reference=1267-len(refs),
                   coverage_gap="2025-04-08 through 2025-12-31", original_ledger_modified=False)
    a.out.mkdir(parents=True,exist_ok=False)
    # Only a candidate patch and aggregate diagnostics; no source CSVs or
    # original MT5 records are published as new artifacts.
    (a.out/"candidate-references.jsonl").write_text("".join(json.dumps(r,sort_keys=True)+"\n" for r in refs),encoding="utf-8")
    (a.out/"summary.json").write_text(json.dumps(summary,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k!="unresolved_families"},sort_keys=True))

if __name__=="__main__":
    main()
