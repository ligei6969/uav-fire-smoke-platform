"""Environment configuration; construction performs no network access."""

import os
import math
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    spring_url: str = "http://127.0.0.1:8080"
    internal_token: str = field(default="", repr=False)
    provider: str = "rules"
    request_timeout: float = 10.0
    max_response_bytes: int = 8_000_000
    max_tool_calls: int = 8
    cache_ttl: float = 600.0

    def __post_init__(self):
        url = urlsplit(self.spring_url)
        if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
            raise ValueError("FIRE_AGENT_SPRING_URL must be an HTTP(S) URL without credentials")
        if self.request_timeout <= 0 or self.max_response_bytes < 1024 or self.max_tool_calls < 1:
            raise ValueError("Agent limits must be positive")
        if self.provider not in ("rules", "mock", "openai-compatible", "anthropic", "local"):
            raise ValueError("Unsupported FIRE_AGENT_PROVIDER")
        if not math.isfinite(self.cache_ttl) or self.cache_ttl < 0:
            raise ValueError("FIRE_AGENT_CACHE_TTL must be finite and nonnegative")

    @classmethod
    def from_env(cls):
        return cls(
            spring_url=os.getenv("FIRE_AGENT_SPRING_URL", "http://127.0.0.1:8080").rstrip("/"),
            internal_token=os.getenv("FIRE_AGENT_INTERNAL_TOKEN", ""),
            provider=os.getenv("FIRE_AGENT_PROVIDER", "rules"),
            request_timeout=float(os.getenv("FIRE_AGENT_HTTP_TIMEOUT", "10")),
            max_response_bytes=int(os.getenv("FIRE_AGENT_MAX_RESPONSE_BYTES", "8000000")),
            max_tool_calls=int(os.getenv("FIRE_AGENT_MAX_TOOL_CALLS", "8")),
            cache_ttl=float(os.getenv("FIRE_AGENT_CACHE_TTL", "600")),
        )
