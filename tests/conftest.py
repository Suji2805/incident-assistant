import os
import sys
from pathlib import Path

import mongomock
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import db  # noqa: E402


@pytest.fixture(autouse=True)
def fake_db(monkeypatch):
    """Every test gets a fresh in-memory MongoDB (no network, no real data)."""
    collection = mongomock.MongoClient()["test"]["incidents"]
    monkeypatch.setattr(db, "get_collection", lambda: collection)
    return collection
