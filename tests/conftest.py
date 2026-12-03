import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import ACCOUNT_ID, app
from app.models import Account


@pytest.fixture()
def client():
    """
    A fresh in-memory SQLite database per test, with the account seeded,
    wired in through FastAPI's dependency override — so tests never touch
    the real welcount.db file and never leak state between each other.

    StaticPool keeps every connection on the same single in-memory database:
    without it, each new connection to ":memory:" would get its own empty
    database and "no such table" errors.
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    seed_db = TestingSessionLocal()
    seed_db.add(Account(id=ACCOUNT_ID))
    seed_db.commit()
    seed_db.close()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
