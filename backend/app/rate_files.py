"""Loads local rates from the states' own files.

    python -m app.rate_files              every state below
    python -m app.rate_files WA TX        some states
    python -m app.rate_files --dir DIR    use files already downloaded to DIR (same file names)

Run it once after setup and again each quarter. Each state is loaded in its own transaction, so a failed download leaves
the earlier rates in place.

  19 Streamlined states  rate and boundary files the states publish through the Streamlined Governing Board, by ZIP and ZIP+4
  TX, IL, CA             city files from the state tax agency
  NY, FL                 county lists the state tax agency publishes as PDF
"""
import argparse
import csv
import io
import json
import re
import ssl
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .models import LocalRate, RateArea, RateFile
from .seed.common import BASELINE

SST = "https://www.streamlinedsalestax.org/ratesandboundry"
SST_STATES = {"AR": "05", "GA": "13", "IA": "19", "KS": "20", "MN": "27", "NE": "31", "NV": "32", "NC": "37", "ND": "38", "OH": "39", "OK": "40", "SD": "46", "TN": "47", "UT": "49", "VT": "50", "WA": "53", "WV": "54", "WI": "55", "WY": "56"}
TX = "https://comptroller.texas.gov/taxes/sales/docs/city-rates.xlsx"
CA = "https://cdtfa.ca.gov/taxes-and-fees/"
IL = "https://tax.illinois.gov/content/dam/soi/en/web/tax/research/taxrates/documents/salestaxrates/"
NY = "https://www.tax.ny.gov/pdf/publications/sales/pub718.pdf"
FL = "https://floridarevenue.com/Forms_library/current/dr15dss_{:02d}.pdf"
CA_STATEWIDE, IL_STATE, NY_STATE = Decimal("0.0725"), Decimal("0.0625"), Decimal("0.04")
# The app's statewide rate for these two includes tax the files count in the county rate, so the county rate is reduced by it.
IN_COUNTY_RATE = {"NV": Decimal("0.0685"), "UT": Decimal("0.0125")}
COUNTIES = json.loads((Path(__file__).parent / "seed" / "counties.json").read_text("utf-8"))
BOROUGHS = {"New York": "New York (Manhattan)", "Kings": "Kings (Brooklyn)", "Queens": "Queens", "Bronx": "Bronx", "Richmond": "Richmond (Staten Island)"}
NYC_NAMES = {"New York": "New York", "New York City": "New York", "Manhattan": "New York", "Brooklyn": "Kings", "Bronx": "Bronx", "Staten Island": "Richmond"}


def _tls() -> ssl.SSLContext:
    """The computer's own certificates, plus the certifi list where it is installed: a new Windows computer can lack some."""
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except ImportError:
        pass
    return context


def _open(url: str, timeout: int):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "sales-tax-rate-loader"}), timeout=timeout, context=_tls())


