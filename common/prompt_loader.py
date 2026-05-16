from functools import lru_cache
from pathlib import Path
from typing import Any


PROMPTS_DIR = Path(__file__).resolve().parents[1] / "agents" / "prompts"


@lru_cache(maxsize=None)
def load_prompt_template(name: str) -> str:
    path = PROMPTS_DIR / str(name or "").strip()
    return path.read_text(encoding="utf-8")


def render_prompt(name: str, **kwargs: Any) -> str:
    normalized = {key: ("" if value is None else value) for key, value in kwargs.items()}
    return load_prompt_template(name).format(**normalized)
