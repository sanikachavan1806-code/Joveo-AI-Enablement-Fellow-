"""Streamlit UI for the Talent Market Scout Agent.

Implements the full Market Scout UI design flow:
Log in -> Home -> Assistant -> Jobs / Brief / Insights / Labs / Reviews / History / Settings -> Log out,
with Light & Dark color modes, equal-height grid alignment, and live LangGraph pause/resume support.
"""
import json
from datetime import datetime

import pandas as pd
import streamlit as st

from src.graph import build_graph
from src.runner import new_thread, pending, resume, start
from src.resume_builder import (
    SAMPLE_RESUME,
    enhance_resume_with_jd,
    extract_text_from_upload,
    scan_resume_against_jd,
)
from src.ui_data import (
    CATEGORIES,
    HOME_METRICS,
    HOW_IT_WORKS,
    SAMPLE_CITY_BATTLE,
    SAMPLE_HIRING_FUNNEL,
    SAMPLE_HISTORY,
    SAMPLE_JOBS,
    SAMPLE_MONTHLY_ADS,
    SAMPLE_REVIEWS,
    SAMPLE_SALARY_VALUES_INR,
    analyze_job_ad,
    ask_scout_answer,
    build_boolean_query,
    format_money,
    load_sample_result,
    make_synthetic_sample_result,
    salary_what_if,
)
from src.ui_theme import build_css

st.set_page_config(page_title="Market Scout", page_icon="🧭", layout="wide")


@st.cache_resource
def get_app():
    return build_graph()


def init_state() -> None:
    ss = st.session_state
    ss.setdefault("logged_in", True)
    ss.setdefault("page", "home")
    ss.setdefault("dark_mode", False)
    ss.setdefault("user_name", "Demo Recruiter")
    ss.setdefault("thread", None)
    ss.setdefault("result", load_sample_result("clear_data_analyst_bangalore"))
    ss.setdefault("currency", "INR")
    ss.setdefault("work_mode_pref", "Any")
    ss.setdefault("min_postings", 30)
    ss.setdefault("plan_approval", False)
    ss.setdefault("alerts_enabled", False)
    ss.setdefault("alert_email", "")
    ss.setdefault("reviews", list(SAMPLE_REVIEWS))
    ss.setdefault("history", list(SAMPLE_HISTORY))
    ss.setdefault("scout_chat", [])
    ss.setdefault("job_filter", "All")
    ss.setdefault("job_sort", "Default")
    ss.setdefault("shortlisted_jobs", set())
    ss.setdefault("selected_job_id", None)
    ss.setdefault("home_query", "")
    ss.setdefault("labs_ad_prefill", "")
    ss.setdefault("resume_text", SAMPLE_RESUME)
    ss.setdefault("resume_jd_text", "")
    ss.setdefault("tailoring_job", None)


def go(page: str) -> None:
    st.session_state.page = page
    st.rerun()


def pill(text: str, kind: str = "") -> str:
    cls = (kind or text).lower().replace(" ", "")
    return f'<span class="ms-pill {cls}">{text}</span>'


def card_html(label: str, value: str, sub: str = "") -> str:
    val_html = f'<div class="value">{value}</div>' if value else ""
    return (
        f'<div class="ms-card">'
        f'<div><div class="label">{label}</div>{val_html}</div>'
        f'<div class="sub">{sub}</div>'
        f'</div>'
    )


def active_result() -> dict:
    if not st.session_state.result:
        st.session_state.result = load_sample_result("clear_data_analyst_bangalore")
    return st.session_state.result


def run_scout(query: str) -> None:
    """Start a real LangGraph run; route to Assistant if paused, else Brief."""
    ss = st.session_state
    q = query.strip()
    if not q:
        return
    app = get_app()
    ss.thread = new_thread()
    cur = ss.currency if ss.currency in ("INR", "USD", "GBP") else ""
    remote = ss.work_mode_pref.lower() if ss.work_mode_pref != "Any" else ""
    with st.spinner("Scouting real job postings, removing duplicates, and computing numbers..."):
        res = start(
            app, q, ss.thread,
            plan_approval=ss.plan_approval,
            user_id="streamlit",
            currency=cur,
            remote=remote,
        )
    res["is_sample"] = False
    ss.result = res
    if pending(res) is not None:
        ss.page = "assistant"
    else:
        _record_history(res, q)
        ss.page = "brief"
    st.rerun()


def _record_history(res: dict, fallback_title: str) -> None:
    b = res.get("brief") or {}
    role = b.get("role") or fallback_title
    loc = b.get("location") or ""
    title = f"{role}, {loc}" if loc else role
    out = (b.get("outlook") or {}).get("label", "Competitive")
    entry = {
        "id": f"run_{datetime.now().strftime('%H%M%S')}",
        "icon": "📊",
        "title": title,
        "when": "Just now",
        "outlook": out,
        "result": res,
        "is_sample": False,
    }
    st.session_state.history.insert(0, entry)


