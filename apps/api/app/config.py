from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://me:me@localhost:5432/marketedge"
    cookie_secure: bool = True
    session_hours: int = 12
    trading_suspended: bool = False  # system-wide kill switch
    price_max_age_hours: int = 24
    # Encrypts two-step login secrets. Two-step login is unavailable while empty.
    secret_key: str = ""
    # Email is "not configured" while smtp_host is empty.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    web_url: str = "http://localhost:3000"
    # With email configured, accounts without an authenticator app get a code by email at sign-in.
    login_email_code: bool = True
    # ID and selfie collection. Leave off until you may lawfully collect them.
    kyc_enabled: bool = False
    real_mode_enabled: bool = False  # nothing real is connected; stays off until licences and providers exist
    # The assistant is "not configured" while anthropic_api_key is empty.
    anthropic_api_key: str = ""
    ai_model: str = "claude-haiku-5-5"
    ai_user_daily_limit: int = 30
    ai_total_daily_limit: int = 500


settings = Settings()
