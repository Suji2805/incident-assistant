"""Optional: load sample incidents so the dashboard isn't empty.
Usage:  python seed.py
Reads MONGO_URI from .streamlit/secrets.toml"""
import tomli as tomllib
import uuid
from datetime import datetime, timedelta, timezone

from pymongo import MongoClient

with open(".streamlit/secrets.toml", "rb") as f:
    uri = tomllib.load(f)["MONGO_URI"]

col = MongoClient(uri)["facility_db"]["incidents"]
now = datetime.now(timezone.utc)

samples = [
    ("Electrical", "Block A, Ground floor lobby", "Sparks coming from the main switchboard", "Critical", "Electrical Team", "Open"),
    ("Plumbing", "Block B, 2nd floor restroom", "Water leaking from the ceiling", "High", "Plumbing Team", "In Progress"),
    ("HVAC", "Block B, Room 305", "AC not cooling, room very hot", "Medium", "HVAC Team", "Open"),
    ("IT/Network", "Block C, Room 110", "No WiFi connectivity for the whole room", "High", "IT Support", "Open"),
    ("Cleaning", "Cafeteria", "Spilled liquid near the entrance", "Low", "Housekeeping", "Resolved"),
    ("Security", "Parking lot, Gate 2", "Broken boom barrier, gate stuck open", "Medium", "Security Team", "In Progress"),
    ("Fire/Safety", "Block A, 3rd floor", "Fire extinguisher missing from its bracket", "High", "Safety Officer", "Open"),
    ("Furniture/Civil", "Conference Room 2", "Chair leg broken, unsafe to sit", "Low", "Civil/Carpentry Team", "Closed"),
]

docs = []
for i, (t, loc, desc, pr, team, st_) in enumerate(samples):
    created = now - timedelta(days=i, hours=i)
    docs.append({
        "incident_id": "INC-" + uuid.uuid4().hex[:6].upper(),
        "issue_type": t, "location": loc, "description": desc,
        "priority": pr, "assigned_team": team, "status": st_,
        "created_at": created, "updated_at": created,
        "history": [{"at": created, "note": "Incident created"}],
    })

col.insert_many(docs)
print(f"Inserted {len(docs)} sample incidents.")
