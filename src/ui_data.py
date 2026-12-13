"""Sample datasets, loaders, and interactive helpers for the Market Scout UI."""
import json
import os
import re
from typing import Optional

from src.render import to_markdown
from src.models import MarketBrief

SAMPLES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "samples")

HOME_METRICS = [
    ("1,240", "Briefs created (sample)", "Updated across demo runs"),
    ("86k", "Job ads analysed (sample)", "Deduped & relevance-checked"),
    ("312", "Active users (sample)", "Recruiters & hiring leads"),
    ("94%", "Rated helpful (sample)", "4.7 / 5 average rating"),
]

CATEGORIES = [
    ("📈", "Data & Analytics", "Data Analyst, Bangalore"),
    ("💻", "Software", "Software Engineer, Austin"),
    ("🏗️", "Engineering", "Mechanical Engineer, Houston"),
    ("🩺", "Healthcare", "Clinical Data Coordinator, Boston"),
    ("📣", "Marketing", "SEO Specialist, Pune"),
    ("🧮", "Finance", "Financial Analyst, London"),
]

HOW_IT_WORKS = [
    ("1. 📝 Tell us the role", "Role, place and any details."),
    ("2. 🤔 Answer quick questions", "Only when the request is unclear."),
    ("3. 🔎 We scout real ads", "Duplicates and unrelated jobs are removed."),
    ("4. 📊 Get your brief", "Pay, skills and demand, with evidence."),
]

SAMPLE_REVIEWS = [
    {
        "stars": 5,
        "quote": "“The evidence links made my client call easy.”",
        "author": "Example review, success manager",
    },
    {
        "stars": 5,
        "quote": "“I got a salary band in minutes.”",
        "author": "Example review, recruiter",
    },
    {
        "stars": 4,
        "quote": "“Clear about what it does not know.”",
        "author": "Example review, hiring lead",
    },
]

SAMPLE_JOBS = [
    {
        "id": "sample-co-a",
        "icon": "📊",
        "title": "Data Analyst",
        "company": "Sample Co A",
        "work_mode": "Hybrid",
        "salary_text": "₹8L",
        "salary_value": 800000,
        "location": "Bangalore",
        "skills": ["SQL", "Excel", "Power BI"],
        "summary": "Own weekly KPI reporting, SQL data pipelines, and Power BI executive dashboards.",
        "url": "",
    },
    {
        "id": "sample-co-b",
        "icon": "📈",
        "title": "Junior Data Analyst",
        "company": "Sample Co B",
        "work_mode": "On-site",
        "salary_text": "₹6L",
        "salary_value": 600000,
        "location": "Bangalore",
        "skills": ["SQL", "Excel"],
        "summary": "Support operations analytics, clean spreadsheets, and maintain daily tracker reports.",
        "url": "",
    },
    {
        "id": "sample-co-c",
        "icon": "🧮",
        "title": "Business Data Analyst",
        "company": "Sample Co C",
        "work_mode": "Remote",
        "salary_text": "Not stated",
        "salary_value": None,
        "location": "Bangalore (Remote)",
        "skills": ["SQL", "Power BI", "Python"],
        "summary": "Partner with product and finance teams to model retention and revenue metrics.",
        "url": "",
    },
    {
        "id": "sample-co-d",
        "icon": "🗂️",
        "title": "Reporting Analyst",
        "company": "Sample Co D",
        "work_mode": "Hybrid",
        "salary_text": "Not stated",
        "salary_value": None,
        "location": "Bangalore",
        "skills": ["Excel", "Power BI"],
        "summary": "Automate recurring MIS dashboards and validate data quality across business units.",
        "url": "",
    },
    {
        "id": "sample-co-e",
        "icon": "💡",
        "title": "Product Analyst",
        "company": "Sample Co E",
        "work_mode": "Remote",
        "salary_text": "₹11L",
        "salary_value": 1100000,
        "location": "Bangalore (Remote)",
        "skills": ["SQL", "Python", "Data Visualization"],
        "summary": "Design funnel experiments, cohort analyses, and self-serve product telemetry.",
        "url": "",
    },
]

SAMPLE_MONTHLY_ADS = [
    {"Month": "Jul", "Postings": 90},
    {"Month": "Aug", "Postings": 104},
    {"Month": "Sep", "Postings": 118},
    {"Month": "Oct", "Postings": 132},
    {"Month": "Nov", "Postings": 149},
    {"Month": "Dec", "Postings": 167},
]

