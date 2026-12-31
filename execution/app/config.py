from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Required, with no default: the service must not start without a token.
    internal_token: SecretStr = Field(min_length=32)
    enable_docs: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
