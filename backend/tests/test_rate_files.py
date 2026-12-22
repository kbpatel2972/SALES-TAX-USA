"""Official rate file loaders, run on small files in the states' own layouts."""
import zipfile
from datetime import date
from decimal import Decimal as D

import pytest
from openpyxl import Workbook
from sqlalchemy import delete, func, select

from app.engine.rates import calculate
from app.engine.rules import RuleBook
from app.models import LocalRate, RateArea, RateFile
from app.rate_files import LOADERS, Source, load_streamlined, load_texas, merge_rates, stale

ON = date(2026, 12, 22)


def area(kind, start, end, z, lo, hi, county, place, *special, city="", plus4=""):
    r = [""] * 40
    r[0], r[1], r[2], r[22], r[23], r[24], r[25] = kind, start, end, "38", "38", county, place
    if kind == "A":
        r[14], r[15], r[16] = city, z, plus4
    else:
        r[17], r[18], r[19], r[20] = z, lo, z, hi
    for i, (code, type_) in enumerate(special):
        r[29], r[30 + 2 * i], r[31 + 2 * i] = "ST", code, type_
    return ",".join(r) + "\r\n"


def streamlined(folder, city_rate="0.0300", quarter="2027Q1", city_start="20250101"):
    (folder / f"NDR{quarter}NOV09.csv").write_text(
        "38,45,38,0.05,0.05,0.05,0.05,20030401,29991231\r\n38,00,017,0.005,0.005,0.005,0.005,20200101,29991231\r\n"
        f"38,01,25700,0.0200,0.0200,0.0200,0.0200,20200101,20241231\r\n38,01,25700,{city_rate},{city_rate},{city_rate},{city_rate},{city_start},29991231\r\n"
        "38,63,90001,0.01,0.01,0.01,0.01,20270101,29991231\r\n")
    rows = (area("Z", "20200101", "29991231", "58102", "", "", "017", "") + area("4", "20200101", "29991231", "58102", "0001", "4999", "017", "25700")
            + area("4", "20200101", "29991231", "58102", "5000", "5000", "017", "25700", ("90001", "79")) + area("Z", "20200101", "29991231", "58104", "", "", "017", "25700")
            + area("A", "20200101", "29991231", "58102", "", "", "017", "25700", city="FARGO", plus4="7001"))
    with zipfile.ZipFile(folder / f"NDB{quarter}NOV09.zip", "w") as z:
        z.writestr("b.csv", rows)
    return Source(folder)


def look(db, on=ON, category="physical", **to):
    return calculate(db, RuleBook(db), on=on, category=category, amount=D(100), ship_from={"state": "OR"}, ship_to=to)


def test_zip_boundaries(db, tmp_path):
    load_streamlined(db, streamlined(tmp_path), "ND", ON)
    one = look(db, state="ND", zip="58104")
    assert (one["local_status"], one["combined_rate"]) == ("LOADED", D("0.085"))
    assert [c["name"] for c in one["components"]] == ["ND state", "Cass County", "Fargo (place 25700)"]
    split = look(db, state="ND", zip="58102")
    assert split["local_status"] == "RANGE" and split["range"] == [D("0.055"), D("0.085")]
    assert look(db, state="ND", zip="58102-1234")["combined_rate"] == D("0.085")
    assert look(db, state="ND", zip="58102-7001")["combined_rate"] == D("0.085")  # known only from an address row
    assert look(db, state="ND", zip="58102-9999")["local_status"] == "RANGE"
    # a district that starts later, matched although the two files give it different types
    assert [look(db, state="ND", zip="58102-5000", on=d)["combined_rate"] for d in (ON, date(2027, 1, 1))] == [D("0.085"), D("0.095")]
    assert look(db, state="ND", zip="58104", on=date(2024, 6, 1))["combined_rate"] == D("0.075")
    assert look(db, state="ND", zip="59999")["local_status"] == "MISSING"


