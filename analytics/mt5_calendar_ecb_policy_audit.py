"""ECB original monetary-decision pages versus MT5 original server clock.

Research only. The ECB's *published schedule* is not evidence of the exact
actual publication second. The institutional 'CET' label is evaluated as
the Europe/Berlin civil clock, explicitly as a testable hypothesis, not as
a proven global MT5 server-time conversion.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from analytics.mt5_calendar_quarterly import QuarterEvidenceError, _clock
from analytics.mt5_calendar_utc_audit import UtcEvidenceError, _source_rows


ORIGIN = "https://www.ecb.europa.eu"
POLICY_URL = ORIGIN + "/press/pr/date/2022/html/ecb.pr220627~73acedf868.en.html"
# Explicit, source-derived releases. A source's date is checked against its
# original HTML; names/addresses alone are never used to certify a release.
RELEASES = {
    "2023-02-02": "ecb.mp230202~08a972ac76",
    "2023-03-16": "ecb.mp230316~aad5249f30",
    "2023-05-04": "ecb.mp230504~cdfd11a697",
    "2023-06-15": "ecb.mp230615~d34cddb4c6",
    "2023-07-27": "ecb.mp230727~da80cfcf24",
    "2023-09-14": "ecb.mp230914~aab39f8c21",
    "2023-10-26": "ecb.mp231026~6028cea576",
    "2023-12-14": "ecb.mp231214~9846e62f62",
    "2024-01-25": "ecb.mp240125~f738889bde",
    "2024-03-07": "ecb.mp240307~a5fa52b82b",
    "2024-04-11": "ecb.mp240411~1345644915",
    "2024-06-06": "ecb.mp240606~2148ecdb3c",
    "2024-07-18": "ecb.mp240718~b9e0ddd9d5",
    "2024-09-12": "ecb.mp240912~67cb23badb",
    "2024-10-17": "ecb.mp241017~aa366eaf20",
    "2024-12-12": "ecb.mp241212~2acab6e51e",
    "2025-01-30": "ecb.mp250130~530b29e622",
    "2025-03-06": "ecb.mp250306~d4340800b3",
    "2025-04-17": "ecb.mp250417~42727d0735",
    "2025-06-05": "ecb.mp250605~3b5f67d007",
    "2025-07-24": "ecb.mp250724~50bc70e13f",
    "2025-09-11": "ecb.mp250911~6afb7a9490",
    "2025-10-30": "ecb.mp251030~cf0540b5c0",
    "2025-12-18": "ecb.mp251218~58b0e415a6",
    "2026-02-05": "ecb.mp260205~001d26959b",
    "2026-03-19": "ecb.mp260319~3057739775",
    "2026-04-30": "ecb.mp260430~81b7179e6f",
    "2026-06-11": "ecb.mp260611~4d41bd5e83",
    "2026-07-23": "ecb.mp260723~29f24d99bc",
    "2026-09-10": "ecb.mp260910~314e508016",
    "2026-10-29": "ecb.mp261029~9a493adf17",
}
RATE_CODES = (
    "ecb-interest-rate-decision",
    "ecb-deposit-rate-decision",
    "ecb-marginal-lending-facility-rate-decision",
)
EXCLUDED_CODES = {
    "ecb-monetary-policy-statement": "DIFFERENT_OFFICIAL_DOCUMENT_PUBLICATION_PHASE",
    "ecb-monetary-policy-press-conference": "LATER_1445_OFFICIAL_START_TIME",
}
EURO_ZONE = ZoneInfo("Europe/Berlin")
MAX_HTML = 1_500_000


class EcbEvidenceError(ValueError):
    """Source unavailable or conflicting; do not infer a safe UTC timestamp."""


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class _VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.headings = []
        self.heading = None
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.ignored += 1
        elif tag == "h1":
            self.heading = []

    def handle_data(self, data):
        if self.ignored:
            return
        self.text.append(data)
        if self.heading is not None:
            self.heading.append(data)

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.ignored:
            self.ignored -= 1
        elif tag == "h1" and self.heading is not None:
            self.headings.append(" ".join("".join(self.heading).split()))
            self.heading = None


def _visible(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_HTML:
        raise EcbEvidenceError("ECB_HTML_SIZE_INVALID")
    try:
        parser = _VisibleText()
        parser.feed(raw.decode("utf-8-sig"))
    except UnicodeError as exc:
        raise EcbEvidenceError("ECB_HTML_ENCODING_INVALID") from exc
    return parser, " ".join(" ".join(parser.text).split())


def release_url(day):
    if day not in RELEASES:
        raise EcbEvidenceError("ECB_DAY_NOT_IN_APPROVED_HISTORICAL_CATALOG")
    year = day[:4]
    link = ORIGIN + f"/press/pr/date/{year}/html/{RELEASES[day]}.en.html"
    if RELEASES[day][6:12] != day[2:].replace("-", ""):
        raise EcbEvidenceError("ECB_RELEASE_FILENAME_DATE_MISMATCH")
    return link


def _allowed(url):
    part = urlsplit(url)
    if (part.scheme != "https" or part.hostname != "www.ecb.europa.eu"
        or part.port is not None or part.username is not None or part.password is not None
        or part.query or part.fragment or url not in
            ({POLICY_URL} | {release_url(x) for x in RELEASES})):
        raise EcbEvidenceError("ECB_UNAPPROVED_SOURCE_URL")


def download(url):
    _allowed(url)
    req = Request(url, headers={"Accept": "text/html",
                                "User-Agent": "AlginOfficialCalendarResearch/1.0"},
                  method="GET")
    try:
        with build_opener(_NoRedirects).open(req, timeout=16) as response:
            if (response.status != 200 or response.headers.get_content_type()
                    not in ("text/html", "application/xhtml+xml")):
                raise EcbEvidenceError("ECB_HTTP_CONTENT_INVALID")
            raw = response.read(MAX_HTML + 1)
    except HTTPError as exc:
        raise EcbEvidenceError(f"ECB_HTTP_{exc.code}") from None
    except (URLError, TimeoutError, OSError):
        raise EcbEvidenceError("ECB_OFFICIAL_HOST_UNAVAILABLE") from None
    _visible(raw)
    return raw


def verify_policy(raw):
    parser, text = _visible(raw)
    if ("New times for ECB’s monetary policy decisions and press conference"
        not in parser.headings
        or "27 June 2022" not in text
        or "14:15 CET" not in text
        or "14:45 CET" not in text
        or "15:00 CET" not in text):
        raise EcbEvidenceError("ECB_OFFICIAL_TIMING_POLICY_NOT_VERIFIED")


def verify_release(raw, day):
    if day not in RELEASES:
        raise EcbEvidenceError("ECB_UNKNOWN_RELEASE_DATE")
    parser, text = _visible(raw)
    expected = date.fromisoformat(day).strftime("%d %B %Y").lstrip("0")
    if ("Monetary policy decisions" not in parser.headings
        or not re.search(r"\b" + re.escape(expected) + r"\b", text)):
        raise EcbEvidenceError("ECB_OFFICIAL_RELEASE_IDENTITY_OR_DATE_INVALID")


def _write_once(path, content):
    if path.exists() or path.is_symlink():
        raise EcbEvidenceError("ECB_OUTPUT_ALREADY_EXISTS")
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as dest:
        dest.write(content)


def collect(dest, getter=None):
    """Acquire original ECB bytes once, with fail-closed inventory/hashes."""
    fetch = download if getter is None else getter
    policy = fetch(POLICY_URL)
    verify_policy(policy)
    snapshots = {"policy-2022.html": policy}
    proofs = {}
    for day in sorted(RELEASES):
        raw = fetch(release_url(day))
        verify_release(raw, day)
        name = "ecb-" + day + ".html"
        snapshots[name] = raw
        proofs[day] = {"source": release_url(day), "sha256": sha256(raw).hexdigest()}
    manifest = {
        "schema": "ALGIN_OFFICIAL_ECB_DECISION_SNAPSHOTS_V1",
        "research_only": True,
        "official_policy_source": POLICY_URL,
        "official_policy_sha256": sha256(policy).hexdigest(),
        "policy_local_clock": "14:15 ECB CET-labelled civil wall clock",
        "official_decision_page_count": len(proofs),
        "decisions": proofs,
        "actual_release_second_verified": False,
        "news_filter_backtest_permitted": False,
    }
    for name, data in snapshots.items():
        _write_once(dest / "snapshots" / name, data)
    _write_once(dest / "manifest.json",
                (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    return manifest


def official_from_snapshots(root):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("schema") != "ALGIN_OFFICIAL_ECB_DECISION_SNAPSHOTS_V1"
        or manifest.get("research_only") is not True
        or manifest.get("actual_release_second_verified") is not False
        or manifest.get("news_filter_backtest_permitted") is not False
        or manifest.get("official_policy_source") != POLICY_URL
        or manifest.get("official_decision_page_count") != len(RELEASES)
        or set(manifest.get("decisions", {})) != set(RELEASES)):
        raise EcbEvidenceError("ECB_SNAPSHOT_MANIFEST_INVALID")
    policy = (root / "snapshots" / "policy-2022.html").read_bytes()
    if sha256(policy).hexdigest() != manifest.get("official_policy_sha256"):
        raise EcbEvidenceError("ECB_POLICY_SHA_MISMATCH")
    verify_policy(policy)
    for day in sorted(RELEASES):
        raw = (root / "snapshots" / f"ecb-{day}.html").read_bytes()
        entry = manifest["decisions"][day]
        if (entry.get("source") != release_url(day)
            or sha256(raw).hexdigest() != entry.get("sha256")):
            raise EcbEvidenceError("ECB_DECISION_SHA_OR_SOURCE_MISMATCH")
        verify_release(raw, day)
    return manifest


def audit(raw, mt5_manifest, *, mt5_source_sha, official_manifest):
    by_code, source_count = _source_rows(raw, mt5_manifest, mt5_source_sha,
                                         currency="EUR")
    if (not isinstance(official_manifest, dict)
        or set(official_manifest.get("decisions", {})) != set(RELEASES)):
        raise EcbEvidenceError("ECB_OFFICIAL_DATE_INVENTORY_INVALID")
    observations = []
    for day in sorted(RELEASES):
        local = datetime.combine(date.fromisoformat(day), datetime.min.time(), tzinfo=EURO_ZONE)
        local = local.replace(hour=14, minute=15)
        expected_utc = local.astimezone(timezone.utc)
        for code in RATE_CODES:
            candidates = by_code.get((day, code), [])
            entry = {
                "date": day,
                "mt5_event_code": code,
                "official_source": release_url(day),
                "official_source_sha256": official_manifest["decisions"][day]["sha256"],
                "official_scheduled_civil_time": local.isoformat(),
                "hypothetical_scheduled_utc": expected_utc.isoformat().replace("+00:00", "Z"),
                "mt5_candidate_count": len(candidates),
                "mt5_value_id": None,
                "mt5_server_time": None,
                "server_minus_hypothetical_scheduled_utc_seconds": None,
            }
            if not candidates:
                entry["status"] = "EXPECTED_MT5_RATE_CODE_ABSENT"
            elif len(candidates) > 1:
                entry["status"] = "MT5_RATE_CODE_AMBIGUOUS"
            else:
                row = candidates[0]
                entry["mt5_value_id"] = row["value_id"]
                entry["mt5_server_time"] = row["server_time"]
                if row["time_mode_code"] != "0":
                    entry["status"] = "MT5_RATE_EVENT_TIME_NOT_EXACT"
                else:
                    delta = int((_clock(row["server_time"]) -
                                 expected_utc.replace(tzinfo=None)).total_seconds())
                    if abs(delta) > 14*3600 or delta % 3600:
                        entry["status"] = "RATE_CLOCK_NOT_WHOLE_HOUR"
                    else:
                        entry["status"] = "ECB_SCHEDULE_CLOCK_CORROBORATED_NOT_ACTUAL"
                        entry["server_minus_hypothetical_scheduled_utc_seconds"] = delta
            observations.append(entry)
    statuses = Counter(x["status"] for x in observations)
    offsets = Counter(x["server_minus_hypothetical_scheduled_utc_seconds"]
                      for x in observations
                      if x["status"] == "ECB_SCHEDULE_CLOCK_CORROBORATED_NOT_ACTUAL")
    return {
        "schema": "ALGIN_MT5_ECB_POLICY_SCHEDULE_CLOCK_AUDIT_V1",
        "research_only": True,
        "mt5_raw_sha256": mt5_source_sha,
        "mt5_raw_row_count": source_count,
        "ecb_official_decision_date_count": len(RELEASES),
        "ecb_official_policy_source": POLICY_URL,
        "ecb_official_policy_sha256": official_manifest["official_policy_sha256"],
        "status_counts": dict(sorted(statuses.items())),
        "observed_hypothetical_offset_seconds_counts": {str(x): offsets[x]
                                                         for x in sorted(offsets)},
        "observations": observations,
        "excluded_separate_event_families": EXCLUDED_CODES,
        "ecb_CET_as_Europe_Berlin_wall_time_verified": False,
        "exact_actual_publication_instant_attested": False,
        "blanket_two_hour_correction_approved": False,
        "general_mt5_utc_normalization_verified": False,
        "historic_as_known_then_calendar_verified": False,
        "news_filter_backtest_permitted": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--official-dir", type=Path, required=True)
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--mt5-manifest", type=Path)
    parser.add_argument("--source-sha256")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.collect:
        info = collect(args.official_dir)
        print("ALGIN_ECB_OFFICIAL_ARCHIVE_RESEARCH_ONLY " + json.dumps({
            "days": info["official_decision_page_count"], "backtest_permitted": False
        }), flush=True)
    if args.output:
        if not all((args.raw, args.mt5_manifest, args.source_sha256)):
            raise EcbEvidenceError("ECB_AUDIT_ARGS_MISSING")
        official = official_from_snapshots(args.official_dir)
        report = audit(args.raw.read_bytes(),
                       json.loads(args.mt5_manifest.read_text(encoding="utf-8")),
                       mt5_source_sha=args.source_sha256,
                       official_manifest=official)
        _write_once(args.output,
                    (json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
        print("ALGIN_ECB_POLICY_CLOCK_RESEARCH_ONLY " + json.dumps({
            "days": report["ecb_official_decision_date_count"],
            "statuses": report["status_counts"],
            "hypothetical_offsets": report["observed_hypothetical_offset_seconds_counts"],
            "backtest_permitted": False,
        }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (EcbEvidenceError, UtcEvidenceError, QuarterEvidenceError,
            ValueError, OSError, KeyError) as exc:
        msg = str(exc) if isinstance(exc, (EcbEvidenceError, UtcEvidenceError)) else "ECB_EVIDENCE_UNAVAILABLE"
        raise SystemExit("ALGIN_ECB_OFFICIAL_CLOCK_AUDIT_FAILED: " + msg) from None
