"""A-01: prompt registry, pricing, cache keys and the budget guard (no database)."""

import pytest

from app.agents.prompts import Prompt, PromptError, load_prompt, prompt_files
from app.core.app_config import Budget, ModelPrice, get_app_config
from app.core.config import AIEndpoint
from app.services.ai import AIConfigError, cost_usd, input_hash, parse_json_object, price_for
from app.services.budget import BudgetGuard, BudgetStop

ENDPOINT = AIEndpoint("deepseek", "key", "https://api.deepseek.com", "deepseek-flash")


def test_every_configured_prompt_exists_and_is_versioned():
    files = prompt_files()
    for version in get_app_config().analysis.prompts.model_dump().values():
        assert version in files
        prompt = load_prompt(version)
        assert prompt.system.strip() and prompt.user.strip()
        assert "JSON" in prompt.system  # JSON mode needs the word in the prompt


def test_render_fills_placeholders_and_refuses_missing_ones():
    prompt = Prompt("x_v1", "System {{a}}", "User {{ b }}")
    assert prompt.render({"a": "1", "b": "2"}) == [
        {"role": "system", "content": "System 1"},
        {"role": "user", "content": "User 2"},
    ]
    with pytest.raises(PromptError, match="missing variables"):
        prompt.render({"a": "1"})


def test_price_and_cost():
    price = price_for(ENDPOINT, get_app_config())
    assert price.input_per_1m_usd == 0.30
    assert cost_usd(ModelPrice(input_per_1m_usd=1.0, output_per_1m_usd=2.0), 1000, 500) == (
        pytest.approx(0.002)
    )


def test_model_without_price_cannot_be_used():
    other = AIEndpoint("deepseek", "key", "", "deepseek-unknown")
    with pytest.raises(AIConfigError, match="no price"):
        price_for(other, get_app_config())
    with pytest.raises(AIConfigError, match="not configured"):
        price_for(AIEndpoint("", "", "", ""), get_app_config())


def test_cache_key_depends_on_provider_model_prompt_and_input():
    base = input_hash(ENDPOINT, "p_v1", [{"role": "user", "content": "a"}], 0.0)
    assert base == input_hash(ENDPOINT, "p_v1", [{"role": "user", "content": "a"}], 0.0)
    other_model = AIEndpoint("deepseek", "key", "", "deepseek-v4-pro")
    assert base != input_hash(other_model, "p_v1", [{"role": "user", "content": "a"}], 0.0)
    assert base != input_hash(ENDPOINT, "p_v2", [{"role": "user", "content": "a"}], 0.0)
    assert base != input_hash(ENDPOINT, "p_v1", [{"role": "user", "content": "b"}], 0.0)


def test_parse_json_object_accepts_a_code_fence():
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError):
        parse_json_object("nie JSON")


def test_budget_guard_stops_after_the_limit():
    guard = BudgetGuard(
        Budget(monthly_usd=10, per_run_usd=2), month_spent_at_start=0, run_limit_usd=1
    )
    guard.check()
    guard.charge(0.6)
    guard.check()  # the current call finishes; the next one is refused
    guard.charge(0.6)
    with pytest.raises(BudgetStop, match="per-run"):
        guard.check()
    monthly = BudgetGuard(Budget(monthly_usd=10, per_run_usd=2), 9.99, 2)
    monthly.charge(0.02)
    with pytest.raises(BudgetStop, match="monthly"):
        monthly.check()
