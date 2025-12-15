from datetime import datetime
from typing import Optional
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime,
    Numeric, Text, ForeignKey, JSON
)
from sqlalchemy.orm import relationship, DeclarativeBase
from pydantic import BaseModel


class Base(DeclarativeBase):
    pass


class Token(Base):
    __tablename__ = "tokens"

    id = Column(Integer, primary_key=True)
    mint_address = Column(String(44), unique=True, nullable=False, index=True)
    name = Column(String(100))
    symbol = Column(String(20))
    description = Column(Text)
    image_url = Column(String(500))
    created_at = Column(DateTime, default=datetime.utcnow)
    bonded_at = Column(DateTime, nullable=True)
    is_bonded = Column(Boolean, default=False)
    holder_count = Column(Integer, default=0)
    unique_traders_24h = Column(Integer, default=0)
    volume_1h = Column(Numeric(20, 2), default=0)
    market_cap = Column(Numeric(20, 2), default=0)
    extra_data = Column(JSON)  # renamed from metadata (reserved)

    communities = relationship("Community", back_populates="token", cascade="all, delete-orphan")
    volume_snapshots = relationship("VolumeSnapshot", back_populates="token", cascade="all, delete-orphan")


class Community(Base):
    __tablename__ = "communities"

    id = Column(Integer, primary_key=True)
    token_id = Column(Integer, ForeignKey("tokens.id", ondelete="CASCADE"))
    platform = Column(String(20))  # twitter, telegram, discord, website
    url = Column(String(500))
    member_count = Column(Integer, nullable=True)
    is_valid = Column(Boolean, default=True)
    last_checked = Column(DateTime, nullable=True)
    found_via = Column(String(50))  # metadata, twitter_search, description

    token = relationship("Token", back_populates="communities")


class VolumeSnapshot(Base):
    __tablename__ = "volume_snapshots"

    id = Column(Integer, primary_key=True)
    token_id = Column(Integer, ForeignKey("tokens.id", ondelete="CASCADE"))
    volume = Column(Numeric(20, 2))
    recorded_at = Column(DateTime, default=datetime.utcnow)

    token = relationship("Token", back_populates="volume_snapshots")


# Pydantic schemas for API responses
class CommunitySchema(BaseModel):
    id: int
    platform: str
    url: str
    member_count: Optional[int]
    is_valid: bool
    found_via: Optional[str]

    class Config:
        from_attributes = True


class TokenSchema(BaseModel):
    id: int
    mint_address: str
    name: Optional[str]
    symbol: Optional[str]
    description: Optional[str]
    image_url: Optional[str]
    created_at: datetime
    bonded_at: Optional[datetime]
    is_bonded: bool
    holder_count: int
    unique_traders_24h: int
    volume_1h: float
    market_cap: float
    communities: list[CommunitySchema] = []

    class Config:
        from_attributes = True


class TokenCreateSchema(BaseModel):
    mint_address: str
    name: Optional[str] = None
    symbol: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    extra_data: Optional[dict] = None
