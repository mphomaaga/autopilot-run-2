"""Settings read once from environment variables (docs/architecture.md)."""

import os


class ConfigError(RuntimeError):
    """A required setting is missing or invalid."""


def _jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET", "").strip()
    if not secret:
        raise ConfigError(
            "JWT_SECRET is not set. Set it in the environment or in .env "
            "(for example: openssl rand -hex 32) and start the app again."
        )
    return secret


def _jwt_expires_minutes() -> int:
    raw = os.environ.get("JWT_EXPIRES_MINUTES", "").strip()
    if not raw:
        return 480
    try:
        minutes = int(raw)
    except ValueError:
        raise ConfigError(f"JWT_EXPIRES_MINUTES must be a whole number, got {raw!r}.") from None
    if minutes <= 0:
        raise ConfigError(f"JWT_EXPIRES_MINUTES must be greater than 0, got {minutes}.")
    return minutes


JWT_SECRET: str = _jwt_secret()
JWT_EXPIRES_MINUTES: int = _jwt_expires_minutes()
JWT_ALGORITHM = "HS256"
