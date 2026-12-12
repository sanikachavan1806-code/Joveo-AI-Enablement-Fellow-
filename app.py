"""Minimal Streamlit UI. Handles the clarifying pause and the optional plan-approval pause.

Run:  streamlit run app.py
The graph, checkpointer and store live in st.cache_resource so a paused thread survives Streamlit reruns.
"""
import json

import streamlit as st

from src.graph import build_graph
from src.runner import new_thread, pending, resume, start


@st.cache_resource
def get_app():
    return build_graph()


app = get_app()
st.set_page_config(page_title="Talent Market Scout", layout="wide")
st.title("Talent Market Scout Agent")
st.caption("Evidence-backed market briefs from real job postings. Every number is computed in Python from fetched ads.")

ss = st.session_state
ss.setdefault("thread", None)
ss.setdefault("result", None)

with st.sidebar:
    st.header("New request")
    request = st.text_input("Hiring request", placeholder="Data Analyst, Bangalore")
    approve = st.checkbox("Let me approve/edit the search plan first", value=False)
    currency = st.text_input("Currency (optional)", "")
    seniority = st.text_input("Seniority (optional)", "")
    if st.button("Run", type="primary", disabled=not request.strip()):
        ss.thread = new_thread()
        with st.spinner("Working..."):
            ss.result = start(app, request.strip(), ss.thread, plan_approval=approve,
                              user_id="streamlit", currency=currency.strip(), seniority=seniority.strip())
        st.rerun()
    st.caption("Thread: " + (ss.thread["configurable"]["thread_id"][:8] if ss.thread else "none"))

result = ss.result
if result is None:
    st.info("Enter a hiring request in the sidebar. Try 'Data Analyst, Bangalore' (goes straight through) "
            "or 'Engineer, Texas' (the agent will pause and ask).")
    st.stop()

payload = pending(result)
if payload and payload["type"] == "clarify":
    st.subheader("The agent needs a bit more information")
    with st.form("clarify"):
        answers = [st.text_input(q, key=f"q{i}") for i, q in enumerate(payload["questions"])]
        if st.form_submit_button("Continue"):
            with st.spinner("Resuming..."):
                ss.result = resume(app, ss.thread, answers)
            st.rerun()
    st.stop()

if payload and payload["type"] == "approve_plan":
    st.subheader("Review the search plan before any API calls are spent")
    plan = payload["plan"]
    with st.form("plan"):
        titles = st.text_area("Job titles to search (one per line)", "\n".join(plan["titles"]))
        loc = st.text_input("Location ('where')", plan["location"])
        days = st.number_input("Max days old", 1, 365, int(plan["max_days_old"]))
        st.caption(f"Country: {plan['country']} · target postings: {plan['target']}")
        if st.form_submit_button("Approve and fetch"):
            edits = {"titles": [t for t in titles.splitlines() if t.strip()], "location": loc, "max_days_old": int(days)}
            with st.spinner("Fetching and analysing..."):
                ss.result = resume(app, ss.thread, edits)
            st.rerun()
    st.stop()

brief = result["brief"]
badge = {"ok": "Brief ready", "insufficient_data": "Insufficient data"}[brief["status"]]
st.subheader(f"{brief['role']} · {brief['location'] or brief['country'].upper()}  ({badge})")
tab_brief, tab_ev, tab_log, tab_json = st.tabs(["Brief", "Evidence", "Run log", "JSON"])
with tab_brief:
    st.markdown(result["brief_md"])
with tab_ev:
    ev = brief.get("evidence", {})
    st.write(f"{len(ev)} postings are linked from the insights above.")
    st.dataframe([{"id": k, **v} for k, v in ev.items()], use_container_width=True,
                 column_config={"url": st.column_config.LinkColumn("link")})
with tab_log:
    st.code("\n".join(result.get("run_log", [])), language="text")
with tab_json:
    st.download_button("Download brief.json", json.dumps(brief, indent=2), "brief.json", "application/json")
    st.download_button("Download brief.md", result["brief_md"], "brief.md", "text/markdown")
    st.json(brief, expanded=False)
