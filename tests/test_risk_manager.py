"""Tests for risk_manager module."""

import pytest
import json
import tempfile
from datetime import datetime, timezone, timedelta
from src.utils.risk_manager import RiskManager


class TestRiskManager:
    """Test risk management functionality."""

    def test_position_size_check_within_limit(self):
        """Test position size check passes when within limit."""
        rm = RiskManager(max_position_size_usd=1000)
        is_valid, msg = rm.check_position_size(500, "BTC")
        assert is_valid is True
        assert msg is None

    def test_position_size_check_exceeds_limit(self):
        """Test position size check fails when exceeding limit."""
        rm = RiskManager(max_position_size_usd=1000)
        is_valid, msg = rm.check_position_size(1500, "BTC")
        assert is_valid is False
        assert "exceeds limit" in msg

    def test_position_size_no_limit(self):
        """Test position size check passes when no limit set."""
        rm = RiskManager(max_position_size_usd=None)
        is_valid, msg = rm.check_position_size(10000, "BTC")
        assert is_valid is True
        assert msg is None

    def test_enforce_position_size_caps(self):
        """Test position size enforcement caps allocation."""
        rm = RiskManager(max_position_size_usd=1000)
        adjusted = rm.enforce_position_size(1500, "BTC")
        assert adjusted == 1000

    def test_enforce_position_size_no_change(self):
        """Test position size enforcement doesn't change valid allocation."""
        rm = RiskManager(max_position_size_usd=1000)
        adjusted = rm.enforce_position_size(500, "BTC")
        assert adjusted == 500

    def test_leverage_check_within_limit(self):
        """Test leverage check passes when within limit."""
        rm = RiskManager(max_leverage=5.0)
        is_valid, msg = rm.check_leverage(
            allocation_usd=1000,
            balance=500,
            existing_exposure=1000
        )
        # Total exposure: 1000 + 1000 = 2000, leverage = 2000/500 = 4x
        assert is_valid is True
        assert msg is None

    def test_leverage_check_exceeds_limit(self):
        """Test leverage check fails when exceeding limit."""
        rm = RiskManager(max_leverage=3.0)
        is_valid, msg = rm.check_leverage(
            allocation_usd=2000,
            balance=500,
            existing_exposure=1000
        )
        # Total exposure: 2000 + 1000 = 3000, leverage = 3000/500 = 6x
        assert is_valid is False
        assert "exceeds limit" in msg

    def test_leverage_check_no_balance(self):
        """Test leverage check fails with zero balance."""
        rm = RiskManager(max_leverage=5.0)
        is_valid, msg = rm.check_leverage(
            allocation_usd=1000,
            balance=0,
            existing_exposure=0
        )
        assert is_valid is False
        assert "No available balance" in msg

    def test_calculate_max_allocation(self):
        """Test max allocation calculation."""
        rm = RiskManager(max_leverage=5.0)
        max_alloc = rm.calculate_max_allocation(
            balance=1000,
            existing_exposure=2000
        )
        # Max total exposure = 1000 * 5 = 5000
        # Max new = 5000 - 2000 = 3000
        assert max_alloc == 3000

    def test_calculate_max_allocation_at_limit(self):
        """Test max allocation when already at leverage limit."""
        rm = RiskManager(max_leverage=5.0)
        max_alloc = rm.calculate_max_allocation(
            balance=1000,
            existing_exposure=5000
        )
        assert max_alloc == 0

    def test_daily_loss_limit_no_limit(self):
        """Test daily loss check passes when no limit set."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False) as f:
            rm = RiskManager(daily_loss_limit_usd=None, diary_path=f.name)
            is_ok, msg, loss = rm.check_daily_loss_limit()
            assert is_ok is True
            assert msg is None
            assert loss == 0.0

    def test_daily_loss_limit_within_limit(self):
        """Test daily loss check passes when under limit."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False) as f:
            # Write some trades with losses
            now = datetime.now(timezone.utc)
            f.write(json.dumps({
                "timestamp": now.isoformat(),
                "action": "close",
                "pnl": -50
            }) + "\n")
            f.flush()

            rm = RiskManager(daily_loss_limit_usd=100, diary_path=f.name)
            is_ok, msg, loss = rm.check_daily_loss_limit()
            assert is_ok is True
            assert msg is None
            assert loss == 50

    def test_daily_loss_limit_exceeded(self):
        """Test daily loss check fails when limit exceeded."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False) as f:
            # Write trades with losses exceeding limit
            now = datetime.now(timezone.utc)
            f.write(json.dumps({
                "timestamp": now.isoformat(),
                "action": "close",
                "pnl": -150
            }) + "\n")
            f.flush()

            rm = RiskManager(daily_loss_limit_usd=100, diary_path=f.name)
            is_ok, msg, loss = rm.check_daily_loss_limit()
            assert is_ok is False
            assert "Daily loss limit exceeded" in msg
            assert loss == 150

    def test_weekly_loss_limit(self):
        """Test weekly loss limit check."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False) as f:
            # Write trades from this week
            now = datetime.now(timezone.utc)
            f.write(json.dumps({
                "timestamp": now.isoformat(),
                "action": "close",
                "pnl": -200
            }) + "\n")
            # Write old trade from last month (should be ignored)
            old_time = now - timedelta(days=30)
            f.write(json.dumps({
                "timestamp": old_time.isoformat(),
                "action": "close",
                "pnl": -500
            }) + "\n")
            f.flush()

            rm = RiskManager(weekly_loss_limit_usd=250, diary_path=f.name)
            is_ok, msg, loss = rm.check_weekly_loss_limit()
            assert is_ok is True
            assert loss == 200  # Only counts this week's loss

    def test_get_risk_status(self):
        """Test risk status summary."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False) as f:
            rm = RiskManager(
                max_position_size_usd=1000,
                max_leverage=5.0,
                daily_loss_limit_usd=100,
                diary_path=f.name
            )

            status = rm.get_risk_status(balance=1000, existing_exposure=2000)

            assert status["current_leverage"] == 2.0
            assert status["max_leverage"] == 5.0
            assert status["leverage_utilization_pct"] == 40.0
            assert status["daily_loss_limit"] == 100
            assert status["max_position_size"] == 1000
            assert status["balance"] == 1000
            assert status["existing_exposure"] == 2000

    def test_check_all_limits(self):
        """Test checking all limits at once."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False) as f:
            rm = RiskManager(
                max_position_size_usd=500,
                max_leverage=3.0,
                daily_loss_limit_usd=100,
                diary_path=f.name
            )

            # Test with valid allocation
            all_ok, errors = rm.check_all_limits(
                allocation_usd=400,
                asset="BTC",
                balance=1000,
                existing_exposure=500
            )
            assert all_ok is True
            assert len(errors) == 0

            # Test with allocation exceeding position size limit
            all_ok, errors = rm.check_all_limits(
                allocation_usd=600,
                asset="BTC",
                balance=1000,
                existing_exposure=0
            )
            assert all_ok is False
            assert len(errors) > 0
            assert any("exceeds limit" in err for err in errors)
