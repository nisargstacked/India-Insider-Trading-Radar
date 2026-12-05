from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/insider_radar_v2.sqlite3")
    dalalos_api_key: str = os.getenv("DALALOS_API_KEY", "").strip()


settings = Settings()
