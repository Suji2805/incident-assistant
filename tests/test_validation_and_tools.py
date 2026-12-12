import tools
from validators import validate_update, ValidationError
import pytest

F = tools.FUNCTIONS


def make(**over):
    args = dict(issue_type="HVAC", location="Block B Room 305",
                description="AC is leaking water", priority="High",
                assigned_team="HVAC Team")
    args.update(over)
    return F["create_incident"](**args)


# ---------- create ----------
def test_create_saves_real_record(fake_db):
    r = make()
    assert r["incident_id"].startswith("INC-") and r["status"] == "Open"
    assert fake_db.count_documents({}) == 1


@pytest.mark.parametrize("bad", [
    dict(issue_type="Magic"), dict(priority="Urgent!!"), dict(assigned_team="Bob"),
    dict(location="  "), dict(description="x"), dict(location="a" * 500),
])
def test_create_rejects_invalid(bad, fake_db):
    assert "error" in make(**bad)
    assert fake_db.count_documents({}) == 0


def test_create_missing_field(fake_db):
    r = F["create_incident"](issue_type="HVAC", location="Block B")
    assert "error" in r and "Missing" in r["error"]


# ---------- get ----------
def test_get_is_case_insensitive_and_validates():
    iid = make()["incident_id"]
    assert F["get_incident"](iid.lower())["location"] == "Block B Room 305"
    assert "error" in F["get_incident"]("not-an-id")
    assert "not found" in F["get_incident"]("INC-FFFFFF")["error"]


# ---------- update ----------
def test_update_status_priority_team_and_history():
    iid = make()["incident_id"]
    u = F["update_incident"](incident_id=iid, status="In Progress",
                             priority="Critical", assigned_team="Electrical Team",
                             note="Technician dispatched")
    assert (u["status"], u["priority"], u["assigned_team"]) == (
        "In Progress", "Critical", "Electrical Team")
    assert len(u["history"]) == 2 and "Technician" in u["history"][-1]["note"]


def test_update_rejects_bad_values_and_unknown_fields(fake_db):
    iid = make()["incident_id"]
    assert "error" in F["update_incident"](incident_id=iid, status="Done")
    assert "error" in F["update_incident"](incident_id=iid, priority="Super")
    assert "error" in F["update_incident"](incident_id=iid, location="Hacked")
    assert fake_db.find_one({"incident_id": iid})["status"] == "Open"


def test_update_rejects_noop_and_empty():
    iid = make()["incident_id"]
    assert "error" in F["update_incident"](incident_id=iid, status="Open")
    assert "error" in F["update_incident"](incident_id=iid)


def test_update_unknown_or_malformed_id():
    assert "not found" in F["update_incident"](incident_id="INC-ABCDEF", status="Closed")["error"]
    assert "error" in F["update_incident"](incident_id="DROP TABLE", status="Closed")
    assert "error" in F["update_incident"](status="Closed")


def test_status_workflow_and_closed_rules():
    iid = make()["incident_id"]
    F["update_incident"](incident_id=iid, status="Resolved")
    assert "error" in F["update_incident"](incident_id=iid, status="Open")  # not allowed
    F["update_incident"](incident_id=iid, status="Closed")
    # closed: cannot change priority/team...
    assert "error" in F["update_incident"](incident_id=iid, priority="Low")
    # ...but can be reopened
    assert F["update_incident"](incident_id=iid, status="Open")["status"] == "Open"


def test_concurrent_modification_detected(monkeypatch):
    iid = make()["incident_id"]
    import db
    real_update = db.update_incident

    def racing_update(incident_id, changes, note=None, expected_status=None):
        # someone else changes status after we read it
        db.get_collection().update_one({"incident_id": incident_id},
                                       {"$set": {"status": "Closed"}})
        return real_update(incident_id, changes, note, expected_status)

    monkeypatch.setattr(db, "update_incident", racing_update)
    r = F["update_incident"](incident_id=iid, status="In Progress")
    assert "modified by someone else" in r["error"]


def test_validate_update_direct():
    cur = {"status": "Open", "priority": "Low", "assigned_team": "IT Support"}
    changes, note = validate_update(cur, {"status": "Closed", "priority": None}, " hi ")
    assert changes == {"status": "Closed"} and note == "hi"
    with pytest.raises(ValidationError):
        validate_update(cur, {"status": "Open"}, None)


# ---------- search ----------
def test_search_filters_and_literal_matching():
    make(location="Block A (lobby)", description="Light is out")
    make(priority="Critical", description="Pipe burst near Block B")
    assert F["search_incidents"]()["count"] == 2
    assert F["search_incidents"](priority="Critical")["count"] == 1
    assert F["search_incidents"](location="block a")["count"] == 1
    assert F["search_incidents"](keyword="pipe")["count"] == 1
    # regex characters are matched literally, not as a pattern
    assert F["search_incidents"](location="(lobby)")["count"] == 1
    assert F["search_incidents"](location=".*")["count"] == 0
    assert "error" in F["search_incidents"](status="Bogus")
    assert "error" in F["search_incidents"](hacker="x")


def test_search_results_are_compact():
    for _ in range(15):
        make()
    r = F["search_incidents"]()
    assert r["count"] == 10 and "history" not in r["incidents"][0]
