"""Render a MarketBrief as readable Markdown."""
from src.models import MarketBrief


def _money(cur: str, v: float) -> str:
    return f"{cur} {v:,.0f}"


def to_markdown(b: MarketBrief) -> str:
    n = b.run_notes
    L = [f"# Talent Market Brief: {b.role} in {b.location or b.country.upper()}", "",
         f"*Generated {b.generated_at} · status: {b.status}*", "", "## Summary", b.summary, ""]
    if b.status == "ok" and b.outlook and b.recommendations:
        L += ["## Hiring outlook", f"**{b.outlook.label}** (confidence: {b.outlook.confidence}): {b.outlook.reason}",
              f"*{b.outlook.basis}*", "", "## Insights", ""]
        for i in b.insights:
            L += [f"- **{i.key.title()}** [{i.confidence} confidence; {i.posting_count} postings]: {i.text}",
                  f"  - Confidence rule: {i.confidence_reason}"]
            refs = ", ".join(f"[{e}]({b.evidence[e]['url']})" for e in i.evidence_ids[:5] if e in b.evidence)
            if refs:
                L.append(f"  - Evidence (first {min(5, len(i.evidence_ids))} of {len(i.evidence_ids)} listed): {refs}")
        r = b.recommendations
        L += ["", "## Recommendations", f"- **Suggested job title:** {r.suggested_title}"]
        if r.salary_band:
            s = r.salary_band
            L.append(f"- **Salary band ({s.period}, {s.currency}):** {_money(s.currency, s.p25)} to {_money(s.currency, s.p75)}, "
                     f"median {_money(s.currency, s.median)} (from {s.postings_used} postings with employer-stated pay)")
        else:
            L.append(f"- **Salary band:** not given. {r.salary_band_note}")
        L.append("- **Lead the job description with:** " + (", ".join(r.top_skills) or "n/a"))
        if r.job_ad_opening:
            L += ["", "### Job ad starter", f"> {r.job_ad_opening}"]
    L += ["", "## Run notes",
          f"- Postings: {n.postings_fetched} fetched -> {n.postings_after_dedupe} after dedupe -> {n.postings_relevant} relevant "
          f"(API reports {n.api_total_matches} total matches, which is not the number fetched)",
          f"- Search calls: {n.tool_calls} ({n.cache_hits} from cache)"]
    if n.questions_asked:
        L.append("- Clarifying questions and answers:")
        for i, q in enumerate(n.questions_asked):
            a = n.answers_given[i] if i < len(n.answers_given) else "(none)"
            L.append(f"  - Q: {q}  A: {a}")
    else:
        L.append("- Clarifying questions: none needed")
    for label, items in (("Assumptions", n.assumptions), ("Broadening retries", n.retries), ("Errors", n.errors)):
        if items:
            L += [f"- {label}:"] + [f"  - {x}" for x in items]
    L += [f"- Verification: {n.verification}" + (" (template text used)" if n.used_template_text else ""),
          "", "## Limitations"] + [f"- {x}" for x in b.limitations]
    if b.evidence:
        L += ["", "## Evidence ledger", "| Posting ID | Title | Company | Link |", "|---|---|---|---|"]
        for pid, e in list(b.evidence.items()):
            L.append(f"| {pid} | {e['title']} | {e['company']} | [link]({e['url']}) |")
    L += ["", "---", f"*{b.attribution}*"]
    return "\n".join(L)
