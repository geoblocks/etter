import re
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    llm_api_key: SecretStr
    llm_model: str = "gpt-6-luna"
    # Sent only when set: gpt-4o and older reject it.
    llm_reasoning_effort: str = "none"
    llm_max_tokens: int = 600
    llm_timeout_seconds: float = 60.0
    llm_requests_per_second: float = 0.5
    llm_max_bucket_size: int = 5

    etter_db_url: SecretStr
    db_schema: str = "public"
    swissnames3d_table: str = "swissnames3d"
    ign_bdcarto_table: str = "ign_bdcarto"

    cors_allow_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    log_level: str = "INFO"

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if value is None or value == "":
            return []
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        return value.upper()

    @field_validator("db_schema", "swissnames3d_table", "ign_bdcarto_table")
    @classmethod
    def validate_identifier(cls, value: str) -> str:
        if not _IDENTIFIER.match(value):
            raise ValueError(f"Invalid SQL identifier: {value!r}")
        return value

    @property
    def swissnames3d_qualified_table(self) -> str:
        return f"{self.db_schema}.{self.swissnames3d_table}"

    @property
    def ign_bdcarto_qualified_table(self) -> str:
        return f"{self.db_schema}.{self.ign_bdcarto_table}"
