from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Required, with no default: the service must not start without a token.
    internal_token: SecretStr = Field(min_length=32)
    enable_docs: bool = False
    # The only website that may show previews in a frame.
    app_origin: str = Field(default="http://localhost:5173", pattern=r"^https?://[\w.:-]+$")
    # The host that browsers use for previews. Internal endpoints do not exist there.
    public_host: str = ""
    # Where the test browser finds this service, and where the browser waits for work.
    own_url: str = "http://127.0.0.1:8100"
    tester_port: int = 8200


@lru_cache
def get_settings() -> Settings:
    return Settings()
