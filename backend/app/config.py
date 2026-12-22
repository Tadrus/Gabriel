"""Application settings and module constants.

Settings are loaded from environment / ``.env`` via pydantic-settings.
``DATABASE_URL`` may be supplied by the environment (the test suite sets it
before importing app modules so the engine is built against the test cluster).
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres@127.0.0.1:5432/gabriel"
    public_base_url: str = "http://localhost:5174"
    cors_origins: str = "http://localhost:5174"
    app_secret: str = "dev-insecure-secret-change-me"
    uploads_dir: str = "uploads"
    worker_enabled: bool = True
    worker_poll_seconds: float = 2.0
    worker_sweep_seconds: float = 60.0
    on_base_url: str = "http://localhost:5055"
    on_token: str = ""
    on_timeout_seconds: float = 30.0
    pesan_notebook_id: str = "notebook:4fv3sxrdd1u5g9e3sf2r"
    pesan_allowlist: str = ""
    deepinfra_api_key: str = ""
    deepinfra_base_url: str = "https://api.deepinfra.com/v1/openai"
    deepinfra_inference_url: str = "https://api.deepinfra.com/v1/inference"
    llm_text_model: str = "deepseek-ai/DeepSeek-V4-Flash-0731"
    llm_vision_model: str = "deepseek-ai/DeepSeek-V4-Flash-Vision-Exp"
    embed_model: str = "Qwen/Qwen3-Embedding-8B"
    rerank_model: str = "Qwen/Qwen3-Reranker-8B"
    llm_timeout_seconds: float = 60.0
    session_ttl_days: int = 7
    magic_link_ttl_minutes: int = 15
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = "tadrus.ai@gmail.com"
    smtp_password: str = ""
    mail_from: str = "Tadrus AI <tadrus.ai@gmail.com>"
    ipaymu_va: str = ""
    ipaymu_api_key: str = ""
    ipaymu_base_url: str = "https://sandbox.ipaymu.com/api/v2"
    context_limit_tokens: int = 250000
    condense_trigger_tokens: int = 125000
    condense_tail_tokens: int = 25000
    max_tool_rounds: int = 5

    @property
    def allowlist(self) -> dict[str, str]:
        """source_id -> kitab name, parsed from ``pesan_allowlist``.

        Empty setting -> empty dict (fail closed: no kitab search results).
        """
        result: dict[str, str] = {}
        for entry in self.pesan_allowlist.split(","):
            entry = entry.strip()
            if not entry:
                continue
            if "=" in entry:
                source_id, name = entry.split("=", 1)
                result[source_id.strip()] = name.strip()
        return result

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Module constants
# ---------------------------------------------------------------------------
USD_IDR_RATE = 18500
TZ_NAME = "Asia/Jakarta"
EVAL_MAX_CHARS = 60000
EXTRACT_MAX_CHARS = 60000
MAX_ATTACH_BYTES = 5 * 1024 * 1024
MAX_CHAT_IMAGES = 4
MAX_MESSAGE_CHARS = 100000
MEMORY_LIMITS = {"user": 1500, "notes": 2000}
PLAN_WEEKLY_IDR = {"anon": 75, "free": 750, "basic": 3000, "plus": 7500}
PLAN_ROLLOVER_MAX_IDR = {"anon": 0, "free": 0, "basic": 6000, "plus": 15000}
SUBSCRIPTION_PRICE_IDR = {"basic": 25000, "plus": 49000}
DONATION_MIN_IDR = 1000
DONATION_MAX_IDR = 5000000
PRICES_USD_PER_1M = {
    "text": {"in": 0.06, "cached": 0.015, "out": 0.18},
    "vision": {"in": 0.44, "cached": 0.014, "out": 1.32},
    "embed": 0.01,
    "rerank": 0.05,
}
IMAGE_TOKEN_ESTIMATE = 1100
KITAB_CANDIDATES = 20
KITAB_TOP = 8
RERANK_CANDIDATES = 40
RERANK_TOP = 20
PROMPT_VERSION = "gabriel-v1"
PLEDGE_TEXT = (
    "Perjanjian Penggunaan Penghasilan. 100% penghasilan yang diterima Tadrus AI "
    "dari Gabriel — dari langganan maupun donasi — digunakan untuk: (1) membantu "
    "orang-orang yang membutuhkan, anak yatim, orang miskin, dan duafa, yang "
    "disalurkan langsung oleh pendiri Tadrus AI sebagai sedekah; dan (2) "
    "pengembangan produk Gabriel. Tadrus AI tidak mengambil bagian keuntungan dari "
    "penghasilan Gabriel. Rincian penyaluran dilaporkan melalui email kepada para "
    "donatur; ringkasan angkanya ditampilkan di halaman publik."
)
IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
DOC_MIMES = {
    "text/plain",
    "text/markdown",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
EVAL_UPLOAD_EXTS = {".txt", ".md", ".docx", ".pdf", ".jpg", ".jpeg", ".png", ".webp"}
LOCALES = ("id", "en", "zh", "ar")