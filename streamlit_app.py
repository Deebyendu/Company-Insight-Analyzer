from __future__ import annotations

import json
import os

import requests
import streamlit as st
from dotenv import load_dotenv

from app.utils.validators import normalize_url

load_dotenv()

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


def call_api(urls: list[str]) -> dict:
    response = requests.post(
        f"{API_BASE_URL.rstrip('/')}/analyze",
        json={"urls": urls},
        timeout=120,
    )
    response.raise_for_status()
    return response.json()


st.set_page_config(page_title="Company Insight Analyzer", layout="wide")
st.title("Company Insight Analyzer")
st.caption("FastAPI + Streamlit project for extracting structured company profiles.")

with st.sidebar:
    st.header("Input")
    raw_input = st.text_area(
        "Enter one URL per line or comma-separated",
        value="https://example.com",
        height=160,
    )
    submitted = st.button("Analyze", use_container_width=True)

urls = []
if raw_input.strip():
    if "\n" in raw_input:
        urls = [normalize_url(line) for line in raw_input.splitlines() if line.strip()]
    else:
        urls = [normalize_url(part) for part in raw_input.split(",") if part.strip()]
    urls = [u for u in urls if u]

if submitted:
    if not urls:
        st.error("Please enter at least one valid URL.")
    else:
        with st.spinner("Analyzing websites..."):
            try:
                data = call_api(urls)
                st.success("Analysis complete.")
                st.json(data)
                st.download_button(
                    "Download JSON",
                    data=json.dumps(data, indent=2, ensure_ascii=False),
                    file_name="company_profiles.json",
                    mime="application/json",
                    use_container_width=True,
                )
            except Exception as exc:
                st.error(f"API request failed: {exc}")
                st.info("Make sure the FastAPI backend is running at the API_BASE_URL in your .env file.")

st.divider()
st.subheader("How to run")
st.code(
    "uvicorn app.main:app --reload\nstreamlit run streamlit_app.py",
    language="bash",
)