SAMPLE_HIRING_FUNNEL = [
    {"Stage": "Ad views", "Count": 4800},
    {"Stage": "Applications", "Count": 212},
    {"Stage": "Shortlisted", "Count": 38},
    {"Stage": "Hired", "Count": 4},
]

SAMPLE_CITY_BATTLE = {
    "Bangalore": {"ads": 167, "median_inr": 800000, "median_label": "₹8L", "disclosure": "14%"},
    "Pune": {"ads": 74, "median_inr": 700000, "median_label": "₹7L", "disclosure": "12%"},
    "Hyderabad": {"ads": 112, "median_inr": 750000, "median_label": "₹7.5L", "disclosure": "16%"},
    "Mumbai": {"ads": 128, "median_inr": 850000, "median_label": "₹8.5L", "disclosure": "15%"},
}

SAMPLE_SALARY_VALUES_INR = [
    600000, 620000, 650000, 680000, 700000, 720000, 740000, 750000,
    760000, 780000, 790000, 800000, 800000, 820000, 840000, 850000,
    880000, 900000, 920000, 950000, 980000, 1020000, 1060000, 1100000,
]

SAMPLE_HISTORY = [
    {
        "id": "sample_da_bangalore",
        "icon": "📊",
        "title": "Data Analyst, Bangalore",
        "when": "Today",
        "outlook": "Competitive",
        "sample_folder": "clear_data_analyst_bangalore",
        "is_sample": True,
    },
    {
        "id": "sample_swe_texas",
        "icon": "💻",
        "title": "Software Engineer, Texas",
        "when": "Today",
        "outlook": "Competitive",
        "sample_folder": "ambiguous_engineer_texas",
        "is_sample": True,
    },
    {
        "id": "sample_mech_houston",
        "icon": "🔧",
        "title": "Mechanical Engineer, Houston",
        "when": "Yesterday",
        "outlook": "Hard to fill",
        "sample_folder": None,
        "is_sample": True,
    },
    {
        "id": "sample_seo_pune",
        "icon": "📣",
        "title": "SEO Specialist, Pune",
        "when": "Last week",
        "outlook": "Favourable",
        "sample_folder": None,
        "is_sample": True,
    },
]


def format_money(currency: str, value: float) -> str:
    cur = (currency or "USD").upper()
    if cur == "INR":
        lakhs = value / 100000.0
        if lakhs >= 1:
            return f"₹{lakhs:.1f}L" if lakhs % 1 else f"₹{int(lakhs)}L"
        return f"₹{value:,.0f}"
    sym = {"USD": "$", "GBP": "£", "EUR": "€"}.get(cur, f"{cur} ")
    return f"{sym}{value:,.0f}"


def load_sample_result(folder_name: str = "clear_data_analyst_bangalore") -> Optional[dict]:
    """Load a pre-generated sample brief into the same dict shape returned by runner.start()."""
    brief_path = os.path.join(SAMPLES_DIR, folder_name, "brief.json")
    if not os.path.exists(brief_path):
        return None
    with open(brief_path, encoding="utf-8") as f:
        brief = json.load(f)
    md_path = os.path.join(SAMPLES_DIR, folder_name, "brief.md")
    if os.path.exists(md_path):
        with open(md_path, encoding="utf-8") as f:
            brief_md = f.read()
    else:
        brief_md = to_markdown(MarketBrief(**brief))
    log_path = os.path.join(SAMPLES_DIR, folder_name, "run_log.txt")
    run_log = []
    if os.path.exists(log_path):
        with open(log_path, encoding="utf-8") as f:
            run_log = f.read().splitlines()

    # Build lightweight stats dict from brief so Brief / Insights / Labs work identically
    rec = brief.get("recommendations") or {}
    band = rec.get("salary_band") or {}
    top_skills = rec.get("top_skills") or ["SQL", "Excel", "Power BI", "Python"]
    n = brief.get("run_notes", {})
    rel = max(n.get("postings_relevant", 32), 1)
    ranked = [(sk, max(1, round(rel * (0.64 - i * 0.11)))) for i, sk in enumerate(top_skills[:5])]
    stats = {
        "demand": {
            "distinct_employers": max(1, round(rel * 0.85)),
            "median_age_days": 4.0,
            "top_employers": [
                {"name": "Sample Co A", "postings": 21},
                {"name": "Sample Co B", "postings": 14},
                {"name": "Sample Co C", "postings": 9},
            ],
        },
        "salary": {
            "postings": rel,
            "disclosed": band.get("postings_used", 0),
            "disclosure_rate": (band.get("postings_used", 0) / rel) if band else 0.0,
            "used": band.get("postings_used", 0),
        },
        "skills": {
            "analysed": rel,
            "ranked": ranked,
        },
    }
    return {
        "brief": brief,
        "brief_md": brief_md,
        "run_log": run_log,
        "stats": stats,
        "is_sample": True,
    }


