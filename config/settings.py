"""Application configuration settings."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "AI Tender Management System"
    APP_VERSION: str = "1.0.0"
    DATABASE_URL: str = "sqlite:///./tender_management.db"
    SECRET_KEY: str = "change-this-to-a-secure-random-key-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # ── Actual Portal API Endpoints ─────────────────────────────────
    # GeM: No public API - scrapes the bid listing page
    GEM_PORTAL_URL: str = "https://bidplus.gem.gov.in/all-bids"

    # CPPP: Serves an HTML table of active tenders
    CPPP_PORTAL_URL: str = "https://eprocure.gov.in/cppp/latestactivetendersnew/cpppdata"

    # IREPS: Indian Railways - HTML tender listings
    IREPS_PORTAL_URL: str = "https://www.ireps.gov.in"

    # TED Europa: Real REST API (POST search endpoint, anonymous for published notices)
    TED_API_URL: str = "https://api.ted.europa.eu/v3/notices/search"

    # UNGM: Public tender listing page (no official REST API without registration)
    UNGM_URL: str = "https://www.ungm.org/Public/Notice"

    # World Bank: Real REST API for procurement notices
    WORLDBANK_API_URL: str = "https://search.worldbank.org/api/procnotices"

    # ADB: No public API - HTML listing page
    ADB_URL: str = "https://www.adb.org/projects/tenders"

    # data.gov.in: Open Government Data API (requires free API key)
    DATA_GOV_IN_API_KEY: str = ""
    DATA_GOV_IN_URL: str = "https://api.data.gov.in/resource"

    # Alert settings
    REMINDER_DAYS_BEFORE: int = 1
    ADMIN_EMAIL: str = ""

    class Config:
        env_file = ".env"


settings = Settings()
