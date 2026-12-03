"""Runtime configuration, loaded from environment / .env."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    serpapi_key: str = os.getenv("SERPAPI_KEY", "")
    # Mock mode is on automatically when there is no SerpApi key.
    mock_flights: bool = _bool("MOCK_FLIGHTS") or _bool("DEMO_MODE") or not os.getenv("SERPAPI_KEY")
    # Scripted run through the real tools — no LLM call. Implies mock flights.
    demo_mode: bool = _bool("DEMO_MODE")
    model: str =os.getenv("AGENT_MODEL", "sonnet")
    default_origin: str = os.getenv("DEFAULT_ORIGIN", "TLV")
    currency: str = os.getenv("CURRENCY", "ILS")
    max_searches_per_request: int = int(os.getenv("MAX_SEARCHES_PER_REQUEST", "8"))
    max_parallel_searches: int = int(os.getenv("MAX_PARALLEL_SEARCHES", "4"))
    cache_ttl_seconds: int = int(os.getenv("CACHE_TTL_SECONDS", "600"))
    max_turns: int = int(os.getenv("AGENT_MAX_TURNS", "12"))
    max_budget_usd: float = float(os.getenv("AGENT_MAX_BUDGET_USD", "0.5"))
    log_dir: Path = BACKEND_DIR / "logs"


settings = Settings()