def render_topbar() -> None:
    ss = st.session_state
    res = ss.result or {}
    is_sample = res.get("is_sample", True)
    badge = '<span class="ms-sample-badge">Sample data</span>' if is_sample else '<span class="ms-pill high">Live run</span>'
    st.markdown(
        f'<div class="ms-topbar">'
        f'<div class="ms-brand">🧭 Market Scout {badge}</div>'
        f'<div class="ms-muted">Signed in as <b>{ss.user_name}</b> · Currency: <b>{ss.currency}</b></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    nav_items = [
        ("home", "🏠 Home"),
        ("assistant", "🤖 Assistant"),
        ("jobs", "💼 Jobs"),
        ("brief", "📊 Brief"),
        ("insights", "📈 Insights"),
        ("labs", "✨ Labs"),
        ("resume", "📄 Resume"),
        ("reviews", "⭐ Reviews"),
        ("history", "🕓 History"),
        ("settings", "⚙️ Settings"),
        ("logout", "🚪 Log out"),
    ]
    cols = st.columns([0.92, 1.12, 0.84, 0.84, 1.02, 0.84, 1.0, 0.98, 0.98, 1.04, 1.02, 0.54], gap="small")
    for idx, (key, label) in enumerate(nav_items):
        btn_type = "primary" if ss.page == key else "secondary"
        if cols[idx].button(label, key=f"nav_{key}", type=btn_type, use_container_width=True):
            if key == "logout":
                ss.logged_in = False
                ss.page = "logout"
            else:
                ss.page = key
            st.rerun()
    theme_icon = "☀️" if ss.dark_mode else "🌓"
    if cols[-1].button(theme_icon, key="toggle_theme", help="Toggle Light / Dark theme", use_container_width=True):
        ss.dark_mode = not ss.dark_mode
        st.rerun()


def render_ask_scout_bar() -> None:
    with st.expander("💬 Ask Scout about this brief"):
        res = active_result()
        c1, c2 = st.columns([4.5, 1], vertical_alignment="center")
        q = c1.text_input(
            "Ask a question",
            placeholder="e.g. 'What is the salary band?', 'Which skills matter most?'",
            label_visibility="collapsed",
            key="ask_scout_input",
        )
        if c2.button("Ask Scout", key="ask_scout_btn", type="primary", use_container_width=True):
            if q.strip():
                ans = ask_scout_answer(q, res)
                st.session_state.scout_chat.append((q.strip(), ans))
        for user_q, bot_a in reversed(st.session_state.scout_chat[-3:]):
            st.markdown(f"**You:** {user_q}")
            st.info(bot_a, icon="🤖")


# --------------------------------------------------------------------------- Pages
def page_login() -> None:
    st.markdown('<div class="ms-login-box">', unsafe_allow_html=True)
    st.markdown("## 🧭 Market Scout")
    st.markdown("Hiring intelligence with proof.")
    name = st.text_input("Your name or email", value=st.session_state.user_name, key="login_name")
    c1, c2 = st.columns(2)
    if c1.button("Log in", type="primary", use_container_width=True):
        st.session_state.user_name = name.strip() or "Demo Recruiter"
        st.session_state.logged_in = True
        go("home")
    if c2.button("Create a free account", use_container_width=True):
        st.session_state.user_name = name.strip() or "New Scout User"
        st.session_state.logged_in = True
        go("home")
    st.caption("Demo only. No account is checked.")
    st.markdown("</div>", unsafe_allow_html=True)


def page_logout() -> None:
    st.markdown('<div class="ms-login-box">', unsafe_allow_html=True)
    st.markdown("## 👋 You are logged out")
    st.markdown("Your saved briefs will be here next time.")
    c1, c2 = st.columns(2)
    if c1.button("Log in again", type="primary", use_container_width=True):
        st.session_state.logged_in = False
        go("login")
    if c2.button("Leave a review first", use_container_width=True):
        st.session_state.logged_in = True
        go("reviews")
    st.markdown("</div>", unsafe_allow_html=True)


def page_home() -> None:
    st.markdown(
        '<div class="ms-hero">'
        '<div class="ms-hero-kicker">✨ Hiring intelligence with proof</div>'
        '<h1>Know the market before you post the job</h1>'
        '<p>See pay, skills and demand, linked to real job ads.</p>'
        '</div>',
        unsafe_allow_html=True,
    )

    s1, s2 = st.columns([4.2, 1.2], vertical_alignment="center")
    query = s1.text_input(
        "Role and location",
        value=st.session_state.home_query,
        placeholder="e.g. Data Analyst, Bangalore or Engineer, Texas",
        label_visibility="collapsed",
        key="home_search_box",
    )
    if s2.button("Scout market 🚀", type="primary", use_container_width=True):
        st.session_state.home_query = query
        run_scout(query)

    t1, t2, t3, t4, t5 = st.columns([0.55, 1.7, 1.5, 1.35, 1.35], vertical_alignment="center")
    t1.markdown("<b>Try:</b>", unsafe_allow_html=True)
    if t2.button("Data Analyst, Bangalore", key="try_da", use_container_width=True):
        st.session_state.home_query = "Data Analyst, Bangalore"
        run_scout("Data Analyst, Bangalore")
    if t3.button("Engineer, Texas", key="try_eng", use_container_width=True):
        st.session_state.home_query = "Engineer, Texas"
        run_scout("Engineer, Texas")
    st.session_state.work_mode_pref = t4.selectbox(
        "Work mode", ["Any", "Remote", "Hybrid", "On-site"],
        index=["Any", "Remote", "Hybrid", "On-site"].index(st.session_state.work_mode_pref),
        label_visibility="collapsed",
    )
    st.session_state.currency = t5.selectbox(
        "Currency", ["INR", "USD", "GBP"],
        index=["INR", "USD", "GBP"].index(st.session_state.currency) if st.session_state.currency in ("INR", "USD", "GBP") else 0,
        label_visibility="collapsed",
    )

    st.write("")
    kpi_cards = "".join(card_html(lbl, val, sub) for val, lbl, sub in HOME_METRICS)
    st.markdown(f'<div class="ms-grid-4">{kpi_cards}</div>', unsafe_allow_html=True)

    st.write("")
    st.subheader("Explore by category")
    cat_cols = st.columns(6, gap="small")
    for col, (icon, label, sample_q) in zip(cat_cols, CATEGORIES):
        if col.button(f"{icon} {label}", key=f"cat_{label}", use_container_width=True):
            st.session_state.home_query = sample_q
            run_scout(sample_q)

    st.write("")
    st.subheader("How it works")
    how_cards = "".join(card_html(title, "", desc) for title, desc in HOW_IT_WORKS)
    st.markdown(f'<div class="ms-grid-4">{how_cards}</div>', unsafe_allow_html=True)

    st.write("")
    st.subheader("💬 What users could say")
    rev_cards = "".join(
        card_html("⭐" * rev["stars"], "", f"<b>{rev['quote']}</b><br><span class='ms-muted'>{rev['author']}</span>")
        for rev in SAMPLE_REVIEWS
    )
    st.markdown(f'<div class="ms-grid-3">{rev_cards}</div>', unsafe_allow_html=True)

    st.write("")
    st.subheader("🕓 Pick up where you left off")
    p1, p2, p3 = st.columns([3.8, 1.1, 1.1], vertical_alignment="center")
    p1.markdown(
        card_html("Recent brief", "Data Analyst, Bangalore", f"{pill('Competitive')} &nbsp; Ready to inspect with evidence"),
        unsafe_allow_html=True,
    )
    if p2.button("Open brief", type="primary", use_container_width=True):
        st.session_state.result = load_sample_result("clear_data_analyst_bangalore")
        go("brief")
    if p3.button("See all", use_container_width=True):
        go("history")

    st.write("")
    render_ask_scout_bar()


