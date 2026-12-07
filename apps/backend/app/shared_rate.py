"""Shared admission control for PostgreSQL deployments; no raw identities stored."""
import hashlib
import hmac
from datetime import timedelta
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from fastapi import HTTPException

from .config import settings
from .models import SecurityRateBucket

WINDOW = 600
MAX_BUCKETS = 20000


def _digest(namespace, value):
    return hmac.new(settings().app_secret.encode(), (namespace + "\0" + value).encode(),
                    hashlib.sha256).hexdigest()


def reserve_shared(bind, dimensions, *, capacity=MAX_BUCKETS):
    """Atomic multi-dimension reservation, committed independently of request success.
    All requests (including successful ones) count toward this outer fixed-window quota.
    Local SQLite development uses the existing bounded LoginGuard instead.
    """
    if bind.dialect.name != "postgresql":
        return True
    keys = [(_digest(namespace, value), limit) for namespace, value, limit in dimensions]
    try:
        with Session(bind=bind) as session, session.begin():
            session.execute(text("SET LOCAL lock_timeout = '2s'"))
            session.execute(text("SET LOCAL statement_timeout = '3s'"))
            # Serialize cardinality check and changes; short independent transaction.
            session.execute(text("SELECT pg_advisory_xact_lock(914240109)"))
            now = session.scalar(select(func.clock_timestamp()))
            session.execute(delete(SecurityRateBucket).where(SecurityRateBucket.expires_at <= now))
            rows = [(key, limit, session.get(SecurityRateBucket, key)) for key, limit in keys]
            if any(row is not None and row.count >= limit for _, limit, row in rows):
                return False
            missing = sum(row is None for _, _, row in rows)
            count = session.scalar(select(func.count()).select_from(SecurityRateBucket))
            if count + missing > capacity:
                return False
            for key, _, row in rows:
                if row is None:
                    session.add(SecurityRateBucket(key=key, expires_at=now + timedelta(seconds=WINDOW), count=1))
                else:
                    row.count += 1
            return True
    except SQLAlchemyError:
        # No permissive fallback if the production shared store is unavailable.
        raise HTTPException(503, "Control de acceso temporalmente no disponible",
                            headers={"Retry-After": "5"}) from None


def require_shared(db, dimensions):
    if not reserve_shared(db.get_bind(), dimensions):
        raise HTTPException(429, "Demasiadas solicitudes", headers={"Retry-After": str(WINDOW)})
