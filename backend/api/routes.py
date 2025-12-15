from fastapi import APIRouter, HTTPException
from typing import Optional

from ..database.connection import get_db
from ..database.models import TokenSchema, CommunitySchema

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/tokens/bonded", response_model=list[TokenSchema])
async def get_bonded_tokens(limit: int = 50, hours: Optional[int] = None):
    """Get recently bonded tokens with communities.

    Args:
        limit: Max number of tokens to return
        hours: Filter to tokens bonded in the last N hours (e.g., 24 for last 24h)
    """
    db = get_db()
    tokens = await db.get_bonded_tokens(limit=limit, hours=hours)

    result = []
    for token in tokens:
        communities = await db.get_communities_for_token(token.id)
        token_data = TokenSchema.model_validate(token)
        token_data.communities = [CommunitySchema.model_validate(c) for c in communities]
        result.append(token_data)

    return result


@router.get("/tokens/high-volume", response_model=list[TokenSchema])
async def get_high_volume_tokens(limit: int = 50):
    """Get tokens with above-average volume"""
    db = get_db()
    tokens = await db.get_high_volume_tokens(limit=limit)

    result = []
    for token in tokens:
        communities = await db.get_communities_for_token(token.id)
        token_data = TokenSchema.model_validate(token)
        token_data.communities = [CommunitySchema.model_validate(c) for c in communities]
        result.append(token_data)

    return result


@router.get("/tokens/high-mcap-7d", response_model=list[TokenSchema])
async def get_high_mcap_tokens_7d(limit: int = 50, min_mcap: float = 68999):
    """Get tokens with market cap > $68,999 launched in the last 7 days"""
    db = get_db()
    tokens = await db.get_high_mcap_tokens_7d(min_mcap=min_mcap, limit=limit)

    # Communities are eagerly loaded, so we can directly validate
    result = []
    for token in tokens:
        token_data = TokenSchema.model_validate(token)
        result.append(token_data)

    return result


@router.get("/tokens/{mint_address}", response_model=TokenSchema)
async def get_token(mint_address: str):
    """Get a specific token by mint address"""
    db = get_db()
    token = await db.get_token_by_mint(mint_address)

    if not token:
        raise HTTPException(status_code=404, detail="Token not found")

    communities = await db.get_communities_for_token(token.id)
    token_data = TokenSchema.model_validate(token)
    token_data.communities = [CommunitySchema.model_validate(c) for c in communities]

    return token_data


@router.get("/tokens/{mint_address}/communities", response_model=list[CommunitySchema])
async def get_token_communities(mint_address: str):
    """Get communities for a specific token"""
    db = get_db()
    token = await db.get_token_by_mint(mint_address)

    if not token:
        raise HTTPException(status_code=404, detail="Token not found")

    communities = await db.get_communities_for_token(token.id)
    return [CommunitySchema.model_validate(c) for c in communities]


@router.get("/stats")
async def get_stats():
    """Get dashboard statistics"""
    db = get_db()
    stats = await db.get_stats()
    return stats


@router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy"}


@router.post("/backfill")
async def trigger_backfill():
    """Manually trigger a backfill of historical tokens from pump.fun API"""
    from fastapi import Request
    from ..main import app

    backfill_worker = getattr(app.state, 'backfill_worker', None)
    if not backfill_worker:
        raise HTTPException(status_code=503, detail="Backfill worker not initialized")

    # Run backfill in background
    import asyncio
    asyncio.create_task(backfill_worker.run_backfill())

    return {
        "status": "started",
        "message": "Backfill started in background. Check logs for progress."
    }


@router.get("/backfill/status")
async def get_backfill_status():
    """Get information about the backfill worker"""
    from ..main import app

    backfill_worker = getattr(app.state, 'backfill_worker', None)
    if not backfill_worker:
        raise HTTPException(status_code=503, detail="Backfill worker not initialized")

    return {
        "running": backfill_worker._running,
        "min_market_cap": backfill_worker.min_market_cap,
        "max_tokens": backfill_worker.max_tokens
    }
