import io
from datetime import date

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import StateRule
from app.rule_values import clean

TODAY = date.today()
Y = TODAY.year - 1  # a complete year, so filing tests don't depend on the day they run


def book_bytes(rows):
    wb = Workbook()
    for r in rows:
        wb.active.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def upload(client, cid, rows, name="sales.xlsx", **data):
    return client.post(f"/api/companies/{cid}/imports", files={"file": (name, book_bytes(rows) if name.endswith("x") else rows)}, data=data)


# --- Access ---------------------------------------------------------------------------------------

def test_setup_works_once(admin):
    assert admin.post("/api/setup", json={"name": "x", "email": "x@example.com", "password": "long enough pass"}).status_code == 409


def test_signed_out_gets_nothing(admin, make_company):
    from fastapi.testclient import TestClient
    from app.main import app
    cid, anon = make_company(), TestClient(app)
    for path in ("/api/companies", f"/api/companies/{cid}/analysis", "/api/rules?category=TAXABILITY", "/api/users", "/api/audit", "/api/reference"):
        assert anon.get(path).status_code == 401, path


def test_staff_and_clients_only_see_their_companies(admin, make_user, make_company):
    mine, other = make_company(), make_company()
    staff, client = make_user("staff", [mine]), make_user("client", [mine])
    for u in (staff, client):
        assert [c["id"] for c in u.get("/api/companies").json()] == [mine]
        for path in ("", "/analysis", "/analysis/TX", "/sales", "/imports", "/registrations", "/documents", "/calendar", "/alerts", "/snapshots", "/activity", "/reports/nexus", "/reports/nexus?format=pdf"):
            assert u.get(f"/api/companies/{other}{path}").status_code == 404, path
        assert u.post(f"/api/companies/{other}/assistant", json={"question": "nexus in TX?"}).status_code == 404
        assert u.get("/api/users").status_code == 403 and u.get("/api/audit").status_code == 403
        assert u.post("/api/rules", json={"state": "TX", "category": "STATE_RATE", "value": {}, "effective_from": "2027-01-01", "confidence": "UNVERIFIED"}).status_code == 403
    assert staff.get(f"/api/companies/{mine}/activity").status_code == 200
    assert client.get(f"/api/companies/{mine}/activity").status_code == 403
    sale = {"state": "TX", "period_type": "month", "period_start": f"{Y}-01-01", "gross_sales": 10, "taxable_sales": 10, "transactions": 1}
    assert client.post(f"/api/companies/{mine}/sales", json=sale).status_code == 403
    assert staff.post(f"/api/companies/{mine}/sales", json=sale).status_code == 201


def test_child_rows_cannot_be_reached_through_another_company(admin, make_user, make_company, add_sales):
    mine, other = make_company(), make_company()
    staff = make_user("staff", [mine])
    row = add_sales(other, "TX", date(Y, 1, 1), 100)
    doc = admin.post(f"/api/companies/{other}/documents", files={"file": ("a.pdf", b"secret")}).json()
    assert staff.delete(f"/api/companies/{mine}/sales/{row['id']}").status_code == 404
    assert staff.get(f"/api/companies/{mine}/documents/{doc['id']}").status_code == 404
    assert admin.get(f"/api/companies/{other}/documents/{doc['id']}").content == b"secret"


def test_deactivated_user_is_signed_out(admin, make_user):
    u = make_user("staff")
    assert u.get("/api/me").status_code == 200
    admin.patch(f"/api/users/{u.user_id}", json={"active": False})
    assert u.get("/api/me").status_code == 401


# --- Sales and import -----------------------------------------------------------------------------

def test_sales_validation(admin, make_company, add_sales):
    cid = make_company()
    add_sales(cid, "TX", date(Y, 1, 1), 1000)
    add_sales(cid, "TX", date(Y, 1, 1), 1000, expect=409)
    add_sales(cid, "TX", date(Y, 1, 1), 1000, kind="year", expect=409)
    add_sales(cid, "TX", date(Y, 2, 1), 1000, taxable_sales=2000, expect=422)
    add_sales(cid, "TX", date(Y, 2, 2), 1000, expect=422)
    add_sales(cid, "ZZ", date(Y, 2, 1), 1000, expect=422)
    add_sales(cid, "TX", date(Y, 2, 1), -5, expect=422)


