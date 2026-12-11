"""LLM agent loop: send the conversation to the model, execute any tool calls
it requests, feed results back, repeat until it gives a final answer.

Uses any OpenAI-compatible endpoint. Default: Groq's FREE tier (Llama 3.3 70B).
Switch providers by changing LLM_BASE_URL / LLM_MODEL / LLM_API_KEY in secrets."""
import json

import openai
import streamlit as st
from openai import OpenAI

from config import get_secret
from tools import TOOLS, FUNCTIONS

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "llama-3.3-70b-versatile"
MAX_STEPS = 6          # safety cap on tool-call rounds per user message
MAX_USER_TURNS_SENT = 6  # only recent turns are sent (free tiers limit tokens)

SYSTEM_PROMPT = """You are a Facility & Incident Management Assistant.

Your job: help users report facility problems and manage incident records.

Rules:
1. To create an incident you need three things: issue type, location, and a
   description. If any is missing, ask ONE short follow-up question. Never guess
   the location.
2. Once you have them, call create_incident. Choose the priority and the
   maintenance team yourself, and explain your reasoning in one sentence.
3. To look up incidents use get_incident (by ID) or search_incidents (filters).
4. To change status, priority or team use update_incident. If the user does not
   give an incident ID, ask for it or search first.
5. NEVER invent incident IDs, statuses or data. Only report what tools return.
   If a tool returns an error, tell the user the reason plainly.
6. After a successful tool call, confirm what was done and include the incident ID.
7. Stay on topic: facility issues and incidents only. Be concise and friendly.
8. Copy the location and facts exactly as the user wrote them; never add floor numbers or details they did not state.
9. Only pass arguments that the user gave or that you can infer. Omit unused ones."""


@st.cache_resource
def _client():
    return OpenAI(
        api_key=get_secret("LLM_API_KEY"),
        base_url=get_secret("LLM_BASE_URL", DEFAULT_BASE_URL),
    )


def _model():
    return get_secret("LLM_MODEL", DEFAULT_MODEL)


def _recent(messages: list) -> list:
    """Keep only the last few user turns. Cutting at a user message keeps
    every assistant tool-call paired with its tool result."""
    user_idx = [i for i, m in enumerate(messages) if m["role"] == "user"]
    if len(user_idx) <= MAX_USER_TURNS_SENT:
        return messages
    return messages[user_idx[-MAX_USER_TURNS_SENT]:]


def _call_llm(client, messages):
    """One LLM request. Open-source models occasionally emit a malformed tool
    call (HTTP 400 'tool_use_failed'); retry once before giving up."""
    for attempt in range(2):
        try:
            return client.chat.completions.create(
                model=_model(),
                messages=[{"role": "system", "content": SYSTEM_PROMPT}] + _recent(messages),
                tools=TOOLS,
                temperature=0.2,
                max_tokens=2000,
            )
        except openai.BadRequestError as exc:
            if attempt == 0 and "tool" in str(exc).lower():
                continue
            raise


def run_agent(messages: list) -> str:
    """`messages` is the running chat history (mutated in place)."""
    client = _client()
    start_len = len(messages)
    try:
        for _ in range(MAX_STEPS):
            response = _call_llm(client, messages)
            msg = response.choices[0].message

            entry = {"role": "assistant", "content": msg.content or ""}
            if msg.tool_calls:
                entry["tool_calls"] = [
                    {"id": c.id, "type": "function",
                     "function": {"name": c.function.name,
                                  "arguments": c.function.arguments}}
                    for c in msg.tool_calls
                ]
            messages.append(entry)

            if not msg.tool_calls:
                return msg.content or ""

            for call in msg.tool_calls:
                try:
                    args = json.loads(call.function.arguments or "{}")
                    args = {k: v for k, v in args.items() if v not in (None, "")}
                    result = FUNCTIONS[call.function.name](**args)
                except Exception as exc:  # never crash the chat on a bad tool call
                    result = {"error": f"Tool call failed: {exc}"}
                messages.append({"role": "tool", "tool_call_id": call.id,
                                 "content": json.dumps(result, default=str)})
        return "Sorry, I couldn't finish that request. Please try rephrasing."
    except openai.RateLimitError:
        del messages[start_len:]  # drop half-finished tool exchange
        return ("The free AI tier's rate limit was hit. Please wait about a minute "
                "and try again.")
    except openai.AuthenticationError:
        del messages[start_len:]
        return "The LLM API key is missing or invalid. Check LLM_API_KEY in your secrets."
    except Exception:
        del messages[start_len:]
        raise
