import os

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://salt:salt@localhost:5432/salt_test")
os.environ["SECRET_KEY"] = "test-key-that-is-long-enough-for-hs256"
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("SETUP_TOKEN", None)

import itertools
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.main import app
from app.seed.load import load_rules

PASSWORD = "correct horse battery"
_n = itertools.count(1)


@pytest.fixture(scope="session", autouse=True)
def database():
    assert engine.url.database.endswith("_test"), "Tests wipe the database, so its name must end in _test"
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")
    with SessionLocal() as s:
        load_rules(s)


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s
        s.rollback()


@pytest.fixture(scope="session")
def admin(database):
    c = TestClient(app)
    r = c.post("/api/setup", json={"name": "Admin", "email": "admin@example.com", "password": PASSWORD})
    assert r.status_code == 201, r.text
    return c


@pytest.fixture
def make_user(admin):
    def make(role, company_ids=()):
        email = f"user{next(_n)}@example.com"
        r = admin.post("/api/users", json={"name": role, "email": email, "password": PASSWORD, "role": role, "company_ids": list(company_ids)})
        assert r.status_code == 201, r.text
        c = TestClient(app)
        assert c.post("/api/login", json={"email": email, "password": PASSWORD}).status_code == 200
        c.user_id = r.json()["id"]
        return c
    return make


@pytest.fixture
def make_company(admin):
    def make(client=None, **kw):
        r = (client or admin).post("/api/companies", json={"legal_name": f"Company {next(_n)}", "entity_type": "LLC", "state": "NV", "categories": ["physical"]} | kw)
        assert r.status_code == 201, r.text
        return r.json()["id"]
    return make


@pytest.fixture
def add_sales(admin):
    def add(cid, state, start: date, gross, kind="month", expect=201, **kw):
        body = {"state": state, "period_type": kind, "period_start": str(start), "gross_sales": gross, "taxable_sales": gross, "transactions": max(1, int(gross // 100)) if gross else 0} | kw
        r = admin.post(f"/api/companies/{cid}/sales", json=body)
        assert r.status_code == expect, r.text
        return r.json()
    return add
