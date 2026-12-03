import pytest
from pydantic import ValidationError

from demo.app.config import Settings


def make_settings(**overrides):
    values = {
        "llm_api_key": "test-key",
        "etter_db_url": "postgresql+psycopg2://user:pass@localhost:5432/geodata",
    }
    values.update(overrides)
    return Settings(**values)


def test_cors_origins_are_split():
    settings = make_settings(cors_allow_origins="https://a.example, https://b.example")
    assert settings.cors_allow_origins == ["https://a.example", "https://b.example"]


def test_empty_cors_origins():
    settings = make_settings(cors_allow_origins="")
    assert settings.cors_allow_origins == []


def test_qualified_table_names():
    settings = make_settings(db_schema="geo")
    assert settings.swissnames3d_qualified_table == "geo.swissnames3d"
    assert settings.ign_bdcarto_qualified_table == "geo.ign_bdcarto"


def test_required_settings():
    with pytest.raises(ValidationError):
        Settings()


def test_invalid_table_identifier():
    with pytest.raises(ValidationError):
        make_settings(swissnames3d_table="swissnames3d; DROP TABLE users")
