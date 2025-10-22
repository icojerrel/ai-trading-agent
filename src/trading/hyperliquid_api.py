import asyncio
import logging
import aiohttp
from typing import Any, Callable
from src.config_loader import CONFIG
from hyperliquid.exchange import Exchange
from hyperliquid.info import Info
from hyperliquid.utils import constants  # For MAINNET/TESTNET
from eth_account import Account
from websocket._exceptions import WebSocketConnectionClosedException
import socket
import time

class HyperliquidAPI:
    """
    API client for Hyperliquid decentralized exchange.

    Handles order placement, position management, and market data retrieval
    with automatic retry logic and connection recovery.
    """
    def __init__(self):
        """
        Initialize Hyperliquid API client.

        Sets up wallet from private key or mnemonic, configures network,
        and initializes exchange and info clients.

        Raises:
            ValueError: If neither private key nor mnemonic is provided
        """
        if "hyperliquid_private_key" in CONFIG and CONFIG["hyperliquid_private_key"]:
            self.wallet = Account.from_key(CONFIG["hyperliquid_private_key"])
        elif "mnemonic" in CONFIG and CONFIG["mnemonic"]:
            self.wallet = Account.from_mnemonic(CONFIG["mnemonic"])
        else:
            raise ValueError("Either HYPERLIQUID_PRIVATE_KEY/LIGHTER_PRIVATE_KEY or MNEMONIC must be provided")

        # Choose base URL: allow override via env-config; fallback to network selection
        network = (CONFIG.get("hyperliquid_network") or "mainnet").lower()
        base_url = CONFIG.get("hyperliquid_base_url")
        if not base_url:
            if network == "testnet":
                base_url = getattr(constants, "TESTNET_API_URL", constants.MAINNET_API_URL)
            else:
                base_url = constants.MAINNET_API_URL
        self.base_url = base_url
        self._meta_cache: list[dict[str, Any]] | None = None
        self._build_clients()
        logging.info(f"Initialized Hyperliquid API on {network} at {self.base_url}")

    def _build_clients(self) -> None:
        """Build exchange and info clients."""
        self.info = Info(self.base_url)
        self.exchange = Exchange(self.wallet, self.base_url)

    def _reset_clients(self) -> None:
        """
        Reset clients after connection issues.

        Attempts to re-instantiate exchange and info clients,
        logging warnings on success or errors on failure.
        """
        try:
            self._build_clients()
            logging.warning("Hyperliquid clients re-instantiated after connection issue")
        except Exception as e:
            logging.error(f"Failed to reset Hyperliquid clients: {e}")

    async def _retry(
        self,
        fn: Callable[..., Any],
        *args: Any,
        max_attempts: int = 3,
        backoff_base: float = 0.5,
        reset_on_fail: bool = True,
        to_thread: bool = True,
        **kwargs: Any
    ) -> Any:
        """
        Execute function with exponential backoff retry logic.

        Args:
            fn: Function to execute
            *args: Positional arguments for fn
            max_attempts: Maximum retry attempts
            backoff_base: Base backoff time in seconds
            reset_on_fail: Whether to reset clients on connection failures
            to_thread: Whether to execute in thread pool
            **kwargs: Keyword arguments for fn

        Returns:
            Function result

        Raises:
            Exception: Last encountered exception if all retries fail
        """
        last_err: Exception | None = None
        for attempt in range(max_attempts):
            try:
                if to_thread:
                    return await asyncio.to_thread(fn, *args, **kwargs)
                return await fn(*args, **kwargs)
            except (WebSocketConnectionClosedException, aiohttp.ClientError, ConnectionError, TimeoutError, socket.timeout) as e:
                last_err = e
                logging.warning(f"HL call failed (attempt {attempt + 1}/{max_attempts}): {e}")
                if reset_on_fail:
                    self._reset_clients()
                await asyncio.sleep(backoff_base * (2 ** attempt))
                continue
            except Exception as e:
                # Unknown errors: don't spin forever, but allow a quick reset once
                last_err = e
                logging.warning(f"HL call unexpected error (attempt {attempt + 1}/{max_attempts}): {e}")
                if reset_on_fail and attempt == 0:
                    self._reset_clients()
                    await asyncio.sleep(backoff_base)
                    continue
                break
        raise last_err if last_err else RuntimeError("Hyperliquid retry: unknown error")

    def round_size(self, asset: str, amount: float) -> float:
        """
        Round amount to asset's szDecimals precision to avoid float_to_wire errors.

        Args:
            asset: Asset symbol
            amount: Order size to round

        Returns:
            Rounded size value
        """
        meta = self._meta_cache[0] if self._meta_cache else None
        if meta:
            universe = meta.get("universe", [])
            asset_info = next((u for u in universe if u.get("name") == asset), None)
            if asset_info:
                decimals = asset_info.get("szDecimals", 8)
                return round(amount, decimals)
        return round(amount, 8)

    def _validate_order_params(self, asset: str, amount: float, price: float | None = None) -> None:
        """
        Validate order parameters.

        Args:
            asset: Asset symbol
            amount: Order size
            price: Order price (optional)

        Raises:
            ValueError: If parameters are invalid
        """
        if not asset or not isinstance(asset, str):
            raise ValueError(f"Invalid asset: {asset}")
        if amount <= 0:
            raise ValueError(f"Invalid amount: {amount}. Must be positive")
        if price is not None and price <= 0:
            raise ValueError(f"Invalid price: {price}. Must be positive")

    async def place_buy_order(self, asset: str, amount: float, slippage: float = 0.01) -> dict[str, Any]:
        """
        Place a market buy order.

        Args:
            asset: Asset symbol
            amount: Order size
            slippage: Maximum slippage tolerance (default: 0.01 = 1%)

        Returns:
            Order result dictionary

        Raises:
            ValueError: If parameters are invalid
        """
        self._validate_order_params(asset, amount)
        amount = self.round_size(asset, amount)
        logging.info(f"Placing BUY order: {asset} amount={amount} slippage={slippage}")
        return await self._retry(lambda: self.exchange.market_open(asset, True, amount, None, slippage))

    async def place_sell_order(self, asset: str, amount: float, slippage: float = 0.01) -> dict[str, Any]:
        """
        Place a market sell order.

        Args:
            asset: Asset symbol
            amount: Order size
            slippage: Maximum slippage tolerance (default: 0.01 = 1%)

        Returns:
            Order result dictionary

        Raises:
            ValueError: If parameters are invalid
        """
        self._validate_order_params(asset, amount)
        amount = self.round_size(asset, amount)
        logging.info(f"Placing SELL order: {asset} amount={amount} slippage={slippage}")
        return await self._retry(lambda: self.exchange.market_open(asset, False, amount, None, slippage))

    async def place_take_profit(self, asset: str, is_buy: bool, amount: float, tp_price: float) -> dict[str, Any]:
        """
        Place a take-profit trigger order.

        Args:
            asset: Asset symbol
            is_buy: Whether the original position was a buy
            amount: Order size
            tp_price: Take-profit trigger price

        Returns:
            Order result dictionary

        Raises:
            ValueError: If parameters are invalid
        """
        self._validate_order_params(asset, amount, tp_price)
        amount = self.round_size(asset, amount)
        order_type = {"trigger": {"triggerPx": tp_price, "isMarket": True, "tpsl": "tp"}}
        logging.info(f"Placing TP order: {asset} amount={amount} trigger={tp_price}")
        return await self._retry(lambda: self.exchange.order(asset, not is_buy, amount, tp_price, order_type, True))

    async def place_stop_loss(self, asset: str, is_buy: bool, amount: float, sl_price: float) -> dict[str, Any]:
        """
        Place a stop-loss trigger order.

        Args:
            asset: Asset symbol
            is_buy: Whether the original position was a buy
            amount: Order size
            sl_price: Stop-loss trigger price

        Returns:
            Order result dictionary

        Raises:
            ValueError: If parameters are invalid
        """
        self._validate_order_params(asset, amount, sl_price)
        amount = self.round_size(asset, amount)
        order_type = {"trigger": {"triggerPx": sl_price, "isMarket": True, "tpsl": "sl"}}
        logging.info(f"Placing SL order: {asset} amount={amount} trigger={sl_price}")
        return await self._retry(lambda: self.exchange.order(asset, not is_buy, amount, sl_price, order_type, True))

    async def cancel_order(self, asset: str, oid: int) -> dict[str, Any]:
        """
        Cancel a specific order.

        Args:
            asset: Asset symbol
            oid: Order ID

        Returns:
            Cancellation result
        """
        logging.info(f"Cancelling order: {asset} oid={oid}")
        return await self._retry(lambda: self.exchange.cancel(asset, oid))

    async def cancel_all_orders(self, asset: str) -> dict[str, Any]:
        """
        Cancel all open orders for an asset.

        Args:
            asset: Asset symbol

        Returns:
            Dictionary with status and cancelled_count
        """
        try:
            open_orders = await self._retry(lambda: self.info.frontend_open_orders(self.wallet.address))
            for order in open_orders:
                if order.get("coin") == asset:
                    oid = order.get("oid")
                    if oid:
                        await self.cancel_order(asset, oid)
            return {"status": "ok", "cancelled_count": len([o for o in open_orders if o.get("coin") == asset])}
        except Exception as e:
            logging.error(f"Cancel all orders error for {asset}: {e}")
            return {"status": "error", "message": str(e)}

    async def get_open_orders(self) -> list[dict[str, Any]]:
        """
        Get all open orders for this wallet.

        Returns:
            List of open order dictionaries
        """
        try:
            orders = await self._retry(lambda: self.info.frontend_open_orders(self.wallet.address))
            # Normalize trigger price if present in orderType
            for o in orders:
                try:
                    ot = o.get("orderType")
                    if isinstance(ot, dict) and "trigger" in ot:
                        trig = ot.get("trigger") or {}
                        if "triggerPx" in trig:
                            o["triggerPx"] = float(trig["triggerPx"])
                except Exception:
                    continue
            return orders
        except Exception as e:
            logging.error(f"Get open orders error: {e}")
            return []

    async def get_recent_fills(self, limit: int = 50) -> list[dict[str, Any]]:
        """
        Get recent fills/trades for this wallet.

        Args:
            limit: Maximum number of fills to return

        Returns:
            List of fill dictionaries
        """
        try:
            # Some SDK versions expose user_fills; fall back gracefully if absent
            if hasattr(self.info, 'user_fills'):
                fills = await self._retry(lambda: self.info.user_fills(self.wallet.address))
            elif hasattr(self.info, 'fills'):
                fills = await self._retry(lambda: self.info.fills(self.wallet.address))
            else:
                return []
            if isinstance(fills, list):
                return fills[-limit:]
            return []
        except Exception as e:
            logging.error(f"Get recent fills error: {e}")
            return []

    def extract_oids(self, order_result: dict[str, Any]) -> list[int]:
        """
        Extract order IDs from order result.

        Args:
            order_result: Order placement result dictionary

        Returns:
            List of extracted order IDs
        """
        oids: list[int] = []
        try:
            statuses = order_result["response"]["data"]["statuses"]
            for st in statuses:
                if "resting" in st and "oid" in st["resting"]:
                    oids.append(st["resting"]["oid"])
                if "filled" in st and "oid" in st["filled"]:
                    oids.append(st["filled"]["oid"])
        except Exception:
            pass
        return oids

    async def get_user_state(self) -> dict[str, Any]:
        """
        Get current user state including positions and balance.

        Returns:
            Dictionary with 'balance' and 'positions' keys
        """
        state = await self._retry(lambda: self.info.user_state(self.wallet.address))
        positions = state.get("assetPositions", [])
        for pos_wrap in positions:
            pos = pos_wrap["position"]
            entry_px = float(pos.get("entryPx", 0) or 0)
            size = float(pos.get("szi", 0) or 0)
            side = "long" if size > 0 else "short"
            current_px = await self.get_current_price(pos["coin"]) if entry_px and size else 0.0
            pnl = (current_px - entry_px) * abs(size) if side == "long" else (entry_px - current_px) * abs(size)
            pos["pnl"] = pnl
        balance = float(state.get("withdrawable", 0.0))
        return {"balance": balance, "positions": [p["position"] for p in positions]}

    async def get_current_price(self, asset: str) -> float:
        """
        Get current mid price for an asset.

        Args:
            asset: Asset symbol

        Returns:
            Current price
        """
        mids = await self._retry(lambda: self.info.all_mids())
        return float(mids.get(asset, 0.0))

    async def get_meta_and_ctxs(self) -> list[dict[str, Any]]:
        """
        Cache meta and asset contexts to avoid repeated calls.

        Returns:
            List containing [meta, asset_ctxs]
        """
        if not self._meta_cache:
            response = await self._retry(lambda: self.info.meta_and_asset_ctxs())
            self._meta_cache = response
        return self._meta_cache

    async def get_open_interest(self, asset: str) -> float | None:
        """
        Get open interest for an asset.

        Args:
            asset: Asset symbol

        Returns:
            Open interest value or None if unavailable
        """
        try:
            data = await self.get_meta_and_ctxs()
            if isinstance(data, list) and len(data) >= 2:
                meta, asset_ctxs = data[0], data[1]
                universe = meta.get("universe", [])
                asset_idx = next((i for i, u in enumerate(universe) if u.get("name") == asset), None)
                if asset_idx is not None and asset_idx < len(asset_ctxs):
                    oi = asset_ctxs[asset_idx].get("openInterest")
                    return round(float(oi), 2) if oi else None
            return None
        except Exception as e:
            logging.error(f"OI fetch error for {asset}: {e}")
            return None

    async def get_funding_rate(self, asset: str) -> float | None:
        """
        Get funding rate for an asset.

        Args:
            asset: Asset symbol

        Returns:
            Funding rate or None if unavailable
        """
        try:
            data = await self.get_meta_and_ctxs()
            if isinstance(data, list) and len(data) >= 2:
                meta, asset_ctxs = data[0], data[1]
                universe = meta.get("universe", [])
                asset_idx = next((i for i, u in enumerate(universe) if u.get("name") == asset), None)
                if asset_idx is not None and asset_idx < len(asset_ctxs):
                    funding = asset_ctxs[asset_idx].get("funding")
                    return round(float(funding), 8) if funding else None
            return None
        except Exception as e:
            logging.error(f"Funding fetch error for {asset}: {e}")
            return None
