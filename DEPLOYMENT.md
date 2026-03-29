# DINAMO Pro — Deployment Guide

## Quick Start (Docker Compose)

```bash
# 1. Clone repo
git clone <your-repo-url>
cd dinamo-pro

# 2. Configure environment
cp .env.production .env
nano .env   # Fill in FLASK_SECRET_KEY and optional API keys

# 3. Launch
docker-compose up -d

# 4. Verify
curl http://localhost:8000/health
```

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `FLASK_SECRET_KEY` | ✅ Yes | — | Min 32 chars random string |
| `REDIS_URL` | Optional | disabled | `redis://host:6379/0` |
| `TWELVE_DATA_API_KEY` | Optional | disabled | Real-time WebSocket prices |
| `FRED_API_KEY` | Optional | disabled | USD/IDR + US10Y macro data |
| `DATABASE_URL` | Optional | SQLite | PostgreSQL for production scale |

## GitHub Actions Setup

Add these repository secrets for CD pipeline:
- `DOCKER_USERNAME` — Docker Hub username
- `DOCKER_TOKEN` — Docker Hub access token

## Health Check

```
GET /health → {"status": "ok", "timestamp": 1234567890, "version": "1.0.0"}
```
