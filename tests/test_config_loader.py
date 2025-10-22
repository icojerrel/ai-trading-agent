"""
Unit tests for configuration loader.
"""
import pytest
import os
from unittest.mock import patch


class TestConfigLoader:
    """Test configuration loading and validation."""

    def test_validate_config_invalid_network(self):
        """Test that invalid network values are rejected."""
        from src.config_loader import _validate_config

        config = {
            "hyperliquid_network": "invalid_network",
            "hyperliquid_private_key": "test_key",
            "mnemonic": None,
            "interval": None,
        }

        with pytest.raises(ValueError, match="Invalid HYPERLIQUID_NETWORK"):
            _validate_config(config)

    def test_validate_config_missing_credentials(self):
        """Test that missing credentials are rejected."""
        from src.config_loader import _validate_config

        config = {
            "hyperliquid_network": "mainnet",
            "hyperliquid_private_key": None,
            "mnemonic": None,
            "interval": None,
        }

        with pytest.raises(ValueError, match="Either HYPERLIQUID_PRIVATE_KEY"):
            _validate_config(config)

    def test_validate_config_invalid_interval(self):
        """Test that invalid interval formats are rejected."""
        from src.config_loader import _validate_config

        config = {
            "hyperliquid_network": "mainnet",
            "hyperliquid_private_key": "test_key",
            "mnemonic": None,
            "interval": "invalid",
        }

        with pytest.raises(ValueError, match="Invalid INTERVAL format"):
            _validate_config(config)

    def test_validate_config_valid_intervals(self):
        """Test that valid interval formats are accepted."""
        from src.config_loader import _validate_config

        valid_intervals = ["5m", "1h", "4h", "1d"]

        for interval in valid_intervals:
            config = {
                "hyperliquid_network": "mainnet",
                "hyperliquid_private_key": "test_key",
                "mnemonic": None,
                "interval": interval,
            }
            # Should not raise
            _validate_config(config)

    def test_get_env_required_missing(self):
        """Test that missing required env vars raise error."""
        from src.config_loader import _get_env

        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(RuntimeError, match="Missing required environment variable"):
                _get_env("NONEXISTENT_VAR", required=True)

    def test_get_env_with_default(self):
        """Test that default values work."""
        from src.config_loader import _get_env

        with patch.dict(os.environ, {}, clear=True):
            result = _get_env("NONEXISTENT_VAR", default="default_value")
            assert result == "default_value"