def page_assistant() -> None:
    st.subheader("🤖 Scout assistant")
    ss = st.session_state
    res = ss.result
    payload = pending(res) if res else None

    if payload and payload["type"] == "clarify":
        st.markdown('<div class="ms-waiting-box">⏸️ Waiting for you</div>', unsafe_allow_html=True)
        questions = payload.get("questions", [])
        for idx, q in enumerate(questions):
            st.markdown(f"#### 👋 {q}")
            if "engineer" in q.lower():
                st.caption("Quick picks:")
                c1, c2, c3, _ = st.columns([1.2, 1.2, 1.2, 3], gap="small")
                for col, opt_label, opt_val in [
                    (c1, "💻 Software", "Software engineer"),
                    (c2, "🏗️ Civil", "Civil engineer"),
                    (c3, "🔧 Mechanical", "Mechanical engineer"),
                ]:
                    if col.button(opt_label, key=f"quick_ans_{idx}_{opt_val}", use_container_width=True):
                        with st.spinner("Resuming the same run..."):
                            answers = [opt_val if j == idx else "" for j in range(len(questions))]
                            res2 = resume(get_app(), ss.thread, answers)
                        res2["is_sample"] = False
                        ss.result = res2
                        if pending(res2) is None:
                            _record_history(res2, opt_val)
                            go("brief")
                        st.rerun()

        with st.form("clarify_form"):
            answers = [st.text_input(q, key=f"clarify_q_{i}") for i, q in enumerate(questions)]
            if st.form_submit_button("Continue", type="primary"):
                with st.spinner("Resuming the same run..."):
                    res2 = resume(get_app(), ss.thread, answers)
                res2["is_sample"] = False
                ss.result = res2
                if pending(res2) is None:
                    _record_history(res2, ", ".join(a for a in answers if a))
                    go("brief")
                st.rerun()
        return

    if payload and payload["type"] == "approve_plan":
        st.markdown('<div class="ms-waiting-box">⏸️ Waiting for your search plan approval</div>', unsafe_allow_html=True)
        plan = payload["plan"]
        with st.form("approve_plan_form"):
            titles = st.text_area("Job titles to search (one per line)", "\n".join(plan["titles"]))
            loc = st.text_input("Location", plan["location"])
            days = st.number_input("Max days old", 1, 365, int(plan["max_days_old"]))
            st.caption(f"Country: {plan['country']} · target postings: {plan['target']}")
            if st.form_submit_button("Approve and fetch", type="primary"):
                edits = {"titles": [t for t in titles.splitlines() if t.strip()], "location": loc, "max_days_old": int(days)}
                with st.spinner("Fetching and analysing..."):
                    res2 = resume(get_app(), ss.thread, edits)
                res2["is_sample"] = False
                ss.result = res2
                _record_history(res2, f"{edits['titles'][0] if edits['titles'] else 'Brief'}, {loc}")
                go("brief")
        return

    st.info("Start a new market scout run below, or ask Scout about your active brief.", icon="🤖")
    c1, c2 = st.columns([4.2, 1.2], vertical_alignment="center")
    new_q = c1.text_input(
        "New hiring request",
        placeholder="e.g. Engineer, Texas or Product Manager, London",
        label_visibility="collapsed",
        key="asst_new_q",
    )
    if c2.button("Run Scout 🚀", type="primary", use_container_width=True):
        run_scout(new_q)

    st.write("")
    render_ask_scout_bar()


