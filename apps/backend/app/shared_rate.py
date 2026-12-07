"""Shared admission control for PostgreSQL deployments; no raw identities stored."""
import hashlib
import hmac
import logging
from threading import Lock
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


class Reservation:
    def __init__(self, entries):
        self.entries = tuple(entries)
        self.used = False
        self.lock = Lock()


def _reserve(bind, dimensions, *, capacity=MAX_BUCKETS):
    """Reserve atomically before authentication; failed attempts remain counted."""
    if bind.dialect.name != "postgresql":
        return Reservation(())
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
                return None
            missing = sum(row is None for _, _, row in rows)
            count = session.scalar(select(func.count()).select_from(SecurityRateBucket))
            if count + missing > capacity:
                return None
            entries = []
            for key, _, row in rows:
                if row is None:
                    expiry = now + timedelta(seconds=WINDOW)
                    session.add(SecurityRateBucket(key=key, expires_at=expiry, count=1))
                else:
                    expiry = row.expires_at
                    row.count += 1
                entries.append((key, expiry))
            return Reservation(entries)
    except SQLAlchemyError:
        # No permissive fallback if the production shared store is unavailable.
        raise HTTPException(503, "Control de acceso temporalmente no disponible",
                            headers={"Retry-After": "5"}) from None


def reserve_shared(bind, dimensions, *, capacity=MAX_BUCKETS):
    return _reserve(bind, dimensions, capacity=capacity) is not None


def require_shared(db, dimensions):
    reservation = _reserve(db.get_bind(), dimensions)
    if reservation is None:
        raise HTTPException(429, "Demasiadas solicitudes", headers={"Retry-After": str(WINDOW)})
    return reservation


def release_shared_success(bind, reservation):
    """Release only this successful authentication, in its original window.

    The in-memory ticket is server-created and single-use. If release fails,
    retain the quota conservatively; never undo another request or bypass admission.
    """
    with reservation.lock:
        if reservation.used:
            return
        reservation.used = True
    if not reservation.entries:
        return
    try:
        with Session(bind=bind) as session, session.begin():
            session.execute(text("SET LOCAL lock_timeout = '2s'"))
            session.execute(text("SET LOCAL statement_timeout = '3s'"))
            session.execute(text("SELECT pg_advisory_xact_lock(914240109)"))
            now = session.scalar(select(func.clock_timestamp()))
            for key, expiry in reservation.entries:
                row = session.get(SecurityRateBucket, key)
                if row is None or row.expires_at != expiry or expiry <= now:
                    continue
                if row.count <= 1:
                    session.delete(row)
                else:
                    row.count -= 1
    except SQLAlchemyError:
        logging.getLogger(__name__).warning("Shared quota release unavailable; reservation retained")
