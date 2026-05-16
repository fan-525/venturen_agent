import json
import os
import time
from typing import Any, Dict, Optional, Tuple

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter

load_dotenv()


_HTTP_SESSION: Optional[requests.Session] = None


def _get_http_session() -> requests.Session:
    global _HTTP_SESSION
    if _HTTP_SESSION is not None:
        return _HTTP_SESSION
    pool_raw = _clean_env_value(os.getenv("DEEPSEEK_POOL_MAXSIZE", "64"))
    try:
        pool_size = int(pool_raw)
    except Exception:
        pool_size = 64
    pool_size = max(8, min(pool_size, 256))
    session = requests.Session()
    adapter = HTTPAdapter(pool_connections=pool_size, pool_maxsize=pool_size, max_retries=0)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    _HTTP_SESSION = session
    return _HTTP_SESSION


def _clean_env_value(value: str) -> str:
    text = (value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        text = text[1:-1].strip()
    return text


def _resolve_api_key() -> str:
    key = _clean_env_value(os.getenv("DEEPSEEK_API_KEY", ""))
    if not key:
        key = _clean_env_value(os.getenv("OPENAI_API_KEY", ""))
    return key


def _resolve_model() -> str:
    value = _clean_env_value(os.getenv("DEEPSEEK_MODEL", "deepseek-chat"))
    return value or "deepseek-chat"


def _resolve_base_url() -> str:
    value = _clean_env_value(os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
    return value or "https://api.deepseek.com"


def _resolve_timeout(default_value: int = 180) -> int:
    raw = _clean_env_value(os.getenv("DEEPSEEK_TIMEOUT", str(default_value)))
    cap_raw = _clean_env_value(os.getenv("DEEPSEEK_TIMEOUT_CAP", "600"))
    try:
        timeout = int(raw)
    except Exception:
        timeout = default_value
    try:
        cap = int(cap_raw)
    except Exception:
        cap = 300
    cap = max(3, cap)
    return max(3, min(timeout, cap))


def _extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < 0 or end <= start:
        return None
    try:
        parsed = json.loads(text[start:end + 1])
    except Exception:
        return None
    return parsed if isinstance(parsed, dict) else None


def deepseek_generate(
    prompt: str,
    model: str = "",
    timeout: int = 0,
    system_prompt: str = "",
    response_format: Optional[Dict[str, Any]] = None,
    max_tokens: int = 0,
    temperature: float = 0.2,
    retries: int = 0,
) -> Tuple[Optional[str], str]:
    api_key = _resolve_api_key()
    if not api_key or api_key == "your_deepseek_api_key":
        return None, "DEEPSEEK_API_KEY未配置"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    messages = []
    if system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt.strip()})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": model or _resolve_model(),
        "messages": messages,
        "temperature": max(0.0, min(float(temperature), 1.5)),
        "stream": False,
    }
    if isinstance(response_format, dict) and response_format:
        payload["response_format"] = response_format
    if max_tokens and max_tokens > 0:
        payload["max_tokens"] = max(128, min(int(max_tokens), 8192))
    else:
        max_tokens_raw = _clean_env_value(os.getenv("DEEPSEEK_MAX_TOKENS", "0"))
        try:
            env_max_tokens = int(max_tokens_raw)
        except Exception:
            env_max_tokens = 0
        if env_max_tokens > 0:
            payload["max_tokens"] = max(128, min(env_max_tokens, 8192))

    effective_timeout = timeout if timeout and timeout > 0 else _resolve_timeout(180)
    effective_timeout = max(5, min(effective_timeout, 600))
    connect_timeout_raw = _clean_env_value(os.getenv("DEEPSEEK_CONNECT_TIMEOUT", "15"))
    try:
        connect_timeout = int(connect_timeout_raw)
    except Exception:
        connect_timeout = 10
    connect_timeout = max(3, min(connect_timeout, 30))
    retry_raw = _clean_env_value(os.getenv("DEEPSEEK_RETRY", "5"))
    try:
        retry_count = int(retries) if int(retries) > 0 else int(retry_raw)
    except Exception:
        retry_count = 2
    retry_count = max(1, min(retry_count, 5))
    fast_timeout_raw = _clean_env_value(os.getenv("DEEPSEEK_FAST_TIMEOUT", "60"))
    try:
        fast_timeout = int(fast_timeout_raw)
    except Exception:
        fast_timeout = 25
    fast_timeout = max(8, min(fast_timeout, effective_timeout))
    strategy = _clean_env_value(os.getenv("DEEPSEEK_TIMEOUT_STRATEGY", "adaptive")).lower()

    errors = []
    session = _get_http_session()
    for idx in range(retry_count):
        if strategy == "adaptive":
            read_timeout = min(effective_timeout, fast_timeout * (2 ** idx))
        else:
            read_timeout = effective_timeout
        try:
            response = session.post(
                f"{_resolve_base_url().rstrip('/')}/chat/completions",
                json=payload,
                headers=headers,
                timeout=(connect_timeout, read_timeout)
            )
            response.raise_for_status()
            data = response.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            if not isinstance(content, str):
                return None, "DeepSeek返回内容不是字符串"
            return content, ""
        except Exception as exc:
            errors.append(f"attempt={idx + 1} timeout={read_timeout}s: {exc}")
            if idx < retry_count - 1:
                time.sleep(min(2 ** idx, 3))
    return None, " | ".join(errors)


def deepseek_generate_json(prompt: str, model: str = "", timeout: int = 0, system_prompt: str = "") -> Tuple[Optional[Dict[str, Any]], str]:
    content, err = deepseek_generate(
        prompt=prompt,
        model=model,
        timeout=timeout,
        system_prompt=system_prompt,
        response_format={"type": "json_object"}
    )
    if content is None:
        return None, err
    parsed = _extract_json_object(content)
    if parsed is None:
        return None, "DeepSeek返回内容中未解析到合法JSON对象"
    return parsed, ""
