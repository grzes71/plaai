"""Pydantic schemas of agent inputs and model answers (docs/AGENT_DESIGN.md).

Model answers are validated here; an answer that does not fit is retried once and then
recorded as a node error (A-03). Quotes returned by a model are checked against the stored
provision text before they are used (docs/AGENT_DESIGN.md, "Weryfikacja dowodów").
"""

from typing import Any, Literal

from pydantic import BaseModel, Field

Confidence = Literal["LOW", "MEDIUM", "HIGH"]
Role = Literal["SOURCE", "COMPARED", "DEFINITION", "REFERENCE_TARGET", "TRANSITIONAL"]
ReviewOutcome = Literal[
    "CONFIRMED", "LIKELY", "PLAUSIBLE", "UNCONFIRMED", "REJECTED", "NEEDS_HUMAN_REVIEW"
]


def _text(max_len: int) -> Any:
    return Field(default="", max_length=max_len)


class Quote(BaseModel):
    logical_provision_id: str = Field(min_length=3, max_length=255)
    quoted_text: str = Field(min_length=3, max_length=4000)
    role: Role = "SOURCE"
    explanation: str = _text(1000)


class ProvisionRef(BaseModel):
    """Evidence item of an IssueCandidate."""

    logical_provision_id: str
    legal_act_version_id: str | None = None
    quoted_text: str
    role: Role
    explanation: str = ""


class IssueCandidate(BaseModel):
    """Common candidate format of every analysis agent (docs/AGENT_DESIGN.md)."""

    issue_type: str
    title: str
    summary: str
    provisions: list[ProvisionRef]
    reasoning: str = ""
    counter_arguments: list[str] = Field(default_factory=list)
    potential_consequence: str = ""
    details: dict[str, Any] = Field(default_factory=dict)
    self_assessed_confidence: Confidence | None = None


class ReferenceAssessment(BaseModel):
    """A-03: is a rule-based BROKEN_REFERENCE candidate really broken?"""

    verdict: Literal["BROKEN", "NOT_BROKEN", "UNCERTAIN"]
    title: str = Field(min_length=5, max_length=200)
    summary: str = Field(min_length=10, max_length=2000)
    reasoning: str = Field(min_length=10, max_length=6000)
    counter_arguments: list[str] = Field(default_factory=list, max_length=10)
    potential_consequence: str = _text(2000)
    explained_by: list[Quote] = Field(default_factory=list, max_length=10)
    self_assessed_confidence: Confidence


class ScopeComparison(BaseModel):
    overlap: Literal["OVERLAPPING", "PARTIALLY_OVERLAPPING", "SEPARATE", "UNCLEAR"]
    explanation: str = Field(min_length=5, max_length=2000)


class DefinitionAssessment(BaseModel):
    """A-06: are two definitions of the same (or a similar) term inconsistent?"""

    inconsistent: bool
    title: str = Field(min_length=5, max_length=200)
    summary: str = Field(min_length=10, max_length=2000)
    reasoning: str = Field(min_length=10, max_length=6000)
    differences: list[str] = Field(default_factory=list, max_length=15)
    scope_comparison: ScopeComparison
    counter_arguments: list[str] = Field(default_factory=list, max_length=10)
    potential_consequence: str = _text(2000)
    quotes: list[Quote] = Field(default_factory=list, max_length=10)
    self_assessed_confidence: Confidence


class ReviewResult(BaseModel):
    """A-07: Legal Reviewer tries to refute the hypothesis."""

    outcome: ReviewOutcome
    reasoning: str = Field(min_length=10, max_length=8000)
    supporting_arguments: list[str] = Field(default_factory=list, max_length=15)
    opposing_arguments: list[str] = Field(default_factory=list, max_length=15)
    cited_evidence: list[Quote] = Field(default_factory=list, max_length=15)
    exceptions_checked: str = _text(3000)
    further_verification: str = _text(3000)
    proposed_solution: str = _text(3000)


class CriterionScore(BaseModel):
    score: int = Field(ge=0, le=10)
    rationale: str = Field(min_length=5, max_length=600)


class ScoringResult(BaseModel):
    """A-08: sub-scores 0–10 with rationales; the final score is computed in code."""

    legal_impact: CriterionScore
    scope: CriterionScore
    rights: CriterionScore
    ambiguity: CriterionScore
    likelihood: CriterionScore
    urgency: CriterionScore