def test_reload_replaces_the_state_and_keeps_the_log(db, tmp_path):
    src = streamlined(tmp_path)
    load_streamlined(db, src, "ND", ON)
    before = db.scalar(select(func.count()).select_from(RateArea))
    streamlined(tmp_path, "0.0400", "2027Q2")  # the newest file wins
    load_streamlined(db, src, "ND", ON)
    assert db.scalar(select(func.count()).select_from(RateArea)) == before
    assert db.scalar(select(func.count()).select_from(RateFile).where(RateFile.state == "ND")) == 2
    assert look(db, state="ND", zip="58104")["combined_rate"] == D("0.095")


def test_agency_list_keeps_history(db):
    row = lambda rate, start, county="Erie": dict(city=None, county=county, area=f"|{county}", kind="county", jurisdiction=f"{county} County", rate=D(rate), effective_from=start)
    a, b, c = date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1)
    merge_rates(db, "NY", "one", "https://x", [row("0.04", a), row("0.03", a, "Wayne")], a, ON)
    merge_rates(db, "NY", "two", "https://x", [row("0.04", b)], b, ON)  # Erie unchanged, Wayne gone
    merge_rates(db, "NY", "three", "https://x", [row("0.045", c)], c, ON)
    merge_rates(db, "NY", "three again", "https://x", [row("0.045", c)], c, ON)
    held = [(r.county, r.rate, r.effective_from, r.effective_to) for r in db.scalars(select(LocalRate).where(LocalRate.state == "NY").order_by(LocalRate.county, LocalRate.effective_from))]
    assert held == [("Erie", D("0.040000"), a, date(2026, 12, 31)), ("Erie", D("0.045000"), c, None), ("Wayne", D("0.030000"), a, date(2026, 6, 30))]
    assert look(db, state="NY", city="Buffalo", county="erie county")["combined_rate"] == D("0.08")
    assert "county" in " ".join(look(db, state="NY", city="Buffalo")["warnings"]).lower()


def test_texas_city_file(db, tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Oct26"
    none = ["n/a", "n/a", 0]
    ws.append(["CityName"] * 22)
    ws.append(["Katyville  ", 2100001, 0.01, "Harris", "n/a", 0, "District 1", 5100001, 0.005, *none, *none, "Houston MTA", 3101990, 0.005, *none, 0.0825])
    ws.append(["Katyville", 2100001, 0.01, "Waller", 4237001, 0.005, *none, *none, *none, *none, *none, 0.0775])
    ws.append(["Oddtown", 2100002, 0.015, "Hill", 4109000, 0.005, *none, *none, *none, *none, *none, 0.0675])  # does not add up
    wb.save(tmp_path / "city-rates.xlsx")
    load_texas(db, Source(tmp_path), "TX", ON)
    both = look(db, state="TX", city="katyville")
    assert both["local_status"] == "RANGE" and both["range"] == [D("0.0775"), D("0.0825")]
    assert look(db, state="TX", city="Katyville", county="Harris")["combined_rate"] == D("0.0825")
    assert any("UNVERIFIED" in w for w in look(db, state="TX", city="Oddtown")["warnings"])
    assert look(db, state="TX", city="Katyville", county="Harris", on=date(2026, 9, 30))["local_status"] == "MISSING"


def test_a_missing_file_changes_nothing(db, tmp_path):
    with pytest.raises(ValueError):
        load_streamlined(db, Source(tmp_path), "ND", ON)


def test_stale_states_are_found(db, tmp_path):
    assert stale(db) == sorted(LOADERS)
    f = load_streamlined(db, streamlined(tmp_path), "ND", ON)
    assert "ND" not in stale(db) and "TX" in stale(db)
    db.execute(delete(RateArea).where(RateArea.state == "ND"))  # a restored backup leaves the ranges out
    assert "ND" in stale(db)
    f.loaded_at = f.loaded_at.replace(year=2025)
    db.flush()
    assert "ND" in stale(db)
