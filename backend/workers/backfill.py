import asyncio
import logging
from datetime import datetime, timedelta

from ..services.pumpfun import PumpFunAPI
from ..database.connection import Database

logger = logging.getLogger(__name__)


class BackfillWorker:
    """
    Worker to backfill historical token data from pump.fun API.
    Fetches tokens with high market cap that may have been missed.
    Uses browser-based fetching to bypass Cloudflare protection.
    """

    def __init__(
        self,
        db: Database,
        pumpfun_api: PumpFunAPI,
        min_market_cap: float = 68999,
        max_tokens: int = 500,
        use_browser: bool = True
    ):
        self.db = db
        self.pumpfun_api = pumpfun_api
        self.min_market_cap = min_market_cap
        self.max_tokens = max_tokens
        self._running = False
        self.use_browser = use_browser
        self._browser_fetcher = None

    async def _get_browser_fetcher(self):
        """Get or create browser fetcher instance."""
        if self._browser_fetcher is None:
            from ..services.browser_fetcher import BrowserFetcher
            self._browser_fetcher = BrowserFetcher()
            await self._browser_fetcher.start()
        return self._browser_fetcher

    async def run_backfill(self) -> dict:
        """
        Run a single backfill operation.
        Returns stats about what was fetched/added.
        """
        stats = {
            "fetched": 0,
            "new_tokens": 0,
            "updated_tokens": 0,
            "errors": 0
        }

        logger.info(f"Starting backfill: min_mcap=${self.min_market_cap}, max_tokens={self.max_tokens}, use_browser={self.use_browser}")

        try:
            # Fetch tokens with high market cap
            if self.use_browser:
                # Use browser to bypass Cloudflare
                browser = await self._get_browser_fetcher()
                coins = await browser.get_coins_by_market_cap(
                    min_market_cap=self.min_market_cap,
                    max_results=self.max_tokens
                )
            else:
                # Try direct API (may fail due to Cloudflare)
                coins = await self.pumpfun_api.get_coins_by_market_cap(
                    min_market_cap=self.min_market_cap,
                    max_results=self.max_tokens
                )

            stats["fetched"] = len(coins)
            logger.info(f"Fetched {len(coins)} tokens from pump.fun")

            for coin in coins:
                try:
                    # Parse the token data
                    token_data = self.pumpfun_api.parse_api_token(coin)
                    if not token_data:
                        continue

                    mint = token_data["mint_address"]

                    # Check if token already exists
                    existing = await self.db.get_token_by_mint(mint)

                    if existing:
                        # Update market cap if it's higher
                        if token_data["market_cap"] > (existing.market_cap or 0):
                            await self.db.update_token(
                                mint,
                                market_cap=token_data["market_cap"],
                                is_bonded=token_data.get("is_bonded", existing.is_bonded)
                            )
                            stats["updated_tokens"] += 1
                    else:
                        # Create new token
                        await self.db.create_token(**token_data)
                        stats["new_tokens"] += 1
                        logger.debug(f"Added new token: {token_data.get('symbol')} (${token_data.get('market_cap', 0):.0f})")

                    # Small delay to avoid overwhelming the database
                    await asyncio.sleep(0.1)

                except Exception as e:
                    logger.warning(f"Error processing token: {e}")
                    stats["errors"] += 1

        except Exception as e:
            logger.error(f"Backfill error: {e}")
            stats["errors"] += 1

        logger.info(
            f"Backfill complete: fetched={stats['fetched']}, "
            f"new={stats['new_tokens']}, updated={stats['updated_tokens']}, "
            f"errors={stats['errors']}"
        )
        return stats

    async def start_periodic(self, interval: int = 3600):
        """
        Start periodic backfill (default: every hour).
        """
        self._running = True
        logger.info(f"Starting periodic backfill (interval: {interval}s)")

        # Run immediately on start
        await self.run_backfill()

        while self._running:
            await asyncio.sleep(interval)
            if self._running:
                await self.run_backfill()

    async def stop(self):
        """Stop the periodic backfill"""
        self._running = False
        if self._browser_fetcher:
            await self._browser_fetcher.stop()
            self._browser_fetcher = None
        logger.info("Backfill worker stopped")