HEAD = ["Reporting Period", "State", "Gross Sales", "Taxable Sales", "Number of Transactions", "Marketplace Sales"]


def test_summary_import_reports_bad_rows(admin, make_company):
    cid = make_company()
    r = upload(admin, cid, [HEAD, [f"{Y}-01", "TX", "$1,000.00", 1000, 5, 0], [f"{Y}-01", "Texas", 500, 500, 5, 0], [f"{Y}-02", "", 500, 500, 5, 0], [f"Q1 {Y}", "Nevada", 900, 900, 3, None],
                            [f"{Y}-03", "TX", -4, 0, 1, 0], ["soon", "TX", 4, 0, 1, 0], [f"{Y}-04", "TX", 4, 9, 1, 0], [f"{Y}-05", "TX", 4, 4, 1.5, 0]])
    j = r.json()
    assert r.status_code == 201 and (j["rows_ok"], j["rows_error"]) == (2, 6), j
    text_ = " ".join(e["message"] for e in j["errors"])
    for part in ("Duplicate", "State is missing", "negative", "not recognised", "higher than gross", "whole number"):
        assert part in text_, part
    report = load_workbook(io.BytesIO(admin.get(f"/api/companies/{cid}/imports/{j['id']}/errors").content))
    assert report.active.max_row == 7
    again = upload(admin, cid, [HEAD, [f"{Y}-01", "TX", 2000, 2000, 5, 0]]).json()
    assert again["rows_ok"] == 0
    assert upload(admin, cid, [HEAD, [f"{Y}-01", "TX", 2000, 2000, 5, 0]], replace="true").json()["rows_ok"] == 1
    assert next(s for s in admin.get(f"/api/companies/{cid}/sales?state=TX").json())["gross_sales"] == 2000


def test_transaction_import_builds_months_and_can_be_undone(admin, make_company):
    cid = make_company()
    head = ["Transaction ID", "Date", "State", "ZIP Code", "Channel", "Sale Type", "Category", "Amount", "Refund", "Tax Collected"]
    csv = "\n".join(",".join(map(str, r)) for r in [head, ["A1", f"{Y}-01-05", "TX", "75201", "direct", "taxable", "Physical products", 100, 0, 8.25], ["A2", f"{Y}-01-09", "TX", "", "marketplace", "taxable", "SaaS", 50, 5, 4],
                                                       ["A1", f"{Y}-01-09", "TX", "", "direct", "taxable", "SaaS", 50, 0, 0], ["A3", f"{Y}-01-09", "TX", "7520", "direct", "taxable", "", 50, 0, 0],
                                                       ["A4", f"{Y}-01-09", "TX", "ABCDE", "direct", "taxable", "SaaS", 50, 0, 0], ["A5", f"{Y}-13-09", "TX", "", "direct", "taxable", "SaaS", 50, 0, 0]])
    j = upload(admin, cid, csv.encode(), name="t.csv").json()
    assert (j["kind"], j["rows_ok"], j["rows_error"]) == ("transactions", 2, 4), j
    (row,) = admin.get(f"/api/companies/{cid}/sales").json()
    assert (row["gross_sales"], row["transactions"], row["marketplace_sales"], row["tax_collected"], row["service_digital_sales"]) == (150, 2, 50, 8.25, 50)
    assert admin.delete(f"/api/companies/{cid}/sales/{row['id']}").status_code == 409
    assert upload(admin, cid, csv.encode(), name="t.csv").json()["rows_ok"] == 0
    assert admin.delete(f"/api/companies/{cid}/imports/{j['id']}").status_code == 204
    assert admin.get(f"/api/companies/{cid}/sales").json() == []


