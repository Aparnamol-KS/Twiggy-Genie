from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.models import Base  # noqa: F401 - registers all mapped tables


engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    """Provide one SQLAlchemy session for a request and always close it."""
    session: Session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
