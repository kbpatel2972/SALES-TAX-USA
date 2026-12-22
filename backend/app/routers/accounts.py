from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from ..auth import (COOKIE, admin_user, audit, check_throttle, clear_failures, current_user, hash_password, make_token, record_failure,
                    verify_password)
from ..config import settings
from ..db import get_db
from ..models import Company, CompanyAccess, User
from ..schemas import LoginIn, PasswordIn, SetupIn, UserIn, UserPatch

router = APIRouter(prefix="/api", tags=["accounts"])
_DUMMY = hash_password("no such user")


def _show(u: User, companies: list[int] | None = None) -> dict:
    out = {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.active}
    return out | ({"company_ids": companies} if companies is not None else {})


def _sign_in(response: Response, user: User) -> None:
    response.set_cookie(COOKIE, make_token(user), max_age=settings.session_hours * 3600, httponly=True, samesite="lax", secure=settings.cookie_secure, path="/")


def _user_ids(db: Session, user_id: int) -> list[int]:
    return list(db.scalars(select(CompanyAccess.company_id).where(CompanyAccess.user_id == user_id)))


def _set_access(db: Session, user_id: int, ids: list[int]) -> None:
    ids = sorted(set(ids))
    if ids and db.scalar(select(func.count()).select_from(Company).where(Company.id.in_(ids))) != len(ids):
        raise HTTPException(422, "One of the selected companies does not exist.")
    db.execute(delete(CompanyAccess).where(CompanyAccess.user_id == user_id))
    db.add_all(CompanyAccess(user_id=user_id, company_id=i) for i in ids)


@router.get("/setup")
def setup_state(db: Session = Depends(get_db)):
    return {"needed": db.scalar(select(func.count()).select_from(User)) == 0, "token_required": bool(settings.setup_token)}


@router.post("/setup", status_code=201)
def setup(body: SetupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """Create the first administrator. Works once, on an empty database."""
    db.execute(text("LOCK TABLE users IN EXCLUSIVE MODE"))
    if db.scalar(select(func.count()).select_from(User)):
        raise HTTPException(409, "Setup is already complete. Sign in instead.")
    if settings.setup_token:
        key = f"setup:{request.client.host if request.client else ''}"
        check_throttle(key)
        if body.setup_token != settings.setup_token:
            record_failure(key)
            raise HTTPException(403, "The setup code is not correct.")
    user = User(email=body.email.lower(), name=body.name, password_hash=hash_password(body.password), role="admin")
    db.add(user)
    db.flush()
    audit(db, user, "user.setup")
    db.commit()
    _sign_in(response, user)
    return _show(user)


@router.post("/login")
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    key = body.email.strip().lower()
    check_throttle(key)
    user = db.scalar(select(User).where(User.email == key))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY)
    if not ok or not user or not user.active:
        record_failure(key)
        raise HTTPException(401, "The email or password is not correct.")
    clear_failures(key)
    audit(db, user, "user.login")
    db.commit()
    _sign_in(response, user)
    return _show(user)


@router.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _show(user)


@router.post("/me/password", status_code=204)
def change_password(body: PasswordIn, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    check_throttle(user.email)
    if not verify_password(body.current, user.password_hash):
        record_failure(user.email)
        raise HTTPException(422, "The current password is not correct.")
    user.password_hash = hash_password(body.new)
    user.token_version += 1
    audit(db, user, "user.password_changed")
    db.commit()
    _sign_in(response, user)


@router.get("/users")
def list_users(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    access: dict[int, list[int]] = {}
    for a in db.scalars(select(CompanyAccess)):
        access.setdefault(a.user_id, []).append(a.company_id)
    return [_show(u, access.get(u.id, [])) for u in db.scalars(select(User).order_by(User.name))]


@router.post("/users", status_code=201)
def add_user(body: UserIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "A user with this email already exists.")
    user = User(email=email, name=body.name, role=body.role, password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    _set_access(db, user.id, body.company_ids)
    audit(db, admin, "user.created", user=email, role=body.role, companies=body.company_ids)
    db.commit()
    return _show(user, body.company_ids)


@router.patch("/users/{user_id}")
def edit_user(user_id: int, body: UserPatch, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found.")
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    if user.id == admin.id and (data.get("active") is False or data.get("role", "admin") != "admin"):
        raise HTTPException(422, "You cannot remove your own administrator access.")
    changed = sorted(data)
    if "company_ids" in data:
        _set_access(db, user.id, data.pop("company_ids"))
    if password := data.pop("password", None):
        user.password_hash = hash_password(password)
        user.token_version += 1
    if data.get("active") is False:
        user.token_version += 1
    for k, v in data.items():
        setattr(user, k, v)
    audit(db, admin, "user.updated", user=user.email, fields=changed)
    db.commit()
    return _show(user, _user_ids(db, user.id))
