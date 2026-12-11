"""Database layer: all MongoDB access lives here (single responsibility)."""
import re
import uuid
from datetime import datetime, timezone

import streamlit as st
from pymongo import MongoClient, DESCENDING

from config import get_secret
from validators import ALLOWED_UPDATE_FIELDS


@st.cache_resource
def get_collection():
    """Create one MongoDB connection per app process and reuse it."""
    client = MongoClient(get_secret("MONGO_URI"), serverSelectionTimeoutMS=8000)
    col = client["facility_db"]["incidents"]
    col.create_index("incident_id", unique=True)
    col.create_index([("created_at", DESCENDING)])
    return col


def _now():
    return datetime.now(timezone.utc)


def create_incident(data: dict) -> dict:
    """Insert a new (already validated) incident and return the stored record."""
    doc = {
        "incident_id": "INC-" + uuid.uuid4().hex[:6].upper(),
        "status": "Open",
        "created_at": _now(),
        "updated_at": _now(),
        "history": [{"at": _now(), "note": "Incident created"}],
        **data,
    }
    get_collection().insert_one(doc)
    doc.pop("_id", None)
    return doc


def get_incident(incident_id: str):
    return get_collection().find_one(
        {"incident_id": incident_id.strip().upper()}, {"_id": 0})


def search_incidents(status=None, priority=None, location=None,
                     keyword=None, issue_type=None, limit=50) -> list:
    """Filter incidents. User text is regex-escaped, so it is matched literally."""
    query = {}
    if status:
        query["status"] = status
    if priority:
        query["priority"] = priority
    if issue_type:
        query["issue_type"] = issue_type
    if location:
        query["location"] = {"$regex": re.escape(location), "$options": "i"}
    if keyword:
        query["description"] = {"$regex": re.escape(keyword), "$options": "i"}
    return list(get_collection().find(query, {"_id": 0})
                .sort("created_at", -1).limit(limit))


def update_incident(incident_id: str, changes: dict, note: str | None = None,
                    expected_status: str | None = None):
    """Update whitelisted fields and append an audit entry.

    expected_status makes the write conditional: if someone else changed the
    status since it was read, nothing is written and None is returned."""
    unknown = set(changes) - ALLOWED_UPDATE_FIELDS
    if unknown:
        raise ValueError(f"Field(s) not updatable: {sorted(unknown)}")
    incident_id = incident_id.strip().upper()
    changes = dict(changes)
    changes["updated_at"] = _now()
    summary = ", ".join(f"{k} -> {v}" for k, v in changes.items() if k != "updated_at")
    entry = {"at": _now(), "note": note or f"Updated: {summary}"}
    if note and summary:
        entry["note"] = f"{note} ({summary})"
    flt = {"incident_id": incident_id}
    if expected_status:
        flt["status"] = expected_status
    result = get_collection().update_one(
        flt, {"$set": changes, "$push": {"history": entry}})
    return get_incident(incident_id) if result.matched_count else None