def make_synthetic_sample_result(title: str, outlook: str) -> dict:
    """Create a clean sample brief for cards like Mechanical Engineer, Houston or SEO Specialist, Pune."""
    role, _, loc = title.partition(",")
    role, loc = role.strip(), loc.strip() or "Remote"
    is_hard = outlook == "Hard to fill"
    brief = {
        "status": "ok",
        "generated_at": "Sample brief",
        "role": role,
        "location": loc,
        "country": "us" if "Houston" in loc else "in",
        "summary": f"Sample brief for {role} in {loc}. Outlook is rated {outlook} based on recent posting volume and employer spread.",
        "insights": [
            {
                "key": "demand",
                "text": f"{'High' if is_hard else 'Steady'} employer demand with {'94' if is_hard else '48'} relevant postings.",
                "confidence": "High" if is_hard else "Medium",
                "confidence_reason": "Sample benchmark data",
                "posting_count": 94 if is_hard else 48,
                "evidence_ids": [],
            },
            {
                "key": "compensation",
                "text": "Sample salary band computed from employer-stated postings only.",
                "confidence": "Medium",
                "confidence_reason": "Sample benchmark data",
                "posting_count": 18,
                "evidence_ids": [],
            },
        ],
        "recommendations": {
            "suggested_title": role,
            "salary_band": {
                "currency": "USD" if "Houston" in loc else "INR",
                "period": "annual",
                "p25": 92000.0 if "Houston" in loc else 500000.0,
                "median": 108000.0 if "Houston" in loc else 650000.0,
                "p75": 124000.0 if "Houston" in loc else 800000.0,
                "postings_used": 18,
            },
            "salary_band_note": "",
            "top_skills": ["CAD", "SolidWorks", "FEA", "ASME"] if "Mechanical" in role else ["SEO", "GA4", "Technical SEO", "Content Strategy"],
            "job_ad_opening": f"We are hiring a {role} in {loc} to lead core projects with clear ownership and transparent pay.",
        },
        "outlook": {
            "label": outlook,
            "reason": f"Sample {outlook.lower()} outlook for {role} in {loc}.",
            "basis": "Demand-based estimate from sample postings; does not measure candidate supply.",
            "confidence": "Medium",
        },
        "run_notes": {
            "questions_asked": [],
            "answers_given": [],
            "assumptions": ["Displayed using built-in sample data."],
            "postings_fetched": 120 if is_hard else 64,
            "postings_after_dedupe": 110 if is_hard else 59,
            "postings_relevant": 94 if is_hard else 48,
            "api_total_matches": 150,
            "retries": [],
            "tool_calls": 0,
            "cache_hits": 0,
            "errors": [],
            "verification": "Sample data",
            "used_template_text": False,
        },
        "evidence": {},
        "limitations": ["This is a sample brief for previewing the UI flow."],
        "attribution": "Sample data for UI preview.",
    }
    return {
        "brief": brief,
        "brief_md": to_markdown(MarketBrief(**brief)),
        "run_log": ["[sample] Loaded sample brief"],
        "stats": {
            "demand": {"distinct_employers": 41 if is_hard else 28, "median_age_days": 3.0, "top_employers": []},
            "salary": {"postings": 94 if is_hard else 48, "disclosed": 18, "disclosure_rate": 0.25, "used": 18},
            "skills": {"analysed": 48, "ranked": [(s, 20 - i * 4) for i, s in enumerate(brief["recommendations"]["top_skills"])]},
        },
        "is_sample": True,
    }


