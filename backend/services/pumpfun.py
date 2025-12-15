import asyncio
import json
import logging
from typing import Callable, Optional
from datetime import datetime
import websockets
from websockets.exceptions import ConnectionClosed

logger = logging.getLogger(__name__)


class PumpFunClient:
    """
    WebSocket client for pump.fun real-time data.
    Monitors new token creations and bonding (graduation) events.
    """

    def __init__(self, ws_url: str):
        self.ws_url = ws_url
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self.running = False
        self.on_new_token: Optional[Callable] = None
        self.on_token_bonded: Optional[Callable] = None
        self.reconnect_delay = 5

    async def connect(self):
        """Establish websocket connection"""
        try:
            self.ws = await websockets.connect(
                self.ws_url,
                ping_interval=30,
                ping_timeout=10
            )
            logger.info("Connected to pump.fun websocket")

            # Subscribe to events
            await self._subscribe()
            return True
        except Exception as e:
            logger.error(f"Failed to connect to pump.fun: {e}")
            return False

    async def _subscribe(self):
        """Subscribe to token events"""
        if not self.ws:
            return

        # Subscribe to new token creations
        subscribe_msg = {
            "method": "subscribeNewToken"
        }
        await self.ws.send(json.dumps(subscribe_msg))
        logger.info("Subscribed to new token events")

    async def start(self):
        """Start listening for events"""
        self.running = True

        while self.running:
            try:
                if not self.ws or self.ws.closed:
                    success = await self.connect()
                    if not success:
                        await asyncio.sleep(self.reconnect_delay)
                        continue

                message = await self.ws.recv()
                await self._handle_message(message)

            except ConnectionClosed:
                logger.warning("WebSocket connection closed, reconnecting...")
                await asyncio.sleep(self.reconnect_delay)
            except Exception as e:
                logger.error(f"Error in websocket loop: {e}")
                await asyncio.sleep(self.reconnect_delay)

    async def _handle_message(self, message: str):
        """Process incoming websocket message"""
        try:
            data = json.loads(message)

            # Handle different message types
            if "mint" in data:
                # New token event
                token_data = self._parse_token_data(data)
                if token_data and self.on_new_token:
                    await self.on_new_token(token_data)

            elif data.get("txType") == "complete" or data.get("complete"):
                # Token bonded/graduated event
                if self.on_token_bonded:
                    await self.on_token_bonded(data)

        except json.JSONDecodeError:
            logger.warning(f"Invalid JSON received: {message[:100]}")
        except Exception as e:
            logger.error(f"Error handling message: {e}")

    def _parse_token_data(self, data: dict) -> Optional[dict]:
        """Parse token data from websocket message"""
        try:
            # Market cap in USD (marketCapSol * SOL price, or use usdMarketCap if available)
            market_cap_sol = data.get("marketCapSol", 0) or 0
            # Rough estimate: 1 SOL ~ $200 (adjust as needed or fetch real price)
            market_cap_usd = data.get("usdMarketCap", market_cap_sol * 200)

            return {
                "mint_address": data.get("mint"),
                "name": data.get("name"),
                "symbol": data.get("symbol"),
                "description": data.get("description", ""),
                "image_url": data.get("image_uri") or data.get("uri"),
                "market_cap": market_cap_usd,
                "extra_data": {
                    "twitter": data.get("twitter"),
                    "telegram": data.get("telegram"),
                    "website": data.get("website"),
                    "creator": data.get("traderPublicKey"),
                    "initial_buy": data.get("initialBuy"),
                    "market_cap_sol": market_cap_sol,
                    "raw": data
                },
                "created_at": datetime.utcnow()
            }
        except Exception as e:
            logger.error(f"Error parsing token data: {e}")
            return None

    async def stop(self):
        """Stop the client"""
        self.running = False
        if self.ws:
            await self.ws.close()
            logger.info("Pump.fun websocket closed")


