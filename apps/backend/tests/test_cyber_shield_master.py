import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import create_engine, delete
from app.models import SecurityRateBucket
from app.shared_rate import reserve_shared, _digest, _reserve, release_shared_success
from app.origin_policy import browser_origin_allowed
from app.private_storage import private_file


@pytest.mark.parametrize("origin,expected", [
    ("https://example.test", True),
    ("https://example.test:443", True),
    ("https://other.test", False),
    ("null", False),
    ("http://example.test", False),
    ("https://example.test:444", False),
    (None, True),
])
def test_browser_origin(origin, expected):
    assert browser_origin_allowed("https://example.test", origin) is expected


def test_hard_link_rejected(tmp_path):
    scope = tmp_path / "org"
    scope.mkdir()
    source = tmp_path / "other.pdf"
    source.write_bytes(b"synthetic")
    target = scope / "file.pdf"
    os.link(source, target)
    assert private_file(tmp_path, "org", target) is None


def test_shared_postgres_quota():
    uri = os.environ.get("TEST_DATABASE_URL")
    if not uri:
        pytest.skip("Requires isolated PostgreSQL CI")
    engine = create_engine(uri)
    assert engine.dialect.name == "postgresql"
    label = "synthetic-" + uuid.uuid4().hex
    SecurityRateBucket.__table__.create(engine, checkfirst=True)
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: reserve_shared(engine, [("test", label, 3)]), range(8)))
        assert sum(results) == 3
        assert not reserve_shared(engine, [("test", label, 3)])
    finally:
        with engine.begin() as conn:
            conn.execute(delete(SecurityRateBucket).where(SecurityRateBucket.key == _digest("test", label)))
        engine.dispose()


def test_shared_success_does_not_consume_quota_or_erase_failures():
    uri = os.environ.get("TEST_DATABASE_URL")
    if not uri:
        pytest.skip("Requires isolated PostgreSQL CI")
    engine = create_engine(uri)
    label = "synthetic-" + uuid.uuid4().hex
    dimensions = [("test-release", label, 2)]
    SecurityRateBucket.__table__.create(engine, checkfirst=True)
    try:
        for _ in range(15):
            ticket = _reserve(engine, dimensions)
            assert ticket is not None
            release_shared_success(engine, ticket)
        failure = _reserve(engine, dimensions)
        success = _reserve(engine, dimensions)
        assert failure is not None and success is not None
        assert _reserve(engine, dimensions) is None
        release_shared_success(engine, success)
        release_shared_success(engine, success)
        assert _reserve(engine, dimensions) is not None
        assert _reserve(engine, dimensions) is None
    finally:
        with engine.begin() as conn:
            conn.execute(delete(SecurityRateBucket).where(SecurityRateBucket.key == _digest("test-release", label)))
        engine.dispose()
