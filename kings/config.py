from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    kings_mode: str = "observe"
    bybit_base_url: str = "https://api.bybit.com"
    bybit_ws_url: str = "wss://stream.bybit.com/v5/public/linear"
    bybit_demo_api_url: str = "https://api-demo.bybit.com"
    bybit_demo_credentials_file: str = ""
    bybit_demo_account_type: str = "UNIFIED"
    scan_interval_seconds: int = Field(default=3600, ge=300)
    kings_db_path: str = "/data/kings.sqlite3"
    kings_api_token: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_webhook_secret: str = ""
    telegram_updates_mode: Literal["polling", "webhook"] = "polling"
    blockmetric_api_key: str = ""
    blockmetric_enabled: bool = False
    blockmetric_allow_keyless: bool = False
    bingx_enabled: bool = False
    external_intelligence_max_age_seconds: int = Field(default=300, ge=30, le=3600)
    funding_extreme_threshold: float = Field(default=0.0005, gt=0, le=0.01)
    min_reward_risk: float = Field(default=1.8, ge=1.0)
    max_signal_age_hours: int = Field(default=12, ge=1)
    log_level: str = "INFO"
    peir_enabled: bool = False
    peir_base_url: str = ""
    peir_hmac_secret_file: str = ""
    peir_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    peir_max_retries: int = Field(default=2, ge=0, le=3)

settings = Settings()