class Source:
    """Fetches a URL, or reads the same file name from a folder."""

    def __init__(self, folder: Path | None = None):
        self.folder = folder
        self._tmp = tempfile.TemporaryDirectory(prefix="rates-", ignore_cleanup_errors=True)

    def get(self, url: str) -> Path:
        name = urllib.parse.unquote(url.rstrip("/").rsplit("/", 1)[-1])
        if self.folder:
            return self.folder / name
        path = Path(self._tmp.name) / name
        with _open(url, 180) as r, open(path, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        return path

    def listing(self, url: str, pattern: str) -> list[str]:
        if self.folder:
            return sorted(p.name for p in self.folder.iterdir() if re.fullmatch(pattern, p.name))
        with _open(url, 60) as r:
            return sorted(set(re.findall(pattern, r.read().decode("utf-8", "replace"))))


def _day(s: str) -> date:
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def _end(s: str) -> date | None:
    return None if int(s[:4]) >= 2075 else _day(s)


def _add(db: Session, st: str, name: str, url: str, rates: int, ranges: int = 0) -> RateFile:
    f = RateFile(state=st, name=name, url=url, rates=rates, ranges=ranges)
    db.add(f)
    db.flush()
    return f


# --- Streamlined states -----------------------------------------------------------------------------

def _lines(path: Path):
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z, z.open(z.infolist()[0]) as f:
            yield from f
    else:
        with open(path, "rb") as f:
            yield from f


def _parts(r: list[str]) -> str:
    """Rate codes on a boundary row: county, place, then up to 20 pairs of special district code and type."""
    out = []
    if r[24]:
        out.append("00:" + r[24].zfill(3))
    if r[25]:
        out.append("01:" + r[25].zfill(5))
    i = 29
    while i < len(r) - 1:
        if not r[i] or r[i].upper() == "ST":
            i += 1
        else:  # the two files do not always agree on a district's type, so only its code is used
            out.append(f"S:{r[i]}")
            i += 2
    return ",".join(out)


def read_boundaries(path: Path, today: date):
    """Returns (rows for rate_areas, city name by place code)."""
    ranges: dict[tuple, list] = defaultdict(list)
    whole: set[tuple] = set()
    seen: dict[tuple, set] = defaultdict(set)
    names: dict[str, Counter] = defaultdict(Counter)
    floor, now = BASELINE.strftime("%Y%m%d"), today.strftime("%Y%m%d")
    for raw in _lines(path):
        r = [c.strip() for c in raw.decode("utf-8-sig", "replace").rstrip("\r\n").split(",")]
        if len(r) < 26 or r[2] < floor:
            continue
        kind = r[0].upper()
        if kind == "A":
            if r[2] < now or not r[15].isdigit():
                continue
            p = _parts(r)
            if r[25] and r[14]:
                names[r[25].zfill(5)][r[14].title()] += 1
            seen[(r[15].zfill(5), int(r[16]) if r[16].isdigit() else -1)].add((p, r[1], r[2]))
        elif kind in "Z4" and r[17].isdigit() and r[19].isdigit():
            p = _parts(r)
            for z in range(int(r[17]), int(r[19]) + 1):
                if kind == "Z":
                    whole.add((f"{z:05d}", p, r[1], r[2]))
                else:
                    ranges[(f"{z:05d}", p, r[1], r[2])].append((int(r[18] or 0) if z == int(r[17]) else 0, int(r[20] or 9999) if z == int(r[19]) else 9999))
    rows = [(z, "Z", 0, 9999, p, a, b) for z, p, a, b in whole]
    covered: dict[str, list] = defaultdict(list)
    for (z, p, a, b), spans in ranges.items():
        for lo, hi in _merge(spans):
            rows.append((z, "4", lo, hi, p, a, b))
            if b >= now:
                covered[z].append((lo, hi))
    covered = {z: _merge(v) for z, v in covered.items()}
    # Address rows fill the ZIP+4s the range rows leave out, but only where every address in the ZIP+4 agrees.
    extra: dict[tuple, list] = defaultdict(list)
    for (z, plus4), found in seen.items():
        if plus4 < 0 or any(lo <= plus4 <= hi for lo, hi in covered.get(z, ())):
            continue
        if len({p for p, _, _ in found}) == 1:
            p = next(iter(found))[0]
            extra[(z, p, max(a for _, a, _ in found), min(b for _, _, b in found))].append((plus4, plus4))
    for (z, p, a, b), spans in extra.items():
        rows += [(z, "A", lo, hi, p, a, b) for lo, hi in _merge(spans)]
    best = {code: c.most_common(1)[0] + (c.total(),) for code, c in names.items()}
    return rows, {code: name for code, (name, n, total) in best.items() if n >= 0.7 * total}


def _merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for lo, hi in sorted(spans):
        if out and lo <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return [(a, b) for a, b in out]


def load_streamlined(db: Session, src: Source, st: str, today: date) -> RateFile:
    latest = lambda kind: _latest(src.listing(f"{SST}/{'Rates' if kind == 'R' else 'Boundary'}/", rf"{st}{kind}\d{{4}}Q\d[A-Za-z]{{3}}\d{{1,2}}\.(?:zip|csv)"))
    rate_name, area_name = latest("R"), latest("B")
    url = f"{SST}/Rates/{rate_name}"
    areas, names = read_boundaries(src.get(f"{SST}/Boundary/{area_name}"), today)
    rates = []
    text = "".join(b.decode("utf-8-sig", "replace") for b in _lines(src.get(url)))
    lines = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text)) if len(r) >= 9]
    # States that exempt groceries outright repeat the general rate in the grocery columns, so those say nothing.
    grocery = any(r[1] == "45" and Decimal(r[4] or 0) != Decimal(r[6] or 0) and _end(r[8]) is None for r in lines)
    for r in lines:
        if r[1] == "45" or r[8] < BASELINE.strftime("%Y%m%d"):
            continue
        kind, code, rate, food = r[1].zfill(2), r[2], Decimal(r[4] or 0), Decimal(r[6] or 0)
        level = {"00": "county", "01": "city"}.get(kind, "district")
        code = code.zfill(3) if kind == "00" else code.zfill(5) if kind == "01" else code
        if kind == "00":
            label = COUNTIES[SST_STATES[st]].get(code, f"County code {code}")
        elif kind == "01":
            label = f"{names[code]} (place {code})" if code in names else f"City or town, place code {code}"
        else:
            label = f"Location {code}" if st == "WA" else f"Special district {code}"
        if st in IN_COUNTY_RATE and kind == "00":
            rate, label = rate - IN_COUNTY_RATE[st], label + " (above the statewide rate)"
        if st == "SD" and kind == "49":  # tribal areas: the listed rate stands in for the state tax
            rate, food, label = Decimal(0), Decimal(0), f"Tribal area {code}, whose tax replaces the state's"
        rates.append(dict(state=st, kind=level, jurisdiction=label, code=f"{kind if level != 'district' else 'S'}:{code}", rate=rate, food_rate=food if grocery else None, effective_from=_day(r[7]), effective_to=_end(r[8])))
    if not rates or not areas:
        raise ValueError("the files hold no usable rows")
    # These files carry their own history, so a new file replaces the earlier copy in full.
    db.execute(delete(RateArea).where(RateArea.state == st))
    db.execute(delete(LocalRate).where(LocalRate.state == st, LocalRate.file_id.is_not(None)))
    f = _add(db, st, f"{rate_name} and {area_name}", url, len(rates), len(areas))
    db.add_all(LocalRate(**r, area=r["code"], file_id=f.id, source_url=url, confidence="VERIFIED", verified_on=today) for r in rates)
    db.flush()
    with db.connection().connection.cursor() as cur, cur.copy("COPY rate_areas (state, zip, source, low, high, parts, effective_from, effective_to) FROM STDIN") as copy:
        for z, kind, lo, hi, p, a, b in areas:
            copy.write_row((st, z, kind, lo, hi, p, _day(a), _end(b)))
    return f