def test_templates_can_be_uploaded_as_they_are(admin, make_company):
    cid = make_company()
    for kind in ("summary", "transactions"):
        t = admin.get(f"/api/import-template/{kind}").content
        r = admin.post(f"/api/companies/{cid}/imports", files={"file": ("t.xlsx", t)})
        assert r.status_code == 201 and r.json()["kind"] == kind and r.json()["rows_error"] == 0, r.text
    assert admin.post(f"/api/companies/{cid}/imports", files={"file": ("t.xlsx", b"junk")}).status_code == 422


# --- Registration, filing and payment -------------------------------------------------------------

@pytest.fixture
def filer(admin, make_company, add_sales):
    cid = make_company(state="TX", zip="75201", city="Dallas", presences=[{"state": "TX", "kind": "office", "start_date": f"{Y}-01-01"}])
    for m in range(1, 13):
        add_sales(cid, "TX", date(Y, m, 1), 10000, tax_collected=825)
    reg = {"status": "Active", "permit_number": "TX-1", "effective_date": f"{Y}-01-01", "filing_frequency": "Quarterly", "average_local_rate": 0.02}
    assert admin.put(f"/api/companies/{cid}/registrations/TX", json=reg).status_code == 200
    return cid


def test_registration_rules(admin, make_company):
    cid = make_company()
    put = lambda st, **b: admin.put(f"/api/companies/{cid}/registrations/{st}", json=b).status_code
    assert put("TX", status="Active", effective_date="2026-01-01") == 422
    assert put("TX", status="Submitted", collection_started="2026-01-01") == 422
    assert put("OR", status="Submitted") == 422
    assert put("TX", status="Submitted", application_date="2026-01-01") == 200


def test_quarterly_liability_and_payment(admin, filer):
    rows = [r for r in admin.get(f"/api/companies/{filer}/calendar").json()["rows"] if r["period_end"] <= f"{Y}-12-31"]
    assert len(rows) == 4 and all(r["liability"] == 2475 and r["status"] == "Overdue" and r["payment_status"] == "Payment Overdue" for r in rows)
    first = rows[0]
    body = {"state": "TX", "period_start": first["period_start"], "period_end": first["period_end"], "filed_on": f"{Y}-04-15", "paid": 2475, "paid_on": f"{Y}-04-15"}
    assert admin.put(f"/api/companies/{filer}/returns", json=body).status_code == 200
    after = admin.get(f"/api/companies/{filer}/calendar").json()["rows"][0]
    assert (after["status"], after["net_due"], after["payment_status"]) == ("Filed", 0, "No Payment Due")
    assert admin.put(f"/api/companies/{filer}/returns", json=body | {"period_end": f"{Y}-02-28"}).status_code == 422
    admin.put(f"/api/companies/{filer}/returns", json=body | {"paid": 2600})
    assert admin.get(f"/api/companies/{filer}/calendar").json()["rows"][0]["payment_status"] == "Refund Potential"


def test_tax_collected_above_liability_is_still_owed(admin, filer):
    first = admin.get(f"/api/companies/{filer}/calendar").json()["rows"][0]
    admin.put(f"/api/companies/{filer}/returns", json={"state": "TX", "period_start": first["period_start"], "period_end": first["period_end"], "tax_collected": 3000})
    r = admin.get(f"/api/companies/{filer}/calendar").json()["rows"][0]
    assert (r["difference"], r["net_due"]) == (525, 3000)


def test_reports_in_every_format(admin, filer):
    for kind in ("nexus", "registration", "calendar", "liability", "management"):
        j = admin.get(f"/api/companies/{filer}/reports/{kind}").json()
        assert all(len(r) == len(s["columns"]) for s in j["sections"] for r in s["rows"]) and "professional" in j["disclaimer"]
        assert admin.get(f"/api/companies/{filer}/reports/{kind}?format=pdf").content.startswith(b"%PDF")
        wb = load_workbook(io.BytesIO(admin.get(f"/api/companies/{filer}/reports/{kind}?format=xlsx").content))
        assert len(wb.sheetnames) == len(j["sections"]) + 1


