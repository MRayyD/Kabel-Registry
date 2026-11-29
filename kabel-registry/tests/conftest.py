import os

os.environ.setdefault("KR_DATABASE_URL", "sqlite://")
os.environ.setdefault("KR_SECRET_KEY", "test-secret")
os.environ.setdefault("KR_BCRYPT_ROUNDS", "4")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db, make_engine
from app.domain import Role
from app.main import app
from app.models import Operator, User
from app.security import hash_password
from app.storage import LocalStorage, get_storage

PASSWORD = "password-123"


@pytest.fixture()
def db_session(tmp_path):
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = Session()
    app.dependency_overrides[get_db] = lambda: (yield session)
    app.dependency_overrides[get_storage] = lambda: LocalStorage(str(tmp_path / "storage"))
    yield session
    session.close()
    app.dependency_overrides.clear()


@pytest.fixture()
def client(db_session):
    return TestClient(app)


def _make_user(db, email, role, operator_id=None):
    u = User(email=email, name=email.split("@")[0], password_hash=hash_password(PASSWORD), role=role, operator_id=operator_id)
    db.add(u)
    db.commit()
    return u


@pytest.fixture()
def users(db_session):
    telkom = Operator(name="Telkom Indonesia", kind="major_isp", aliases=["Telkom", "IndiHome"])
    biznet = Operator(name="Biznet", kind="major_isp", aliases=["Biznet Networks"])
    db_session.add_all([telkom, biznet])
    db_session.commit()
    _make_user(db_session, "admin@x.id", Role.ADMIN)
    _make_user(db_session, "officer@x.id", Role.OFFICER)
    _make_user(db_session, "viewer@x.id", Role.VIEWER)
    _make_user(db_session, "svc@x.id", Role.SERVICE)
    _make_user(db_session, "telkom@x.id", Role.OPERATOR, telkom.id)
    _make_user(db_session, "biznet@x.id", Role.OPERATOR, biznet.id)
    return {"telkom": telkom.id, "biznet": biznet.id}


def login(client, email):
    r = client.post("/auth/login", data={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def auth(client, users):
    return {name: login(client, f"{name}@x.id") for name in ("admin", "officer", "viewer", "svc", "telkom", "biznet")}
