"""Reads settings from Streamlit secrets, falling back to environment variables
(so the same code works in the app, in scripts and in tests)."""
import os

import streamlit as st


def get_secret(name: str, default=None):
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass  # no secrets file found; fall back to environment
    return os.environ.get(name, default)
