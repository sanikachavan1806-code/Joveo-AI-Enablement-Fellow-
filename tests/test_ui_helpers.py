"""Tests for UI data loaders, theme tokens, resume builder, and interactive helpers."""
from src.resume_builder import (
    SAMPLE_RESUME,
    enhance_resume_with_jd,
    extract_text_from_upload,
    scan_resume_against_jd,
)
from src.ui_data import (
    analyze_job_ad,
    ask_scout_answer,
    build_boolean_query,
    format_money,
    load_sample_result,
    make_synthetic_sample_result,
    salary_what_if,
)
from src.ui_theme import DARK_TOKENS, LIGHT_TOKENS, build_css


def test_theme_tokens_and_css():
    assert LIGHT_TOKENS["ground"] == "#F4F6FD"
    assert DARK_TOKENS["ground"] == "#0E1328"
    assert "#F4F6FD" in build_css(dark=False)
    assert "#0E1328" in build_css(dark=True)


def test_load_sample_results():
    res = load_sample_result("clear_data_analyst_bangalore")
    assert res is not None
    assert res["is_sample"] is True
    assert res["brief"]["role"] == "Data Analyst"
    assert res["brief_md"]

    synth = make_synthetic_sample_result("Mechanical Engineer, Houston", "Hard to fill")
    assert synth["brief"]["outlook"]["label"] == "Hard to fill"
    assert synth["brief"]["role"] == "Mechanical Engineer"


def test_format_money():
    assert format_money("INR", 800000) == "₹8L"
    assert format_money("USD", 156950) == "$156,950"


def test_labs_helpers_and_ask_scout():
    chk = analyze_job_ad("Looking for SQL and Power BI skills. Salary ₹8L per year.", ["SQL", "Power BI", "Python"])
    assert chk["has_salary"] is True
    assert "SQL" in chk["matched"]
    assert "Python" in chk["missing"]

    beaten, total = salary_what_if(800000, [600000, 800000, 1000000])
    assert (beaten, total) == (2, 3)

    res = load_sample_result("clear_data_analyst_bangalore")
    ans = ask_scout_answer("What is the salary band?", res)
    assert "Data Analyst" in ans or "₹" in ans

    q = build_boolean_query("Data Analyst", ["SQL", "Power BI"])
    assert '"Data Analyst"' in q and '"SQL"' in q and '"Power BI"' in q


def test_resume_builder_scan_and_enhance():
    jd = "Hiring a Data Analyst with SQL, Power BI, Python, and Excel."
    scan = scan_resume_against_jd(SAMPLE_RESUME, jd)
    assert "Excel" in scan["matched_skills"]
    assert "SQL" in scan["missing_skills"]
    assert scan["ats_score"] < 100

    tailored = enhance_resume_with_jd(SAMPLE_RESUME, "Data Analyst", scan["missing_skills"], "Data Analyst with SQL and Power BI.")
    after = scan_resume_against_jd(tailored, jd)
    assert after["ats_score"] > scan["ats_score"]
    assert after["missing_skills"] == []
    assert extract_text_from_upload("resume.txt", b"SQL Python") == "SQL Python"