def analyze_job_ad(ad_text: str, target_skills: list[str]) -> dict:
    """Quick deterministic health check for a pasted job ad."""
    text = (ad_text or "").strip()
    if not text:
        return {"score": 0, "matched": [], "missing": target_skills, "has_salary": False, "notes": ["Paste a job ad above to check it."]}
    lower = text.lower()
    matched = [s for s in target_skills if s.lower() in lower]
    missing = [s for s in target_skills if s.lower() not in lower]
    has_salary = bool(re.search(r"(₹|\$|£|€|\binr\b|\busd\b|\bgbp\b|\blpa\b|\bsalary\b|\bcompensation\b)", lower))
    word_count = len(text.split())
    score = 40
    if target_skills:
        score += round(35 * (len(matched) / len(target_skills)))
    if has_salary:
        score += 15
    if 60 <= word_count <= 450:
        score += 10
    notes = []
    if not has_salary:
        notes.append("Add an explicit salary band — ads with stated pay attract more qualified applicants.")
    if missing:
        notes.append(f"Consider mentioning top market skills: {', '.join(missing[:3])}.")
    if word_count < 60:
        notes.append("Ad is quite short; add 2–3 sentences on day-to-day responsibilities.")
    elif word_count > 450:
        notes.append("Ad is long; lead with the 3 most important skills in the first paragraph.")
    if not notes:
        notes.append("Strong ad: covers key market skills, includes pay transparency, and is concise.")
    return {
        "score": min(100, score),
        "matched": matched,
        "missing": missing,
        "has_salary": has_salary,
        "word_count": word_count,
        "notes": notes,
    }


def salary_what_if(offer: float, values: list[float]) -> tuple[int, int]:
    """Return (count_at_or_below, total) for a given offer."""
    if not values:
        return 0, 0
    beaten = sum(1 for v in values if offer >= v)
    return beaten, len(values)


def build_boolean_query(role: str, skills: list[str]) -> str:
    """Build a ready-to-paste Boolean search string for LinkedIn/job boards."""
    clean_role = (role or "Data Analyst").strip()
    top = [s.strip() for s in skills[:4] if s.strip()]
    if not top:
        return f'"{clean_role}"'
    skills_part = " OR ".join(f'"{s}"' for s in top)
    return f'"{clean_role}" AND ({skills_part})'


def ask_scout_answer(question: str, result: Optional[dict]) -> str:
    """Answer a user question grounded in the active brief without hallucinating numbers."""
    q = (question or "").strip().lower()
    if not result or "brief" not in result:
        return "No brief is loaded yet. Run a search on Home or open a sample brief from History, and I can answer questions about it."
    b = result["brief"]
    rec = b.get("recommendations") or {}
    band = rec.get("salary_band")
    n = b.get("run_notes", {})
    out = b.get("outlook") or {}

    if any(w in q for w in ("pay", "salary", "band", "comp", "offer", "money")):
        if band:
            return (f"Based on {band['postings_used']} postings with employer-stated pay for **{b['role']}**, "
                    f"the middle 50% range is **{format_money(band['currency'], band['p25'])} – {format_money(band['currency'], band['p75'])}**, "
                    f"with a median of **{format_money(band['currency'], band['median'])}**.")
        return rec.get("salary_band_note") or "Not enough employer-stated salaries were found to compute a reliable band."
    if any(w in q for w in ("skill", "tool", "tech", "require")):
        skills = ", ".join(rec.get("top_skills") or []) or "none extracted"
        return f"The top requested skills in the analysed postings are **{skills}**."
    if any(w in q for w in ("outlook", "hard", "competitive", "favourable", "demand", "how many")):
        return (f"The hiring outlook for **{b['role']} ({b['location']})** is **{out.get('label', 'n/a')}**. "
                f"{out.get('reason', '')} ({n.get('postings_relevant', 0)} relevant postings out of {n.get('postings_fetched', 0)} fetched).")
    if any(w in q for w in ("evidence", "source", "link", "proof", "where")):
        ev_count = len(b.get("evidence") or {})
        return (f"This brief links to **{ev_count}** real job postings in the **Jobs** tab. "
                f"Source: {b.get('attribution', 'Sample data')}.")
    return (f"**{b['role']} · {b['location']}** — Outlook: **{out.get('label', 'n/a')}**, "
            f"**{n.get('postings_relevant', 0)}** relevant postings analysed. "
            f"Ask me about **salary**, **top skills**, **demand/outlook**, or **evidence**!")
