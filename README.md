# Market Edge

African and global markets platform. **Current stage: paper trading and demo wallets only.** No live market data, broker or payments are connected; simulated prices are invented.

## Run it

With Docker:

    docker compose up --build

Then open http://localhost:3000.

The AI assistant needs `ANTHROPIC_API_KEY` (each message is billed to that key). Emailed sign-in codes need SMTP settings; ID upload also needs `KYC_ENABLED=true` (read docs/PROGRESS.md first). Two-step login needs `SECRET_KEY`; email confirmation and password reset need SMTP settings. Copy `.env.example` to `.env` and fill them in (Docker Compose reads it). Without Docker, set them in the API's environment.

Without Docker (Python 3.13, Node 22, PostgreSQL 16 with database `marketedge` owned by user `me`, password `me`):

    cd apps/api && pip install -r requirements.txt && alembic upgrade head && python -m app.seed
    COOKIE_SECURE=false uvicorn app.main:app --port 8000
    # second terminal: the worker. Without it bots, stop losses and waiting orders are not checked
    cd apps/api && python -m app.worker
    # third terminal
    cd apps/web && npm ci && npm run dev

API documentation: http://localhost:8000/api/v1/docs. Write requests need the header `X-Requested-With: market-edge`.

## Test

    cd apps/api && python -m pytest      # needs database marketedge_test, or set TEST_DATABASE_URL
    python -m pytest e2e                 # needs both apps running and Playwright

## Documents

- [Progress and known limitations](docs/PROGRESS.md)
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
