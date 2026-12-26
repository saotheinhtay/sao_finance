import logging
import time

from fastapi import FastAPI, Request
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest
from app.core.observability import configure_logging, record_http_request, request_id as make_request_id
from fastapi.middleware.cors import CORSMiddleware
from app.api.health import router as health_router
from app.api.auth import router as auth_router
from app.api.organizations import router as organizations_router
from app.api.members import router as members_router
from app.api.merchants import router as merchants_router
from app.api.payment_intents import router as payment_intents_router
from app.api.ledger import router as ledger_router
from app.api.providers import router as providers_router
from app.api.commercial import router as commercial_router
from app.api.settlements import router as settlements_router
from app.api.loyalty import router as loyalty_router
from app.api.invitations import router as invitations_router
from app.core.config import settings

configure_logging()
logger = logging.getLogger("sao.http")

app = FastAPI(title=settings.app_name, version="1.0.0")


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    correlation_id = make_request_id(request.headers.get("x-request-id"))
    started = time.perf_counter()
    status_code = 500
    route = "unmatched"
    try:
        response = await call_next(request)
        status_code = response.status_code
        route_obj = request.scope.get("route")
        route = getattr(route_obj, "path", "unmatched")
        response.headers["X-Request-ID"] = correlation_id
        return response
    except Exception:
        logger.exception(
            "request_failed",
            extra={"event": "request_failed", "request_id": correlation_id,
                   "method": request.method, "route": route, "status_code": 500},
        )
        raise
    finally:
        duration = time.perf_counter() - started
        record_http_request(request.method, route, status_code, duration)
        logger.info(
            "http_request",
            extra={"event": "http_request", "request_id": correlation_id,
                   "method": request.method, "route": route,
                   "status_code": status_code, "duration_ms": round(duration * 1000, 2)},
        )


@app.get("/metrics", include_in_schema=False)
def metrics(request: Request):
    if not settings.metrics_enabled:
        return Response(status_code=404)
    expected = settings.metrics_token
    supplied = request.headers.get("authorization", "")
    import hmac
    if not expected or not hmac.compare_digest(supplied, f"Bearer {expected}"):
        return Response(status_code=404)
    return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Provider-Timestamp", "X-Provider-Signature"],
)
app.include_router(health_router)
app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(organizations_router, prefix=settings.api_v1_prefix)
app.include_router(members_router, prefix=settings.api_v1_prefix)
app.include_router(merchants_router, prefix=settings.api_v1_prefix)
app.include_router(payment_intents_router, prefix=settings.api_v1_prefix)
app.include_router(ledger_router, prefix=settings.api_v1_prefix)
app.include_router(providers_router, prefix=settings.api_v1_prefix)
app.include_router(commercial_router, prefix=settings.api_v1_prefix)
app.include_router(settlements_router, prefix=settings.api_v1_prefix)
app.include_router(loyalty_router, prefix=settings.api_v1_prefix)
app.include_router(invitations_router, prefix=settings.api_v1_prefix)
