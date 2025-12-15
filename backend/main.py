import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import init_database, get_db, TokenSchema
from .services import PumpFunClient, PumpFunAPI, SolanaRPC, CommunityFinder
from .workers import BondWatcher, VolumeTracker, Pruner, BackfillWorker
from .api import router, websocket_endpoint, get_manager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

# Global workers (for cleanup)
workers = []


async def on_new_bond(token):
    """Callback when a token bonds - notify all connected clients"""
    manager = get_manager()
    token_data = {
        "mint_address": token.mint_address,
        "name": token.name,
        "symbol": token.symbol,
        "holder_count": token.holder_count,
        "bonded_at": token.bonded_at.isoformat() if token.bonded_at else None
    }
    await manager.send_new_bond(token_data)
    logger.info(f"Broadcast new bond: {token.symbol}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler"""
    global workers

    # Initialize database
    logger.info("Initializing database...")
    db = init_database(settings.database_url)
    await db.init_db()

    # Initialize services
    pumpfun_client = PumpFunClient(settings.pumpfun_ws)
    pumpfun_api = PumpFunAPI()
    solana_rpc = SolanaRPC(settings.solana_rpc)
    community_finder = CommunityFinder(
        settings.nitter_instances,
        settings.community_rate_limit
    )

    # Initialize workers
    bond_watcher = BondWatcher(
        db=db,
        pumpfun_client=pumpfun_client,
        pumpfun_api=pumpfun_api,
        community_finder=community_finder,
        on_new_bond=on_new_bond
    )

    volume_tracker = VolumeTracker(
        db=db,
        solana_rpc=solana_rpc,
        interval=settings.volume_check_interval,
        min_holders_for_tracking=settings.min_holders_for_tracking
    )

    pruner = Pruner(
        db=db,
        prune_after_days=settings.prune_after_days
    )

    backfill_worker = BackfillWorker(
        db=db,
        pumpfun_api=pumpfun_api,
        min_market_cap=68999,  # $69K+ threshold
        max_tokens=500,
        use_browser=True  # Use Playwright to bypass Cloudflare
    )

    workers = [bond_watcher, volume_tracker, pruner, backfill_worker]

    # Store backfill worker in app state for manual trigger
    app.state.backfill_worker = backfill_worker

    # Start workers in background
    logger.info("Starting background workers...")
    tasks = [
        asyncio.create_task(bond_watcher.start()),
        asyncio.create_task(volume_tracker.start()),
        asyncio.create_task(pruner.start()),
        asyncio.create_task(backfill_worker.start_periodic(interval=3600))  # Run hourly
    ]

    # Run initial backfill immediately on startup
    logger.info("Running initial backfill of historical tokens...")
    asyncio.create_task(backfill_worker.run_backfill())

    logger.info("Application started successfully!")
    logger.info(f"Dashboard available at http://localhost:{settings.port}")

    yield

    # Cleanup
    logger.info("Shutting down...")
    for worker in workers:
        await worker.stop()

    for task in tasks:
        task.cancel()

    logger.info("Shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="Pump.fun Bonding Tracker",
    description="Track tokens that bond from pump.fun and find their communities",
    version="1.0.0",
    lifespan=lifespan
)

# CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(router)

# WebSocket endpoint
app.websocket("/ws")(websocket_endpoint)

# Serve frontend static files
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host=settings.host,
        port=settings.port,
        reload=True
    )
