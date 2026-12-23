"""Runs the whole app on one computer: database, API and web pages, with nothing installed system-wide.

    launcher.py start | rates | backup | restore | reset-password

The program folder holds only the software. Client data lives in the user's own profile, so a newer program folder picks it
up. Everything listens on 127.0.0.1, so other computers cannot reach it.
"""
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import zipfile
from datetime import datetime
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""
PG = Path(os.environ.get("SALT_PG_BIN") or PROGRAM / "postgres" / "bin")
NODE = os.environ.get("SALT_NODE") or str(PROGRAM / "node" / f"node{EXE}")
HOME = Path(os.environ.get("SALT_HOME") or Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "SalesTaxApp")
BACKUPS = Path(os.environ.get("SALT_BACKUPS") or Path.home() / "Sales Tax App Backups")
DB_PORT, API_PORT, WEB_PORT = 54329, 8765, 3210  # the web pages are built for this API port
WEB = f"http://localhost:{WEB_PORT}"
KEEP_AUTOMATIC = 30


class Stop(Exception):
    """A problem the person can act on. Shown without a traceback."""


def say(text: str = "") -> None:
    print(text, flush=True)


def settings() -> dict:
    path = HOME / "settings.json"
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    if (HOME / "database").exists():
        raise Stop(f"The settings file is missing from {HOME}, so the database cannot be opened. Restore that file from a copy of the folder.")
    HOME.mkdir(parents=True, exist_ok=True)
    made = {"secret_key": secrets.token_hex(32), "db_password": secrets.token_hex(24)}
    path.write_text(json.dumps(made), "utf-8")
    if not WINDOWS:
        path.chmod(0o600)
    return made


def environment(conf: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
    return env | {"DATABASE_URL": f"postgresql+psycopg://salt:{conf['db_password']}@127.0.0.1:{DB_PORT}/salt", "SECRET_KEY": conf["secret_key"], "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1",
                  "PGPASSWORD": conf["db_password"]}


def run(args: list, env: dict, log: str, **kw) -> int:
    """Runs a command to the end. Its output goes to a log file, because a server it starts would hold a pipe open."""
    (HOME / "logs").mkdir(parents=True, exist_ok=True)
    with open(HOME / "logs" / log, "ab") as out:
        return subprocess.run([str(a) for a in args], env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **kw).returncode


def must(args: list, env: dict, log: str, what: str, **kw) -> None:
    if run(args, env, log, **kw):
        raise Stop(f"{what} did not work. Details are in {HOME / 'logs' / log}")


def answers(url: str) -> bool:
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def app_is_running() -> bool:
    return answers(f"{WEB}/api/health")


# --- Database ---------------------------------------------------------------------------------------

def pg(name: str) -> Path:
    return PG / f"{name}{EXE}"


def database_is_running(env: dict) -> bool:
    return run([pg("pg_ctl"), "-D", HOME / "database", "status"], env, "database-control.log") == 0


def end_leftovers() -> None:
    """Ends database processes left behind by a server that is gone. On Windows they hold its port and log, so a new one cannot start.
    Only this app's own copy of PostgreSQL is touched, never one installed on the computer."""
    if not WINDOWS:
        return
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    pids, used = (wintypes.DWORD * 16384)(), wintypes.DWORD()
    k.K32EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(used))
    for pid in pids[:used.value // 4]:
        process = k.OpenProcess(0x101001, False, pid)  # may end it, wait for it and read its path
        if not process:
            continue
        path, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
        if k.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)) and path.value.lower().endswith("\\program\\postgres\\bin\\postgres.exe"):
            k.TerminateProcess(process, 1)
            k.WaitForSingleObject(process, 10000)
        k.CloseHandle(process)


