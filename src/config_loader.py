import os
import logging
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class ConfigValidationError(Exception):
    """Raised when configuration validation fails."""
    pass


def _get_env(name: str, default: str | None = None, required: bool = False) -> str | None:
    value = os.getenv(name, default)
    if required and (value is None or value == ""):
        raise ConfigValidationError(f"Missing required environment variable: {name}")
    return value


def _validate_config(config: dict) -> None:
    """Validate configuration and fail fast if invalid."""
    errors = []

    # Required API keys
    if not config.get("taapi_api_key"):
        errors.append("TAAPI_API_KEY is required")
    if not config.get("openrouter_api_key"):
        errors.append("OPENROUTER_API_KEY is required")

    # Wallet validation: at least one method required
    has_private_key = bool(config.get("hyperliquid_private_key"))
    has_mnemonic = bool(config.get("mnemonic"))
    if not has_private_key and not has_mnemonic:
        errors.append("Either HYPERLIQUID_PRIVATE_KEY/LIGHTER_PRIVATE_KEY or MNEMONIC must be provided")

    # Validate network if provided
    network = config.get("hyperliquid_network", "").lower()
    if network and network not in ["mainnet", "testnet"]:
        errors.append(f"HYPERLIQUID_NETWORK must be 'mainnet' or 'testnet', got: {network}")

    # Validate API port
    try:
        port = int(config.get("api_port", "3000"))
        if port < 1 or port > 65535:
            errors.append(f"API_PORT must be between 1 and 65535, got: {port}")
    except (ValueError, TypeError):
        errors.append(f"API_PORT must be a valid integer, got: {config.get('api_port')}")

    # Validate interval format if provided
    interval = config.get("interval")
    if interval:
        if not (interval.endswith('m') or interval.endswith('h') or interval.endswith('d')):
            errors.append(f"INTERVAL must end with 'm', 'h', or 'd', got: {interval}")
        try:
            value = int(interval[:-1])
            if value <= 0:
                errors.append(f"INTERVAL value must be positive, got: {interval}")
        except (ValueError, IndexError):
            errors.append(f"INTERVAL format invalid, expected format like '5m', '1h', got: {interval}")

    # Validate sanitize model
    sanitize_model = config.get("sanitize_model")
    if sanitize_model and not isinstance(sanitize_model, str):
        errors.append(f"SANITIZE_MODEL must be a string, got: {type(sanitize_model)}")

    # Risk limit validation
    try:
        max_position_size = config.get("max_position_size_usd")
        if max_position_size is not None:
            max_position_size = float(max_position_size)
            if max_position_size <= 0:
                errors.append(f"MAX_POSITION_SIZE_USD must be positive, got: {max_position_size}")
    except (ValueError, TypeError):
        errors.append(f"MAX_POSITION_SIZE_USD must be a valid number, got: {config.get('max_position_size_usd')}")

    try:
        max_leverage = config.get("max_leverage")
        if max_leverage is not None:
            max_leverage = float(max_leverage)
            if max_leverage <= 0 or max_leverage > 50:
                errors.append(f"MAX_LEVERAGE must be between 0 and 50, got: {max_leverage}")
    except (ValueError, TypeError):
        errors.append(f"MAX_LEVERAGE must be a valid number, got: {config.get('max_leverage')}")

    try:
        daily_loss_limit = config.get("daily_loss_limit_usd")
        if daily_loss_limit is not None:
            daily_loss_limit = float(daily_loss_limit)
            if daily_loss_limit <= 0:
                errors.append(f"DAILY_LOSS_LIMIT_USD must be positive, got: {daily_loss_limit}")
    except (ValueError, TypeError):
        errors.append(f"DAILY_LOSS_LIMIT_USD must be a valid number, got: {config.get('daily_loss_limit_usd')}")

    if errors:
        error_msg = "Configuration validation failed:\n" + "\n".join(f"  - {err}" for err in errors)
        raise ConfigValidationError(error_msg)

    logger.info("Configuration validated successfully")


CONFIG = {
    "taapi_api_key": _get_env("TAAPI_API_KEY", required=True),
    "hyperliquid_private_key": _get_env("HYPERLIQUID_PRIVATE_KEY") or _get_env("LIGHTER_PRIVATE_KEY"),
    "mnemonic": _get_env("MNEMONIC"),
    # Hyperliquid network/base URL overrides
    "hyperliquid_base_url": _get_env("HYPERLIQUID_BASE_URL"),
    "hyperliquid_network": _get_env("HYPERLIQUID_NETWORK", "mainnet"),
    # LLM via OpenRouter
    "openrouter_api_key": _get_env("OPENROUTER_API_KEY", required=True),
    "openrouter_base_url": _get_env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
    "openrouter_referer": _get_env("OPENROUTER_REFERER"),
    "openrouter_app_title": _get_env("OPENROUTER_APP_TITLE", "trading-agent"),
    "llm_model": _get_env("LLM_MODEL", "x-ai/grok-4"),
    "sanitize_model": _get_env("SANITIZE_MODEL", "openai/gpt-5"),
    # Runtime controls via env
    "assets": _get_env("ASSETS"),  # e.g., "BTC ETH SOL" or "BTC,ETH,SOL"
    "interval": _get_env("INTERVAL"),  # e.g., "5m", "1h"
    # API server
    "api_host": _get_env("API_HOST", "0.0.0.0"),
    "api_port": _get_env("APP_PORT") or _get_env("API_PORT") or "3000",
    # Risk management limits
    "max_position_size_usd": _get_env("MAX_POSITION_SIZE_USD"),  # Per-asset max position size
    "max_leverage": _get_env("MAX_LEVERAGE", "5"),  # Maximum leverage allowed
    "daily_loss_limit_usd": _get_env("DAILY_LOSS_LIMIT_USD"),  # Daily loss limit (optional)
    "weekly_loss_limit_usd": _get_env("WEEKLY_LOSS_LIMIT_USD"),  # Weekly loss limit (optional)
}

# Validate configuration on module load
_validate_config(CONFIG)
