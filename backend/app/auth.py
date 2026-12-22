import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Cookie, Depends, HTTPException, Path
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuditLog, Company, CompanyAccess, User

COOKIE = "salt_session"
_failures: dict[str, deque[float]] = defaultdict(deque)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
        return hmac.compare_digest(got.hex(), digest)
    except ValueError:
        return False


def check_throttle(key: str) -> None:
    """Allow 8 failed sign-ins per address in 15 minutes."""
    hits = _failures[key]
    while hits and hits[0] < time.time() - 900:
        hits.popleft()
    if len(hits) >= 8:
        raise HTTPException(429, "Too many failed sign-ins. Try again in 15 minutes.")


def record_failure(key: str) -> None:
    _failures[key].append(time.time())


def clear_failures(key: str) -> None:
    _failures.pop(key, None)


def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.session_hours)
    return jwt.encode({"sub": str(user.id), "v": user.token_version, "exp": exp}, settings.secret_key, "HS256")


def current_user(salt_session: str | None = Cookie(None), db: Session = Depends(get_db)) -> User:
    if not salt_session:
        raise HTTPException(401, "Sign in to continue.")
    try:
        data = jwt.decode(salt_session, settings.secret_key, ["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Your session has ended. Sign in again.")
    user = db.get(User, int(data["sub"]))
    if not user or not user.active or user.token_version != data.get("v"):
        raise HTTPException(401, "Your session has ended. Sign in again.")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Only an administrator can do this.")
    return user


def firm_user(user: User = Depends(current_user)) -> User:
    if user.role == "client":
        raise HTTPException(403, "Client accounts are read only.")
    return user


def company_for_read(company_id: int = Path(), user: User = Depends(current_user),
                     db: Session = Depends(get_db)) -> Company:
    company = db.get(Company, company_id)
    allowed = company and (user.role == "admin" or db.get(CompanyAccess, (user.id, company_id)))
    if not allowed:
        # The same answer for "missing" and "not yours", so ids can't be probed.
        raise HTTPException(404, "Company not found.")
    return company


def company_for_write(company: Company = Depends(company_for_read), user: User = Depends(firm_user)) -> Company:
    return company


def audit(db: Session, user: User | None, action: str, company_id: int | None = None, /, **detail) -> None:
    db.add(AuditLog(user_email=user.email if user else "system", company_id=company_id, action=action, detail=detail))
