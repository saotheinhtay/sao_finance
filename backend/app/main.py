from fastapi import FastAPI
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

app = FastAPI(title=settings.app_name, version="1.0.0")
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
