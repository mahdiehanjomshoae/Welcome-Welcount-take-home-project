from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings

# check_same_thread is a SQLite-only quirk (one connection, many request
# threads); it would be meaningless, and wrong, for a server-based database
# like Postgres, so only pass it when DATABASE_URL still points at SQLite —
# this is what lets a deployment swap the env var without touching code.
_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(settings.database_url, connect_args=_connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
