from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    kings_mode: str = "observe"
    blofin_rest_base_url: str = "https://demo-trading-openapi.blofin.com"
    blofin_ws_url: str = "wss://demo-trading-openapi.blofin.com/ws/public"
    scan_interval_seconds: int = Field(default=3600, ge=300)
    kings_db_path: str = "/data/kings.sqlite3"
    kings_api_token: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_webhook_secret: str = ""
    telegram_updates_mode: Literal["polling", "webhook"] = "polling"
    blockmetric_api_key: str = ""
    blockmetric_api_key_file: str = ""
    blockmetric_enabled: bool = False
    blockmetric_allow_keyless: bool = False
    external_intelligence_max_age_seconds: int = Field(default=300, ge=30, le=3600)
    min_reward_risk: float = Field(default=1.8, ge=1.0)
    max_signal_age_hours: int = Field(default=12, ge=1)
    log_level: str = "INFO"
    peir_enabled: bool = False
    peir_base_url: str = ""
    peir_hmac_secret_file: str = ""
    peir_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    peir_max_retries: int = Field(default=2, ge=0, le=3)

    @model_validator(mode="after")
    def load_blockmetric_key_file(self):
        """Load the optional read-only key from a protected env-style file."""
        if self.blockmetric_api_key.strip() or not self.blockmetric_api_key_file.strip():
            return self
        try:
            contents = Path(self.blockmetric_api_key_file).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return self
        for line in contents.splitlines():
            name, separator, value = line.partition("=")
            if not separator or not name.strip().upper().endswith("_BLOCKMETRIC_API_KEY"):
                continue
            if value.strip():
                self.blockmetric_api_key = value.strip()
                break
        return self

settings = Settings()
