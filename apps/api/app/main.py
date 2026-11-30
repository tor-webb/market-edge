from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .routers import assistant, auth, automation, identity, markets, paper, simulated, wallet

app = FastAPI(title="Market Edge API", version="0.1.0",
              docs_url="/api/v1/docs", openapi_url="/api/v1/openapi.json")


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    # Browsers cannot add a custom header cross-site without CORS approval, which we never give.
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "market-edge":
        return JSONResponse({"detail": "Missing X-Requested-With header"}, status_code=403)
    # Refuse oversized bodies before reading them.
    length = request.headers.get("content-length")
    if request.headers.get("transfer-encoding"):  # would override Content-Length
        return JSONResponse({"detail": "Content-Length is required"}, status_code=411)
    if length and int(length) > 9_000_000:
        return JSONResponse({"detail": "Request is too large"}, status_code=413)
    return await call_next(request)


for r in (auth.router, markets.router, paper.router, simulated.router, assistant.router, identity.router, automation.router, wallet.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/api/v1/health")
def health():
    return {"status": "ok"}


@app.get("/api/v1/ready")
def ready(db: Session = Depends(get_db)):
    db.execute(text("select 1"))
    return {"status": "ready", "mode": "paper", "live_trading": False,
            "trading_suspended": settings.trading_suspended}
