from typing import Optional

import os

PORT_MIN = 8110
PORT_MAX = 8119
DEFAULT_API_PORT = 8110


def parse_api_port(value: object) -> int:
    raw = str(value or "").strip()
    if not raw:
        return DEFAULT_API_PORT
    try:
        port = int(raw)
    except Exception as exc:
        raise ValueError(
            f"API_PORT 必须是整数，且范围限制为 {PORT_MIN}-{PORT_MAX}。当前值: {raw}"
        ) from exc
    if not (PORT_MIN <= port <= PORT_MAX):
        raise ValueError(
            f"API_PORT 超出允许范围，当前值: {port}，允许范围: {PORT_MIN}-{PORT_MAX}"
        )
    return port


def get_api_port(strict: bool = False) -> int:
    raw = os.getenv("API_PORT", str(DEFAULT_API_PORT))
    try:
        return parse_api_port(raw)
    except ValueError:
        if strict:
            raise
        return DEFAULT_API_PORT


def get_api_base_url(host: Optional[str] = None, strict: bool = False) -> str:
    resolved_host = str(host or os.getenv("API_HOST", "localhost")).strip() or "localhost"
    if resolved_host in {"0.0.0.0", "::"}:
        resolved_host = "localhost"
    return f"http://{resolved_host}:{get_api_port(strict=strict)}"
