"""Immutable historical inputs. Download only pre-existing GitHub artifacts."""
import csv
import hashlib
import json
import subprocess
import zipfile
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parent / 'design' / 'burime'
MANIFEST = HERE / 'inputs.json'
REPO = 'petabytedesigner/Algin'
UTC = timezone.utc
EPOCH = datetime(1970, 1, 1)
ZONE = ZoneInfo('Europe/Helsinki')
MONTHS = [f'{y:04d}-{m:02d}' for y in range(2023, 2027) for m in range(1, 13)
          if (y, m) <= (2026, 10)]


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as source:
        for chunk in iter(lambda: source.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def checked(path, digest, size=None):
    if (size is not None and path.stat().st_size != size) or sha(path) != digest:
        raise ValueError(f'input integrity mismatch: {path.name}')


def load_manifest():
    data = json.loads(MANIFEST.read_text())
    if [row['month'] for row in data['months']] != MONTHS:
        raise ValueError('month inventory mismatch')
    for name, digest in data['calendar'].items():
        checked(DESIGN / 'C' / name, digest)
    return data


@lru_cache(maxsize=256)
def raw_hour_offset(hour):
    # UTC is a modeled coordinate, never a claim about actual server timezone.
    local = EPOCH + timedelta(hours=hour)
    possibilities = set()
    for fold in (0, 1):
        candidate = local.replace(tzinfo=ZONE, fold=fold).astimezone(UTC)
        if candidate.astimezone(ZONE).replace(tzinfo=None) == local:
            possibilities.add(int((local - candidate.replace(tzinfo=None)).total_seconds()) * 1000)
    if len(possibilities) != 1:
        raise ValueError('ambiguous/nonexistent raw hour: ' + local.isoformat())
    return possibilities.pop()


def utc_ms(raw_ms):
    return raw_ms - raw_hour_offset(raw_ms // 3_600_000)


def instant(ms):
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=ms)


def millis(t):
    return int((t - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1))


def month_boundary(month):
    raw = int((datetime.fromisoformat(month + '-01') - EPOCH).total_seconds() * 1000)
    return utc_ms(raw)


def following(month):
    y, m = map(int, month.split('-'))
    return f'{y + (m == 12):04d}-{m % 12 + 1:02d}'


def download(row, archive):
    with archive.open('wb') as f:
        subprocess.run(['gh', 'api', f'repos/{REPO}/actions/artifacts/{row["artifact_id"]}/zip'],
                       stdout=f, check=True)


def prepare_month(row, folder, aggregator, input_dir=None):
    """Validate archive bytes, raw bytes, and reconstructed bars before replay."""
    folder.mkdir(parents=True, exist_ok=True)
    month = row['month']
    archive = folder / 'source.zip'
    raw = folder / 'ticks.csv'
    bars = folder / 'bars.csv'
    if input_dir is None:
        download(row, archive)
    else:
        archive = Path(input_dir) / f'mt5-raw-ticks-{month}.zip'
    checked(archive, row['archive_sha256'], row['archive_bytes'])
    # Extract exactly the intended member, never arbitrary archive paths.
    with zipfile.ZipFile(archive) as z, z.open('algin_tick_month.csv') as f, raw.open('wb') as out:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            out.write(chunk)
    checked(raw, row['raw_sha256'])
    with raw.open('rb') as inp, bars.open('wb') as out:
        subprocess.run([str(aggregator)], stdin=inp, stdout=out, check=True)
    checked(bars, row['bars_sha256'])
    with bars.open() as f:
        counts = [list(map(int, r)) for r in csv.reader(f)]
    if (len(counts), sum(r[5] for r in counts), sum(r[6] for r in counts)) != (
            row['bars'], row['rows'], row['zero_ticks']):
        raise ValueError('bar count mismatch')
    return raw, counts


def ticks(path):
    """Read sequentially and preserve same-millisecond ordinal and raw flags."""
    with path.open('rb') as f:
        if f.readline().strip() != b'time_msc_raw,bid,ask,flags':
            raise ValueError('tick schema')
        previous = -1
        ordinal = 0
        for line in f:
            raw, bid, ask, flags = line.rstrip().split(b',')
            raw = int(raw)
            timestamp = utc_ms(raw)
            if timestamp < previous:
                raise ValueError('UTC candidate regressed')
            ordinal = ordinal + 1 if timestamp == previous else 0
            previous = timestamp
            yield timestamp, ordinal, bid.decode('ascii'), ask.decode('ascii'), int(flags)
