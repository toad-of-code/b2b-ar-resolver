from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

class Settings(BaseSettings):
    DATABASE_URL: str
    RBI_REPO_RATE: float = 6.5
    RAZORPAY_WEBHOOK_SECRET: str = ""
    RAZORPAY_KEY_ID: str
    RAZORPAY_KEY_SECRET: str 
    # Allows loading from a .env file securely
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
