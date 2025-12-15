import asyncio
import logging
from datetime import datetime
from typing import Callable, Optional

from ..services.pumpfun import PumpFunClient, PumpFunAPI
from ..services.community_finder import CommunityFinder
from ..database.connection import Database

logger = logging.getLogger(__name__)


class BondWatcher:
    """
    Watches for new tokens and bonding events from pump.fun.
    Processes tokens and finds communities.
    """

    def __init__(
        self,
        db: Database,
        pumpfun_client: PumpFunClient,
        pumpfun_api: PumpFunAPI,
        community_finder: CommunityFinder,
        on_new_bond: Optional[Callable] = None  # Callback for notifications
    ):
        self.db = db
        self.pumpfun_client = pumpfun_client
        self.pumpfun_api = pumpfun_api
        self.community_finder = community_finder
        self.on_new_bond = on_new_bond
        self._running = False

    async def start(self):
        """Start watching for bonds"""
        self._running = True

        # Set up callbacks
        self.pumpfun_client.on_new_token = self._handle_new_token
        self.pumpfun_client.on_token_bonded = self._handle_bond

        logger.info("Bond watcher started")

        # Start the websocket listener
        await self.pumpfun_client.start()

    async def stop(self):
        """Stop the watcher"""
        self._running = False
        await self.pumpfun_client.stop()
        logger.info("Bond watcher stopped")

    async def _handle_new_token(self, token_data: dict):
        """Handle new token creation event"""
        try:
            mint = token_data.get("mint_address")
            if not mint:
                return

            # Check if already exists
            existing = await self.db.get_token_by_mint(mint)
            if existing:
                return

            # Create token in database
            token = await self.db.create_token(**token_data)
            logger.info(f"New token tracked: {token_data.get('symbol')} ({mint[:8]}...)")

            # Queue community finding (async, don't block)
            asyncio.create_task(self._find_and_save_communities(token.id, token_data))

        except Exception as e:
            logger.error(f"Error handling new token: {e}")

    async def _handle_bond(self, data: dict):
        """Handle token bonding/graduation event"""
        try:
            mint = data.get("mint")
            if not mint:
                return

            # Update token as bonded
            token = await self.db.update_token(
                mint,
                is_bonded=True,
                bonded_at=datetime.utcnow()
            )

            if token:
                logger.info(f"Token bonded: {token.symbol} ({mint[:8]}...)")

                # Notify via callback (for browser notifications)
                if self.on_new_bond:
                    await self.on_new_bond(token)
            else:
                # Token not in DB yet, fetch and create
                token_info = await self.pumpfun_api.get_token_info(mint)
                if token_info:
                    token_data = {
                        "mint_address": mint,
                        "name": token_info.get("name"),
                        "symbol": token_info.get("symbol"),
                        "description": token_info.get("description"),
                        "image_url": token_info.get("image_uri"),
                        "is_bonded": True,
                        "bonded_at": datetime.utcnow(),
                        "extra_data": token_info
                    }
                    token = await self.db.create_token(**token_data)
                    logger.info(f"Bonded token created: {token.symbol}")

                    asyncio.create_task(self._find_and_save_communities(token.id, token_data))

                    if self.on_new_bond:
                        await self.on_new_bond(token)

        except Exception as e:
            logger.error(f"Error handling bond event: {e}")

    async def _find_and_save_communities(self, token_id: int, token_data: dict):
        """Find and save community links for a token"""
        try:
            communities = await self.community_finder.find_communities(token_data)

            for comm in communities:
                # Check if already exists
                exists = await self.db.community_exists(token_id, comm["url"])
                if not exists:
                    # Validate the link
                    is_valid, member_count = await self.community_finder.validate_link(comm["url"])

                    await self.db.add_community(
                        token_id=token_id,
                        platform=comm["platform"],
                        url=comm["url"],
                        found_via=comm["found_via"],
                        member_count=member_count,
                        is_valid=is_valid,
                        last_checked=datetime.utcnow()
                    )

            logger.debug(f"Found {len(communities)} communities for token {token_id}")

        except Exception as e:
            logger.error(f"Error finding communities: {e}")