def page_jobs() -> None:
    st.subheader("💼 Job postings behind the brief")
    res = active_result()
    brief = res.get("brief", {})
    is_sample = res.get("is_sample", True)

    fcols = st.columns([0.85, 0.95, 0.95, 0.95, 1.25, 1.2, 1.8, 1.2], gap="small", vertical_alignment="center")
    filters = ["All", "Remote", "Hybrid", "On-site", "💰 Salary stated", "⭐ Shortlisted"]
    for col, flt in zip(fcols[:6], filters):
        if col.button(flt, key=f"job_flt_{flt}", type="primary" if st.session_state.job_filter == flt else "secondary", use_container_width=True):
            st.session_state.job_filter = flt
            st.rerun()
    search_txt = fcols[6].text_input("Filter", placeholder="Search title or company...", label_visibility="collapsed")
    st.session_state.job_sort = fcols[7].selectbox(
        "Sort", ["Default", "Title A-Z", "Company A-Z"],
        index=["Default", "Title A-Z", "Company A-Z"].index(st.session_state.job_sort),
        label_visibility="collapsed",
    )

    ev = brief.get("evidence") or {}
    if ev:
        jobs = [
            {
                "id": k,
                "icon": "💼",
                "title": v.get("title", "Role"),
                "company": v.get("company", "Employer"),
                "work_mode": "Remote",
                "salary_text": "See posting",
                "location": brief.get("location", ""),
                "skills": (brief.get("recommendations") or {}).get("top_skills", [])[:3],
                "summary": f"Linked evidence posting from {v.get('company', 'employer')}.",
                "url": v.get("url", ""),
            }
            for k, v in ev.items()
        ]
    else:
        jobs = list(SAMPLE_JOBS)

    flt = st.session_state.job_filter
    filtered = []
    for j in jobs:
        if flt in ("Remote", "Hybrid", "On-site") and j["work_mode"] != flt:
            continue
        if flt == "💰 Salary stated" and j["salary_text"] in ("Not stated", "See posting"):
            continue
        if flt == "⭐ Shortlisted" and j["id"] not in st.session_state.shortlisted_jobs:
            continue
        if search_txt.strip():
            needle = search_txt.strip().lower()
            if needle not in j["title"].lower() and needle not in j["company"].lower():
                continue
        filtered.append(j)

    if st.session_state.job_sort == "Title A-Z":
        filtered.sort(key=lambda x: x["title"].lower())
    elif st.session_state.job_sort == "Company A-Z":
        filtered.sort(key=lambda x: x["company"].lower())

    st.caption(f"Showing {len(filtered)} of {len(jobs)} postings · {len(st.session_state.shortlisted_jobs)} shortlisted")
    for j in filtered:
        is_saved = j["id"] in st.session_state.shortlisted_jobs
        with st.container(border=True):
            c1, c2, c3, c4, c5 = st.columns([3.5, 1.2, 1.2, 0.9, 1.3], vertical_alignment="center")
            c1.markdown(f"**{j['icon']} {j['title']}**  \n<span class='ms-muted'>{j['company']} · {j['location']}</span>", unsafe_allow_html=True)
            c2.markdown(f"`{j['work_mode']}`")
            c3.markdown(f"**{j['salary_text']}**")
            if c4.button("★ Saved" if is_saved else "☆ Save", key=f"save_{j['id']}", use_container_width=True):
                if is_saved:
                    st.session_state.shortlisted_jobs.discard(j["id"])
                else:
                    st.session_state.shortlisted_jobs.add(j["id"])
                st.rerun()
            if c5.button("View details", key=f"view_{j['id']}", use_container_width=True):
                st.session_state.selected_job_id = None if st.session_state.selected_job_id == j["id"] else j["id"]
                st.rerun()
            if st.session_state.selected_job_id == j["id"]:
                st.divider()
                st.write(j["summary"])
                if j.get("skills"):
                    st.write("**Skills:** " + ", ".join(j["skills"]))
                a1, a2 = st.columns(2, gap="small")
                if a1.button("✨ Tailor Resume & Apply", key=f"tailor_{j['id']}", type="primary", use_container_width=True):
                    st.session_state.tailoring_job = j
                    skills_str = ", ".join(j.get("skills") or [])
                    st.session_state.resume_jd_text = (
                        f"Role: {j['title']}\n"
                        f"Company: {j['company']} ({j.get('location', '')})\n"
                        f"Description: {j['summary']}\n"
                        f"Required skills: {skills_str}"
                    )
                    go("resume")
                if j.get("url") and j["url"] != "#":
                    a2.link_button("Open job posting ↗", j["url"], use_container_width=True)
                else:
                    a2.caption("Illustrative sample card — run a live search or open Data Analyst, Bangalore for direct job links.")

    st.write("")
    render_ask_scout_bar()