class PumpFunAPI:
    """HTTP client for pump.fun API calls"""

    def __init__(self):
        self.base_url = "https://frontend-api.pump.fun"
        self.client_url = "https://client-api-2-74b1891ee9f9.herokuapp.com"

    async def get_token_info(self, mint: str) -> Optional[dict]:
        """Get detailed token info from API"""
        import httpx

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.base_url}/coins/{mint}",
                    timeout=10.0
                )
                if response.status_code == 200:
                    return response.json()
        except Exception as e:
            logger.error(f"Error fetching token info: {e}")
        return None

    async def check_if_bonded(self, mint: str) -> bool:
        """Check if token has graduated to Raydium"""
        info = await self.get_token_info(mint)
        if info:
            return info.get("complete", False) or info.get("raydium_pool") is not None
        return False

    async def get_coins_list(
        self,
        offset: int = 0,
        limit: int = 50,
        sort: str = "market_cap",
        order: str = "DESC",
        include_nsfw: bool = False
    ) -> list[dict]:
        """
        Fetch list of coins from pump.fun API.

        Args:
            offset: Pagination offset
            limit: Number of results (max ~200)
            sort: Sort field (market_cap, created_timestamp, last_trade_timestamp)
            order: ASC or DESC
            include_nsfw: Include NSFW tokens
        """
        import httpx

        try:
            async with httpx.AsyncClient() as client:
                # Try the main API endpoint
                response = await client.get(
                    f"{self.base_url}/coins",
                    params={
                        "offset": offset,
                        "limit": limit,
                        "sort": sort,
                        "order": order,
                        "includeNsfw": str(include_nsfw).lower()
                    },
                    timeout=30.0,
                    headers={
                        "Accept": "application/json",
                        "Origin": "https://pump.fun",
                        "Referer": "https://pump.fun/"
                    }
                )
                if response.status_code == 200:
                    data = response.json()
                    # Handle both list and dict responses
                    if isinstance(data, list):
                        return data
                    elif isinstance(data, dict) and "coins" in data:
                        return data["coins"]
                    return []
                else:
                    logger.warning(f"API returned status {response.status_code}")
        except Exception as e:
            logger.error(f"Error fetching coins list: {e}")
        return []

    async def get_coins_by_market_cap(
        self,
        min_market_cap: float = 0,
        max_results: int = 500
    ) -> list[dict]:
        """
        Fetch coins sorted by market cap, filtering by minimum market cap.
        Paginates through results until we have enough or hit the threshold.
        """
        import httpx
        from datetime import timedelta

        all_coins = []
        offset = 0
        batch_size = 50

        # Headers to mimic browser request
        headers = {
            "Accept": "application/json",
            "Accept-Language": "en-US,en;q=0.9",
            "Origin": "https://pump.fun",
            "Referer": "https://pump.fun/",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }

        try:
            async with httpx.AsyncClient() as client:
                while len(all_coins) < max_results:
                    response = await client.get(
                        f"{self.base_url}/coins",
                        params={
                            "offset": offset,
                            "limit": batch_size,
                            "sort": "market_cap",
                            "order": "DESC",
                            "includeNsfw": "false"
                        },
                        timeout=30.0,
                        headers=headers
                    )

                    if response.status_code != 200:
                        logger.warning(f"API returned status {response.status_code}")
                        break

                    data = response.json()
                    coins = data if isinstance(data, list) else data.get("coins", [])

                    if not coins:
                        break

                    for coin in coins:
                        mcap = coin.get("usd_market_cap") or coin.get("market_cap", 0)
                        if mcap and mcap >= min_market_cap:
                            all_coins.append(coin)
                        elif mcap and mcap < min_market_cap:
                            # Since sorted by market cap DESC, we can stop
                            return all_coins

                    offset += batch_size
                    # Small delay to avoid rate limiting
                    await asyncio.sleep(0.5)

        except Exception as e:
            logger.error(f"Error fetching coins by market cap: {e}")

        return all_coins

    async def get_graduated_coins(self, limit: int = 100) -> list[dict]:
        """Fetch coins that have graduated to Raydium"""
        import httpx

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.base_url}/coins/king-of-the-hill",
                    params={"limit": limit},
                    timeout=30.0,
                    headers={
                        "Accept": "application/json",
                        "Origin": "https://pump.fun",
                        "Referer": "https://pump.fun/"
                    }
                )
                if response.status_code == 200:
                    return response.json()
        except Exception as e:
            logger.error(f"Error fetching graduated coins: {e}")
        return []

    def parse_api_token(self, data: dict) -> Optional[dict]:
        """Parse token data from API response into our format"""
        try:
            mint = data.get("mint")
            if not mint:
                return None

            # Get market cap - API may provide it in different fields
            market_cap_usd = data.get("usd_market_cap") or 0
            market_cap_sol = data.get("market_cap") or 0

            # If only SOL market cap, convert (rough estimate)
            if not market_cap_usd and market_cap_sol:
                market_cap_usd = market_cap_sol * 200

            # Parse created timestamp
            created_ts = data.get("created_timestamp")
            if created_ts:
                created_at = datetime.fromtimestamp(created_ts / 1000 if created_ts > 1e12 else created_ts)
            else:
                created_at = datetime.utcnow()

            # Check if bonded/completed
            is_bonded = data.get("complete", False) or data.get("raydium_pool") is not None

            return {
                "mint_address": mint,
                "name": data.get("name"),
                "symbol": data.get("symbol"),
                "description": data.get("description", ""),
                "image_url": data.get("image_uri") or data.get("uri") or data.get("image"),
                "market_cap": market_cap_usd,
                "is_bonded": is_bonded,
                "bonded_at": datetime.utcnow() if is_bonded else None,
                "extra_data": {
                    "twitter": data.get("twitter"),
                    "telegram": data.get("telegram"),
                    "website": data.get("website"),
                    "creator": data.get("creator"),
                    "market_cap_sol": market_cap_sol,
                    "virtual_sol_reserves": data.get("virtual_sol_reserves"),
                    "virtual_token_reserves": data.get("virtual_token_reserves"),
                },
                "created_at": created_at
            }
        except Exception as e:
            logger.error(f"Error parsing API token data: {e}")
            return None
