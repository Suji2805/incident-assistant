"""Tests the agent loop with a FAKE LLM that emits scripted tool calls.
Proves the loop: LLM tool request -> real function -> real DB -> final answer."""
import json
from types import SimpleNamespace as NS

import agent


def tool_call(name, args, id_="call_1"):
    return NS(id=id_, function=NS(name=name, arguments=json.dumps(args)))


def reply(content=None, tool_calls=None):
    return NS(choices=[NS(message=NS(content=content, tool_calls=tool_calls))])


class FakeClient:
    def __init__(self, scripted):
        self.scripted = list(scripted)
        self.seen = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        self.seen.append(kwargs["messages"])
        return self.scripted.pop(0)


def test_full_create_flow(monkeypatch, fake_db):
    fake = FakeClient([
        reply(tool_calls=[tool_call("create_incident", {
            "issue_type": "Plumbing", "location": "Block B restroom",
            "description": "Water leaking from ceiling",
            "priority": "High", "assigned_team": "Plumbing Team",
            "status": None})]),            # model also passes a stray null
        reply(content="Created your incident."),
    ])
    monkeypatch.setattr(agent, "_client", lambda: fake)
    messages = [{"role": "user", "content": "Ceiling leaking in Block B restroom"}]
    out = agent.run_agent(messages)
    assert out == "Created your incident."
    assert fake_db.count_documents({}) == 1            # real record stored
    roles = [m["role"] for m in messages]
    assert roles == ["user", "assistant", "tool", "assistant"]


def test_tool_error_is_returned_to_model_not_raised(monkeypatch):
    fake = FakeClient([
        reply(tool_calls=[tool_call("update_incident",
                                    {"incident_id": "INC-ABCDEF", "status": "Closed"})]),
        reply(content="That incident doesn't exist."),
    ])
    monkeypatch.setattr(agent, "_client", lambda: fake)
    messages = [{"role": "user", "content": "close INC-ABCDEF"}]
    assert agent.run_agent(messages) == "That incident doesn't exist."
    tool_msg = [m for m in messages if m["role"] == "tool"][0]
    assert "not found" in tool_msg["content"]


def test_unknown_tool_and_bad_json_do_not_crash(monkeypatch):
    bad = NS(id="c1", function=NS(name="drop_database", arguments="{oops"))
    fake = FakeClient([reply(tool_calls=[bad]), reply(content="Sorry.")])
    monkeypatch.setattr(agent, "_client", lambda: fake)
    assert agent.run_agent([{"role": "user", "content": "x"}]) == "Sorry."


def test_infinite_tool_loop_is_capped(monkeypatch):
    looping = [reply(tool_calls=[tool_call("search_incidents", {}, f"c{i}")])
               for i in range(agent.MAX_STEPS)]
    monkeypatch.setattr(agent, "_client", lambda: FakeClient(looping))
    out = agent.run_agent([{"role": "user", "content": "x"}])
    assert "couldn't finish" in out


def test_history_trimming_keeps_tool_pairs():
    msgs = []
    for i in range(10):
        msgs += [{"role": "user", "content": f"q{i}"},
                 {"role": "assistant", "content": "", "tool_calls": [{"id": "x"}]},
                 {"role": "tool", "tool_call_id": "x", "content": "{}"},
                 {"role": "assistant", "content": f"a{i}"}]
    trimmed = agent._recent(msgs)
    assert trimmed[0]["role"] == "user"
    assert sum(m["role"] == "user" for m in trimmed) == agent.MAX_USER_TURNS_SENT