def page_brief() -> None:
    res = active_result()
    brief = res.get("brief", {})
    stats = res.get("stats", {})
    n = brief.get("run_notes", {})
    where = brief.get("location") or brief.get("country", "").upper()

    st.subheader(f"{brief.get('role', 'Role')}, {where}")
    if brief.get("status") != "ok":
        st.warning(brief.get("summary", "Insufficient data for a brief."))
        st.caption(brief.get("attribution", ""))
        return

    out = brief.get("outlook", {})
    rec = brief.get("recommendations", {})
    band = rec.get("salary_band")
    out_label = out.get("label", "Competitive")
    out_cls = out_label.lower().replace(" ", "")
    st.markdown(
        f'<div class="ms-outlook {out_cls}">'
        f'<div style="font-size:1.25rem;font-weight:800">⚡ {out_label}</div>'
        f'<div style="margin-top:4px">{out.get("reason", "")}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    rel = n.get("postings_relevant", 0)
    card_demand = card_html("📦 Demand", f"{rel:,}", f"relevant postings<br><br>{pill('🟢 High confidence', 'high')}")

    if band:
        rng = f"{format_money(band['currency'], band['p25'])} to {format_money(band['currency'], band['p75'])}"
        med = format_money(band["currency"], band["median"])
        disc = round(100 * stats.get("salary", {}).get("disclosure_rate", 0))
        lo, hi = band["p25"], band["p75"]
        pos = round(100 * (band["median"] - lo) / max(hi - lo, 1))
        range_bar = (
            f'<div class="ms-range-wrap">'
            f'<div class="ms-range-track"><div class="ms-range-marker" style="left:{pos}%"></div></div>'
            f'<div class="ms-range-labels"><span>P25: {format_money(band["currency"], lo)}</span>'
            f'<span>Med: {med}</span><span>P75: {format_money(band["currency"], hi)}</span></div></div>'
        )
        sub_sal = f"{band['postings_used']} postings ({disc}%){range_bar}<br>{pill('🟠 Medium confidence', 'medium')}"
    else:
        rng = "Not enough data"
        sub_sal = rec.get("salary_band_note") or "Needs 5+ employer-stated salaries"
    card_salary = card_html("💰 Stated salary per year", rng, sub_sal)

    ranked = stats.get("skills", {}).get("ranked", [])
    analysed = max(stats.get("skills", {}).get("analysed", 1), 1)
    bars_html = ""
    for sk, cnt in ranked[:4]:
        pct = min(100, round(100 * cnt / analysed))
        bars_html += (
            f'<div class="ms-skill-row">'
            f'<div class="ms-skill-head"><span>{sk}</span><span>{pct}%</span></div>'
            f'<div class="ms-skill-bar-bg"><div class="ms-skill-bar-fill" style="width:{pct}%"></div></div>'
            f'</div>'
        )
    card_skills = (
        f'<div class="ms-card"><div><div class="label">🛠️ Top skills</div><div style="margin-top:10px">{bars_html}</div></div>'
        f'<div class="sub">{pill("🟠 Medium: ad text is cut short", "medium")}</div></div>'
    )

    st.markdown(f'<div class="ms-grid-3">{card_demand}{card_salary}{card_skills}</div>', unsafe_allow_html=True)

    st.write("")
    rec_text = (
        f'Title it “{rec.get("suggested_title", brief.get("role"))}”, lead with {", ".join(rec.get("top_skills", [])[:3]) or "core skills"}'
        + (f', and offer {format_money(band["currency"], band["median"])} to {format_money(band["currency"], band["p75"])}.' if band else '.')
    )
    st.markdown(card_html("✅ Recommendation", "", f"<b style='font-size:1.02rem'>{rec_text}</b>"), unsafe_allow_html=True)

    if rec.get("job_ad_opening"):
        st.write("")
        with st.expander("✍️ Copy-ready job ad opening", expanded=True):
            st.code(rec["job_ad_opening"], language=None)

    st.write("")
    st.markdown(
        card_html(
            "📝 Run notes",
            "",
            f"{n.get('postings_fetched', 0)} fetched, {n.get('postings_relevant', 0)} analysed. "
            f"Outlook reflects demand only, not candidate supply. Verification: {n.get('verification', 'n/a')}.",
        ),
        unsafe_allow_html=True,
    )

    if n.get("questions_asked") or n.get("assumptions") or res.get("run_log"):
        with st.expander("🔍 Assumptions, Q&A and run log"):
            for i, q in enumerate(n.get("questions_asked", [])):
                a = n["answers_given"][i] if i < len(n.get("answers_given", [])) else "(none)"
                st.markdown(f"- **Q:** {q} → **A:** {a}")
            for a in n.get("assumptions", []):
                st.markdown(f"- **Assumption:** {a}")
            if res.get("run_log"):
                st.code("\n".join(res["run_log"]), language="text")

    st.write("")
    b1, b2, b3 = st.columns(3, gap="small")
    if b1.button("🔗 See evidence", use_container_width=True):
        go("jobs")
    b2.download_button(
        "⬇️ Export JSON",
        json.dumps(brief, indent=2),
        file_name="brief.json",
        mime="application/json",
        use_container_width=True,
    )
    b3.download_button(
        "⬇️ Export Markdown",
        res.get("brief_md", ""),
        file_name="brief.md",
        mime="text/markdown",
        use_container_width=True,
    )

    st.write("")
    render_ask_scout_bar()


def page_insights() -> None:
    st.subheader("📈 Insights")
    res = active_result()
    is_sample = res.get("is_sample", True)
    brief = res.get("brief", {})
    stats = res.get("stats", {})
    n = brief.get("run_notes", {})

    if is_sample:
        st.info("All charts use sample data.", icon="ℹ️")

    rel = n.get("postings_relevant", 167) if not is_sample else 167
    emp_count = stats.get("demand", {}).get("distinct_employers", 58) if not is_sample else 58
    med_age = stats.get("demand", {}).get("median_age_days", 4.0)
    top_cards = (
        card_html("Relevant openings", f"{rel:,}", "sample" if is_sample else "from live run")
        + card_html("Employers hiring", f"{emp_count:,}", "sample" if is_sample else "distinct employers")
        + card_html("Median ad age", f"{med_age} days", "freshness across postings")
    )
    st.markdown(f'<div class="ms-grid-3">{top_cards}</div>', unsafe_allow_html=True)

    st.write("")
    ch1, ch2 = st.columns(2)
    with ch1:
        with st.container(border=True):
            st.markdown("#### 📈 Job ads per month")
            df_m = pd.DataFrame(SAMPLE_MONTHLY_ADS).set_index("Month")
            st.bar_chart(df_m, color="#3340C4")
            st.caption("Jul: 90 · Dec: 167")

    with ch2:
        with st.container(border=True):
            st.markdown("#### 💰 Ads that state pay")
            disc = round(100 * stats.get("salary", {}).get("disclosure_rate", 0.14)) if not is_sample else 14
            df_pay = pd.DataFrame({"Share (%)": [disc, 100 - disc]}, index=["State pay", "Do not state pay"])
            st.bar_chart(df_pay, color="#0B6B4B")
            st.caption(f"{disc}% state pay, {100 - disc}% do not")

    ch3, ch4 = st.columns(2)
    with ch3:
        with st.container(border=True):
            st.markdown("#### 🏢 Top employers")
            emp_list = stats.get("demand", {}).get("top_employers") or [
                {"name": "Co A", "postings": 21},
                {"name": "Co B", "postings": 14},
                {"name": "Co C", "postings": 9},
            ]
            df_emp = pd.DataFrame(emp_list).rename(columns={"name": "Employer", "postings": "Postings"}).set_index("Employer")
            st.bar_chart(df_emp, color="#3340C4", horizontal=True)

    with ch4:
        with st.container(border=True):
            st.markdown("#### 🎯 Sample hiring funnel")
            df_fun = pd.DataFrame(SAMPLE_HIRING_FUNNEL).set_index("Stage")
            st.bar_chart(df_fun, color="#8A5200", horizontal=True)
            st.caption("Ad views: 4,800 → Applications: 212 → Shortlisted: 38 → Hired: 4")

    st.write("")
    render_ask_scout_bar()


def page_labs() -> None:
    st.subheader("✨ Labs: tools that set us apart")
    res = active_result()
    brief = res.get("brief", {})
    rec = brief.get("recommendations") or {}
    top_skills = rec.get("top_skills") or ["SQL", "Excel", "Power BI", "Python"]

    l1, l2 = st.columns(2)
    with l1:
        with st.container(border=True):
            h1, h2 = st.columns([2.5, 1.3], vertical_alignment="center")
            h1.markdown("#### 🩺 Job ad health check")
            if h2.button("Load sample ad", key="load_sample_ad", use_container_width=True):
                st.session_state.labs_ad_prefill = (
                    f"We are hiring a {brief.get('role', 'Data Analyst')} skilled in "
                    f"{', '.join(top_skills[:2])}. Annual compensation ₹8L–₹10L."
                )
            ad_text = st.text_area(
                "Paste an ad and click outside the box to check it.",
                value=st.session_state.labs_ad_prefill,
                placeholder="Paste your draft job ad here...",
                height=115,
                key="labs_ad_text",
            )
            if ad_text.strip():
                chk = analyze_job_ad(ad_text, top_skills)
                st.metric("Health score", f"{chk['score']} / 100")
                st.write("**Matched skills:** " + (", ".join(chk["matched"]) or "None"))
                for note in chk["notes"]:
                    st.caption("• " + note)

    with l2:
        with st.container(border=True):
            st.markdown("#### 🎛️ Salary what-if")
            offer_lakhs = st.slider("Proposed annual offer (₹ Lakhs)", 4.0, 15.0, 8.0, 0.5, key="labs_whatif")
            beaten, total = salary_what_if(offer_lakhs * 100000, SAMPLE_SALARY_VALUES_INR)
            st.metric("Market position", f"At or above {beaten} of {total} sample salaries")
            st.progress(beaten / max(total, 1))
            st.markdown("#### 🔎 Boolean search builder")
            st.caption("Copy into LinkedIn Recruiter or job boards:")
            st.code(build_boolean_query(brief.get("role", "Data Analyst"), top_skills), language=None)

    l3, l4 = st.columns(2)
    with l3:
        with st.container(border=True):
            st.markdown("#### ⚖️ City battle")
            ca, cb = st.columns(2)
            city_a = ca.selectbox("City A", list(SAMPLE_CITY_BATTLE.keys()), index=0)
            city_b = cb.selectbox("City B", list(SAMPLE_CITY_BATTLE.keys()), index=1)
            da, db = SAMPLE_CITY_BATTLE[city_a], SAMPLE_CITY_BATTLE[city_b]
            ca.metric(city_a, f"{da['ads']} ads", f"Median {da['median_label']} · {da['disclosure']} pay stated")
            cb.metric(city_b, f"{db['ads']} ads", f"Median {db['median_label']} · {db['disclosure']} pay stated")

    with l4:
        with st.container(border=True):
            st.markdown("#### 🧮 Proof trail")
            st.caption("Tap any number to see its ads.")
            choice = st.radio("Select metric", ["Demand (167)", "Stated salary (24)", "Top skills (SQL 64%)"], horizontal=True)
            if st.button("Try it", key="labs_proof_btn"):
                ev = brief.get("evidence") or {}
                if ev:
                    for k, v in list(ev.items())[:3]:
                        st.markdown(f"- **{v.get('title')}** ({v.get('company')}) — [open]({v.get('url')})")
                else:
                    st.markdown(f"- Showing sample proof trail for **{choice}** across `Sample Co A`, `Sample Co B`, `Sample Co E`.")

    l5, l6 = st.columns(2)
    with l5:
        with st.container(border=True):
            st.markdown("#### 🚦 Honesty meter")
            st.markdown(
                f"{pill('Demand: strong', 'high')} &nbsp; "
                f"{pill('Pay: partial', 'medium')} &nbsp; "
                f"{pill('Supply: unknown', 'low')}",
                unsafe_allow_html=True,
            )
            st.caption("Market Scout never invents candidate supply numbers or predicted salaries.")

    with l6:
        with st.container(border=True):
            st.markdown("#### 🔔 Market alerts")
            e1, e2 = st.columns([2.5, 1.3], vertical_alignment="center")
            email = e1.text_input("Email for weekly alerts", value=st.session_state.alert_email, placeholder="you@company.com", label_visibility="collapsed")
            if e2.button("Turn on alerts" if not st.session_state.alerts_enabled else "Alerts active ✓", type="primary", use_container_width=True):
                st.session_state.alert_email = email
                st.session_state.alerts_enabled = True
                st.success("Weekly market alerts turned on for this role.")

    st.write("")
    render_ask_scout_bar()


def page_reviews() -> None:
    st.subheader("⭐ Reviews and feedback")
    top_cards = (
        card_html("Average rating (sample)", "4.7 / 5", "Across recruiter & hiring lead reviews")
        + card_html("Would use again (sample)", "94%", "Based on post-brief feedback")
    )
    st.markdown(f'<div class="ms-grid-2">{top_cards}</div>', unsafe_allow_html=True)

    st.write("")
    rev_cards = "".join(
        card_html("⭐" * rev["stars"], "", f"<b>{rev['quote']}</b><br><span class='ms-muted'>{rev['author']}</span>")
        for rev in st.session_state.reviews[:3]
    )
    st.markdown(f'<div class="ms-grid-3">{rev_cards}</div>', unsafe_allow_html=True)

    st.write("")
    with st.form("feedback_form"):
        st.markdown("#### How was your brief?")
        stars = st.slider("Rating", 1, 5, 5)
        comment = st.text_input("Your feedback", placeholder="What helped most or what was missing?")
        if st.form_submit_button("Send feedback", type="primary"):
            if comment.strip():
                st.session_state.reviews.insert(0, {
                    "stars": stars,
                    "quote": f"“{comment.strip()}”",
                    "author": f"{st.session_state.user_name}",
                })
            st.success("Thank you! Your feedback has been recorded.")

    st.write("")
    render_ask_scout_bar()


def page_history() -> None:
    st.subheader("🕓 Past briefs")
    for item in st.session_state.history:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([3.2, 1.2, 1.4, 1.6], vertical_alignment="center")
            c1.markdown(f"**{item['icon']} {item['title']}**")
            c2.markdown(f"<span class='ms-muted'>{item['when']}</span>", unsafe_allow_html=True)
            c3.markdown(pill(item["outlook"]), unsafe_allow_html=True)
            btn_lbl = "Open sample brief" if item.get("is_sample") else "Open brief"
            if c4.button(btn_lbl, key=f"hist_{item['id']}", use_container_width=True):
                if "result" in item:
                    st.session_state.result = item["result"]
                elif item.get("sample_folder"):
                    st.session_state.result = load_sample_result(item["sample_folder"])
                else:
                    st.session_state.result = make_synthetic_sample_result(item["title"], item["outlook"])
                go("brief")

    st.write("")
    if st.button("➕ New search", type="primary"):
        go("home")

    st.write("")
    render_ask_scout_bar()


def page_resume() -> None:
    st.subheader("📄 Resume Builder & JD Scanner (Rexume Mode)")
    st.caption("Upload your resume, scan it against a specific job posting or Market Brief, add missing skills, and apply.")

    tjob = st.session_state.tailoring_job
    if tjob:
        tb1, tb2 = st.columns([4.2, 1], vertical_alignment="center")
        tb1.info(f"🎯 Tailoring resume for **{tjob['title']}** at **{tjob['company']}**", icon="💼")
        if tb2.button("Clear job", key="clear_tailor_job", use_container_width=True):
            st.session_state.tailoring_job = None
            st.rerun()

    res = active_result()
    brief = res.get("brief", {})
    rec = brief.get("recommendations") or {}
    brief_skills = (tjob.get("skills") if tjob and tjob.get("skills") else None) or rec.get("top_skills") or ["SQL", "Power BI", "Excel", "Python"]
    target_role_default = (tjob.get("title") if tjob else None) or rec.get("suggested_title") or brief.get("role") or "Data Analyst"

    if not st.session_state.resume_jd_text.strip():
        st.session_state.resume_jd_text = (
            f"Role: {target_role_default}\n"
            f"{rec.get('job_ad_opening') or brief.get('summary', '')}\n"
            f"Required skills: {', '.join(brief_skills)}"
        )

    c_left, c_right = st.columns(2, gap="medium")
    with c_left:
        with st.container(border=True):
            r1, r2 = st.columns([2.4, 1.4], vertical_alignment="center")
            r1.markdown("#### 1. Upload or paste resume")
            if r2.button("Load sample", key="res_load_sample", use_container_width=True):
                st.session_state.resume_text = SAMPLE_RESUME
                st.rerun()

            uploaded = st.file_uploader(
                "Upload PDF, DOCX, TXT, or MD",
                type=["pdf", "docx", "txt", "md"],
                key="resume_uploader",
            )
            if uploaded is not None:
                extracted = extract_text_from_upload(uploaded.name, uploaded.getvalue())
                if extracted:
                    st.session_state.resume_text = extracted
                    st.success(f"Loaded {uploaded.name} ({len(extracted.splitlines())} lines)")

            st.session_state.resume_text = st.text_area(
                "Resume text",
                value=st.session_state.resume_text,
                height=240,
                label_visibility="collapsed",
                key="resume_text_area",
            )

    with c_right:
        with st.container(border=True):
            j1, j2 = st.columns([2.2, 1.6], vertical_alignment="center")
            j1.markdown("#### 2. Target Job Description")
            if j2.button("Sync active brief", key="res_sync_brief", use_container_width=True):
                st.session_state.resume_jd_text = (
                    f"Role: {target_role_default}\n"
                    f"{rec.get('job_ad_opening') or brief.get('summary', '')}\n"
                    f"Required skills: {', '.join(brief_skills)}"
                )
                st.rerun()

            target_role = st.text_input("Target role title", value=target_role_default, key="res_target_role")
            st.session_state.resume_jd_text = st.text_area(
                "Job Description",
                value=st.session_state.resume_jd_text,
                height=225,
                label_visibility="collapsed",
                key="resume_jd_area",
            )

    scan = scan_resume_against_jd(st.session_state.resume_text, st.session_state.resume_jd_text, brief_skills)

    st.write("")
    st.markdown("### 3. JD Scan & ATS Match")
    matched_txt = ", ".join(scan["matched_skills"]) or "None yet"
    missing_txt = ", ".join(scan["missing_skills"]) or "None — 100% skill match!"
    sec_passed = sum(1 for v in scan["sections"].values() if v)
    scan_cards = (
        card_html("ATS Match Score", f"{scan['ats_score']}%", pill("High" if scan["ats_score"] >= 75 else "Medium" if scan["ats_score"] >= 50 else "Low"))
        + card_html("Matched JD Skills", f"{len(scan['matched_skills'])} / {len(scan['jd_skills'])}", matched_txt)
        + card_html("Missing JD Skills", f"{len(scan['missing_skills'])}", missing_txt)
        + card_html("Section Checks", f"{sec_passed} / {len(scan['sections'])}", ", ".join(k for k, v in scan["sections"].items() if v))
    )
    st.markdown(f'<div class="ms-grid-4">{scan_cards}</div>', unsafe_allow_html=True)

    st.write("")
    with st.container(border=True):
        st.markdown("### 4. Auto-Add Missing Skills & Build Tailored Resume")
        skills_to_add = st.multiselect(
            "Select missing JD skills to inject into your resume",
            options=scan["missing_skills"] + [s for s in brief_skills if s not in scan["missing_skills"] and s not in scan["matched_skills"]],
            default=scan["missing_skills"],
            key="res_skills_add",
        )
        custom_summary = st.text_input(
            "Optional tailored summary line",
            placeholder=f"e.g. Results-driven {target_role} experienced in {', '.join((scan['matched_skills'] + skills_to_add)[:3])}.",
            key="res_custom_summary",
        )
        tailored = enhance_resume_with_jd(st.session_state.resume_text, target_role, skills_to_add, custom_summary)
        after_scan = scan_resume_against_jd(tailored, st.session_state.resume_jd_text, brief_skills)

        delta = after_scan["ats_score"] - scan["ats_score"]
        st.success(f"Updated ATS Match Score: **{after_scan['ats_score']}%** (+{max(0, delta)}% boost)")

        t1, t2 = st.tabs(["✨ Tailored Resume Preview", "📄 Original Resume"])
        with t1:
            st.code(tailored, language=None)
        with t2:
            st.code(st.session_state.resume_text, language=None)

        if tjob and tjob.get("url") and tjob["url"] != "#":
            d1, d2, d3 = st.columns(3, gap="small")
            d1.download_button(
                "⬇️ Download (.md)",
                tailored,
                file_name="tailored_resume.md",
                mime="text/markdown",
                use_container_width=True,
            )
            d2.download_button(
                "⬇️ Download (.txt)",
                tailored,
                file_name="tailored_resume.txt",
                mime="text/plain",
                use_container_width=True,
            )
            d3.link_button("🚀 Apply Now on Posting ↗", tjob["url"], use_container_width=True)
        else:
            d1, d2 = st.columns(2, gap="small")
            d1.download_button(
                "⬇️ Download Tailored Resume (.md)",
                tailored,
                file_name="tailored_resume.md",
                mime="text/markdown",
                use_container_width=True,
            )
            d2.download_button(
                "⬇️ Download Tailored Resume (.txt)",
                tailored,
                file_name="tailored_resume.txt",
                mime="text/plain",
                use_container_width=True,
            )

    st.write("")
    render_ask_scout_bar()



def page_settings() -> None:
    st.subheader("⚙️ Settings")
    ss = st.session_state
    with st.form("settings_form"):
        cur = st.radio(
            "💱 Currency",
            ["INR", "USD", "GBP"],
            index=["INR", "USD", "GBP"].index(ss.currency) if ss.currency in ("INR", "USD", "GBP") else 0,
            format_func=lambda c: {"INR": "INR ₹", "USD": "USD $", "GBP": "GBP £"}[c],
            horizontal=True,
        )
        min_p = st.number_input("📦 Minimum postings before broadening", min_value=5, max_value=100, value=int(ss.min_postings))
        approve = st.checkbox("☑️ Let me approve/edit the search plan before fetching", value=bool(ss.plan_approval))
        dark = st.checkbox("🌓 Dark mode", value=bool(ss.dark_mode))
        if st.form_submit_button("Save settings", type="primary"):
            ss.currency = cur
            ss.min_postings = int(min_p)
            ss.plan_approval = approve
            ss.dark_mode = dark
            st.success("Settings saved.")
            st.rerun()

    st.write("")
    render_ask_scout_bar()


# --------------------------------------------------------------------------- Main router
init_state()
st.markdown(build_css(st.session_state.dark_mode), unsafe_allow_html=True)

if not st.session_state.logged_in or st.session_state.page == "login":
    page_login()
elif st.session_state.page == "logout":
    page_logout()
else:
    render_topbar()
    page = st.session_state.page
    PAGES = {
        "home": page_home,
        "assistant": page_assistant,
        "jobs": page_jobs,
        "brief": page_brief,
        "insights": page_insights,
        "labs": page_labs,
        "resume": page_resume,
        "reviews": page_reviews,
        "history": page_history,
        "settings": page_settings,
    }
    PAGES.get(page, page_home)()