MONTHS = {m: i for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), 1)}


def _latest(names: list[str]) -> str:
    if not names:
        raise ValueError("no file is listed for this state")
    def key(n):
        m = re.match(r"..[RB](\d{4})Q(\d)([A-Za-z]{3})(\d+)", n)
        return int(m[1]), int(m[2]), MONTHS[m[3].upper()], int(m[4])
    return max(names, key=key)


# --- State agency lists -----------------------------------------------------------------------------

def merge_rates(db: Session, st: str, name: str, url: str, rows: list[dict], starts: date | None, today: date) -> RateFile:
    """Adds a list to what is on file. A changed rate closes the old row the day before; old rows are never edited or removed.

    `starts` is given for lists that show one moment: places missing from such a list are closed too."""
    if not rows:
        raise ValueError("no rates could be read")
    key = lambda r: (r["area"], r["kind"], r["jurisdiction"])
    held: dict[tuple, list[LocalRate]] = defaultdict(list)
    for r in db.scalars(select(LocalRate).where(LocalRate.state == st, LocalRate.file_id.is_not(None)).order_by(LocalRate.effective_from)):
        held[(r.area, r.kind, r.jurisdiction)].append(r)
    f = _add(db, st, name, url, len(rows))
    listed = set()
    for r in sorted(rows, key=lambda r: r["effective_from"]):
        k = key(r)
        listed.add(k)
        old = held[k]
        last = old[-1] if old else None
        if last and last.effective_from >= r["effective_from"]:
            continue  # on file already
        if last and last.effective_to is None:
            if (last.rate, last.food_rate) == (r["rate"], r.get("food_rate")):
                continue
            last.effective_to = r["effective_from"] - timedelta(days=1)
        new = LocalRate(**{"state": st, "file_id": f.id, "source_url": url, "confidence": "VERIFIED", "verified_on": today} | r)
        db.add(new)
        old.append(new)
    if starts:
        for k, old in held.items():
            if k not in listed and old and old[-1].effective_to is None and old[-1].effective_from < starts:
                old[-1].effective_to = starts - timedelta(days=1)
    db.flush()
    return f