def start_database(env: dict) -> bool:
    """Returns True when this call started it."""
    data = HOME / "database"
    if not (data / "PG_VERSION").exists():
        if data.exists():  # an earlier first start was cut short before the database held anything
            data.rename(HOME / f"database-unfinished-{datetime.now():%Y%m%d-%H%M%S}")
        say("Preparing the database. This happens once.")
        building, secret = HOME / "database-new", HOME / "pw.tmp"
        shutil.rmtree(building, ignore_errors=True)
        secret.write_text(env["PGPASSWORD"], "ascii")
        try:
            must([pg("initdb"), "-D", building, "-U", "salt", "-E", "UTF8", "--locale=C", "--auth=scram-sha-256", f"--pwfile={secret}"], env, "database-setup.log", "Preparing the database")
        finally:
            secret.unlink(missing_ok=True)
        building.rename(data)
    if database_is_running(env):
        return False
    end_leftovers()
    must([pg("pg_ctl"), "-D", data, "-l", HOME / "logs" / "database.log", "-w", "-t", "90", "-o", f"-p {DB_PORT} -c listen_addresses=127.0.0.1", "start"], env, "database-control.log", "Starting the database",
         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # its own hidden console, so closing the app's window does not cut the database off mid-write
    return True


def stop_database(env: dict) -> None:
    run([pg("pg_ctl"), "-D", HOME / "database", "-m", "fast", "-w", "-t", "60", "stop"], env, "database-control.log")


def connect(env: dict, name: str = "postgres"):
    import psycopg
    return psycopg.connect(host="127.0.0.1", port=DB_PORT, user="salt", password=env["PGPASSWORD"], dbname=name, autocommit=True)


def database_names(env: dict) -> set[str]:
    with connect(env) as c:
        return {r[0] for r in c.execute("select datname from pg_database")}


def python(*args) -> list:
    return [sys.executable, "-m", *args]


# --- Backups ----------------------------------------------------------------------------------------

def backup(env: dict, kind: str) -> Path:
    """Everything except the ZIP boundary table, which is large and is loaded again from the states' files."""
    BACKUPS.mkdir(parents=True, exist_ok=True)
    target = BACKUPS / f"{kind} backup {datetime.now():%Y-%m-%d %H%M%S}.zip"
    dump, part = HOME / "backup.tmp", target.with_suffix(".part")
    try:
        must([pg("pg_dump"), "-h", "127.0.0.1", "-p", DB_PORT, "-U", "salt", "-d", "salt", "--format=custom", "--compress=0", "--no-owner", "--exclude-table-data=rate_areas", "-f", dump], env, "backup.log", "The backup")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(dump, "salt.dump")
        part.rename(target)
    finally:
        dump.unlink(missing_ok=True)
        part.unlink(missing_ok=True)
    for old in sorted(BACKUPS.glob("Automatic backup *.zip"))[:-KEEP_AUTOMATIC]:
        old.unlink()
    return target


def daily_backup(env: dict) -> None:
    if list(BACKUPS.glob(f"Automatic backup {datetime.now():%Y-%m-%d} *.zip")):
        return
    with connect(env, "salt") as c:
        ready = c.execute("select to_regclass('users') is not null").fetchone()[0] and c.execute("select exists(select 1 from users)").fetchone()[0]
    if ready:
        say(f"Saved today's backup: {backup(env, 'Automatic')}")


def restore(env: dict) -> None:
    files = sorted(BACKUPS.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise Stop(f"There are no backups in {BACKUPS}")
    if app_is_running():
        raise Stop("The app is running. Stop it first: type stop in its window and press Enter.")
    say("Backups, newest first:")
    for i, f in enumerate(files[:40], 1):
        say(f"  {i}. {f.stem}")
    pick = input("\nNumber to restore, or just Enter to cancel: ").strip()
    if not pick.isdigit() or not 1 <= int(pick) <= len(files[:40]):
        say("Nothing was changed.")
        return
    chosen = files[int(pick) - 1]
    say(f"\nThe app will go back to: {chosen.stem}\nAnything entered since then will no longer show. The present data is kept aside, not deleted.")
    if input("Type YES to go ahead: ").strip().upper() != "YES":
        say("Nothing was changed.")
        return
    started = start_database(env)
    dump = HOME / "restore.tmp"
    try:
        with zipfile.ZipFile(chosen) as z, z.open("salt.dump") as src, open(dump, "wb") as out:
            shutil.copyfileobj(src, out)
        stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
        with connect(env) as c:
            c.execute(f'create database "restoring_{stamp}"')
        must([pg("pg_restore"), "-h", "127.0.0.1", "-p", DB_PORT, "-U", "salt", "--no-owner", "--exit-on-error", "-d", f"restoring_{stamp}", dump], env, "restore.log", "Reading the backup")
        with connect(env) as c:
            if "salt" in database_names(env):
                c.execute(f'alter database salt rename to "before_restore_{stamp}"')
            c.execute(f'alter database "restoring_{stamp}" rename to salt')
        say("\nRestored. Start the app as usual. It loads the local rates again, which takes a few minutes.")
    finally:
        dump.unlink(missing_ok=True)
        if started:
            stop_database(env)


def reset_password(env: dict) -> None:
    started = start_database(env)
    try:
        code = subprocess.run(python("app.reset_password"), env=env, cwd=PROGRAM / "backend").returncode
        if code:
            raise Stop("The password was not changed.")
    finally:
        if started:
            stop_database(env)


# --- Start ------------------------------------------------------------------------------------------

def update_schema(env: dict) -> None:
    fresh = "salt" not in database_names(env)
    if fresh:
        with connect(env) as c:
            c.execute("create database salt")
    else:
        daily_backup(env)  # before a newer version changes any table
    must(python("alembic", "upgrade", "head"), env, "setup.log", "Preparing the tables", cwd=PROGRAM / "backend")
    must(python("app.seed.load"), env, "setup.log", "Loading the rules", cwd=PROGRAM / "backend")


def load_rates(env: dict, *extra: str) -> int:
    return subprocess.run(python("app.rate_files", *extra), env=env, cwd=PROGRAM / "backend", stdin=subprocess.DEVNULL).returncode


def refresh_rates(env: dict, stop: threading.Event) -> None:
    """Loads states with no rates, or with rates loaded over 30 days ago. The app can be used meanwhile."""
    with open(HOME / "logs" / "rates.log", "ab") as log:
        p = subprocess.Popen(python("app.rate_files", "--stale"), env=env, cwd=PROGRAM / "backend", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        first, failed = True, False
        for raw in p.stdout:
            log.write(raw)
            log.flush()
            line = raw.decode("utf-8", "replace")
            failed |= "not loaded" in line
            if first and line.startswith("Loading"):
                say("\n" + line.strip() + " You can use the app in the meantime.")
                first = False
            if stop.is_set():
                p.terminate()
        p.wait()
    if stop.is_set() or first:
        return
    say("Some local rates could not be loaded. The app tries again at the next start." if failed or p.returncode else "Local rates are up to date.")


def start(env: dict) -> None:
    if app_is_running():
        say("The app is already running. Opening it in your browser.")
        webbrowser.open(WEB)
        return
    say("Starting the Sales Tax app. Please wait.")
    for port in (API_PORT, WEB_PORT):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                raise Stop(f"Another program is using port {port}. Restart the computer and start the app again.")
    start_database(env)  # one left running by a window that was closed is taken over and stopped at the end
    children: list[tuple[str, subprocess.Popen]] = []
    logs, stopping = [], threading.Event()
    try:
        update_schema(env)
        web = PROGRAM / "web"
        for name, args, cwd, extra in (("api", python("uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(API_PORT)), PROGRAM / "backend", {}),
                                       ("web", [NODE, "server.js"], web, {"PORT": str(WEB_PORT), "HOSTNAME": "127.0.0.1", "NEXT_TELEMETRY_DISABLED": "1"})):
            log = open(HOME / "logs" / f"{name}.log", "ab")
            logs.append(log)
            children.append((name, subprocess.Popen(args, cwd=cwd, env=env | extra, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)))
        deadline = time.time() + 120
        while not app_is_running():
            for name, p in children:
                if p.poll() is not None:
                    raise Stop(f"The app could not start. Restart the computer and try again. Details are in {HOME / 'logs' / (name + '.log')}")
            if time.time() > deadline:
                raise Stop(f"The app did not start in time. Details are in {HOME / 'logs'}")
            time.sleep(0.5)
        say(f"\nThe app is ready: {WEB}\n\nKeep this window open while you work. You can minimise it.\nTo finish, type stop here and press Enter.")
        if not os.environ.get("SALT_NO_BROWSER"):
            webbrowser.open(WEB)
        threading.Thread(target=refresh_rates, args=(env, stopping), daemon=True).start()
        ended = threading.Event()
        threading.Thread(target=_wait_for_stop, args=(ended,), daemon=True).start()
        while not ended.wait(1):
            for name, p in children:
                if p.poll() is not None:
                    raise Stop(f"A part of the app stopped. Close this window and start the app again. Details are in {HOME / 'logs' / (name + '.log')}")
    finally:
        say("\nStopping. Please wait.")
        stopping.set()
        for _, p in children:
            p.terminate()
        for _, p in children:
            try:
                p.wait(15)
            except subprocess.TimeoutExpired:
                p.kill()
        stop_database(env)
        for log in logs:
            log.close()
        say("Stopped. Your data is saved.")


def _wait_for_stop(ended: threading.Event) -> None:
    for line in sys.stdin:
        if line.strip().lower() == "stop":
            break
        say("Type stop and press Enter to finish.")
    else:
        return  # no keyboard attached: run until the window closes
    ended.set()


def main() -> int:
    what = sys.argv[1] if len(sys.argv) > 1 else "start"
    try:
        env = environment(settings())
        if what == "start":
            start(env)
        elif what in ("backup", "rates"):
            started = start_database(env)
            try:
                if "salt" not in database_names(env):
                    raise Stop("Start the app once first.")
                if what == "backup":
                    say(f"Saved: {backup(env, 'Manual')}\n\nCopy this file to a USB stick or another safe place.")
                else:
                    say("Loading local rates from the states' files. This takes about five minutes.")
                    return load_rates(env)
            finally:
                if started:
                    stop_database(env)
        elif what == "restore":
            restore(env)
        elif what == "reset-password":
            reset_password(env)
        else:
            raise Stop(f"Unknown command: {what}")
    except Stop as e:
        say(f"\n{e}")
        return 1
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
