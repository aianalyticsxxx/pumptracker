"""
Browser-based fetcher for pump.fun API using Playwright.
Bypasses Cloudflare protection by running a real browser and
intercepting API responses from the main site.
"""
import asyncio
import json
import logging
from typing import Optional, Union, List, Dict
from playwright.async_api import async_playwright, Browser, Page

logger = logging.getLogger(__name__)


class BrowserFetcher:
    """Fetch pump.fun data using a headless browser to bypass Cloudflare."""

    def __init__(self):
        self.browser: Optional[Browser] = None
        self._playwright = None
        self._context = None

    async def start(self):
        """Start the browser."""
        if self.browser:
            return

        self._playwright = await async_playwright().start()
        self.browser = await self._playwright.chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-setuid-sandbox']
        )

        # Create a persistent context with realistic browser settings
        self._context = await self.browser.new_context(
            user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            viewport={'width': 1920, 'height': 1080},
            locale='en-US'
        )

        logger.info("Browser fetcher started")

    async def stop(self):
        """Stop the browser."""
        if self.browser:
            await self.browser.close()
            self.browser = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None
        logger.info("Browser fetcher stopped")

    async def get_coins_by_market_cap(
        self,
        min_market_cap: float = 0,
        max_results: int = 500
    ) -> List[Dict]:
        """
        Fetch coins by visiting pump.fun and intercepting the API calls.
        This approach works because the browser loads the page naturally
        and makes authenticated API calls.
        """
        if not self.browser:
            await self.start()

        all_coins = []
        page = await self._context.new_page()

        try:
            # Intercept API responses
            captured_coins = []

            async def handle_response(response):
                if 'coins' in response.url and response.status == 200:
                    try:
                        data = await response.json()
                        coins_data = []
                        if isinstance(data, list):
                            coins_data = data
                        elif isinstance(data, dict) and 'coins' in data:
                            coins_data = data['coins']

                        captured_coins.extend(coins_data)

                        # Log market cap range
                        if coins_data:
                            mcaps = [c.get('usd_market_cap') or c.get('market_cap', 0) or 0 for c in coins_data]
                            mcaps = [m for m in mcaps if m > 0]
                            if mcaps:
                                logger.info(f"Captured {len(coins_data)} coins, mcap range: ${min(mcaps):.0f} - ${max(mcaps):.0f}")
                    except Exception as e:
                        logger.warning(f"Could not parse response: {e}")

            page.on('response', handle_response)

            # Visit pump.fun board page which loads coins sorted by market cap
            logger.info("Loading pump.fun to capture coin data...")
            try:
                await page.goto('https://pump.fun/board', wait_until='domcontentloaded', timeout=30000)
            except Exception as nav_error:
                logger.warning(f"Page navigation issue (continuing): {nav_error}")

            # Wait for API responses to be captured
            await asyncio.sleep(5)

            # If we got coins, process them; otherwise try scrolling
            if captured_coins:
                logger.info(f"Initial load captured {len(captured_coins)} coins")
            else:
                # Try scrolling to trigger lazy loading
                for i in range(5):
                    try:
                        await page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
                        await asyncio.sleep(2)
                    except:
                        pass

                    if captured_coins:
                        break

            # Filter coins by market cap
            for coin in captured_coins:
                mcap = coin.get('usd_market_cap') or coin.get('market_cap', 0) or 0
                if mcap >= min_market_cap:
                    # Avoid duplicates
                    if not any(c.get('mint') == coin.get('mint') for c in all_coins):
                        all_coins.append(coin)

                if len(all_coins) >= max_results:
                    break

            logger.info(f"Total unique coins with mcap >= ${min_market_cap}: {len(all_coins)}")

        except Exception as e:
            logger.error(f"Browser fetch error: {e}")
        finally:
            await page.close()

        return all_coins


# Singleton instance
_browser_fetcher: Optional[BrowserFetcher] = None


async def get_browser_fetcher() -> BrowserFetcher:
    """Get or create the browser fetcher singleton."""
    global _browser_fetcher
    if _browser_fetcher is None:
        _browser_fetcher = BrowserFetcher()
        await _browser_fetcher.start()
    return _browser_fetcher