def load_texas(db: Session, src: Source, st: str, today: date) -> RateFile:
    from openpyxl import load_workbook
    sheet = load_workbook(src.get(TX), read_only=True).worksheets[0]
    m = re.fullmatch(r"([A-Za-z]{3})[a-z]*\s*'?(\d\d)", sheet.title.strip())
    if not m:
        raise ValueError(f"the sheet name {sheet.title!r} does not give an effective month")
    starts = date(2000 + int(m[2]), MONTHS[m[1].upper()], 1)
    rows, used = [], Counter()
    clean = lambda v: " ".join(str(v or "").split())
    for i, line in enumerate(sheet.iter_rows(values_only=True)):
        if i == 0 or clean(line[0]).lower() in ("", "n/a", "end of worksheet"):  # rows with no city describe parts of a county
            continue
        city, county, parts = clean(line[0]), clean(line[3]), []
        for at, kind in ((0, "city"), (3, "county"), (6, "district"), (9, "district"), (12, "district"), (15, "district"), (18, "district")):
            rate = Decimal(str(line[at + 2] or 0))
            if rate:
                label = clean(line[at])
                parts.append((kind, label + (" County" if kind == "county" else ""), clean(line[at + 1]), rate))
        # A few rows in the state's file list parts that do not add up to its own total.
        adds_up = line[21] is not None and sum(p[3] for p in parts) + Decimal("0.0625") == Decimal(str(line[21]))
        area = f"{city}|{county}|" + "+".join(sorted(p[2] for p in parts))
        used[area] += 1
        if used[area] > 1:
            continue
        parts = parts or [("city", city, None, Decimal(0))]
        rows += [dict(city=city, county=county, area=area, kind=k, jurisdiction=j, code=c, rate=r, effective_from=starts, confidence="VERIFIED" if adds_up else "UNVERIFIED") for k, j, c, r in parts]
    return merge_rates(db, st, f"City rates, {starts:%B %Y}", TX, rows, starts, today)


def load_california(db: Session, src: Source, st: str, today: date) -> RateFile:
    from openpyxl import load_workbook
    names = src.listing(CA + "sales-use-tax-rates.htm", r"SalesTaxRates\d+-\d+-\d+\.xlsx")
    dated = sorted((date(2000 + int(y), int(m), int(d)), n) for n in names for m, d, y in [re.findall(r"\d+", n)])
    f = None
    for starts, name in dated:
        rows = []
        for line in load_workbook(src.get(CA + name), read_only=True).worksheets[0].iter_rows(values_only=True):
            place, rate, county, kind = (list(line) + [None] * 4)[:4]
            if not isinstance(rate, (int, float)) or kind not in ("City", "County"):
                continue
            place, county = " ".join(place.split()), " ".join(county.split())
            city = place if kind == "City" else None
            rows.append(dict(city=city, county=county, area=f"{city or ''}|{county}", kind="district", jurisdiction=f"{place}, district taxes", rate=Decimal(str(round(rate, 6))) - CA_STATEWIDE, effective_from=starts))
        f = merge_rates(db, st, f"City and county rates, {starts:%B} {starts.day}, {starts.year}", CA + name, rows, starts, today)
    if not f:
        raise ValueError("no rate file is listed")
    return f


