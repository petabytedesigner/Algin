"""Archived Eurostat euro-area HICP flash/final release vs original MT5.

Only the 92 original MT5 EU-group CPI date candidates are in scope. The
scheduled 11:00 Europe/Luxembourg release clock is NOT an attestation of
actual publication time nor of point-in-time calendar availability.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from analytics.mt5_calendar_eurostat_identity_audit import RAW_SHA256, SCHEMA
from analytics.mt5_calendar_quarterly import _clock


ORIGINAL_REPORT_SHA = "04656399cc82fb1712a6c256caed3e981956459e77d281045216b529eb77156b"
SOURCE_SCHEMA = "ALGIN_OFFICIAL_EUROSTAT_HICP_ORIGINAL_HTML_V1"
REPORT_SCHEMA = "ALGIN_MT5_EUROSTAT_HICP_FULL_PHASE_CLOCK_V1"
ZONE = ZoneInfo("Europe/Luxembourg")
MAX_HTML = 2_000_000
PILOT_ORIGINAL_SHA = {
    "06012023": "131371da07fd03ffe58d077b4e8ddd4e8e8cee0f370ac8641bb5ee55d38d436e",
    "18012023": "4d317c8c0d7ee3a4b7c06647f51b32f171f470b941fe9bc121654e643f4d0f78",
    "02102026": "d4cd9631dbebb2ef098fe5d5caf5acf6e86e56af4a5437d23f3c2fa6ffb1e0f4",
    "16102026": "343d1a47ab51b5583f6b53fc844bfaf453ae3b66d2eda5f544ddb8baee3836ad",
}
MONTHS = "January February March April May June July August September October November December".split()
_MONTH = "(?:" + "|".join(MONTHS) + ")"
_FLASH = re.compile(
    r"\bEuro area annual inflation is expected to be\b.{0,300}?"
    rf"\bin\s+({_MONTH})\s+(20\d{{2}})\b.{{0,220}}?"
    r"\baccording to a flash estimate\b", re.I | re.S)
_FINAL = re.compile(
    r"\bThe euro area annual inflation rate was\b.{0,280}?"
    rf"\bin\s+({_MONTH})\s+(20\d{{2}})\b", re.I | re.S)


class EurostatEvidenceError(ValueError):
    """Official source provenance, time or publication phase not attested."""


class _Visible(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skipping += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.skipping = max(0, self.skipping - 1)

    def handle_data(self, data):
        if self.skipping == 0 and data.strip():
            self.parts.append(" ".join(data.split()))


def _date_key(day):
    try:
        d = date.fromisoformat(day)
    except (ValueError, TypeError):
        raise EurostatEvidenceError("EUROSTAT_DAY_INVALID") from None
    if not date(2023, 1, 1) <= d < date(2026, 11, 1):
        raise EurostatEvidenceError("EUROSTAT_DAY_OUTSIDE_FROZEN_SCOPE")
    return d.strftime("%d%m%Y")


def candidate_url(day):
    key = _date_key(day)
    # This is a URL *candidate* constructed from an MT5 date. Actual official
    # identity is certified only after downloading and parsing the original.
    return f"https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-{key}-ap"


def _expected_reference_months():
    return {f"{y}-{m:02d}" for y in range(2022, 2027) for m in range(1, 13)
            if (y, m) >= (2022, 12) and (y, m) <= (2026, 9)}


def _report_observations(report_bytes):
    if sha256(report_bytes).hexdigest() != ORIGINAL_REPORT_SHA:
        raise EurostatEvidenceError("EUROSTAT_SOURCE_REPORT_SHA_MISMATCH")
    try:
        report = json.loads(report_bytes)
    except (ValueError, UnicodeError) as exc:
        raise EurostatEvidenceError("EUROSTAT_SOURCE_REPORT_JSON_INVALID") from exc
    rows = report.get("observations")
    if (report.get("schema") != SCHEMA or report.get("research_only") is not True
        or report.get("source_raw_sha256") != RAW_SHA256
        or report.get("backtest_news_filter_permitted") is not False
        or report.get("utc_calibration_verified") is not False
        or report.get("mt5_eu_cpi_primary_count") != 92
        or not isinstance(rows, list) or len(rows) != 92):
        raise EurostatEvidenceError("EUROSTAT_SOURCE_REPORT_CONTRACT_INVALID")
    by_day = {}
    for entry in rows:
        day = entry.get("mt5_server_date")
        _date_key(day)
        if (day in by_day or entry.get("mt5_event_id") != "999030013"
            or entry.get("companion_event_id") != "999030011"
            or entry.get("official_release_utc") is not None
            or entry.get("server_minus_official_utc_seconds") is not None):
            raise EurostatEvidenceError("EUROSTAT_SOURCE_REPORT_ROW_INVALID")
        by_day[day] = entry
    if len(by_day) != 92:
        raise EurostatEvidenceError("EUROSTAT_SOURCE_REPORT_DAYS_INVALID")
    return by_day


def parse_article(raw, day):
    """Authenticate article title, original publication day and reference month."""
    key = _date_key(day)
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_HTML:
        raise EurostatEvidenceError("EUROSTAT_OFFICIAL_HTML_SIZE_INVALID")
    try:
        html = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise EurostatEvidenceError("EUROSTAT_OFFICIAL_HTML_ENCODING_INVALID") from None
    title_match = re.search(r"<title[^>]*>([^<]{1,300})</title>", html, re.I)
    title = unescape(title_match.group(1)).strip() if title_match else ""
    if ("inflation" not in title.lower() or "euro area" not in title.lower()
        or "Eurostat" not in title):
        raise EurostatEvidenceError("EUROSTAT_OFFICIAL_WRONG_ARTICLE_TITLE")
    if not re.search(rf"\b2-{key}-ap\b", html, re.I):
        raise EurostatEvidenceError("EUROSTAT_OFFICIAL_PRODUCT_CODE_MISMATCH")
    parser = _Visible()
    parser.feed(html)
    text = " ".join(parser.parts)
    date_label = date.fromisoformat(day).strftime("%-d %B %Y")
    if not re.search(rf"\bEuro indicators\s+{re.escape(date_label)}\b", text, re.I):
        raise EurostatEvidenceError("EUROSTAT_OFFICIAL_PUBLICATION_DATE_UNATTESTED")
    fm, final = _FLASH.search(text), _FINAL.search(text)
    if (fm is None) == (final is None):
        raise EurostatEvidenceError("EUROSTAT_OFFICIAL_RELEASE_PHASE_AMBIGUOUS")
    phase, match = ("FLASH", fm) if fm is not None else ("FINAL", final)
    reference = date(int(match.group(2)), MONTHS.index(match.group(1).title()) + 1, 1)
    if reference.strftime("%Y-%m") not in _expected_reference_months():
        raise EurostatEvidenceError("EUROSTAT_OFFICIAL_REFERENCE_MONTH_OUT_OF_SCOPE")
    publication = date.fromisoformat(day)
    # 2024 HICP Methodological Manual: HICP releases are scheduled for 11:00
    # CET/CEST. This clock must NEVER be renamed 'actual publication UTC'.
    scheduled_local = datetime(publication.year, publication.month, publication.day,
                               11, 0, tzinfo=ZONE)
    utc = scheduled_local.astimezone(timezone.utc)
    return {
        "publication_day": day,
        "product_code": f"2-{key}-AP",
        "official_title": title,
        "phase": phase,
        "reference_month": reference.strftime("%Y-%m"),
        "scheduled_local": scheduled_local.isoformat(),
        "scheduled_utc": utc.isoformat().replace("+00:00", "Z"),
        "clock_provenance": "HICP_METHOD_MANUAL_SCHEDULED_11_CET_CEST_NOT_ACTUAL_POST_TIME",
        "url": candidate_url(day),
    }


def download_article(url):
    if not (url.startswith("https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-")
            and url.endswith("-ap")):
        raise EurostatEvidenceError("EUROSTAT_DOWNLOAD_URL_UNAPPROVED")
    # The four primary pages were initially obtained successfully with curl
    # in GitHub Actions. Keep the same transport, bounded automatic retry for
    # 429/5xx responses, and a fixed inter-request pause to respect Eurostat.
    cmd = ["curl", "--fail", "--location", "--silent", "--show-error",
           "--retry", "2", "--retry-delay", "12",
           "--connect-timeout", "15", "--max-time", "40",
           "--max-redirs", "3", "--proto-redir", "=https",
           "--max-filesize", str(MAX_HTML),
           "--user-agent", "Algin-Historical-Release-Verification/1.0 (+public research)",
           "--write-out", "%{stderr}HTTP_STATUS:%{http_code} FINAL_URL:%{url_effective}\n",
           url]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=180, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise EurostatEvidenceError("EUROSTAT_DOWNLOAD_NETWORK_UNAVAILABLE") from None
    lines = result.stderr.decode("utf-8", "replace")
    stamp = re.search(r"HTTP_STATUS:(\d{3}) FINAL_URL:(\S+)", lines)
    if result.returncode or stamp is None or stamp.group(1) != "200":
        code = stamp.group(1) if stamp else "UNKNOWN"
        raise EurostatEvidenceError(f"EUROSTAT_HTTP_{code}_CURL_EXIT_{result.returncode}")
    final = urlsplit(stamp.group(2))
    if (final.hostname != "ec.europa.eu"
        or not final.path.lower().endswith(urlsplit(url).path.lower().split("/")[-1])):
        raise EurostatEvidenceError("EUROSTAT_REDIRECT_INVALID")
    if not 0 < len(result.stdout) <= MAX_HTML:
        raise EurostatEvidenceError("EUROSTAT_DOWNLOAD_SIZE_INVALID")
    return result.stdout


def _write_once(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise EurostatEvidenceError("EUROSTAT_EVIDENCE_OVERWRITE_DIFFERENT_BYTES")
    else:
        path.write_bytes(data)


def _phase_coverage(entries):
    by_reference = defaultdict(list)
    for entry in entries.values():
        by_reference[entry["reference_month"]].append(entry["phase"])
    if (set(by_reference) != _expected_reference_months()
        or any(sorted(p) != ["FINAL", "FLASH"] for p in by_reference.values())):
        raise EurostatEvidenceError("EUROSTAT_REFERENCE_MONTH_PHASE_COVERAGE_INVALID")
    return dict(sorted((month, sorted(phases)) for month, phases in by_reference.items()))


def collect(original_report_bytes, pilot_dir, official_dir, *, fetch=None):
    source = _report_observations(original_report_bytes)
    getter = download_article if fetch is None else fetch
    releases = {}
    snapshots = {}
    for day, row in sorted(source.items()):
        key = _date_key(day)
        saved = official_dir / "original_pages" / f"{key}.html"
        if saved.exists():
            raw = saved.read_bytes()
        elif key in PILOT_ORIGINAL_SHA:
            raw = (pilot_dir / f"{key}.html").read_bytes()
            if sha256(raw).hexdigest() != PILOT_ORIGINAL_SHA[key]:
                raise EurostatEvidenceError("EUROSTAT_PILOT_ORIGINAL_SHA_MISMATCH")
        else:
            try:
                raw = getter(candidate_url(day))
            except EurostatEvidenceError as exc:
                raise EurostatEvidenceError(f"{exc}: {day} {candidate_url(day)}") from None
            if fetch is None:
                time.sleep(4)  # polite pacing for public statistical server
        parsed = parse_article(raw, day)
        _write_once(saved, raw)  # retain validated pages even if a later page fails
        if fetch is None:
            print(f"VERIFIED_EUROSTAT_PAGE {day} {parsed['phase']} "
                  f"{parsed['reference_month']} SHA256={sha256(raw).hexdigest()}", flush=True)
        snapshots[f"{key}.html"] = raw
        releases[day] = {
            **parsed, "original_html_sha256": sha256(raw).hexdigest(),
            "mt5_value_id": row["mt5_value_id"],
        }
    cover = _phase_coverage(releases)
    manifest = {
        "schema": SOURCE_SCHEMA,
        "research_only": True,
        "source_original_mt5_raw_sha256": RAW_SHA256,
        "source_identity_report_sha256": ORIGINAL_REPORT_SHA,
        "original_pilot_artifact_run": 46710381551,
        "official_article_count": len(releases),
        "reused_original_pilot_count": len(PILOT_ORIGINAL_SHA),
        "counts_by_phase": dict(sorted(Counter(e["phase"] for e in releases.values()).items())),
        "complete_reference_month_phase_pairs": len(cover),
        "reference_month_phase_inventory": cover,
        "original_articles": releases,
        "actual_publication_utc_attested": False,
        "point_in_time_calendar_attested": False,
        "all_usd_eur_news_complete": False,
        "news_filter_backtest_permitted": False,
    }
    for filename, data in snapshots.items():
        _write_once(official_dir / "original_pages" / filename, data)
    _write_once(official_dir / "manifest.json",
                (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    return manifest


def replay(original_report_bytes, official_dir):
    source = _report_observations(original_report_bytes)
    manifest = json.loads((official_dir / "manifest.json").read_bytes())
    releases = manifest.get("original_articles")
    if (manifest.get("schema") != SOURCE_SCHEMA
        or manifest.get("research_only") is not True
        or manifest.get("source_identity_report_sha256") != ORIGINAL_REPORT_SHA
        or manifest.get("source_original_mt5_raw_sha256") != RAW_SHA256
        or manifest.get("news_filter_backtest_permitted") is not False
        or manifest.get("actual_publication_utc_attested") is not False
        or manifest.get("point_in_time_calendar_attested") is not False
        or not isinstance(releases, dict) or set(releases) != set(source)
        or manifest.get("official_article_count") != 92):
        raise EurostatEvidenceError("EUROSTAT_FULL_MANIFEST_INVALID")
    observations = []
    for day, row in sorted(source.items()):
        key = _date_key(day)
        raw = (official_dir / "original_pages" / f"{key}.html").read_bytes()
        digest = sha256(raw).hexdigest()
        record = releases[day]
        if (record != {**parse_article(raw, day), "original_html_sha256": digest,
                       "mt5_value_id": row["mt5_value_id"]}):
            raise EurostatEvidenceError("EUROSTAT_ORIGINAL_ARTICLE_HASH_OR_IDENTITY_MISMATCH")
        if key in PILOT_ORIGINAL_SHA and digest != PILOT_ORIGINAL_SHA[key]:
            raise EurostatEvidenceError("EUROSTAT_PILOT_SHA_REPLAY_MISMATCH")
        original_clock = _clock(row["mt5_server_time_unconverted"])
        schedule_utc = datetime.fromisoformat(record["scheduled_utc"].replace("Z", "+00:00"))
        offset = int((original_clock - schedule_utc.replace(tzinfo=None)).total_seconds())
        observations.append({
            "day": day, "mt5_original_server_time": row["mt5_server_time_unconverted"],
            "mt5_value_id": row["mt5_value_id"], "official_source": record["url"],
            "official_html_sha256": digest, "reference_month": record["reference_month"],
            "phase": record["phase"], "official_scheduled_utc_not_actual": record["scheduled_utc"],
            "mt5_server_minus_scheduled_utc_seconds": offset,
            "actual_official_publication_utc": None,
        })
    cover = _phase_coverage(releases)
    if (manifest.get("complete_reference_month_phase_pairs") != len(cover)
        or manifest.get("reference_month_phase_inventory") != cover
        or manifest.get("counts_by_phase") != {"FINAL": 46, "FLASH": 46}
        or manifest.get("reused_original_pilot_count") != len(PILOT_ORIGINAL_SHA)):
        raise EurostatEvidenceError("EUROSTAT_FULL_PHASE_COUNTS_INVALID")
    counts = Counter(x["mt5_server_minus_scheduled_utc_seconds"] for x in observations)
    return {
        "schema": REPORT_SCHEMA, "research_only": True,
        "source_mt5_raw_sha256": RAW_SHA256,
        "source_original_eurostat_manifest_sha256": sha256(
            (official_dir / "manifest.json").read_bytes()).hexdigest(),
        "reference_month_count": len(cover),
        "original_eurostat_page_count": len(observations),
        "flash_count": 46, "final_count": 46,
        "mt5_minus_official_scheduled_utc_seconds_counts": {
            str(k): counts[k] for k in sorted(counts)},
        "observations": observations,
        "mt5_country_999_statistical_series_identical_to_eurozone_hicp_attested": False,
        "actual_release_instant_attested": False,
        "independent_complete_release_archive_attested": False,
        "point_in_time_calendar_attested": False,
        "backtest_news_filter_permitted": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--collect", action="store_true")
    mode.add_argument("--replay", action="store_true")
    parser.add_argument("--identity-report", type=Path, required=True)
    parser.add_argument("--official-dir", type=Path, required=True)
    parser.add_argument("--pilot-dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = args.identity_report.read_bytes()
    if args.collect:
        if args.pilot_dir is None:
            parser.error("--pilot-dir required for --collect")
        result = collect(report, args.pilot_dir, args.official_dir)
    else:
        if args.output is None:
            parser.error("--output required for --replay")
        result = replay(report, args.official_dir)
        _write_once(args.output, (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    print(json.dumps({k: v for k, v in result.items()
                      if k not in ("original_articles", "observations", "reference_month_phase_inventory")},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
