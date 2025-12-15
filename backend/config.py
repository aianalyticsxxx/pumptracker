from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # Database (SQLite for easy local setup)
    database_url: str = "sqlite+aiosqlite:///./pumptracker.db"

    # Solana RPC - use Helius free tier or public RPC
    solana_rpc: str = "https://api.mainnet-beta.solana.com"

    # Pump.fun websocket
    pumpfun_ws: str = "wss://pumpportal.fun/api/data"

    # Filtering thresholds
    min_holders: int = 100
    min_holders_for_tracking: int = 20

    # Worker intervals (seconds)
    volume_check_interval: int = 300  # 5 minutes
    community_rate_limit: float = 2.0  # seconds between requests
    prune_interval: int = 86400  # 24 hours

    # Data retention
    prune_after_days: int = 7

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # Nitter instances for Twitter scraping (rotate if one fails)
    nitter_instances: list[str] = [
        "https://nitter.net",
        "https://nitter.privacydev.net",
        "https://nitter.poast.org",
    ]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