def test_alerts_and_acknowledgement(admin, filer):
    alerts = admin.get(f"/api/companies/{filer}/alerts").json()
    assert {"Late return", "Late payment"} <= {a["kind"] for a in alerts}
    key = alerts[0]["key"]
    assert admin.post(f"/api/companies/{filer}/alerts/ack", json={"key": key}).status_code == 204
    assert next(a for a in admin.get(f"/api/companies/{filer}/alerts").json() if a["key"] == key)["acknowledged_by"] == "admin@example.com"
    admin.put(f"/api/companies/{filer}/registrations/TX", json={"status": "Active", "permit_number": "TX-1", "effective_date": f"{Y}-01-01", "filing_frequency": "Monthly"})
    assert "Filing frequency change" in {a["kind"] for a in admin.get(f"/api/companies/{filer}/alerts").json()}


def test_snapshot_is_kept(admin, filer):
    s = admin.post(f"/api/companies/{filer}/snapshots").json()
    assert len(admin.get(f"/api/companies/{filer}/snapshots/{s['id']}").json()["states"]) == 51


# --- Rates and rules ------------------------------------------------------------------------------

def calc(client, frm, to, on=str(TODAY), category="physical", amount=100):
    return client.post("/api/rates/calculate", json={"ship_from": frm, "ship_to": to, "category": category, "amount": amount, "date": on}).json()


LOCAL_HEAD = "state,zip,city,kind,jurisdiction,code,rate_percent,effective_from,effective_to,source_url,confidence\n"


def test_rate_sourcing(admin):
    rows = "".join(f"TX,,Dallas,{k},{n},,1,2023-01-01,,https://comptroller.texas.gov/,VERIFIED\n" for k, n in (("city", "Dallas"), ("district", "Dallas MTA")))
    assert admin.post("/api/local-rates/import", files={"file": ("r.csv", (LOCAL_HEAD + rows).encode())}).json()["saved"] == 2
    tx = calc(admin, {"state": "TX", "city": "Dallas"}, {"state": "TX", "city": "Houston"})
    assert tx["sourcing"] == "ORIGIN" and tx["combined_rate"] == 0.0825 and tx["tax"] == 8.25
    remote = calc(admin, {"state": "NV", "city": "Reno"}, {"state": "TX", "city": "Houston"})
    assert remote["sourcing"] == "DESTINATION" and remote["local_status"] == "MISSING" and any("Do not invoice" in w for w in remote["warnings"])
    assert calc(admin, {"state": "NV"}, {"state": "OR"})["tax"] == 0
    pgh, phl = {"state": "PA", "city": "Pittsburgh"}, {"state": "PA", "city": "Philadelphia"}
    assert calc(admin, pgh, phl, "2026-09-30")["combined_rate"] == 0.07
    assert calc(admin, pgh, phl, "2026-10-01")["combined_rate"] == 0.08


def test_historical_state_rate(admin):
    assert calc(admin, {"state": "NV"}, {"state": "SD"}, "2023-06-30")["components"][0]["rate"] == 0.045
    assert calc(admin, {"state": "NV"}, {"state": "SD"}, "2023-07-01")["components"][0]["rate"] == 0.042


def test_every_seeded_rule_fits_the_admin_form(db):
    for r in db.scalars(select(StateRule).where(StateRule.created_by == "seed")):
        clean(r.category, r.key, r.value)


def test_seeded_rules_have_sources_and_do_not_overlap(db):
    seen = {}
    for r in db.scalars(select(StateRule).where(StateRule.superseded_by.is_(None)).order_by(StateRule.effective_from)):
        assert r.confidence != "VERIFIED" or (r.source_url and r.verified_on or r.created_by != "seed")
        prev = seen.get((r.state, r.category, r.key))
        assert prev is None or (prev.effective_to and prev.effective_to < r.effective_from), (r.state, r.category, r.key)
        seen[(r.state, r.category, r.key)] = r


