import asyncio
import re
import logging
from typing import Optional
from datetime import datetime
from urllib.parse import urlparse, quote
import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class CommunityFinder:
    """
    Finds community links for tokens via:
    1. Parsing pump.fun metadata
    2. Searching Twitter/X via Nitter
    3. Extracting links from descriptions
    """

    def __init__(self, nitter_instances: list[str], rate_limit: float = 2.0):
        self.nitter_instances = nitter_instances
        self.current_nitter_idx = 0
        self.rate_limit = rate_limit
        self.last_request_time = 0
        self._queue: asyncio.Queue = asyncio.Queue()
        self._running = False

    async def _rate_limit_wait(self):
        """Ensure rate limiting between requests"""
        now = asyncio.get_event_loop().time()
        elapsed = now - self.last_request_time
        if elapsed < self.rate_limit:
            await asyncio.sleep(self.rate_limit - elapsed)
        self.last_request_time = asyncio.get_event_loop().time()

    def _get_nitter_instance(self) -> str:
        """Get current Nitter instance, rotate on failure"""
        return self.nitter_instances[self.current_nitter_idx]

    def _rotate_nitter(self):
        """Switch to next Nitter instance"""
        self.current_nitter_idx = (self.current_nitter_idx + 1) % len(self.nitter_instances)
        logger.info(f"Rotated to Nitter instance: {self._get_nitter_instance()}")

    async def find_communities(self, token_data: dict) -> list[dict]:
        """
        Find all community links for a token.
        Returns list of {platform, url, found_via, member_count}
        """
        communities = []

        # 1. Extract from metadata (pump.fun provides these directly)
        metadata_links = self._extract_from_metadata(token_data.get("extra_data", {}))
        communities.extend(metadata_links)

        # 2. Extract from description
        description = token_data.get("description", "")
        if description:
            desc_links = self._extract_from_description(description)
            communities.extend(desc_links)

        # 3. Search Twitter for token mentions (rate limited)
        await self._rate_limit_wait()
        symbol = token_data.get("symbol", "")
        name = token_data.get("name", "")
        if symbol:
            twitter_links = await self._search_twitter(symbol, name)
            communities.extend(twitter_links)

        # Deduplicate by URL
        seen_urls = set()
        unique_communities = []
        for c in communities:
            if c["url"] not in seen_urls:
                seen_urls.add(c["url"])
                unique_communities.append(c)

        return unique_communities

    def _extract_from_metadata(self, metadata: dict) -> list[dict]:
        """Extract social links from pump.fun metadata"""
        communities = []

        if metadata.get("twitter"):
            twitter = metadata["twitter"]
            if not twitter.startswith("http"):
                twitter = f"https://twitter.com/{twitter.lstrip('@')}"
            communities.append({
                "platform": "twitter",
                "url": twitter,
                "found_via": "metadata",
                "member_count": None
            })

        if metadata.get("telegram"):
            telegram = metadata["telegram"]
            if not telegram.startswith("http"):
                telegram = f"https://t.me/{telegram.lstrip('@')}"
            communities.append({
                "platform": "telegram",
                "url": telegram,
                "found_via": "metadata",
                "member_count": None
            })

        if metadata.get("website"):
            website = metadata["website"]
            if not website.startswith("http"):
                website = f"https://{website}"
            communities.append({
                "platform": "website",
                "url": website,
                "found_via": "metadata",
                "member_count": None
            })

        return communities

    def _extract_from_description(self, description: str) -> list[dict]:
        """Extract social links from token description"""
        communities = []

        # Patterns for common platforms
        patterns = {
            "twitter": [
                r'(?:https?://)?(?:www\.)?(?:twitter\.com|x\.com)/([a-zA-Z0-9_]+)',
                r'@([a-zA-Z0-9_]+)'  # Twitter handles
            ],
            "telegram": [
                r'(?:https?://)?(?:www\.)?t\.me/([a-zA-Z0-9_]+)',
                r'(?:https?://)?(?:www\.)?telegram\.me/([a-zA-Z0-9_]+)'
            ],
            "discord": [
                r'(?:https?://)?(?:www\.)?discord\.(?:gg|com/invite)/([a-zA-Z0-9]+)'
            ],
            "website": [
                r'(?:https?://)?(?:www\.)?([a-zA-Z0-9][-a-zA-Z0-9]+\.[a-zA-Z]{2,}(?:/[^\s]*)?)'
            ]
        }

        for platform, pattern_list in patterns.items():
            for pattern in pattern_list:
                matches = re.findall(pattern, description, re.IGNORECASE)
                for match in matches:
                    if platform == "twitter":
                        url = f"https://twitter.com/{match}"
                    elif platform == "telegram":
                        url = f"https://t.me/{match}"
                    elif platform == "discord":
                        url = f"https://discord.gg/{match}"
                    else:
                        url = f"https://{match}" if not match.startswith("http") else match

                    # Skip if it's a known non-community URL
                    if self._is_spam_url(url):
                        continue

                    communities.append({
                        "platform": platform,
                        "url": url,
                        "found_via": "description",
                        "member_count": None
                    })

        return communities

    def _is_spam_url(self, url: str) -> bool:
        """Check if URL is likely spam/not useful"""
        spam_domains = [
            "pump.fun", "solscan.io", "birdeye.so", "dexscreener.com",
            "raydium.io", "jup.ag", "phantom.app"
        ]
        try:
            parsed = urlparse(url)
            return any(domain in parsed.netloc for domain in spam_domains)
        except:
            return False

    async def _search_twitter(self, symbol: str, name: str) -> list[dict]:
        """Search Twitter/X for token mentions via Nitter"""
        communities = []

        try:
            nitter = self._get_nitter_instance()
            search_query = quote(f"${symbol} OR {name} solana")

            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{nitter}/search",
                    params={"q": search_query, "f": "users"},
                    timeout=15.0,
                    follow_redirects=True,
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
                )

                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, "lxml")

                    # Find user profiles in search results
                    for user_card in soup.select(".timeline-item .username")[:3]:
                        username = user_card.get_text().strip().lstrip("@")
                        if username:
                            communities.append({
                                "platform": "twitter",
                                "url": f"https://twitter.com/{username}",
                                "found_via": "twitter_search",
                                "member_count": None
                            })
                elif response.status_code in [429, 503]:
                    # Rate limited or unavailable, rotate instance
                    self._rotate_nitter()

        except Exception as e:
            logger.warning(f"Twitter search failed: {e}")
            self._rotate_nitter()

        return communities

    async def validate_link(self, url: str) -> tuple[bool, Optional[int]]:
        """
        Check if a community link is valid/accessible.
        Returns (is_valid, member_count if available)
        """
        try:
            async with httpx.AsyncClient() as client:
                response = await client.head(
                    url,
                    timeout=10.0,
                    follow_redirects=True,
                    headers={"User-Agent": "Mozilla/5.0"}
                )

                is_valid = response.status_code < 400
                member_count = None

                # For Telegram, try to get member count
                if "t.me" in url and is_valid:
                    member_count = await self._get_telegram_members(url)

                return is_valid, member_count

        except Exception as e:
            logger.debug(f"Link validation failed for {url}: {e}")
            return False, None

    async def _get_telegram_members(self, url: str) -> Optional[int]:
        """Try to get Telegram group/channel member count"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    url,
                    timeout=10.0,
                    follow_redirects=True,
                    headers={"User-Agent": "Mozilla/5.0"}
                )

                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, "lxml")

                    # Look for member count in preview page
                    members_elem = soup.select_one(".tgme_page_extra")
                    if members_elem:
                        text = members_elem.get_text()
                        match = re.search(r'([\d,]+)\s*(?:members?|subscribers?)', text, re.I)
                        if match:
                            return int(match.group(1).replace(",", ""))

        except Exception as e:
            logger.debug(f"Failed to get Telegram members: {e}")

        return None
