from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import select, func, delete
from sqlalchemy.orm import selectinload
from datetime import datetime, timedelta
from typing import Optional
import logging

from .models import Base, Token, Community, VolumeSnapshot

logger = logging.getLogger(__name__)


class Database:
    def __init__(self, database_url: str):
        self.engine = create_async_engine(database_url, echo=False)
        self.async_session = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )

    async def init_db(self):
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    @asynccontextmanager
    async def session(self):
        async with self.async_session() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    # Token operations
    async def get_token_by_mint(self, mint_address: str) -> Optional[Token]:
        async with self.session() as session:
            result = await session.execute(
                select(Token).where(Token.mint_address == mint_address)
            )
            return result.scalar_one_or_none()

    async def create_token(self, **kwargs) -> Token:
        async with self.session() as session:
            token = Token(**kwargs)
            session.add(token)
            await session.flush()
            await session.refresh(token)
            return token

    async def update_token(self, mint_address: str, **kwargs) -> Optional[Token]:
        async with self.session() as session:
            result = await session.execute(
                select(Token).where(Token.mint_address == mint_address)
            )
            token = result.scalar_one_or_none()
            if token:
                for key, value in kwargs.items():
                    setattr(token, key, value)
                await session.flush()
                await session.refresh(token)
            return token

    async def get_bonded_tokens(self, limit: int = 50, hours: Optional[int] = None) -> list[Token]:
        async with self.session() as session:
            query = select(Token).where(Token.is_bonded == True)

            if hours:
                cutoff = datetime.utcnow() - timedelta(hours=hours)
                query = query.where(Token.bonded_at >= cutoff)

            result = await session.execute(
                query.order_by(Token.bonded_at.desc()).limit(limit)
            )
            return list(result.scalars().all())

    async def get_high_volume_tokens(self, limit: int = 50) -> list[Token]:
        """Get tokens with volume above 24h average"""
        async with self.session() as session:
            # Calculate 24h average volume
            avg_result = await session.execute(
                select(func.avg(Token.volume_1h))
                .where(Token.created_at >= datetime.utcnow() - timedelta(hours=24))
            )
            avg_volume = avg_result.scalar() or 0

            result = await session.execute(
                select(Token)
                .where(Token.is_bonded == False)
                .where(Token.holder_count >= 100)
                .where(Token.volume_1h > avg_volume)
                .order_by(Token.volume_1h.desc())
                .limit(limit)
            )
            return list(result.scalars().all())

    async def get_high_mcap_tokens_7d(self, min_mcap: float = 68999, limit: int = 50) -> list[Token]:
        """Get tokens with market cap > min_mcap launched in the last 7 days"""
        async with self.session() as session:
            cutoff = datetime.utcnow() - timedelta(days=7)
            result = await session.execute(
                select(Token)
                .options(selectinload(Token.communities))  # Eagerly load communities
                .where(Token.created_at >= cutoff)
                .where(Token.market_cap > min_mcap)
                .order_by(Token.market_cap.desc())
                .limit(limit)
            )
            return list(result.scalars().all())

    async def get_average_volume_24h(self) -> float:
        async with self.session() as session:
            result = await session.execute(
                select(func.avg(Token.volume_1h))
                .where(Token.created_at >= datetime.utcnow() - timedelta(hours=24))
            )
            return float(result.scalar() or 0)

    async def get_tokens_for_volume_update(self, min_holders: int = 20) -> list[Token]:
        """Get tokens that need volume tracking"""
        async with self.session() as session:
            result = await session.execute(
                select(Token)
                .where(Token.is_bonded == False)
                .where(Token.holder_count >= min_holders)
            )
            return list(result.scalars().all())

    # Community operations
    async def add_community(self, token_id: int, **kwargs) -> Community:
        async with self.session() as session:
            community = Community(token_id=token_id, **kwargs)
            session.add(community)
            await session.flush()
            return community

    async def get_communities_for_token(self, token_id: int) -> list[Community]:
        async with self.session() as session:
            result = await session.execute(
                select(Community).where(Community.token_id == token_id)
            )
            return list(result.scalars().all())

    async def community_exists(self, token_id: int, url: str) -> bool:
        async with self.session() as session:
            result = await session.execute(
                select(Community)
                .where(Community.token_id == token_id)
                .where(Community.url == url)
            )
            return result.scalar_one_or_none() is not None

    # Volume snapshot operations
    async def add_volume_snapshot(self, token_id: int, volume: float):
        async with self.session() as session:
            snapshot = VolumeSnapshot(token_id=token_id, volume=volume)
            session.add(snapshot)

    # Cleanup operations
    async def prune_old_tokens(self, days: int = 7) -> int:
        """Remove unbonded tokens older than X days"""
        async with self.session() as session:
            cutoff = datetime.utcnow() - timedelta(days=days)
            result = await session.execute(
                delete(Token)
                .where(Token.is_bonded == False)
                .where(Token.created_at < cutoff)
            )
            return result.rowcount

    # Stats
    async def get_stats(self) -> dict:
        async with self.session() as session:
            total = await session.execute(select(func.count(Token.id)))
            bonded = await session.execute(
                select(func.count(Token.id)).where(Token.is_bonded == True)
            )
            avg_vol = await self.get_average_volume_24h()

            return {
                "total_tokens": total.scalar() or 0,
                "bonded_tokens": bonded.scalar() or 0,
                "average_volume_24h": avg_vol
            }


# Global database instance
db: Optional[Database] = None


def get_db() -> Database:
    if db is None:
        raise RuntimeError("Database not initialized")
    return db


def init_database(database_url: str) -> Database:
    global db
    db = Database(database_url)
    return db
