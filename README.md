# Pump.fun Bonding Tracker

A real-time dashboard that tracks tokens graduating (bonding) from pump.fun to Raydium, with automatic community link discovery.

## Features

- **Real-time Tracking**: WebSocket connection to pump.fun for instant bond notifications
- **Two Views**:
  - Recently Bonded - tokens that graduated to Raydium
  - High Volume - tokens with above-average 24h volume
- **Community Discovery**: Automatically finds Twitter, Telegram, Discord links via:
  - Pump.fun metadata parsing
  - Twitter/X search (via Nitter)
  - Description link extraction
- **Browser Notifications**: Sound + visual alerts for new bonds
- **Filtering**: Minimum 100 holders threshold
- **Auto-cleanup**: Removes unbonded tokens after 7 days

## Quick Start

### 1. Start PostgreSQL

```bash
cd Tracking_new_coins
docker-compose up -d
```

### 2. Create Python Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure (Optional)

```bash
cp .env.example .env
# Edit .env with your settings (optional - defaults work fine)
```

### 4. Run the Application

```bash
cd Tracking_new_coins
python -m uvicorn backend.main:app --reload
```

### 5. Open Dashboard

Navigate to http://localhost:8000 in your browser.

## Architecture

```
┌─────────────────────────────────────────┐
│          Frontend (Browser)              │
│    HTML/CSS/JS + WebSocket Client       │
└─────────────────┬───────────────────────┘
                  │
┌─────────────────▼───────────────────────┐
│         Python Backend (FastAPI)         │
│   REST API + WebSocket + Workers        │
└─────────────────┬───────────────────────┘
                  │
┌─────────────────▼───────────────────────┐
│            PostgreSQL                    │
│   tokens, communities, volume_snapshots │
└─────────────────────────────────────────┘
```

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /api/tokens/bonded` | Recently bonded tokens |
| `GET /api/tokens/high-volume` | High volume tokens |
| `GET /api/tokens/{mint}` | Get specific token |
| `GET /api/tokens/{mint}/communities` | Get token communities |
| `GET /api/stats` | Dashboard statistics |
| `WS /ws` | Real-time updates |

## Configuration

Environment variables (in `.env`):

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://...` | PostgreSQL connection |
| `SOLANA_RPC` | `https://api.mainnet-beta.solana.com` | Solana RPC endpoint |
| `MIN_HOLDERS` | `100` | Minimum holders to display |
| `VOLUME_CHECK_INTERVAL` | `300` | Volume update interval (seconds) |
| `PRUNE_AFTER_DAYS` | `7` | Days before pruning unbonded tokens |

## Extending

### Add New Data Sources
Add new service files to `backend/services/`

### Add New Filters
Add columns to the tokens table in `init.sql` and update queries in `database/connection.py`

### Add New Platforms
Add platform handlers to `services/community_finder.py`

### Add Webhooks/Alerts
Extend `services/notifier.py` (not yet implemented)

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy (async)
- **Database**: PostgreSQL 16
- **Frontend**: Vanilla HTML/CSS/JS
- **Real-time**: WebSockets

## License

MIT
