import os
from typing import Any
from dotenv import load_dotenv

load_dotenv()

def _get_env(name: str, default: str | None = None, required: bool = False) -> str | None:
    """
    Get environment variable with optional default and required validation.

    Args:
        name: Environment variable name
        default: Default value if not set
        required: Whether the variable is required

    Returns:
        The environment variable value or default

    Raises:
        RuntimeError: If required variable is missing
    """
    value = os.getenv(name, default)
    if required and (value is None or value == ""):
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value

def _validate_config(config: dict[str, Any]) -> None:
    """
    Validate configuration values for common issues.

    Args:
        config: Configuration dictionary

    Raises:
        ValueError: If configuration is invalid
    """
    # Validate network
    if config["hyperliquid_network"] not in ("mainnet", "testnet"):
        raise ValueError(f"Invalid HYPERLIQUID_NETWORK: {config['hyperliquid_network']}. Must be 'mainnet' or 'testnet'")

    # Ensure either private key or mnemonic is provided
    if not config["hyperliquid_private_key"] and not config["mnemonic"]:
        raise ValueError("Either HYPERLIQUID_PRIVATE_KEY/LIGHTER_PRIVATE_KEY or MNEMONIC must be provided")

    # Validate interval format if provided
    interval = config.get("interval")
    if interval:
        if not any(interval.endswith(suffix) for suffix in ('m', 'h', 'd')):
            raise ValueError(f"Invalid INTERVAL format: {interval}. Must end with 'm', 'h', or 'd'")

CONFIG: dict[str, Any] = {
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
    "sanitize_model": _get_env("SANITIZE_MODEL", "openai/gpt-4o-mini"),
    # Runtime controls via env
    "assets": _get_env("ASSETS"),  # e.g., "BTC ETH SOL" or "BTC,ETH,SOL"
    "interval": _get_env("INTERVAL"),  # e.g., "5m", "1h"
    # API server
    "api_host": _get_env("API_HOST", "0.0.0.0"),
    "api_port": _get_env("APP_PORT") or _get_env("API_PORT") or "3000",
}

# Validate configuration on load
_validate_config(CONFIG)
