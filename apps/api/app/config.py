from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://me:me@localhost:5432/marketedge"
    cookie_secure: bool = True
    session_hours: int = 12
    trading_suspended: bool = False  # system-wide kill switch
    price_max_age_hours: int = 24


settings = Settings()
