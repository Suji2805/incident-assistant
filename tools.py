"""Tool (function-calling) definitions the LLM can use, plus the Python
functions that run when it calls them. Every function validates its input
with validators.py before touching the database."""
import db
from validators import (ISSUE_TYPES, PRIORITIES, TEAMS, STATUSES, ValidationError,
                        normalize_incident_id, validate_new_incident,
                        validate_update, validate_filters)

# JSON schemas sent to the LLM. Enums nudge it to pick valid values;
# validators.py enforces them regardless.
TOOLS = [
    {"type": "function", "function": {
        "name": "create_incident",
        "description": ("Create a new facility incident. Call ONLY when issue type, "
                        "location and description are all known."),
        "parameters": {"type": "object", "properties": {
            "issue_type": {"type": "string", "enum": ISSUE_TYPES},
            "location": {"type": "string",
                         "description": "copy exactly as the user stated it; never add floor, building or other details"},
            "description": {"type": "string",
                            "description": "Short summary using only facts the user stated"},
            "priority": {"type": "string", "enum": PRIORITIES,
                         "description": ("Critical: fire, flooding, electrical shock "
                                         "risk, safety threat or total outage. "
                                         "High: major disruption to work. "
                                         "Medium: needs fixing soon, work continues. "
                                         "Low: cosmetic or minor.")},
            "assigned_team": {"type": "string", "enum": TEAMS},
        }, "required": ["issue_type", "location", "description",
                        "priority", "assigned_team"]}}},
    {"type": "function", "function": {
        "name": "get_incident",
        "description": "Fetch a single incident by its ID, e.g. INC-1A2B3C.",
        "parameters": {"type": "object", "properties": {
            "incident_id": {"type": "string"}}, "required": ["incident_id"]}}},
    {"type": "function", "function": {
        "name": "search_incidents",
        "description": ("List or search incidents. All filters are optional; "
                        "with no filters it returns the most recent incidents."),
        "parameters": {"type": "object", "properties": {
            "status": {"type": "string", "enum": STATUSES},
            "priority": {"type": "string", "enum": PRIORITIES},
            "issue_type": {"type": "string", "enum": ISSUE_TYPES},
            "location": {"type": "string"},
            "keyword": {"type": "string",
                        "description": "word to look for in the description"},
        }}}},
    {"type": "function", "function": {
        "name": "update_incident",
        "description": ("Update status, priority or assigned team of an existing "
                        "incident, optionally with a note."),
        "parameters": {"type": "object", "properties": {
            "incident_id": {"type": "string"},
            "status": {"type": "string", "enum": STATUSES},
            "priority": {"type": "string", "enum": PRIORITIES},
            "assigned_team": {"type": "string", "enum": TEAMS},
            "note": {"type": "string",
                     "description": "Optional comment for the audit history"},
        }, "required": ["incident_id"]}}},
]

SEARCH_RESULT_LIMIT = 10  # keeps tool output small (free LLM tiers have token limits)


def _compact(incident: dict) -> dict:
    """Short version of an incident for search results."""
    desc = incident.get("description", "")
    return {
        "incident_id": incident["incident_id"],
        "issue_type": incident.get("issue_type"),
        "location": incident.get("location"),
        "description": desc if len(desc) <= 120 else desc[:117] + "...",
        "priority": incident.get("priority"),
        "status": incident.get("status"),
        "assigned_team": incident.get("assigned_team"),
    }


def _create_incident(issue_type=None, location=None, description=None,
                     priority=None, assigned_team=None, **_ignored):
    try:
        clean = validate_new_incident({
            "issue_type": issue_type, "location": location,
            "description": description, "priority": priority,
            "assigned_team": assigned_team})
        return db.create_incident(clean)
    except ValidationError as e:
        return {"error": str(e)}


def _get_incident(incident_id=None, **_ignored):
    try:
        iid = normalize_incident_id(incident_id)
    except ValidationError as e:
        return {"error": str(e)}
    incident = db.get_incident(iid)
    if not incident:
        return {"error": f"Incident {iid} not found"}
    incident["history"] = incident.get("history", [])[-5:]  # last 5 entries
    return incident


def _search_incidents(**filters):
    try:
        clean = validate_filters(filters)
    except ValidationError as e:
        return {"error": str(e)}
    results = db.search_incidents(**clean, limit=SEARCH_RESULT_LIMIT)
    return {"count": len(results),
            "note": f"Showing up to {SEARCH_RESULT_LIMIT} most recent matches.",
            "incidents": [_compact(i) for i in results]}


def _update_incident(incident_id=None, note=None, **changes):
    try:
        iid = normalize_incident_id(incident_id)
        current = db.get_incident(iid)
        if not current:
            return {"error": f"Incident {iid} not found"}
        clean_changes, clean_note = validate_update(current, changes, note)
        updated = db.update_incident(iid, clean_changes, clean_note,
                                     expected_status=current["status"])
        if updated is None:
            return {"error": "The incident was modified by someone else. "
                             "Please fetch it again and retry."}
        return updated
    except ValidationError as e:
        return {"error": str(e)}


FUNCTIONS = {
    "create_incident": _create_incident,
    "get_incident": _get_incident,
    "search_incidents": _search_incidents,
    "update_incident": _update_incident,
}
