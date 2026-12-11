import pytest
from pydantic import ValidationError

from app.core.config import Settings


def make_settings(**overrides: object) -> Settings:
    # _env_file=None: read only the test environment, never backend/.env
    return Settings(_env_file=None, **overrides)  # type: ignore[call-arg]


def test_loads_from_environment() -> None:
    settings = make_settings()

    assert settings.environment == "test"
    assert settings.embedding_dimensions == 768
    assert settings.llm_base_url == "http://llm.test/v1"


def test_cors_origins_parsed_from_comma_separated_string() -> None:
    settings = make_settings(cors_origins="http://a.test, http://b.test ,")

    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_missing_jwt_secret_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET_KEY")

    with pytest.raises(ValidationError, match="jwt_secret_key"):
        make_settings()


def test_short_jwt_secret_fails() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        make_settings(jwt_secret_key="too-short")


def test_jwt_secret_hidden_in_repr() -> None:
    settings = make_settings()

    assert "test-secret-key" not in repr(settings)


def test_database_url_requires_psycopg_driver() -> None:
    with pytest.raises(ValidationError, match="postgresql\\+psycopg://"):
        make_settings(database_url="postgresql://u:p@localhost/db")


def test_chunk_overlap_must_be_smaller_than_chunk_size() -> None:
    with pytest.raises(ValidationError, match="CHUNK_OVERLAP_TOKENS"):
        make_settings(chunk_size_tokens=100, chunk_overlap_tokens=100)


def test_llm_base_url_trailing_slash_removed() -> None:
    assert make_settings(llm_base_url="http://x.test/v1/").llm_base_url == "http://x.test/v1"


@pytest.mark.parametrize("dimensions", [0, 2001])
def test_embedding_dimensions_must_fit_the_hnsw_index(dimensions: int) -> None:
    with pytest.raises(ValidationError, match="embedding_dimensions"):
        make_settings(embedding_dimensions=dimensions)
