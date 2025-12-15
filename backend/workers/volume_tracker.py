import asyncio
import logging
from datetime import datetime

from ..services.solana_rpc import SolanaRPC
from ..database.connection import Database

logger = logging.getLogger(__name__)


class VolumeTracker:
    """
    Periodically updates volume and holder data for tracked tokens.
    Runs every X minutes (default 5).
    """

    def __init__(
        self,
        db: Database,
        solana_rpc: SolanaRPC,
        interval: int = 300,  # 5 minutes
        min_holders_for_tracking: int = 20
    ):
        self.db = db
        self.solana_rpc = solana_rpc
        self.interval = interval
        self.min_holders = min_holders_for_tracking
        self._running = False

    async def start(self):
        """Start the volume tracking loop"""
        self._running = True
        logger.info(f"Volume tracker started (interval: {self.interval}s)")

        while self._running:
            try:
                await self._update_all_tokens()
            except Exception as e:
                logger.error(f"Error in volume tracker: {e}")

            await asyncio.sleep(self.interval)

    async def stop(self):
        """Stop the tracker"""
        self._running = False
        logger.info("Volume tracker stopped")

    async def _update_all_tokens(self):
        """Update volume and holder data for all eligible tokens"""
        tokens = await self.db.get_tokens_for_volume_update(self.min_holders)
        logger.debug(f"Updating {len(tokens)} tokens")

        for token in tokens:
            if not self._running:
                break

            try:
                await self._update_token(token)
                # Small delay between tokens to avoid rate limits
                await asyncio.sleep(0.5)
            except Exception as e:
                logger.warning(f"Failed to update token {token.mint_address}: {e}")

    async def _update_token(self, token):
        """Update a single token's metrics"""
        mint = token.mint_address

        # Get holder count
        holder_count = await self.solana_rpc.get_token_holders_count(mint)

        # Get volume estimate
        volume_1h = await self.solana_rpc.estimate_volume_1h(mint)

        # Get unique traders
        unique_traders = await self.solana_rpc.get_unique_traders_24h(mint)

        # Update token
        await self.db.update_token(
            mint,
            holder_count=holder_count,
            volume_1h=volume_1h,
            unique_traders_24h=unique_traders
        )

        # Save volume snapshot for averaging
        await self.db.add_volume_snapshot(token.id, volume_1h)

        logger.debug(f"Updated {token.symbol}: holders={holder_count}, vol={volume_1h}")
