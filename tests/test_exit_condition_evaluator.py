"""Tests for exit_condition_evaluator module."""

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock
from src.utils.exit_condition_evaluator import ExitConditionEvaluator


class TestExitConditionEvaluator:
    """Test exit condition evaluation."""

    @pytest.fixture
    def mock_taapi(self):
        """Create mock TAAPI client."""
        mock = MagicMock()
        mock.fetch_value = MagicMock(return_value=50000)
        mock.get_indicators = MagicMock(return_value={
            "macd": {"valueMACD": -10, "valueMADSignal": 5}
        })
        return mock

    @pytest.fixture
    def mock_hyperliquid(self):
        """Create mock Hyperliquid API."""
        mock = MagicMock()
        mock.get_current_price = AsyncMock(return_value=60000)
        return mock

    @pytest.fixture
    def evaluator(self, mock_taapi, mock_hyperliquid):
        """Create exit condition evaluator with mocks."""
        return ExitConditionEvaluator(mock_taapi, mock_hyperliquid)

    async def test_empty_exit_plan(self, evaluator):
        """Test that empty exit plan returns False."""
        trade = {"asset": "BTC", "exit_plan": ""}
        result = await evaluator.evaluate(trade)
        assert result is False

    async def test_no_exit_plan(self, evaluator):
        """Test that missing exit plan returns False."""
        trade = {"asset": "BTC"}
        result = await evaluator.evaluate(trade)
        assert result is False

    async def test_cooldown_active(self, evaluator):
        """Test that active cooldown prevents exit."""
        future_time = datetime.now(timezone.utc) + timedelta(hours=1)
        trade = {
            "asset": "BTC",
            "exit_plan": f"cooldown until {future_time.isoformat()}"
        }
        result = await evaluator.evaluate(trade)
        assert result is False

    async def test_cooldown_expired(self, evaluator):
        """Test that expired cooldown allows other conditions to be checked."""
        past_time = datetime.now(timezone.utc) - timedelta(hours=1)
        trade = {
            "asset": "BTC",
            "exit_plan": f"cooldown until {past_time.isoformat()}, close above 55000"
        }
        # Current price is 60000 from mock
        result = await evaluator.evaluate(trade)
        assert result is True

    async def test_price_above_condition_met(self, evaluator):
        """Test price above condition when met."""
        trade = {
            "asset": "BTC",
            "exit_plan": "close above 50000"
        }
        # Current price is 60000 from mock
        result = await evaluator.evaluate(trade)
        assert result is True

    async def test_price_above_condition_not_met(self, evaluator):
        """Test price above condition when not met."""
        trade = {
            "asset": "BTC",
            "exit_plan": "close above 70000"
        }
        # Current price is 60000 from mock
        result = await evaluator.evaluate(trade)
        assert result is False

    async def test_price_below_condition_met(self, evaluator):
        """Test price below condition when met."""
        trade = {
            "asset": "BTC",
            "exit_plan": "price below 70000"
        }
        # Current price is 60000 from mock
        result = await evaluator.evaluate(trade)
        assert result is True

    async def test_price_below_condition_not_met(self, evaluator):
        """Test price below condition when not met."""
        trade = {
            "asset": "BTC",
            "exit_plan": "price below 50000"
        }
        # Current price is 60000 from mock
        result = await evaluator.evaluate(trade)
        assert result is False

    async def test_ema_above_condition_met(self, evaluator, mock_taapi):
        """Test EMA above condition when met."""
        mock_taapi.fetch_value.return_value = 50000  # EMA50 = 50000
        trade = {
            "asset": "BTC",
            "exit_plan": "close above ema50"
        }
        # Current price is 60000 from mock
        result = await evaluator.evaluate(trade)
        assert result is True

    async def test_ema_above_condition_not_met(self, evaluator, mock_taapi):
        """Test EMA above condition when not met."""
        mock_taapi.fetch_value.return_value = 70000  # EMA50 = 70000
        trade = {
            "asset": "BTC",
            "exit_plan": "close above ema50"
        }
        # Current price is 60000 from mock
        result = await evaluator.evaluate(trade)
        assert result is False

    async def test_macd_below_condition_met(self, evaluator, mock_taapi):
        """Test MACD below condition when met."""
        mock_taapi.get_indicators.return_value = {
            "macd": {"valueMACD": -20}
        }
        trade = {
            "asset": "BTC",
            "exit_plan": "macd below -10"
        }
        result = await evaluator.evaluate(trade)
        assert result is True

    async def test_macd_below_condition_not_met(self, evaluator, mock_taapi):
        """Test MACD below condition when not met."""
        mock_taapi.get_indicators.return_value = {
            "macd": {"valueMACD": 5}
        }
        trade = {
            "asset": "BTC",
            "exit_plan": "macd below -10"
        }
        result = await evaluator.evaluate(trade)
        assert result is False

    async def test_rsi_above_condition_met(self, evaluator, mock_taapi):
        """Test RSI above condition when met."""
        mock_taapi.fetch_value.return_value = 75  # RSI = 75
        trade = {
            "asset": "BTC",
            "exit_plan": "rsi above 70"
        }
        result = await evaluator.evaluate(trade)
        assert result is True

    async def test_rsi_below_condition_met(self, evaluator, mock_taapi):
        """Test RSI below condition when met."""
        mock_taapi.fetch_value.return_value = 25  # RSI = 25
        trade = {
            "asset": "BTC",
            "exit_plan": "rsi below 30"
        }
        result = await evaluator.evaluate(trade)
        assert result is True

    async def test_time_condition_hold_duration_met(self, evaluator):
        """Test time-based hold duration condition when met."""
        opened_time = datetime.now(timezone.utc) - timedelta(hours=25)
        trade = {
            "asset": "BTC",
            "exit_plan": "hold for 24 hours",
            "opened_at": opened_time.isoformat()
        }
        result = await evaluator.evaluate(trade)
        assert result is True

    async def test_time_condition_hold_duration_not_met(self, evaluator):
        """Test time-based hold duration condition when not met."""
        opened_time = datetime.now(timezone.utc) - timedelta(hours=12)
        trade = {
            "asset": "BTC",
            "exit_plan": "hold for 24 hours",
            "opened_at": opened_time.isoformat()
        }
        result = await evaluator.evaluate(trade)
        assert result is False

    async def test_time_condition_exit_after_met(self, evaluator):
        """Test exit after timestamp condition when met."""
        past_time = datetime.now(timezone.utc) - timedelta(hours=1)
        trade = {
            "asset": "BTC",
            "exit_plan": f"exit after {past_time.isoformat()}"
        }
        result = await evaluator.evaluate(trade)
        assert result is True

    async def test_time_condition_exit_after_not_met(self, evaluator):
        """Test exit after timestamp condition when not met."""
        future_time = datetime.now(timezone.utc) + timedelta(hours=1)
        trade = {
            "asset": "BTC",
            "exit_plan": f"exit after {future_time.isoformat()}"
        }
        result = await evaluator.evaluate(trade)
        assert result is False

    async def test_missing_asset(self, evaluator):
        """Test that missing asset returns False."""
        trade = {
            "exit_plan": "close above 50000"
        }
        result = await evaluator.evaluate(trade)
        assert result is False
