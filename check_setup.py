"""LIVE connectivity check. Run this after filling .streamlit/secrets.toml:

    python check_setup.py

It verifies (1) MongoDB can be reached and written to, and (2) your free LLM key
works AND the model supports tool calling. Nothing here uses mocks."""
import json
import sys
import tomli as tomllib
from pathlib import Path

from openai import OpenAI
from pymongo import MongoClient

secrets = tomllib.loads(Path(".streamlit/secrets.toml").read_text())
ok = True

print("1) MongoDB ...", end=" ", flush=True)
try:
    col = MongoClient(secrets["MONGO_URI"], serverSelectionTimeoutMS=8000)["facility_db"]["_healthcheck"]
    res = col.insert_one({"ping": "ok"})
    assert col.find_one({"_id": res.inserted_id})["ping"] == "ok"
    col.delete_one({"_id": res.inserted_id})
    print("PASS (connected, wrote and read a document)")
except Exception as e:
    ok = False
    print(f"FAIL -> {e}\n   Check MONGO_URI, DB user password, and Atlas Network Access (0.0.0.0/0).")

print("2) LLM tool calling ...", end=" ", flush=True)
try:
    client = OpenAI(api_key=secrets["LLM_API_KEY"],
                    base_url=secrets.get("LLM_BASE_URL", "https://api.groq.com/openai/v1"))
    model = secrets.get("LLM_MODEL", "llama-3.3-70b-versatile")
    resp = client.chat.completions.create(
        model=model, temperature=0,
        messages=[{"role": "user", "content": "Look up incident INC-ABC123."}],
        tools=[{"type": "function", "function": {
            "name": "get_incident", "description": "Fetch an incident by ID",
            "parameters": {"type": "object",
                           "properties": {"incident_id": {"type": "string"}},
                           "required": ["incident_id"]}}}])
    calls = resp.choices[0].message.tool_calls
    assert calls, "model answered in text instead of calling the tool"
    print(f"PASS (model '{model}' called {calls[0].function.name}"
          f"({json.loads(calls[0].function.arguments)}))")
except Exception as e:
    ok = False
    print(f"FAIL -> {e}\n   Check LLM_API_KEY / LLM_MODEL (model names change; see console.groq.com).")

sys.exit(0 if ok else 1)
