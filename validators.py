"""Server-side validation. Every write to the database passes through here,
no matter what the LLM (or a user) asks for. The LLM is NOT trusted."""
import re

ISSUE_TYPES = ["Electrical", "Plumbing", "HVAC", "IT/Network", "Cleaning",
               "Security", "Furniture/Civil", "Fire/Safety", "Other"]
PRIORITIES = ["Critical", "High", "Medium", "Low"]
TEAMS = ["Electrical Team", "Plumbing Team", "HVAC Team", "IT Support",
         "Housekeeping", "Security Team", "Civil/Carpentry Team",
         "Safety Officer", "General Maintenance"]
STATUSES = ["Open", "In Progress", "Resolved", "Closed"]

INCIDENT_ID_RE = re.compile(r"^INC-[0-9A-F]{6}$")

# Only these fields may ever be changed on an existing incident.
ALLOWED_UPDATE_FIELDS = {"status", "priority", "assigned_team"}

# Allowed status workflow. A Closed incident can only be reopened.
TRANSITIONS = {
    "Open": {"In Progress", "Resolved", "Closed"},
    "In Progress": {"Open", "Resolved", "Closed"},
    "Resolved": {"In Progress", "Closed"},
    "Closed": {"Open"},
}

LIMITS = {"location": (3, 120), "description": (5, 1000),
          "note": (1, 300), "search_text": (1, 100)}


class ValidationError(ValueError):
    """Raised with a user-friendly message when input is rejected."""


def clean_text(value, field: str, min_len: int, max_len: int) -> str:
    if value is None:
        raise ValidationError(f"{field} is required.")
    text = " ".join(str(value).split())  # trim and collapse whitespace
    if len(text) < min_len:
        raise ValidationError(f"{field} is too short (minimum {min_len} characters).")
    if len(text) > max_len:
        raise ValidationError(f"{field} is too long (maximum {max_len} characters).")
    return text


def check_choice(value, allowed: list, field: str) -> str:
    if value not in allowed:
        raise ValidationError(f"Invalid {field} '{value}'. Allowed: {', '.join(allowed)}.")
    return value


def normalize_incident_id(raw) -> str:
    if raw is None:
        raise ValidationError("incident_id is required.")
    incident_id = str(raw).strip().upper()
    if not INCIDENT_ID_RE.match(incident_id):
        raise ValidationError(
            f"'{raw}' is not a valid incident ID. Expected format like INC-1A2B3C.")
    return incident_id


def validate_new_incident(data: dict) -> dict:
    required = ["issue_type", "location", "description", "priority", "assigned_team"]
    missing = [f for f in required if data.get(f) in (None, "")]
    if missing:
        raise ValidationError(f"Missing required field(s): {', '.join(missing)}.")
    return {
        "issue_type": check_choice(data["issue_type"], ISSUE_TYPES, "issue_type"),
        "location": clean_text(data["location"], "location", *LIMITS["location"]),
        "description": clean_text(data["description"], "description", *LIMITS["description"]),
        "priority": check_choice(data["priority"], PRIORITIES, "priority"),
        "assigned_team": check_choice(data["assigned_team"], TEAMS, "assigned_team"),
    }


def validate_update(current: dict, changes: dict, note=None):
    """Validate an update against the CURRENT stored record.
    Returns (clean_changes, clean_note). Raises ValidationError if rejected."""
    changes = {k: v for k, v in changes.items() if v not in (None, "")}

    unknown = set(changes) - ALLOWED_UPDATE_FIELDS
    if unknown:
        raise ValidationError(
            f"Cannot update field(s): {', '.join(sorted(unknown))}. "
            f"Only {', '.join(sorted(ALLOWED_UPDATE_FIELDS))} can be changed.")

    if "status" in changes:
        check_choice(changes["status"], STATUSES, "status")
    if "priority" in changes:
        check_choice(changes["priority"], PRIORITIES, "priority")
    if "assigned_team" in changes:
        check_choice(changes["assigned_team"], TEAMS, "assigned_team")

    clean_note = None
    if note not in (None, ""):
        clean_note = clean_text(note, "note", *LIMITS["note"])

    # Drop fields that already have the requested value.
    for field in list(changes):
        if current.get(field) == changes[field]:
            del changes[field]

    if not changes and not clean_note:
        raise ValidationError("Nothing to change: the incident already has those values.")

    if current.get("status") == "Closed" and (set(changes) - {"status"}):
        raise ValidationError(
            "This incident is Closed. Reopen it (status 'Open') before changing other fields.")

    if "status" in changes:
        allowed = TRANSITIONS[current["status"]]
        if changes["status"] not in allowed:
            raise ValidationError(
                f"Cannot move from '{current['status']}' to '{changes['status']}'. "
                f"Allowed: {', '.join(sorted(allowed))}.")

    return changes, clean_note


def validate_filters(filters: dict) -> dict:
    f = {k: v for k, v in filters.items() if v not in (None, "")}
    unknown = set(f) - {"status", "priority", "issue_type", "location", "keyword"}
    if unknown:
        raise ValidationError(f"Unknown filter(s): {', '.join(sorted(unknown))}.")
    if "status" in f:
        check_choice(f["status"], STATUSES, "status")
    if "priority" in f:
        check_choice(f["priority"], PRIORITIES, "priority")
    if "issue_type" in f:
        check_choice(f["issue_type"], ISSUE_TYPES, "issue_type")
    for text_field in ("location", "keyword"):
        if text_field in f:
            f[text_field] = clean_text(f[text_field], text_field, *LIMITS["search_text"])
    return f
