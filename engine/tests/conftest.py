"""Fixtures isoladas de teste (SQLite temporário + Storage temporário + FastAPI TestClient)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.v1 import router as api_router
from app.core.database import build_engine, get_db, init_db
from app.core.storage import LocalStorageAdapter
from app.main import create_app


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_bpo.db"
    storage_dir = tmp_path / "storage"
    test_engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(test_engine)
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    test_storage = LocalStorageAdapter(base_dir=storage_dir)
    monkeypatch.setattr(api_router, "storage_adapter", test_storage)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": TestingSessionLocal,
            "storage": test_storage,
        }
    test_engine.dispose()
