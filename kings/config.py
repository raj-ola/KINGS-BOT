from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    kings_mode: str = "observe"
    binance_base_url: str = "https://fapi.binance.com"
    scan_interval_seconds: int = Field(default=3600, ge=300)
    kings_db_path: str = "/data/kings.sqlite3"
    kings_api_token: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    min_reward_risk: float = Field(default=1.8, ge=1.0)
    max_signal_age_hours: int = Field(default=12, ge=1)
    log_level: str = "INFO"

settings = Settings()
