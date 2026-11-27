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


settings = Settings()
