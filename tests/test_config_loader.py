"""Tests for config_loader module."""

import pytest
import os
from unittest.mock import patch
from src.config_loader import _get_env, _validate_config, ConfigValidationError


class TestConfigLoader:
    """Test configuration loading and validation."""

    def test_get_env_with_default(self):
        """Test getting env var with default value."""
        with patch.dict(os.environ, {}, clear=True):
            value = _get_env("NONEXISTENT", default="default_value")
            assert value == "default_value"

    def test_get_env_required_missing(self):
        """Test that required env var raises error when missing."""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ConfigValidationError, match="Missing required environment variable"):
                _get_env("REQUIRED_VAR", required=True)

    def test_get_env_required_exists(self):
        """Test that required env var returns value when exists."""
        with patch.dict(os.environ, {"REQUIRED_VAR": "test_value"}):
            value = _get_env("REQUIRED_VAR", required=True)
            assert value == "test_value"

    def test_validate_config_missing_api_keys(self):
        """Test validation fails when API keys are missing."""
        config = {
            "taapi_api_key": None,
            "openrouter_api_key": None,
            "hyperliquid_private_key": "0x123",
        }
        with pytest.raises(ConfigValidationError, match="TAAPI_API_KEY is required"):
            _validate_config(config)

    def test_validate_config_missing_wallet(self):
        """Test validation fails when no wallet method provided."""
        config = {
            "taapi_api_key": "key1",
            "openrouter_api_key": "key2",
            "hyperliquid_private_key": None,
            "mnemonic": None,
        }
        with pytest.raises(ConfigValidationError, match="HYPERLIQUID_PRIVATE_KEY"):
            _validate_config(config)

    def test_validate_config_invalid_network(self):
        """Test validation fails with invalid network."""
        config = {
            "taapi_api_key": "key1",
            "openrouter_api_key": "key2",
            "hyperliquid_private_key": "0x123",
            "hyperliquid_network": "invalid_network",
        }
        with pytest.raises(ConfigValidationError, match="must be 'mainnet' or 'testnet'"):
            _validate_config(config)

    def test_validate_config_invalid_port(self):
        """Test validation fails with invalid port."""
        config = {
            "taapi_api_key": "key1",
            "openrouter_api_key": "key2",
            "hyperliquid_private_key": "0x123",
            "api_port": "99999",
        }
        with pytest.raises(ConfigValidationError, match="API_PORT must be between"):
            _validate_config(config)

    def test_validate_config_invalid_interval(self):
        """Test validation fails with invalid interval format."""
        config = {
            "taapi_api_key": "key1",
            "openrouter_api_key": "key2",
            "hyperliquid_private_key": "0x123",
            "interval": "invalid",
        }
        with pytest.raises(ConfigValidationError, match="INTERVAL must end with"):
            _validate_config(config)

    def test_validate_config_invalid_leverage(self):
        """Test validation fails with invalid leverage."""
        config = {
            "taapi_api_key": "key1",
            "openrouter_api_key": "key2",
            "hyperliquid_private_key": "0x123",
            "max_leverage": "100",
        }
        with pytest.raises(ConfigValidationError, match="MAX_LEVERAGE must be between"):
            _validate_config(config)

    def test_validate_config_valid(self):
        """Test validation passes with valid config."""
        config = {
            "taapi_api_key": "key1",
            "openrouter_api_key": "key2",
            "hyperliquid_private_key": "0x123",
            "hyperliquid_network": "mainnet",
            "api_port": "3000",
            "interval": "1h",
            "max_leverage": "5",
        }
        # Should not raise
        _validate_config(config)
