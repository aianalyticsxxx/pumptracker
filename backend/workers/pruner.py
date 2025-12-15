import asyncio
import logging
from datetime import datetime

from ..database.connection import Database

logger = logging.getLogger(__name__)


class Pruner:
    """
    Periodically removes old unbonded tokens to prevent database bloat.
    Runs daily by default.
    """

    def __init__(
        self,
        db: Database,
        interval: int = 86400,  # 24 hours
        prune_after_days: int = 7
    ):
        self.db = db
        self.interval = interval
        self.prune_after_days = prune_after_days
        self._running = False

    async def start(self):
        """Start the pruning loop"""
        self._running = True
        logger.info(f"Pruner started (will remove unbonded tokens older than {self.prune_after_days} days)")

        while self._running:
            try:
                await self._prune()
            except Exception as e:
                logger.error(f"Error in pruner: {e}")

            await asyncio.sleep(self.interval)

    async def stop(self):
        """Stop the pruner"""
        self._running = False
        logger.info("Pruner stopped")

    async def _prune(self):
        """Remove old unbonded tokens"""
        count = await self.db.prune_old_tokens(self.prune_after_days)
        if count > 0:
            logger.info(f"Pruned {count} old unbonded tokens")
