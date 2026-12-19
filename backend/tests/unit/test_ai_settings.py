from app.core.config import Settings


def make(**env: str) -> Settings:
    return Settings(_env_file=None, **env)


def test_chat_and_reviewer_models_share_the_provider() -> None:
    s = make(
        ai_provider="deepseek",
        ai_api_key="k",
        ai_base_url="https://api.deepseek.com",
        ai_model="deepseek-flash",
    )
    assert s.chat_model.is_configured
    assert s.chat_model.price_key == "deepseek/deepseek-flash"
    assert s.reviewer_model.model == "deepseek-flash"
    assert s.reviewer_model.base_url == "https://api.deepseek.com"


def test_reviewer_model_can_be_overridden() -> None:
    s = make(ai_provider="gemini", ai_api_key="k", ai_model="fast", ai_reviewer_model="strong")
    assert s.reviewer_model.model == "strong"
    assert s.chat_model.model == "fast"


def test_embeddings_fall_back_to_chat_provider_but_can_differ() -> None:
    same = make(ai_provider="openai", ai_api_key="k1", ai_model="m", ai_embedding_model="emb")
    assert same.embedding_model.provider == "openai"
    assert same.embedding_model.api_key == "k1"

    split = make(
        ai_provider="deepseek",
        ai_api_key="k1",
        ai_model="deepseek-flash",
        ai_embedding_provider="gemini",
        ai_embedding_api_key="k2",
        ai_embedding_base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        ai_embedding_model="emb",
    )
    assert split.embedding_model.provider == "gemini"
    assert split.embedding_model.api_key == "k2"
    assert split.embedding_model.price_key == "gemini/emb"


def test_unconfigured_provider_and_key_not_in_repr() -> None:
    s = make(ai_provider="openai", ai_api_key="secret-key", ai_model="")
    assert not s.chat_model.is_configured
    assert "secret-key" not in repr(s.chat_model)
