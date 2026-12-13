"""Resume Builder (Rexume AI mode): parse uploaded resumes, scan against a JD, and add missing skills."""
import io
import re
from typing import Iterable

COMMON_SKILLS = [
    "SQL", "Python", "Excel", "Power BI", "Tableau", "DAX", "Looker", "R", "SAS",
    "Data Visualization", "Data Modeling", "ETL", "Snowflake", "BigQuery", "Redshift",
    "dbt", "Spark", "Airflow", "AWS", "Azure", "GCP", "Docker", "Kubernetes",
    "Java", "TypeScript", "JavaScript", "React", "Node.js", "Go", "C++", "REST APIs",
    "Machine Learning", "Statistics", "A/B Testing", "Pandas", "NumPy", "Scikit-learn",
    "Git", "CI/CD", "Agile", "Scrum", "Jira", "Communication", "Stakeholder Management",
    "SEO", "GA4", "Google Analytics", "Technical SEO", "Content Strategy",
    "CAD", "SolidWorks", "AutoCAD", "FEA", "MATLAB",
]

SAMPLE_RESUME = """Alex Rivera
Bangalore, India | alex.rivera@example.com | +91-98765-43210

SUMMARY
Detail-oriented Analyst with 3 years of experience turning operational datasets into actionable business reports.

EXPERIENCE
Operations Analyst | FinServe Pvt Ltd (2023 - Present)
- Built weekly KPI trackers and automated monthly revenue reconciliations, saving 6 hours per week.
- Collaborated with product and finance teams to investigate customer churn trends.

Junior Reporting Analyst | RetailPulse (2021 - 2023)
- Maintained daily sales spreadsheets and prepared executive slide decks.

SKILLS
Excel, Communication, Data Cleaning, Reporting

EDUCATION
B.Tech in Computer Science, 2021
"""


def extract_text_from_upload(filename: str, data: bytes) -> str:
    """Extract plain text from PDF, DOCX, TXT, or MD uploaded bytes."""
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        except Exception:
            pass
    elif name.endswith(".docx"):
        try:
            from docx import Document
            doc = Document(io.BytesIO(data))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip()).strip()
        except Exception:
            pass
    return data.decode("utf-8", errors="ignore").strip()


def extract_jd_skills(jd_text: str, extra_skills: Iterable[str] = ()) -> list[str]:
    """Extract required skills from a job description plus any brief top_skills."""
    lower = (jd_text or "").lower()
    found: list[str] = []
    seen: set[str] = set()
    for sk in list(extra_skills) + COMMON_SKILLS:
        clean = sk.strip()
        if not clean:
            continue
        k = clean.lower()
        if k in seen:
            continue
        # Match whole token / phrase where appropriate
        pattern = r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])"
        if re.search(pattern, lower) or k in {s.lower() for s in extra_skills}:
            found.append(clean)
            seen.add(k)
    return found


def scan_resume_against_jd(resume_text: str, jd_text: str, extra_skills: Iterable[str] = ()) -> dict:
    """Scan resume text against a JD and return match score, matched/missing skills, and section checks."""
    res_lower = (resume_text or "").lower()
    jd_skills = extract_jd_skills(jd_text, extra_skills)

    matched: list[str] = []
    missing: list[str] = []
    for sk in jd_skills:
        pattern = r"(?<![a-z0-9])" + re.escape(sk.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, res_lower):
            matched.append(sk)
        else:
            missing.append(sk)

    skill_ratio = (len(matched) / len(jd_skills)) if jd_skills else 0.5
    sections = {
        "Summary": any(h in res_lower for h in ("summary", "profile", "objective")),
        "Experience": any(h in res_lower for h in ("experience", "employment", "work history")),
        "Skills": "skills" in res_lower,
        "Education": "education" in res_lower,
        "Metrics / Impact": bool(re.search(r"(\d+%|\$\d+|₹\d+|\d+\s*(hours|hrs|x|days|users|clients))", res_lower)),
    }
    section_score = sum(1 for v in sections.values() if v) / len(sections)
    ats_score = min(100, round(skill_ratio * 70 + section_score * 30))

    return {
        "ats_score": ats_score,
        "jd_skills": jd_skills,
        "matched_skills": matched,
        "missing_skills": missing,
        "sections": sections,
    }


def enhance_resume_with_jd(
    resume_text: str,
    target_role: str,
    skills_to_add: list[str],
    custom_summary: str = "",
) -> str:
    """Build a tailored resume with added JD skills and targeted summary/bullets."""
    text = (resume_text or "").strip()
    if not text:
        return ""

    added_line = ", ".join(skills_to_add)
    lines = text.splitlines()
    out_lines: list[str] = []
    skills_updated = False
    i = 0
    while i < len(lines):
        line = lines[i]
        out_lines.append(line)
        if not skills_updated and line.strip().lower() in ("skills", "technical skills", "core skills"):
            if i + 1 < len(lines) and lines[i + 1].strip():
                existing = lines[i + 1].strip()
                if added_line:
                    out_lines.append(f"{existing}, {added_line}")
                else:
                    out_lines.append(existing)
                i += 2
                skills_updated = True
                continue
            elif added_line:
                out_lines.append(added_line)
                skills_updated = True
        i += 1

    result = "\n".join(out_lines)
    if not skills_updated and added_line:
        result += f"\n\nSKILLS (JD-Aligned)\n{added_line}"

    if custom_summary.strip():
        result = f"TARGET ROLE: {target_role}\nTAILORED SUMMARY\n{custom_summary.strip()}\n\n" + result
    elif target_role.strip():
        result = f"TARGET ROLE: {target_role.strip()}\n\n" + result

    if skills_to_add:
        result += (
            "\n\nSUGGESTED JD-ALIGNED HIGHLIGHTS\n"
            + "\n".join(f"- Applied {sk} to deliver measurable improvements aligned with {target_role or 'the target role'}." for sk in skills_to_add[:4])
        )
    return result
