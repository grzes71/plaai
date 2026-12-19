"""Application configuration loaded from config/*.yaml and validated at startup."""

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator


class ConfigError(RuntimeError):
    """Raised when a configuration file is missing or invalid."""


class CorpusAct(BaseModel):
    short_name: str
    domain: str | None = None
    eli_id: str | None = None
    enabled: bool = False
    starter: bool = False  # M2 thin slice: synced by default (docs/IMPLEMENTATION_PLAN.md)
    # names other acts use for this one, e.g. "Kodeksu postępowania administracyjnego"
    aliases: list[str] = Field(default_factory=list)
    priority: int = Field(ge=1)

    @model_validator(mode="after")
    def enabled_requires_eli(self) -> "CorpusAct":
        if self.enabled and not self.eli_id:
            raise ValueError(f"act '{self.short_name}' is enabled but has no verified eli_id")
        return self


class Corpus(BaseModel):
    name: str
    version: int
    acts: list[CorpusAct]


class CorpusFile(BaseModel):
    corpus: Corpus


class Budget(BaseModel):
    monthly_usd: float = Field(gt=0)
    per_run_usd: float = Field(gt=0)

    @model_validator(mode="after")
    def per_run_within_monthly(self) -> "Budget":
        if self.per_run_usd > self.monthly_usd:
            raise ValueError("budget.per_run_usd cannot exceed budget.monthly_usd")
        return self


class ModelPrice(BaseModel):
    """Price in USD per one million tokens."""

    input_per_1m_usd: float = Field(ge=0)
    output_per_1m_usd: float = Field(0, ge=0)


class AIOptions(BaseModel):
    temperature: float = Field(default=0.0, ge=0, le=2)
    max_output_tokens: int = Field(default=2000, gt=0)
    request_timeout_seconds: float = Field(default=120, gt=0)
    embedding_batch_size: int = Field(default=64, gt=0, le=2048)


class PromptVersions(BaseModel):
    assess_reference: str = "assess_reference_v1"
    analyze_definition: str = "analyze_definition_v1"
    legal_review: str = "legal_review_v1"
    priority_scoring: str = "priority_scoring_v1"


class TokenEstimate(BaseModel):
    input: int = Field(ge=0)
    output: int = Field(ge=0)


class Estimates(BaseModel):
    default_reference_candidates: int = Field(default=20, ge=0)
    default_definition_pairs: int = Field(default=30, ge=0)
    tokens: dict[str, TokenEstimate] = Field(default_factory=dict)
    chars_per_token: float = Field(default=3.0, gt=0)


class DefinitionOptions(BaseModel):
    term_similarity_threshold: float = Field(default=0.86, ge=0, le=1)
    max_pairs: int = Field(default=60, ge=0)


class SearchOptions(BaseModel):
    context_provisions: int = Field(default=6, ge=0, le=50)
    max_provision_chars: int = Field(default=2500, gt=100)


class AnalysisConfig(BaseModel):
    issue_types: list[str] = Field(min_length=1)
    enabled_analyses: list[str] = Field(default_factory=list)
    budget: Budget
    # Keyed by "<AI_PROVIDER>/<model>". A model without a price cannot be used, because its cost
    # could not be counted against the budget.
    pricing: dict[str, ModelPrice] = Field(default_factory=dict)
    ai: AIOptions = AIOptions()
    prompts: PromptVersions = PromptVersions()
    estimates: Estimates = Estimates()
    definitions: DefinitionOptions = DefinitionOptions()
    search: SearchOptions = SearchOptions()

    @model_validator(mode="after")
    def enabled_are_known(self) -> "AnalysisConfig":
        unknown = set(self.enabled_analyses) - set(self.issue_types)
        if unknown:
            raise ValueError(f"enabled_analyses contains unknown issue types: {sorted(unknown)}")
        return self


class ScoringWeights(BaseModel):
    legal_impact: float
    scope: float
    rights: float
    ambiguity: float
    likelihood: float
    urgency: float

    @model_validator(mode="after")
    def weights_sum_to_one(self) -> "ScoringWeights":
        total = sum(self.model_dump().values())
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"scoring weights must sum to 1.0, got {total}")
        return self


class Thresholds(BaseModel):
    top10_confidence: float = Field(ge=0, le=100)
    review_priority: float = Field(ge=0, le=100)


class ConfidenceConfig(BaseModel):
    base: dict[str, float]
    adj_self_assessed: dict[str, float]
    adj_rule_based: float
    adj_parse_degraded: float
    adj_partial: float


class RuleScores(BaseModel):
    legal_impact: float = Field(ge=0, le=10)
    scope: float = Field(ge=0, le=10)
    rights: float = Field(ge=0, le=10)
    ambiguity: float = Field(ge=0, le=10)
    likelihood: float = Field(ge=0, le=10)
    urgency: float = Field(ge=0, le=10)
    rationale: str = ""


class Rubric(BaseModel):
    name: str
    anchors: dict[int, str]

    @model_validator(mode="after")
    def has_anchor_points(self) -> "Rubric":
        if set(self.anchors) != {0, 5, 10}:
            raise ValueError(f"rubric '{self.name}' needs anchors 0, 5 and 10")
        return self


class ScoringConfig(BaseModel):
    weights: ScoringWeights
    thresholds: Thresholds
    confidence: ConfidenceConfig
    rule_scores: dict[str, RuleScores] = Field(default_factory=dict)
    rubrics: dict[str, Rubric] = Field(default_factory=dict)

    @model_validator(mode="after")
    def rubrics_cover_weights(self) -> "ScoringConfig":
        if self.rubrics and set(self.rubrics) != set(ScoringWeights.model_fields):
            raise ValueError("rubrics must cover exactly the scoring criteria of `weights`")
        return self


class AppConfig(BaseModel):
    corpus: Corpus
    analysis: AnalysisConfig
    scoring: ScoringConfig


def _read_yaml(path: Path) -> dict:
    if not path.is_file():
        raise ConfigError(f"configuration file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a mapping at the top level")
    return data


def load_app_config(config_dir: Path) -> AppConfig:
    """Load and validate all configuration files. Raises ConfigError with a readable message."""
    try:
        return AppConfig(
            corpus=CorpusFile.model_validate(_read_yaml(config_dir / "legal_corpus.yaml")).corpus,
            analysis=AnalysisConfig.model_validate(_read_yaml(config_dir / "analysis.yaml")),
            scoring=ScoringConfig.model_validate(_read_yaml(config_dir / "scoring.yaml")),
        )
    except ValueError as exc:  # pydantic.ValidationError is a ValueError
        raise ConfigError(f"invalid configuration in {config_dir}:\n{exc}") from exc


@lru_cache
def get_app_config() -> AppConfig:
    from app.core.config import get_settings

    return load_app_config(get_settings().config_dir)