def _illinois(path: Path, width: int, at: int):
    """Fixed-width rows: place, county, then the rate now in force and the one before it."""
    for line in path.read_text("latin-1").splitlines():
        if len(line) > at + 20:
            yield line[:10], line[10:width].strip(), " ".join(line[width:width + 25].split()), line


def load_illinois(db: Session, src: Source, st: str, today: date) -> RateFile:
    """The jurisdiction file marks some places as address specific and leaves their rate empty. For those the base rate
    comes from the address file, whose row without a street is the place outside its business districts."""
    base: dict[str, list] = {}
    for code, _, _, line in _illinois(src.get(IL + "ordmacha-current.txt"), 38, 98):
        if not line[63:98].strip():
            base[code] = _illinois_periods(line[98:], 50)
    food = {code: _illinois_periods(line[60:], 19) for code, _, _, line in _illinois(src.get(IL + "grocerymache-current.txt"), 35, 60)}
    rows = []
    for code, place, county, line in _illinois(src.get(IL + "ordmache-current.txt"), 35, 61):
        if int(code[:3]) >= 200:  # other states and foreign countries
            continue
        varies = line[60] == "Y"
        general = base.get(code) if varies else _illinois_periods(line[61:], 71)
        if not general:
            continue
        place, county = _title(place), _title(county)
        whole_county = place.endswith(" County")
        cuts = sorted({max(p[0], BASELINE) for p in general + food.get(code, [])})
        for i, a in enumerate(cuts):
            b = cuts[i + 1] - timedelta(days=1) if i + 1 < len(cuts) else None
            rate = next((r for s, e, r in general if s <= a and (e is None or a <= e)), None)
            grocery = next((r for s, e, r in food.get(code, []) if s <= a and (e is None or a <= e)), None)
            if rate is None:
                continue
            rows.append(dict(city=None if whole_county else place, county=county, area=f"{code}", kind="other", code=code, rate=rate - IL_STATE, food_rate=grocery, effective_from=a, effective_to=b,
                             jurisdiction=f"{place}{'' if whole_county else f', {county} County'}: all local taxes" + (". Business districts here can add more" if varies else "")))
    return merge_rates(db, st, "Jurisdiction, address and grocery rate files", IL + "ordmache-current.txt", rows, None, today)


def _title(s: str) -> str:
    s = re.sub(r"\bMc([a-z])", lambda m: "Mc" + m[1].upper(), s.title())
    return s.replace("Dupage", "DuPage").replace("Dekalb", "DeKalb").replace("Lasalle", "LaSalle").replace("Dewitt", "DeWitt")


def _illinois_periods(s: str, step: int) -> list[tuple[date, date | None, Decimal]]:
    """[(from, to, rate)]: `step` is the width of the rates block that follows the first date."""
    out = [(_day(s[:8]), None, Decimal(s[8:13]) / 100000)]
    prior = s[step:]
    if prior[:16].isdigit():
        out.append((_day(prior[:8]), out[0][0] - timedelta(days=1), Decimal(prior[16:21]) / 100000))
    return out


def _pdf(path: Path) -> str:
    from pypdf import PdfReader
    return PdfReader(path).pages[0].extract_text()


FRACTIONS = {"": 0, "⅛": 125, "¼": 250, "⅜": 375, "½": 500, "⅝": 625, "¾": 750, "⅞": 875}


def load_new_york(db: Session, src: Source, st: str, today: date) -> RateFile:
    text = _pdf(src.get(NY))
    m = re.search(r"Effective\s+([A-Z][a-z]+)\s+(\d+),\s+(\d{4})", text)
    starts = date(int(m[3]), MONTHS[m[1][:3].upper()], int(m[2]))
    rows, county = [], None
    for name, note, whole, frac in re.findall(r"^\s*\*?\s*([A-Z][A-Za-z. ]+?)\s*(–\s*except|\(city\))?\s+(\d)([⅛¼⅜½⅝¾⅞]?)\s+\d{4}\s*$", text, re.M):
        if name == "New York State only":
            continue
        rate = Decimal(int(whole) * 1000 + FRACTIONS[frac]) / 100000 - NY_STATE
        if name == "New York City":
            places = [(None, c, label) for c, label in BOROUGHS.items()] + [(c, k, "New York City") for c, k in NYC_NAMES.items()]
        elif note == "(city)":
            places = [(name, county, f"{name}, {county} County")]
        else:
            county = name
            places = [(None, name, f"{name} County" + (", outside its separately listed cities" if note else ""))]
        rows += [dict(city=c, county=k, area=f"{c or ''}|{k}", kind="county" if c is None else "city", jurisdiction=j, rate=rate, effective_from=starts) for c, k, j in places]
    counties = {r["county"] for r in rows if r["city"] is None}
    if len(counties) != 62:
        raise ValueError(f"expected 62 counties, read {len(counties)}")
    return merge_rates(db, st, f"Publication 718, {starts:%B} {starts.day}, {starts.year}", NY, rows, starts, today)


