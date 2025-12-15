-- Tokens table
CREATE TABLE IF NOT EXISTS tokens (
    id SERIAL PRIMARY KEY,
    mint_address VARCHAR(44) UNIQUE NOT NULL,
    name VARCHAR(100),
    symbol VARCHAR(20),
    description TEXT,
    image_url VARCHAR(500),
    created_at TIMESTAMP DEFAULT NOW(),
    bonded_at TIMESTAMP,
    is_bonded BOOLEAN DEFAULT FALSE,
    holder_count INT DEFAULT 0,
    unique_traders_24h INT DEFAULT 0,
    volume_1h DECIMAL(20, 2) DEFAULT 0,
    market_cap DECIMAL(20, 2) DEFAULT 0,
    extra_data JSONB
);

-- Communities table
CREATE TABLE IF NOT EXISTS communities (
    id SERIAL PRIMARY KEY,
    token_id INT REFERENCES tokens(id) ON DELETE CASCADE,
    platform VARCHAR(20),
    url VARCHAR(500),
    member_count INT,
    is_valid BOOLEAN DEFAULT TRUE,
    last_checked TIMESTAMP,
    found_via VARCHAR(50)
);

-- Volume snapshots for calculating averages
CREATE TABLE IF NOT EXISTS volume_snapshots (
    id SERIAL PRIMARY KEY,
    token_id INT REFERENCES tokens(id) ON DELETE CASCADE,
    volume DECIMAL(20, 2),
    recorded_at TIMESTAMP DEFAULT NOW()
);

-- Indexes for fast queries
CREATE INDEX IF NOT EXISTS idx_tokens_bonded ON tokens(is_bonded, bonded_at DESC);
CREATE INDEX IF NOT EXISTS idx_tokens_volume ON tokens(volume_1h DESC) WHERE NOT is_bonded;
CREATE INDEX IF NOT EXISTS idx_tokens_holders ON tokens(holder_count DESC);
CREATE INDEX IF NOT EXISTS idx_volume_snapshots_time ON volume_snapshots(recorded_at);
CREATE INDEX IF NOT EXISTS idx_communities_token ON communities(token_id);
