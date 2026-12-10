from pathlib import Path
from typing import List
from dotenv import load_dotenv
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")


class Settings(BaseSettings):
    # Core Persistence & Queue
    DATABASE_URL: str
    REDIS_URL: str = "redis://localhost:6379/0"

    # CORS & Frontend Origins (comma-separated)
    FRONTEND_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Business / Compliance Rules
    RBI_REPO_RATE: float = 6.5

    # Demo & Safety Controls
    DEMO_MODE: bool = False
    MOCK_EXTERNAL_SERVICES: bool = False
    PUBLIC_DEMO_MODE: bool = False
    ENABLE_LIVE_LLM: bool = False
    ENABLE_REAL_WEBHOOKS: bool = True
    ENABLE_DEMO_RESET: bool = False
    DEMO_ADMIN_TOKEN: str = ""
    DEMO_RATE_LIMIT_PER_MIN: int = 30
    DEMO_MAX_INVOICES: int = 500
    DEMO_RETENTION_HOURS: int = 24

    # Razorpay Credentials (required unless MOCK_EXTERNAL_SERVICES or PUBLIC_DEMO_MODE is enabled)
    RAZORPAY_WEBHOOK_SECRET: str = ""
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""

    # Hugging Face Inference (optional, disabled by default unless ENABLE_LIVE_LLM=True)
    HUGGINGFACE_API_KEY: str = ""

    # Meta WhatsApp Cloud API (optional when mocked)
    META_ACCESS_TOKEN: str = ""
    META_PHONE_NUMBER_ID: str = ""
    META_VERIFY_TOKEN: str = ""
    META_APP_SECRET: str = ""
    META_TEMPLATE_CONFIG: str = ""

    # AWS SES Configuration (optional — graceful fallback to logging if not set)
    AWS_REGION: str = ""
    AWS_SES_SENDER_EMAIL: str = ""

    # Slack Webhook (optional — graceful fallback to logging if not set)
    SLACK_WEBHOOK_URL: str = ""

    # Twilio Configuration (optional — graceful fallback to logging if not set)
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_enabled_integrations(self) -> "Settings":
        if not self.REDIS_URL or not self.REDIS_URL.startswith(("redis://", "rediss://")):
            raise ValueError("REDIS_URL must be a valid redis:// or rediss:// URL.")

        if not self.should_mock_external:
            if not self.RAZORPAY_KEY_ID or not self.RAZORPAY_KEY_SECRET:
                raise ValueError(
                    "RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET are required when "
                    "MOCK_EXTERNAL_SERVICES and PUBLIC_DEMO_MODE are disabled."
                )

        if self.ENABLE_LIVE_LLM and not self.DEMO_MODE and not self.PUBLIC_DEMO_MODE:
            if not self.HUGGINGFACE_API_KEY:
                raise ValueError("HUGGINGFACE_API_KEY is required when ENABLE_LIVE_LLM is enabled.")

        if self.ENABLE_DEMO_RESET and self.PUBLIC_DEMO_MODE and not self.DEMO_ADMIN_TOKEN:
            raise ValueError("DEMO_ADMIN_TOKEN is required when ENABLE_DEMO_RESET is enabled in PUBLIC_DEMO_MODE.")

        return self

    @property
    def allowed_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.FRONTEND_ORIGINS.split(",") if o.strip()]
        return origins or ["http://localhost:3000"]

    @property
    def should_mock_external(self) -> bool:
        return self.MOCK_EXTERNAL_SERVICES or self.PUBLIC_DEMO_MODE

    @property
    def webhooks_enabled(self) -> bool:
        return self.ENABLE_REAL_WEBHOOKS and not self.PUBLIC_DEMO_MODE


settings = Settings()
