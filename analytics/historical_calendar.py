"""Offline research-only EUR/USD entry gate; never a live news provider."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import io
import json
import zipfile

ARCHIVE_SHA256 = "8b74ada28a63c5148ba667dbad6d6dcff9cc27cf18ba693a8a3af58b3e1f695e"
SCENARIOS = ("reference", "sensitivity")
# Conservative interior of observed calendar dates, not completeness proof.
START = datetime(2023, 1, 4, tzinfo=timezone.utc)
END = datetime(2026, 10, 30, tzinfo=timezone.utc)


def utc(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError("Explicit UTC timestamp required")
    return value.astimezone(timezone.utc)


class HistoricalCalendar:
    def __init__(self, archive, *, scenario):
        if scenario not in SCENARIOS:
            raise ValueError("Explicit research scenario required")
        raw = Path(archive).read_bytes()
        if hashlib.sha256(raw).hexdigest() != ARCHIVE_SHA256:
            raise ValueError("Unexpected calendar archive digest")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            rows = [json.loads(line) for line in z.read("data/high_research.jsonl").splitlines()]
        if len(rows) != 2490 or len({r["value_id"] for r in rows}) != 2490:
            raise ValueError("Calendar coverage mismatch")
        self.scenario = scenario
        intervals = []
        uncertain = []
        for r in rows:
            if (r["currency"] not in ("EUR", "USD") or r["research_only"] is not True
                or r["historical_news_filter_permitted"] is not False):
                raise ValueError("Unexpected research contract")
            key = "reference_windows_10m" if scenario == "reference" else "sensitivity_windows_10m"
            windows = r[key]
            if r["date_only"] or not windows:
                uncertain.append((*map(utc, r["original_modeled_envelope_utc"]), r["value_id"]))
            for a, b in windows:
                intervals.append((utc(a), utc(b), r["value_id"]))
            if scenario == "reference" and r["requires_uncertainty_handling"]:
                uncertain.append((*map(utc, r["original_modeled_envelope_utc"]), r["value_id"]))
        self.intervals = tuple(sorted(intervals))
        self.uncertain = tuple(sorted(set(uncertain)))

    def evaluate_entry(self, timestamp, *, instrument):
        """Evaluate proposed execution instant, not candle start or position exit."""
        t = utc(timestamp)
        result = dict(research_only=True, historical_news_filter_permitted=False,
                      scenario=self.scenario, timestamp=t.isoformat(), hypothetical_entry_allowed=False)
        if instrument != "EUR_USD" or not START <= t < END:
            return dict(result, status="OUTSIDE_RESEARCH_SCOPE", event_ids=[])
        matches = sorted({i for a,b,i in self.intervals if a <= t <= b})
        unknown = sorted({i for a,b,i in self.uncertain if a <= t <= b})
        if matches:
            return dict(result, status="MODELED_NEWS_BLOCK", event_ids=matches,
                        uncertain_event_ids=unknown)
        if unknown:
            return dict(result, status="MODELED_TIMING_UNKNOWN", event_ids=unknown)
        return dict(result, status="NO_MODELED_BLOCK", event_ids=[],
                    hypothetical_entry_allowed=True)  # hypothetical scenario only, never actual clearance


def annotate_candidates(calendar, candidates):
    """Attach a research entry decision to each historical signal, without trades."""
    return [dict(candidate, historical_news=calendar.evaluate_entry(
        candidate["decision_utc"], instrument="EUR_USD")) for candidate in candidates]
