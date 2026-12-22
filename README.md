# Sales tax nexus, registration and compliance platform

A web app for US accounting firms. For each client it works out where physical and economic nexus exists across the 50 states and DC, what has to be registered, when collection starts, which returns and payments are due, and why.

Results are guidance. A qualified state and local tax professional should review them before a client acts.

## Run it

With Docker:

    cp .env.example .env      # fill in POSTGRES_PASSWORD (letters and digits only), SECRET_KEY and SETUP_TOKEN
    docker compose up --build

Open http://localhost:3000 and create the administrator with your setup code.

Without Docker you need Python 3.12+, Node 20.9+ and PostgreSQL 14+:

    createdb salt
    cd backend
    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt
    export DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/salt
    export SECRET_KEY=$(openssl rand -hex 32)
    alembic upgrade head
    python -m app.seed.load
    uvicorn app.main:app --port 8000

    # in a second terminal
    cd frontend && npm ci && npm run build && npm start

Then load the local tax rates from the states' official files. This takes about five minutes and downloads around 280 MB:

    docker compose exec api python -m app.rate_files     # or `python -m app.rate_files` in backend

Run the same command before each quarter starts. If one state's file cannot be read, the others still load and that state keeps its earlier rates.

To load three invented clients: `python -m app.seed.demo` in `backend`, or `docker compose exec api python -m app.seed.demo`.

Before real client data goes in: serve it over https with a reverse proxy, set `COOKIE_SECURE=true`, encrypt the database disk, and schedule `scripts/backup.sh`. `scripts/restore.sh` restores into an empty database only.

## Run it on one Windows computer, free

`bash desktop/build_windows.sh SalesTaxApp-Windows.zip` builds a folder that needs nothing else installed: Python, PostgreSQL, Node and the app. The person extracts it and double-clicks "Start Sales Tax App". The steps for them are in `desktop/windows/READ ME FIRST.txt`. Everything listens on 127.0.0.1 only. Data is kept in `%LOCALAPPDATA%\SalesTaxApp` and backups in `Sales Tax App Backups` in the user folder.

The package was tested under Wine 10, not on a real Windows computer.

## Make a review file

`review/` turns the app's screens into one HTML file with the sample clients, for looking through the app without installing it. Start the app with a fresh database and the sample clients (`python -m app.seed.demo`), then:

    cd review && npm ci
    node record.mjs http://localhost:8000 EMAIL PASSWORD > data.json
    node build.mjs data.json review.html

## Assistant

It answers from the rule library and the client's records with no outside service. If you set `ANTHROPIC_API_KEY`, free-form questions go to Claude, which can only read the same data through four lookup tools. The question and the client figures it looks up are then sent to the Claude API. The default model needs 30-day data retention on your Anthropic account. If Claude declines or cannot be reached, the built-in answer is used. Outside Docker, export the key before starting the API. Keys come from the Claude Console: https://platform.claude.com

## Tests

    cd backend && pip install -r requirements-dev.txt
    createdb salt_test
    TEST_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/salt_test pytest

The tests wipe that database. Its name has to end in `_test`.

## Where things are

| Folder | What it holds |
| --- | --- |
| `backend/app/engine` | Nexus tests, determination, rates, calendar, alerts, versioned rules |
| `backend/app/seed` | The starting rule library, one file for each kind of rule |
| `backend/app/rate_files.py` | Loads local rates from the states' own files |
| `backend/app/importer.py` | Excel and CSV import, templates, validation |
| `backend/app/reports.py` | The five reports as PDF and Excel |
| `backend/app/routers` | The REST API, described at `/api/docs` on port 8000 |
| `backend/migrations` | Database schema and the triggers that protect rule history and the activity log |
| `frontend/src` | The screens (Next.js, TypeScript, Tailwind) |
| `docs` | How results are decided, and what the rule library still lacks |
