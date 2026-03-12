"""Application configuration settings."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "AI Tender Management System"
    APP_VERSION: str = "1.0.0"
    DATABASE_URL: str = "sqlite:///./tender_management.db"
    SECRET_KEY: str = "change-this-to-a-secure-random-key-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # Tender portal APIs
    GEM_PORTAL_URL: str = "https://bidplus.gem.gov.in/all-bids"
    CPPP_PORTAL_URL: str = "https://eprocure.gov.in/cppp/latestactivetendersnew/cpppdata"
    IREPS_PORTAL_URL: str = "https://www.ireps.gov.in"
    TED_EUROPA_URL: str = "https://ted.europa.eu/api/v3.0"
    UNGM_URL: str = "https://www.ungm.org/Public/Notice"
    WORLDBANK_URL: str = "https://projects.worldbank.org/en/projects-operations/procurement"
    ADB_URL: str = "https://www.adb.org/projects/tenders"

    # Alert settings
    REMINDER_DAYS_BEFORE: int = 1
    ADMIN_EMAIL: str = ""

    class Config:
        env_file = ".env"


settings = Settings()
