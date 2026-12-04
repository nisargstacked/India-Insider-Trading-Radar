from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from insider_radar.config import ROOT, settings
from insider_radar.models import Base


if settings.database_url.startswith("sqlite:///"):
    db_path = settings.database_url.removeprefix("sqlite:///")
    if db_path != ":memory:" and not db_path.startswith("/"):
        (ROOT / Path(db_path)).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
    )
else:
    engine = create_engine(settings.database_url, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def create_tables() -> None:
    """Create tables for local development; deployments should run Alembic migrations."""
    Base.metadata.create_all(bind=engine)
