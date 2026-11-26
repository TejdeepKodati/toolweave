from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent


def _is_dir_writable(path: Path) -> bool:
    """Return True if path exists (or can be created) and accepts file writes."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def resolve_db_path() -> Path:
    """Resolve SQLite database path with Vercel ephemeral /tmp fallback."""
    explicit = os.environ.get("TOOLWEAVE_DB_PATH", "").strip()
    if explicit:
        target = Path(explicit)
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
        return Path("/tmp/toolweave.db")

    local_data_dir = ROOT_DIR / "data"
    if _is_dir_writable(local_data_dir):
        return local_data_dir / "toolweave.db"

    return Path(tempfile.gettempdir()) / "toolweave.db"


@dataclass(frozen=True)
class RuntimeSettings:
    db_path: Path
    openai_api_key: str
    gemini_api_key: str
    default_provider: str
    default_model: str
    default_base_url: str

    @property
    def has_env_llm_key(self) -> bool:
        return bool(self.openai_api_key or self.gemini_api_key)

    @property
    def default_runtime_label(self) -> str:
        if self.openai_api_key:
            return f"Live LLM Provider (openai:{self.default_model})"
        if self.gemini_api_key:
            return f"Live LLM Provider (gemini:{self.default_model})"
        return "Local Deterministic Planner"


def get_settings() -> RuntimeSettings:
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    provider = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if not provider:
        provider = "gemini" if (gemini_key and not openai_key) else "openai"

    default_model = os.environ.get("LLM_MODEL", "").strip()
    if not default_model:
        default_model = "gemini-2.0-flash" if provider == "gemini" else "gpt-4o-mini"

    default_base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    return RuntimeSettings(
        db_path=resolve_db_path(),
        openai_api_key=openai_key,
        gemini_api_key=gemini_key,
        default_provider=provider,
        default_model=default_model,
        default_base_url=default_base_url,
    )
