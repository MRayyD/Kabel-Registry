from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, require_roles
from ..domain import Role
from ..models import Operator, User
from ..schemas import Token, UserCreate, UserOut
from ..security import create_access_token, hash_password, verify_password
from ..services.registry import audit

router = APIRouter(tags=["auth"])


# shortcut: tanpa pembatasan percobaan login; tambahkan rate limit sebelum API dibuka ke internet.
@router.post("/auth/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == form.username.strip().lower()))
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "Email atau kata sandi salah.")
    return Token(access_token=create_access_token(user.id, user.role.value))


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_roles())):
    return list(db.scalars(select(User).order_by(User.id)))


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), admin: User = Depends(require_roles())):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email sudah terdaftar.")
    if body.role == Role.OPERATOR:
        if body.operator_id is None or db.get(Operator, body.operator_id) is None:
            raise HTTPException(422, "Pengguna berperan operator harus terhubung ke operator yang valid.")
    user = User(
        email=email,
        name=body.name,
        password_hash=hash_password(body.password),
        role=body.role,
        operator_id=body.operator_id if body.role == Role.OPERATOR else None,
    )
    db.add(user)
    db.flush()
    audit(db, admin, "user.create", "user", user.id, {"role": body.role.value})
    db.commit()
    return user
