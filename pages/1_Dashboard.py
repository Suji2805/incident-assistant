"""Dashboard page: live view of incident records with search and filters."""
import pandas as pd
import streamlit as st

import db

st.set_page_config(page_title="Incident Dashboard", page_icon="📊", layout="wide")
st.title("📊 Incident Dashboard")

if st.button("🔄 Refresh"):
    st.rerun()

records = db.search_incidents(limit=1000)
if not records:
    st.info("No incidents yet. Report one from the chatbot page.")
    st.stop()

df = pd.DataFrame(records)

# --- Metrics ---
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total", len(df))
c2.metric("Open", int((df["status"] == "Open").sum()))
c3.metric("In Progress", int((df["status"] == "In Progress").sum()))
c4.metric("Critical", int((df["priority"] == "Critical").sum()))

# --- Filters ---
with st.sidebar:
    st.header("Filters")
    f_status = st.multiselect("Status", sorted(df["status"].unique()))
    f_priority = st.multiselect("Priority", sorted(df["priority"].unique()))
    f_type = st.multiselect("Issue type", sorted(df["issue_type"].unique()))
    f_team = st.multiselect("Assigned team", sorted(df["assigned_team"].unique()))
    search = st.text_input("Search (ID, location, description)")

if f_status:
    df = df[df["status"].isin(f_status)]
if f_priority:
    df = df[df["priority"].isin(f_priority)]
if f_type:
    df = df[df["issue_type"].isin(f_type)]
if f_team:
    df = df[df["assigned_team"].isin(f_team)]
if search:
    s = search.lower()
    blob = (df["incident_id"] + " " + df["location"] + " " + df["description"]).str.lower()
    df = df[blob.str.contains(s, regex=False)]

st.subheader(f"Incidents ({len(df)})")
columns = ["incident_id", "issue_type", "location", "description", "priority",
           "status", "assigned_team", "created_at", "updated_at"]
st.dataframe(df[columns], hide_index=True)

# --- Detail view with audit history ---
if len(df):
    st.subheader("Incident details")
    chosen = st.selectbox("Select an incident", df["incident_id"].tolist())
    inc = db.get_incident(chosen)
    if inc:
        st.write(f"**{inc['issue_type']}** at **{inc['location']}**")
        st.write(inc["description"])
        st.write(f"Priority: **{inc['priority']}** | Status: **{inc['status']}** "
                 f"| Team: **{inc['assigned_team']}**")
        st.markdown("**History**")
        for h in inc.get("history", []):
            st.write(f"- {h['at']:%Y-%m-%d %H:%M} UTC: {h['note']}")

