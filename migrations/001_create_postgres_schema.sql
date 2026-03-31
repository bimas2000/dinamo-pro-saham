-- Migration 001: Core user data tables (replaces SQLite saham.db)
-- Run on PostgreSQL 14+ with: psql $DATABASE_URL -f 001_create_postgres_schema.sql

CREATE TABLE IF NOT EXISTS favorit (
    ticker TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS portofolio (
    ticker      TEXT PRIMARY KEY,
    avg_price   NUMERIC(14, 4) NOT NULL CHECK (avg_price > 0),
    lot         INTEGER        NOT NULL CHECK (lot > 0),
    updated_at  TIMESTAMPTZ    DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS riwayat (
    id          BIGSERIAL PRIMARY KEY,
    ticker      TEXT        NOT NULL,
    jenis       TEXT        NOT NULL CHECK (jenis IN ('BELI', 'JUAL')),
    harga       NUMERIC(14, 4) NOT NULL CHECK (harga > 0),
    lot         INTEGER     NOT NULL CHECK (lot > 0),
    waktu       TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_riwayat_ticker ON riwayat (ticker);
CREATE INDEX IF NOT EXISTS idx_riwayat_waktu  ON riwayat (waktu DESC);
