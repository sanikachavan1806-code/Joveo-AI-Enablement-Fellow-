"""Pydantic schemas: LLM structured outputs (top) and the final brief (bottom)."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Confidence = Literal["High", "Medium", "Low"]
OutlookLabel = Literal["Favourable", "Competitive", "Hard to fill"]


# ---------------------------------------------------------------- LLM outputs
class RequestAssessment(BaseModel):
    """Result of reading the raw hiring request."""
    role: Optional[str] = Field(None, description="Job title/role, or null if missing or ambiguous")
    location: Optional[str] = Field(None, description="City/state/country, or null if missing")
    country: Optional[str] = Field(None, description="ISO 3166 alpha-2 lowercase code, or null if unknown")
    seniority: Optional[str] = None
    remote: Optional[str] = Field(None, description="remote | on-site | hybrid | null")
    currency: Optional[str] = Field(None, description="ISO currency code if the user stated one")
    is_clear: bool = Field(description="True only if role AND location are specific enough to search")
    missing: list[str] = Field(default_factory=list, description="What is missing or ambiguous")
    questions: list[str] = Field(default_factory=list, description="At most 3 targeted questions")


class ResolvedRequest(BaseModel):
    """Request after merging the user's clarification answers."""
    role: str
    location: str
    country: Optional[str] = None
    seniority: Optional[str] = None
    remote: Optional[str] = None
    currency: Optional[str] = None
    assumptions: list[str] = Field(default_factory=list, description="Defaults applied for vague/missing answers")


class SearchPlanDraft(BaseModel):
    title_variants: list[str] = Field(description="1-4 job titles to search; first is the primary title")
    broader_title_variants: list[str] = Field(default_factory=list, description="Up to 3 looser titles for retries")
    location: str = Field(description="Location string for the API's 'where' field")
    wider_location: str = Field("", description="A wider area (e.g. the state) for the last retry; '' = whole country")
    max_days_old: int = 30


class Judgement(BaseModel):
    id: str
    relevant: bool
    reason: str = Field(description="Very short reason")


class RelevanceBatch(BaseModel):
    judgements: list[Judgement]


class PostingSkills(BaseModel):
    id: str
    skills: list[str] = Field(description="Skills/tools/qualifications explicitly named in the text")


class SkillBatch(BaseModel):
    items: list[PostingSkills]


class InsightText(BaseModel):
    key: str
    text: str


class BriefText(BaseModel):
    """All free text of the brief. Numbers must come from the supplied facts only."""
    summary: str = Field(description="2-3 sentences on the market for this role and location")
    insights: list[InsightText]
    recommended_title: str
    outlook_reason: str = Field(description="One line justifying the (given) hiring outlook")
    job_ad_opening: str = Field(description="2-3 sentence opening for a job ad")


# ------------------------------------------------------------------ the brief
class Insight(BaseModel):
    key: str
    text: str
    confidence: Confidence
    confidence_reason: str
    posting_count: int
    evidence_ids: list[str]


class SalaryBand(BaseModel):
    currency: str
    period: str = "annual"
    p25: float
    median: float
    p75: float
    postings_used: int


class Recommendations(BaseModel):
    suggested_title: str
    salary_band: Optional[SalaryBand] = None
    salary_band_note: str = ""
    top_skills: list[str]
    job_ad_opening: str = ""


class Outlook(BaseModel):
    label: OutlookLabel
    reason: str
    basis: str = "Demand-based estimate from job postings; it does not measure candidate supply."
    confidence: Confidence


class RunNotes(BaseModel):
    questions_asked: list[str] = Field(default_factory=list)
    answers_given: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    postings_fetched: int = 0
    postings_after_dedupe: int = 0
    postings_relevant: int = 0
    api_total_matches: int = 0
    retries: list[str] = Field(default_factory=list)
    tool_calls: int = 0
    cache_hits: int = 0
    errors: list[str] = Field(default_factory=list)
    verification: str = ""
    used_template_text: bool = False


class MarketBrief(BaseModel):
    status: Literal["ok", "insufficient_data"] = "ok"
    generated_at: str
    role: str
    location: str
    country: str
    summary: str
    insights: list[Insight] = Field(default_factory=list)
    recommendations: Optional[Recommendations] = None
    outlook: Optional[Outlook] = None
    run_notes: RunNotes
    evidence: dict[str, dict] = Field(default_factory=dict, description="posting id -> title/company/url")
    limitations: list[str] = Field(default_factory=list)
    attribution: str