def load_florida(db: Session, src: Source, st: str, today: date) -> RateFile:
    f, problems = None, []
    for year in (today.year, today.year + 1):
        url, starts = FL.format(year % 100), date(year, 1, 1)
        try:
            text = _pdf(src.get(url))
        except OSError as e:  # next year's list comes out in the autumn
            problems.append(str(e))
            continue
        if f"Calendar Year {year}" not in text:
            raise ValueError(f"{url} is not the list for {year}")
        found = re.findall(r"^\s*([A-Z][A-Za-z.\- ]+?)\s+(None|\d*\.?\d+%)(?=\s|$)", text, re.M)
        rows = [dict(city=None, county=c, area=f"|{c}", kind="county", jurisdiction=f"{c} County surtax", rate=Decimal(0) if r == "None" else Decimal(r[:-1]) / 100, effective_from=starts) for c, r in found]
        if len(rows) != 67 or len({r["county"] for r in rows}) != 67:
            raise ValueError(f"expected 67 counties for {year}, read {len(rows)}")
        f = merge_rates(db, st, f"Form DR-15DSS, calendar year {year}", url, rows, starts, today)
    if not f:
        raise ValueError("; ".join(problems))
    return f


LOADERS = {st: load_streamlined for st in SST_STATES} | {"TX": load_texas, "CA": load_california, "IL": load_illinois, "NY": load_new_york, "FL": load_florida}


def stale(db: Session, days: int = 30) -> list[str]:
    """States never loaded, loaded more than `days` ago, or whose ZIP ranges are missing, as after a restore."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    fresh = set(db.scalars(select(RateFile.state).group_by(RateFile.state).having(func.max(RateFile.loaded_at) > since)))
    mapped = {st for st in SST_STATES if db.scalar(select(RateArea.id).where(RateArea.state == st).limit(1))}
    return [st for st in sorted(LOADERS) if st not in fresh or (st in SST_STATES and st not in mapped)]


def main() -> int:
    from .db import SessionLocal
    p = argparse.ArgumentParser(description="Load local sales tax rates from official files.")
    p.add_argument("states", nargs="*", metavar="STATE", help="two-letter codes; all when left out")
    p.add_argument("--stale", action="store_true", help="only states not loaded in the last 30 days")
    p.add_argument("--dir", type=Path, help="read files from this folder instead of downloading")
    args = p.parse_args()
    unknown = set(args.states) - set(LOADERS)
    if unknown:
        p.error(f"no official file is set up for {', '.join(sorted(unknown))}. Choose from {', '.join(sorted(LOADERS))}")
    states = args.states or sorted(LOADERS)
    if args.stale:
        with SessionLocal() as db:
            due = stale(db)
        states = [st for st in states if st in due]
        if not states:
            return 0
        print(f"Loading local rates for {len(states)} states from official files.", flush=True)
    failed = 0
    for st in states:
        with SessionLocal() as db:
            try:
                f = LOADERS[st](db, Source(args.dir), st, date.today())
                db.commit()
                print(f"{st}: {f.name}: {f.rates:,} rates" + (f", {f.ranges:,} ZIP ranges" if f.ranges else ""), flush=True)
            except Exception as e:  # one state's problem should not stop the others
                db.rollback()
                failed += 1
                print(f"{st}: not loaded, earlier rates kept. {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
