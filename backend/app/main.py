"""Punto de entrada principal de la API FastAPI NexusERP SAT."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import admin, credits, health, movements, products, qr, sat
from app.security import RateLimitMiddleware

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="API segura de control de inventarios, QR, catálogo SAT CFDI 4.0 y créditos.",
    docs_url="/api/docs" if settings.app_env == "development" else None,
    redoc_url=None,
)

app.add_middleware(RateLimitMiddleware, max_requests_per_minute=settings.rate_limit_per_minute)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health.router)
app.include_router(products.router)
app.include_router(sat.router)
app.include_router(movements.router)
app.include_router(credits.router)
app.include_router(qr.router)
app.include_router(admin.router)
