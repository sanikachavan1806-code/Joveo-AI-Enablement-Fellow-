"""Streamlit UI for the Talent Market Scout Agent.

Run:  streamlit run app.py
Handles both pauses (clarifying questions, plan approval) on one thread_id. The graph, checkpointer and
store live in st.cache_resource so a paused thread survives Streamlit reruns.
"""
import json

import pandas as pd
import streamlit as st

from src.graph import build_graph
from src.runner import new_thread, pending, resume, start

st.set_page_config(page_title="Talent Market Scout", page_icon="🧭", layout="wide")

CSS = """
<style>
.block-container {padding-top: 1.6rem; max-width: 1200px;}
.hero {background: linear-gradient(120deg,#4f46e5 0%,#7c3aed 55%,#db2777 100%); color:#fff; padding: 26px 30px;
       border-radius: 18px; margin-bottom: 18px;}
.hero h1 {margin:0; font-size: 2rem; color:#fff;}
.hero p {margin:6px 0 0 0; opacity:.92; font-size:1.02rem;}
.card {background:#fff; border:1px solid #e2e8f0; border-radius:14px; padding:16px 18px; box-shadow:0 1px 3px rgba(15,23,42,.06);}
.card .label {color:#64748b; font-size:.78rem; text-transform:uppercase; letter-spacing:.06em;}
.card .value {font-size:1.7rem; font-weight:700; color:#0f172a; line-height:1.25;}
.card .sub {color:#64748b; font-size:.82rem;}
.pill {display:inline-block; padding:2px 11px; border-radius:999px; font-size:.78rem; font-weight:600;}
.High,.Favourable {background:#dcfce7; color:#166534;}
.Medium,.Competitive {background:#fef3c7; color:#92400e;}
.Low,.HardToFill {background:#fee2e2; color:#991b1b;}
.insight {background:#fff; border:1px solid #e2e8f0; border-left:5px solid #4f46e5; border-radius:12px;
          padding:12px 16px; margin-bottom:10px;}
.insight .why {color:#64748b; font-size:.82rem; margin-top:4px;}
.outlook {border-radius:16px; padding:18px 22px; margin: 6px 0 14px 0; color:#fff;}
.outlook.Favourable {background:linear-gradient(120deg,#16a34a,#22c55e);}
.outlook.Competitive {background:linear-gradient(120deg,#d97706,#f59e0b);}
.outlook.HardToFill {background:linear-gradient(120deg,#dc2626,#f43f5e);}
.outlook h2 {margin:0; color:#fff;}
.stepper {display:flex; gap:8px; flex-wrap:wrap; margin: 4px 0 10px 0;}
.step {background:#eef2ff; color:#3730a3; padding:3px 11px; border-radius:999px; font-size:.78rem;}
.stDownloadButton button, .stButton button {border-radius:10px;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_resource
def get_app():
    return build_graph()


def card(label: str, value: str, sub: str = "") -> str:
    return f'<div class="card"><div class="label">{label}</div><div class="value">{value}</div><div class="sub">{sub}</div></div>'


def pill(text: str) -> str:
    return f'<span class="pill {text.replace(" ", "")}">{text}</span>'


def money(cur: str, v: float) -> str:
    return f"{cur} {v:,.0f}"


def show_brief(result: dict) -> None:
    brief, stats = result["brief"], result.get("stats", {})
    where = brief["location"] or brief["country"].upper()
    st.markdown(f"### {brief['role']} · {where}")
    n = brief["run_notes"]

    if brief["status"] != "ok":
        st.warning(brief["summary"])
        st.caption(brief["attribution"])
        with st.expander("Run log"):
            st.code("\n".join(result.get("run_log", [])), language="text")
        return

    out, rec = brief["outlook"], brief["recommendations"]
    cls = out["label"].replace(" ", "")
    st.markdown(f'<div class="outlook {cls}"><div style="opacity:.85;font-size:.8rem;letter-spacing:.08em">'
                f'HIRING OUTLOOK · DEMAND-BASED ESTIMATE</div><h2>{out["label"]}</h2><div>{out["reason"]}</div></div>',
                unsafe_allow_html=True)

    band = rec["salary_band"]
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(card("Relevant postings", f"{n['postings_relevant']:,}",
                     f"{n['postings_fetched']:,} fetched · {n['postings_after_dedupe']:,} after dedupe"), unsafe_allow_html=True)
    demand = stats.get("demand", {})
    c2.markdown(card("Employers hiring", f"{demand.get('distinct_employers', 0):,}",
                     f"median ad age {demand.get('median_age_days', 'n/a')} days"), unsafe_allow_html=True)
    c3.markdown(card("Median pay (annual)", money(band["currency"], band["median"]) if band else "Not enough data",
                     f"{band['postings_used']} stated salaries" if band else "needs 5+ employer-stated salaries"),
                unsafe_allow_html=True)
    sal = stats.get("salary", {})
    c4.markdown(card("Pay disclosed", f"{round(100 * sal.get('disclosure_rate', 0))}%",
                     "predicted salaries excluded"), unsafe_allow_html=True)

    st.write("")
    t_over, t_pay, t_skills, t_ev, t_log, t_json = st.tabs(
        ["Overview", "Compensation", "Skills & employers", "Evidence", "Run log", "Export"])

    with t_over:
        st.markdown(brief["summary"])
        st.markdown("#### Insights")
        for i in brief["insights"]:
            st.markdown(f'<div class="insight"><b>{i["key"].title()}</b> &nbsp;{pill(i["confidence"])} '
                        f'<span style="color:#64748b;font-size:.8rem">&nbsp;{i["posting_count"]} postings</span><br>{i["text"]}'
                        f'<div class="why">Why {i["confidence"]}: {i["confidence_reason"]}</div></div>', unsafe_allow_html=True)
        st.markdown("#### Recommendations")
        r1, r2 = st.columns(2)
        r1.markdown(card("Suggested job title", rec["suggested_title"]), unsafe_allow_html=True)
        r2.markdown(card("Lead the job ad with", ", ".join(rec["top_skills"]) or "n/a"), unsafe_allow_html=True)
        if rec.get("job_ad_opening"):
            st.info(rec["job_ad_opening"], icon="✍️")
        if n["assumptions"] or n["retries"] or n["errors"] or n["questions_asked"]:
            with st.expander("Questions, assumptions and search changes"):
                for i, q in enumerate(n["questions_asked"]):
                    a = n["answers_given"][i] if i < len(n["answers_given"]) else "(none)"
                    st.markdown(f"- **Q:** {q}  \n  **A:** {a}")
                for label, items in (("Assumption", n["assumptions"]), ("Broadening", n["retries"]), ("Error", n["errors"])):
                    for x in items:
                        st.markdown(f"- **{label}:** {x}")

    with t_pay:
        if band:
            cols = st.columns(3)
            cols[0].metric("25th percentile", money(band["currency"], band["p25"]))
            cols[1].metric("Median", money(band["currency"], band["median"]))
            cols[2].metric("75th percentile", money(band["currency"], band["p75"]))
            st.caption(f"Annual, {band['currency']}. Based on {band['postings_used']} postings with employer-stated pay. "
                       "Predicted salaries are never used; hourly values are converted to annual; outliers removed.")
            lo, hi = band["p25"], band["p75"]
            span = max(hi - lo, 1)
            pos = 100 * (band["median"] - lo) / span
            st.markdown(f'<div style="background:#e0e7ff;border-radius:999px;height:16px;position:relative;margin:18px 0">'
                        f'<div style="position:absolute;left:{pos:.0f}%;top:-4px;width:6px;height:24px;background:#4f46e5;'
                        f'border-radius:3px"></div></div><div style="display:flex;justify-content:space-between;color:#64748b">'
                        f'<span>{money(band["currency"], lo)}</span><span>middle 50% of employer-stated pay</span>'
                        f'<span>{money(band["currency"], hi)}</span></div>', unsafe_allow_html=True)
        else:
            st.warning(rec.get("salary_band_note") or "No salary band could be computed.")
        if sal:
            st.markdown("#### How the salary data was cleaned")
            st.dataframe(pd.DataFrame([
                ("Postings analysed", sal.get("postings")), ("Employer-stated salaries", sal.get("disclosed")),
                ("Predicted salaries ignored", sal.get("predicted_ignored")),
                ("Hourly/monthly values converted to annual", sal.get("hourly_converted")),
                ("Other-currency salaries excluded", sal.get("other_currency_excluded")),
                ("Implausible values removed", sal.get("implausible_removed")),
                ("Outliers removed", sal.get("outliers_removed")), ("Used for the band", sal.get("used"))],
                columns=["Step", "Postings"]), hide_index=True, width="stretch")

    with t_skills:
        left, right = st.columns(2)
        ranked = stats.get("skills", {}).get("ranked", [])
        analysed = max(stats.get("skills", {}).get("analysed", 1), 1)
        with left:
            st.markdown("#### Most requested skills")
            if ranked:
                df = pd.DataFrame(ranked, columns=["Skill", "Postings"]).set_index("Skill")
                st.bar_chart(df, color="#4f46e5", horizontal=True)
                st.caption(f"Counted once per posting, out of {analysed} postings. From truncated snippets, so counts are lower bounds.")
            else:
                st.write("No skills found.")
        with right:
            st.markdown("#### Top hiring employers")
            emp = demand.get("top_employers", [])
            if emp:
                df = pd.DataFrame(emp).rename(columns={"name": "Employer", "postings": "Postings"}).set_index("Employer")
                st.bar_chart(df, color="#db2777", horizontal=True)

    with t_ev:
        ev = brief.get("evidence", {})
        st.write(f"**{len(ev)}** postings are linked as evidence for the insights. Every number above traces to these ads.")
        st.dataframe([{"id": k, **v} for k, v in ev.items()], width="stretch", hide_index=True,
                     column_config={"url": st.column_config.LinkColumn("link", display_text="open posting")})
        st.markdown("#### Limitations")
        for x in brief["limitations"]:
            st.markdown(f"- {x}")

    with t_log:
        st.markdown("**Verification:** " + (n["verification"] or "n/a") + (" (template text used)" if n["used_template_text"] else ""))
        st.code("\n".join(result.get("run_log", [])), language="text")

    with t_json:
        d1, d2 = st.columns(2)
        d1.download_button("Download brief.json", json.dumps(brief, indent=2), "brief.json", "application/json", width="stretch")
        d2.download_button("Download brief.md", result["brief_md"], "brief.md", "text/markdown", width="stretch")
        with st.expander("Markdown preview"):
            st.markdown(result["brief_md"])
        st.json(brief, expanded=False)
    st.caption(brief["attribution"])


# --------------------------------------------------------------------------- page
app = get_app()
ss = st.session_state
ss.setdefault("thread", None)
ss.setdefault("result", None)

st.markdown('<div class="hero"><h1>🧭 Talent Market Scout</h1><p>Evidence-backed hiring briefs from real job postings. '
            'Every number is computed in Python, and every insight links to the ads behind it.</p></div>', unsafe_allow_html=True)

with st.sidebar:
    st.header("New request")
    request = st.text_input("Hiring request", placeholder="Data Analyst, Bangalore")
    st.caption("Quick examples")
    e1, e2 = st.columns(2)
    if e1.button("Data Analyst, Bangalore", width="stretch"):
        ss.prefill = "Data Analyst, Bangalore"
    if e2.button("Engineer, Texas", width="stretch"):
        ss.prefill = "Engineer, Texas"
    request = ss.pop("prefill", None) or request
    approve = st.checkbox("Let me approve/edit the search plan first", value=False)
    with st.expander("Optional details"):
        currency = st.text_input("Currency", "")
        seniority = st.text_input("Seniority", "")
    if st.button("Run agent", type="primary", width="stretch", disabled=not request.strip()):
        ss.thread = new_thread()
        with st.spinner("Agent is working: understanding, fetching, analysing..."):
            ss.result = start(app, request.strip(), ss.thread, plan_approval=approve, user_id="streamlit",
                              currency=currency.strip(), seniority=seniority.strip())
        st.rerun()
    st.divider()
    st.caption("Thread: " + (ss.thread["configurable"]["thread_id"][:8] if ss.thread else "none"))

result = ss.result
if result is None:
    c1, c2, c3 = st.columns(3)
    c1.markdown(card("1. Ask", "Clarifies if vague", "pauses with 1-3 questions"), unsafe_allow_html=True)
    c2.markdown(card("2. Fetch", "Real postings", "deduped and relevance-filtered"), unsafe_allow_html=True)
    c3.markdown(card("3. Brief", "Checked numbers", "confidence tags and evidence"), unsafe_allow_html=True)
    st.info("Enter a request in the sidebar, or click an example. 'Engineer, Texas' will pause and ask you questions.")
    st.stop()

payload = pending(result)
if payload and payload["type"] == "clarify":
    st.markdown('<div class="stepper"><span class="step">⏸ Paused: clarifying question</span></div>', unsafe_allow_html=True)
    st.subheader("The agent needs a bit more information")
    with st.form("clarify"):
        answers = [st.text_input(q, key=f"q{i}") for i, q in enumerate(payload["questions"])]
        if st.form_submit_button("Continue", type="primary"):
            with st.spinner("Resuming the same run..."):
                ss.result = resume(app, ss.thread, answers)
            st.rerun()
    st.stop()

if payload and payload["type"] == "approve_plan":
    st.markdown('<div class="stepper"><span class="step">⏸ Paused: approve search plan</span></div>', unsafe_allow_html=True)
    st.subheader("Review the search plan before any API calls are spent")
    plan = payload["plan"]
    with st.form("plan"):
        titles = st.text_area("Job titles to search (one per line)", "\n".join(plan["titles"]))
        loc = st.text_input("Location ('where')", plan["location"])
        days = st.number_input("Max days old", 1, 365, int(plan["max_days_old"]))
        st.caption(f"Country: {plan['country']} · target postings: {plan['target']}")
        if st.form_submit_button("Approve and fetch", type="primary"):
            edits = {"titles": [t for t in titles.splitlines() if t.strip()], "location": loc, "max_days_old": int(days)}
            with st.spinner("Fetching and analysing..."):
                ss.result = resume(app, ss.thread, edits)
            st.rerun()
    st.stop()

show_brief(result)