def test_new_rule_version_keeps_the_old_one(admin):
    old = next(r for r in admin.get("/api/rules?category=STATE_RATE").json() if r["state"] == "WY")
    body = {"state": "WY", "category": "STATE_RATE", "value": {"rate": 0.05, "uniform": False, "has_tax": True}, "effective_from": "2027-07-01", "confidence": "VERIFIED"}
    assert admin.post("/api/rules", json=body).status_code == 422  # no source link
    assert admin.post("/api/rules", json=body | {"source_url": "https://example.gov", "value": {"rate": 5}}).status_code == 422
    assert admin.post("/api/rules", json=body | {"source_url": "https://example.gov"}).status_code == 201
    hist = admin.get("/api/rules?category=STATE_RATE&state=WY&history=true").json()
    assert len(hist) == 2 and hist[1]["value"] == old["value"] and hist[1]["effective_to"] == "2027-06-30"
    fix = admin.post("/api/rules", json=body | {"source_url": "https://example.gov", "value": {"rate": 0.045, "uniform": False, "has_tax": True}}).json()
    hist = admin.get("/api/rules?category=STATE_RATE&state=WY&history=true").json()
    assert len(hist) == 3 and hist[1]["superseded_by"] == fix["id"]


def test_database_refuses_to_rewrite_history(db):
    for sql in ("UPDATE state_rules SET value='{}' WHERE state='TX'", "DELETE FROM state_rules WHERE state='TX'", "DELETE FROM audit_log"):
        with pytest.raises(DBAPIError):
            db.execute(text(sql))
        db.rollback()


def test_local_rate_import_keeps_history(admin):
    head = LOCAL_HEAD
    row = "WA,98101,Seattle,city,Seattle,1726,{},{},,https://dor.wa.gov/,UNVERIFIED\n"
    up = lambda t: admin.post("/api/local-rates/import", files={"file": ("r.csv", t.encode())}).json()
    assert up(head + row.format("3.85", "2025-01-01") + "WA,9810,,city,Bad,,1,2025-01-01,,https://x.gov,VERIFIED\n") | {"errors": 0} == {"saved": 1, "rejected": 1, "errors": 0}
    assert up(head + row.format("4.05", "2026-01-01"))["saved"] == 1
    at = lambda d: calc(admin, {"state": "NV"}, {"state": "WA", "zip": "98101"}, d)["combined_rate"]
    assert (round(at("2025-06-01"), 6), round(at("2026-06-01"), 6)) == (0.1035, 0.1055)


# --- Assistant ------------------------------------------------------------------------------------

def test_assistant_sample_questions(admin, filer):
    ask = lambda q: admin.post(f"/api/companies/{filer}/assistant", json={"question": q}).json()
    text_ = lambda r: " ".join(r["lines"])
    assert "California" in text_(ask("Do I have nexus in California?"))
    assert "Texas" in text_(ask("Do I need to register in TX?")) and "TX-1" in text_(ask("Do I need to register in TX?"))
    assert "Texas: Quarterly" in text_(ask("Which states require quarterly filing?"))
    assert "Overdue" in text_(ask("When is my next return due?"))
    assert "outstanding" in text_(ask("How much sales tax is outstanding?"))
    assert "not confirmed" in text_(ask("Do marketplace sales count toward the threshold?")) or "It depends" in text_(ask("Do marketplace sales count toward the threshold?"))
    saas = ask("Is SaaS taxable in Texas?")
    assert "taxable" in text_(saas) and saas["sources"] and saas["kind"] == "Professional review required"
    assert "2027" in text_(ask("Is SaaS taxable in California?"))
    assert "zero-return" in text_(ask("Do I need to file a zero return in Ohio?"))
    assert "Kentucky" in text_(ask("Which states changed their thresholds?"))
    assert "won't guess" in text_(ask("What is the capital gains rate for trusts?"))
    assert ask("Is consulting taxable?")["needs"]
