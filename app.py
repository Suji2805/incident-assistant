"""Chatbot page (main entry point). Run with: streamlit run app.py"""
import streamlit as st

from agent import run_agent

MAX_USER_TURNS = 40  # protects the public demo's API budget

st.set_page_config(page_title="Facility Incident Assistant", page_icon="🛠️")
st.title("🛠️ Facility & Incident Assistant")
st.caption("Report issues, check status, and update incidents in plain English. "
           "See the Dashboard page for all records.")

if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    if st.button("🗑️ New chat"):
        st.session_state.messages = []
        st.rerun()
    st.markdown("**Try:**")
    st.markdown("- The AC in Block B room 305 is leaking water\n"
                "- Show all open critical incidents\n"
                "- Mark INC-XXXXXX as In Progress\n"
                "- Reassign INC-XXXXXX to the Plumbing Team")

# Replay history (hide raw tool messages and empty tool-call turns)
for m in st.session_state.messages:
    if m["role"] in ("user", "assistant") and m.get("content"):
        st.chat_message(m["role"]).write(m["content"])

user_turns = sum(1 for m in st.session_state.messages if m["role"] == "user")

if prompt := st.chat_input("Describe an issue or ask about incidents..."):
    if user_turns >= MAX_USER_TURNS:
        st.warning("Chat limit reached. Click 'New chat' in the sidebar.")
    else:
        st.session_state.messages.append({"role": "user", "content": prompt})
        st.chat_message("user").write(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Working..."):
                try:
                    reply = run_agent(st.session_state.messages)
                except Exception as exc:
                    reply = f"Something went wrong: {exc}"
            st.write(reply)
