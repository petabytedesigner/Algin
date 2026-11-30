"""Full archived BEA GDP/PCE release clock comparison with original MT5 USD.

Research only, not historical calendar completeness or backtest approval.
The actual official release-page EMBARGO timestamp is the clock anchor; MT5
GDP and PCE component events are matched only to their own source product.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from analytics.historical_official_bea_probe import (
    PRODUCTS, BeaEvidenceError, _write_once, archive_rows, archive_url,
    download, parse_release,
)
from analytics.mt5_calendar_quarterly import QuarterEvidenceError, _clock
from analytics.mt5_calendar_utc_audit import UtcEvidenceError, _source_rows
from analytics.mt5_calendar_utc_probe import _utc_instant


FROZEN_START = date(2023, 1, 1)
FROZEN_END = date(2026, 11, 1)
PILOT_SCHEMA = "CATEGORY30_OFFICIAL_BEA_RESEARCH_PILOT_V1"
SOURCE_SCHEMA = "ALGIN_OFFICIAL_BEA_GDP_PCE_FULL_SNAPSHOTS_V1"
CODE_BY_PRODUCT = {
    "GDP": "gross-domestic-product-qq",
    "PCE": "pce-price-index-mm",
}


def _release_filename(url):
    return "bea-release-" + sha256(url.encode()).hexdigest()[:20] + ".html"


def _verify_old_pilot(source_dir: Path):
    """Validate all original BEA archive indexes, not just cached release data."""
    report_bytes = (source_dir / "report.json").read_bytes()
    report = json.loads(report_bytes)
    if (report.get("schema") != PILOT_SCHEMA
        or report.get("research_only") is not True
        or report.get("net_pnl_backtest_permitted") is not False
        or report.get("historical_eur_usd_news_completeness_attested") is not False):
        raise BeaEvidenceError("BEA_PILOT_SOURCE_CONTRACT_INVALID")
    indexes = report.get("archive_index_sources")
    if not isinstance(indexes, list) or len(indexes) != 8:
        raise BeaEvidenceError("BEA_PILOT_INDEX_INVENTORY_INVALID")
    page_keys = set()
    entries = {}
    for item in indexes:
        if not isinstance(item, dict):
            raise BeaEvidenceError("BEA_PILOT_INDEX_METADATA_INVALID")
        product, page = item.get("product"), item.get("page")
        if product not in PRODUCTS or type(page) is not int or not 0 <= page < 4:
            raise BeaEvidenceError("BEA_PILOT_INDEX_SCOPE_INVALID")
        key = (product, page)
        if key in page_keys or item.get("source") != archive_url(product, page):
            raise BeaEvidenceError("BEA_PILOT_INDEX_IDENTITY_INVALID")
        page_keys.add(key)
        raw = (source_dir / "snapshots" /
               f"bea-index-{product}-page{page}.html").read_bytes()
        if sha256(raw).hexdigest() != item.get("sha256"):
            raise BeaEvidenceError("BEA_PILOT_INDEX_SHA_MISMATCH")
        rows = archive_rows(raw, product=product, page=page)
        if len(rows) != item.get("row_count"):
            raise BeaEvidenceError("BEA_PILOT_INDEX_ROW_COUNT_MISMATCH")
        for entry in rows:
            if not FROZEN_START <= entry["publication_date"] < FROZEN_END:
                continue
            if entry["url"] in entries:
                raise BeaEvidenceError("BEA_PILOT_RELEASE_URL_DUPLICATE")
            entries[entry["url"]] = entry
    if page_keys != {(p, n) for p in PRODUCTS for n in range(4)}:
        raise BeaEvidenceError("BEA_PILOT_INDEX_PAGES_MISSING")
    counts = Counter(x["product"] for x in entries.values())
    if (dict(counts) != report.get("archive_release_inventory")
        or any(counts[p] < 30 for p in PRODUCTS)):
        raise BeaEvidenceError("BEA_PILOT_RELEASE_COUNT_MISMATCH")
    return report, entries, sha256(report_bytes).hexdigest()


def collect(source_dir: Path, output_dir: Path, *, getter=None):
    """Retrieve each listed BEA page, reusing 3 previously archived samples."""
    report, entries, report_digest = _verify_old_pilot(source_dir)
    fetch = download if getter is None else getter
    previous_samples = report.get("sample_release_sha256", {})
    if not isinstance(previous_samples, dict) or not set(previous_samples) <= set(entries):
        raise BeaEvidenceError("BEA_PILOT_SAMPLE_MANIFEST_INVALID")
    snapshots = {}
    releases = {}
    reused = 0
    without_official_clock = 0
    for url, entry in sorted(entries.items(), key=lambda pair: (
            pair[1]["publication_date"], pair[1]["product"], pair[0])):
        filename = _release_filename(url)
        if url in previous_samples:
            raw = (source_dir / "snapshots" / filename).read_bytes()
            if sha256(raw).hexdigest() != previous_samples[url]:
                raise BeaEvidenceError("BEA_PILOT_SAMPLE_SHA_MISMATCH")
            reused += 1
        else:
            raw = fetch(url)
        try:
            parsed = parse_release(raw, entry)
        except BeaEvidenceError as exc:
            if str(exc) != "BEA_RELEASE_EMBARGO_TIME_UNVERIFIED":
                raise BeaEvidenceError(
                    f"{exc}: {entry['product']} {entry['publication_date']} {url}") from None
            # The original publication's identity/date were already checked
            # by parse_release. Preserve its original HTML, but NO guessed
            # 08:30 clock. A BEA "Data Update" may not publish an embargo.
            parsed = None
            without_official_clock += 1
        if parsed is not None and not FROZEN_START <= _utc_instant(
                parsed["time_utc"]).date() < FROZEN_END:
            raise BeaEvidenceError("BEA_RELEASE_UTC_OUTSIDE_FROZEN_SCOPE")
        snapshots[filename] = raw
        releases[url] = {
            "product": entry["product"],
            "published_date": entry["publication_date"].isoformat(),
            "official_title": entry["title"],
            "official_utc": parsed["time_utc"] if parsed else None,
            "official_time_status": ("EXACT_EMBARGO_PUBLICATION_UTC" if parsed
                                     else "OFFICIAL_RELEASE_TIME_NOT_ATTESTED"),
            "raw_sha256": sha256(raw).hexdigest(),
            "source": url,
        }
    manifest = {
        "schema": SOURCE_SCHEMA,
        "research_only": True,
        "previous_pilot_report_sha256": report_digest,
        "previous_pilot_index_sha256_by_product_page": {
            f"{i['product']}:{i['page']}": i["sha256"]
            for i in report["archive_index_sources"]
        },
        "release_count": len(releases),
        "release_counts_by_product": dict(sorted(Counter(
            x["product"] for x in releases.values()).items())),
        "reused_prior_verified_article_count": reused,
        "official_releases_without_attested_time": without_official_clock,
        "releases": releases,
        "all_usd_eur_news_complete": False,
        "point_in_time_schedule_verified": False,
        "news_filter_backtest_permitted": False,
    }
    for name, data in snapshots.items():
        _write_once(output_dir / "snapshots" / name, data)
    _write_once(output_dir / "manifest.json",
                (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    return manifest


def official_from_snapshots(root: Path, old_pilot_dir: Path):
    old, entries, report_digest = _verify_old_pilot(old_pilot_dir)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("schema") != SOURCE_SCHEMA
        or manifest.get("research_only") is not True
        or manifest.get("news_filter_backtest_permitted") is not False
        or manifest.get("point_in_time_schedule_verified") is not False
        or manifest.get("all_usd_eur_news_complete") is not False
        or manifest.get("previous_pilot_report_sha256") != report_digest
        or set(manifest.get("releases", {})) != set(entries)
        or manifest.get("release_count") != len(entries)
        or manifest.get("previous_pilot_index_sha256_by_product_page") != {
            f"{i['product']}:{i['page']}": i["sha256"]
            for i in old["archive_index_sources"]}):
        raise BeaEvidenceError("BEA_FULL_SNAPSHOT_MANIFEST_INVALID")
    counts = Counter()
    for url, entry in entries.items():
        record = manifest["releases"][url]
        raw = (root / "snapshots" / _release_filename(url)).read_bytes()
        try:
            parsed = parse_release(raw, entry)
        except BeaEvidenceError as exc:
            if str(exc) != "BEA_RELEASE_EMBARGO_TIME_UNVERIFIED":
                raise
            parsed = None
        if (record.get("source") != url
            or record.get("product") != entry["product"]
            or record.get("published_date") != entry["publication_date"].isoformat()
            or record.get("official_title") != entry["title"]
            or record.get("official_utc") != (parsed["time_utc"] if parsed else None)
            or record.get("official_time_status") != (
                "EXACT_EMBARGO_PUBLICATION_UTC" if parsed
                else "OFFICIAL_RELEASE_TIME_NOT_ATTESTED")
            or record.get("raw_sha256") != sha256(raw).hexdigest()):
            raise BeaEvidenceError("BEA_FULL_OFFICIAL_ARTICLE_SHA_OR_IDENTITY_INVALID")
        counts[entry["product"]] += 1
    if dict(counts) != manifest.get("release_counts_by_product"):
        raise BeaEvidenceError("BEA_FULL_PRODUCT_COUNTS_INVALID")
    if sum(x["official_utc"] is None for x in manifest["releases"].values()) != (
            manifest.get("official_releases_without_attested_time")):
        raise BeaEvidenceError("BEA_FULL_UNTIMED_RELEASE_COUNT_INVALID")
    return manifest


def audit(raw, raw_manifest, official_manifest, *, raw_sha):
    rows, source_count = _source_rows(raw, raw_manifest, raw_sha, currency="USD")
    if (official_manifest.get("schema") != SOURCE_SCHEMA
        or not isinstance(official_manifest.get("releases"), dict)
        or not official_manifest["releases"]):
        raise BeaEvidenceError("BEA_FULL_AUDIT_SOURCE_INVALID")
    observations = []
    seen_product_day = set()
    for url, release in sorted(official_manifest["releases"].items()):
        product = release["product"]
        if product not in CODE_BY_PRODUCT or release.get("source") != url:
            raise BeaEvidenceError("BEA_FULL_AUDIT_PRODUCT_INVALID")
        if release.get("official_time_status") not in (
                "EXACT_EMBARGO_PUBLICATION_UTC", "OFFICIAL_RELEASE_TIME_NOT_ATTESTED"):
            raise BeaEvidenceError("BEA_FULL_AUDIT_CLOCK_STATUS_INVALID")
        has_time = release["official_time_status"] == "EXACT_EMBARGO_PUBLICATION_UTC"
        if has_time != (release.get("official_utc") is not None):
            raise BeaEvidenceError("BEA_FULL_AUDIT_CLOCK_PROVENANCE_INVALID")
        utc = _utc_instant(release["official_utc"]) if has_time else None
        day = utc.date().isoformat() if utc else release["published_date"]
        identity = (product, day)
        if identity in seen_product_day:
            raise BeaEvidenceError("BEA_OFFICIAL_MULTIPLE_SAME_PRODUCT_DAY")
        seen_product_day.add(identity)
        code = CODE_BY_PRODUCT[product]
        candidates = rows.get((day, code), [])
        item = {
            "day": day,
            "product": product,
            "mt5_event_code": code,
            "official_source": url,
            "official_source_sha256": release["raw_sha256"],
            "official_utc": release["official_utc"],
            "mt5_candidates": len(candidates),
            "mt5_value_id": None,
            "mt5_server_time": None,
            "server_minus_official_utc_seconds": None,
        }
        if not has_time:
            item["status"] = "BEA_OFFICIAL_RELEASE_CLOCK_UNVERIFIED"
        elif not candidates:
            item["status"] = "BEA_MT5_PRIMARY_CODE_ABSENT"
        elif len(candidates) > 1:
            item["status"] = "BEA_MT5_PRIMARY_CODE_AMBIGUOUS"
        else:
            row = candidates[0]
            item["mt5_value_id"] = row["value_id"]
            item["mt5_server_time"] = row["server_time"]
            if row["time_mode_code"] != "0":
                item["status"] = "BEA_MT5_TIME_MODE_NOT_EXACT"
            else:
                offset = int((_clock(row["server_time"]) -
                              utc.replace(tzinfo=None)).total_seconds())
                if abs(offset) > 14*3600 or offset % 3600:
                    item["status"] = "BEA_MT5_CLOCK_NOT_WHOLE_HOUR"
                else:
                    item["status"] = "BEA_ACTUAL_PUBLICATION_CLOCK_MATCH"
                    item["server_minus_official_utc_seconds"] = offset
        observations.append(item)
    if not observations:
        raise BeaEvidenceError("BEA_FULL_AUDIT_OBSERVATIONS_EMPTY")
    counts = Counter(x["status"] for x in observations)
    offsets = Counter(x["server_minus_official_utc_seconds"] for x in observations
                      if x["status"] == "BEA_ACTUAL_PUBLICATION_CLOCK_MATCH")
    return {
        "schema": "ALGIN_MT5_BEA_FULL_ACTUAL_RELEASE_CLOCK_V1",
        "research_only": True,
        "original_mt5_raw_sha256": raw_sha,
        "original_mt5_row_count": source_count,
        "official_release_count": len(observations),
        "official_release_count_by_product": official_manifest["release_counts_by_product"],
        "status_counts": dict(sorted(counts.items())),
        "observed_offset_seconds_counts": {str(x): offsets[x] for x in sorted(offsets)},
        "official_releases_without_attested_time": sum(
            x["status"] == "BEA_OFFICIAL_RELEASE_CLOCK_UNVERIFIED" for x in observations),
        "observations": sorted(observations, key=lambda e: (e["day"], e["product"])),
        "missing_mt5_primary_code_not_safe_news_free_day": True,
        "blanket_two_hour_correction_approved": False,
        "complete_usd_or_eur_calendar_attested": False,
        "point_in_time_realtime_schedule_attested": False,
        "news_filter_backtest_permitted": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--pilot-dir", required=True, type=Path)
    parser.add_argument("--official-dir", required=True, type=Path)
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--raw-manifest", type=Path)
    parser.add_argument("--source-sha256")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.collect:
        item = collect(args.pilot_dir, args.official_dir)
        print("ALGIN_BEA_FULL_OFFICIAL_ARCHIVE_RESEARCH_ONLY " + json.dumps({
            "release_count": item["release_count"],
            "reused_original_articles": item["reused_prior_verified_article_count"],
            "backtest_permitted": False,
        }, sort_keys=True), flush=True)
    if args.output:
        if not all((args.raw, args.raw_manifest, args.source_sha256)):
            raise BeaEvidenceError("BEA_FULL_AUDIT_ARGS_MISSING")
        official = official_from_snapshots(args.official_dir, args.pilot_dir)
        result = audit(args.raw.read_bytes(),
                       json.loads(args.raw_manifest.read_text(encoding="utf-8")),
                       official, raw_sha=args.source_sha256)
        _write_once(args.output,
                    (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
        print("ALGIN_BEA_FULL_MT5_CLOCK_RESEARCH_ONLY " + json.dumps({
            "release_count": result["official_release_count"],
            "statuses": result["status_counts"],
            "offsets": result["observed_offset_seconds_counts"],
            "backtest_permitted": False,
        }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (BeaEvidenceError, UtcEvidenceError, QuarterEvidenceError,
            ValueError, KeyError, OSError) as exc:
        value = (str(exc) if isinstance(exc, (BeaEvidenceError, UtcEvidenceError))
                 else "BEA_FULL_EVIDENCE_UNAVAILABLE")
        raise SystemExit("ALGIN_BEA_FULL_CLOCK_AUDIT_FAILED: " + value) from None
