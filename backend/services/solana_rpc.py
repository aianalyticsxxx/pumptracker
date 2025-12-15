import asyncio
import logging
from typing import Optional
from datetime import datetime, timedelta
import httpx

logger = logging.getLogger(__name__)


class SolanaRPC:
    """
    Solana RPC client for fetching on-chain data.
    Includes caching to reduce API calls.
    """

    def __init__(self, rpc_url: str):
        self.rpc_url = rpc_url
        self._cache: dict = {}
        self._cache_ttl = 60  # seconds

    async def _call_rpc(self, method: str, params: list) -> Optional[dict]:
        """Make RPC call to Solana"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.rpc_url,
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": method,
                        "params": params
                    },
                    timeout=30.0
                )
                result = response.json()
                if "error" in result:
                    logger.warning(f"RPC error: {result['error']}")
                    return None
                return result.get("result")
        except Exception as e:
            logger.error(f"RPC call failed: {e}")
            return None

    def _get_cached(self, key: str) -> Optional[any]:
        """Get cached value if not expired"""
        if key in self._cache:
            value, timestamp = self._cache[key]
            if datetime.utcnow() - timestamp < timedelta(seconds=self._cache_ttl):
                return value
            del self._cache[key]
        return None

    def _set_cached(self, key: str, value: any):
        """Cache a value"""
        self._cache[key] = (value, datetime.utcnow())

    async def get_token_holders_count(self, mint_address: str) -> int:
        """
        Get the number of token holders.
        Note: This is an approximation using token accounts.
        """
        cache_key = f"holders_{mint_address}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        try:
            # Get token accounts for this mint
            result = await self._call_rpc(
                "getProgramAccounts",
                [
                    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                    {
                        "encoding": "jsonParsed",
                        "filters": [
                            {"dataSize": 165},
                            {"memcmp": {"offset": 0, "bytes": mint_address}}
                        ]
                    }
                ]
            )

            if result:
                # Count accounts with non-zero balance
                holders = sum(
                    1 for acc in result
                    if acc.get("account", {}).get("data", {}).get("parsed", {})
                    .get("info", {}).get("tokenAmount", {}).get("uiAmount", 0) > 0
                )
                self._set_cached(cache_key, holders)
                return holders

        except Exception as e:
            logger.error(f"Error getting holder count: {e}")

        return 0

    async def get_token_supply(self, mint_address: str) -> Optional[dict]:
        """Get token supply info"""
        cache_key = f"supply_{mint_address}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        result = await self._call_rpc("getTokenSupply", [mint_address])
        if result:
            self._set_cached(cache_key, result)
        return result

    async def get_signatures_for_address(
        self,
        address: str,
        limit: int = 100,
        before: Optional[str] = None
    ) -> list:
        """Get recent transaction signatures for an address"""
        params = [address, {"limit": limit}]
        if before:
            params[1]["before"] = before

        result = await self._call_rpc("getSignaturesForAddress", params)
        return result or []

    async def get_unique_traders_24h(self, mint_address: str) -> int:
        """
        Get count of unique traders in last 24h.
        This is an approximation based on recent transactions.
        """
        cache_key = f"traders_{mint_address}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        try:
            signatures = await self.get_signatures_for_address(mint_address, limit=500)

            if not signatures:
                return 0

            # Filter to last 24h
            cutoff = datetime.utcnow() - timedelta(hours=24)
            unique_signers = set()

            for sig in signatures:
                block_time = sig.get("blockTime")
                if block_time:
                    tx_time = datetime.utcfromtimestamp(block_time)
                    if tx_time < cutoff:
                        break

                # Note: To get actual signers, we'd need to fetch full tx details
                # For now, use signature count as approximation
                unique_signers.add(sig.get("signature"))

            count = len(unique_signers)
            self._set_cached(cache_key, count)
            return count

        except Exception as e:
            logger.error(f"Error getting unique traders: {e}")
            return 0

    async def estimate_volume_1h(self, mint_address: str) -> float:
        """
        Estimate 1h trading volume.
        This is a rough approximation based on transaction count and typical sizes.
        For accurate volume, you'd need a DEX API or parse transactions.
        """
        cache_key = f"volume_{mint_address}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        try:
            signatures = await self.get_signatures_for_address(mint_address, limit=100)

            if not signatures:
                return 0.0

            # Filter to last 1h
            cutoff = datetime.utcnow() - timedelta(hours=1)
            tx_count = 0

            for sig in signatures:
                block_time = sig.get("blockTime")
                if block_time:
                    tx_time = datetime.utcfromtimestamp(block_time)
                    if tx_time >= cutoff:
                        tx_count += 1
                    else:
                        break

            # Rough volume estimate (tx count * average trade size in SOL)
            # This is very approximate - real implementation would parse tx data
            estimated_volume = tx_count * 0.5  # Assume 0.5 SOL average trade
            self._set_cached(cache_key, estimated_volume)
            return estimated_volume

        except Exception as e:
            logger.error(f"Error estimating volume: {e}")
            return 0.0

    def clear_cache(self):
        """Clear all cached data"""
        self._cache.clear()
