-- Migration 002: OHLCV time-series table using TimescaleDB
-- Prerequisites: CREATE EXTENSION timescaledb; (done by TimescaleDB install)
-- Run AFTER 001.

CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

CREATE TABLE IF NOT EXISTS ohlcv (
    time    TIMESTAMPTZ    NOT NULL,
    ticker  TEXT           NOT NULL,
    open    NUMERIC(14, 4),
    high    NUMERIC(14, 4),
    low     NUMERIC(14, 4),
    close   NUMERIC(14, 4),
    volume  BIGINT,
    PRIMARY KEY (time, ticker)
);

-- Convert to hypertable (partitioned by time, 1 month per chunk)
SELECT create_hypertable('ohlcv', 'time',
    chunk_time_interval => INTERVAL '1 month',
    if_not_exists => TRUE
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_ohlcv_ticker_time ON ohlcv (ticker, time DESC);

-- Enable compression for chunks older than 3 months
ALTER TABLE ohlcv SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ticker'
);
SELECT add_compression_policy('ohlcv', INTERVAL '3 months', if_not_exists => TRUE);
