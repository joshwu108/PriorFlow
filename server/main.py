"""
PriorFlow Orchestration Server.

FastAPI application that dispatches Browser Use agents and serves data to the frontend.
Owned by Dev 1 (Infrastructure Architect).
"""

from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from server.auth import require_api_key
from server.config import settings
from server.security_middleware import SecurityHeadersMiddleware, constant_time_compare_strings
from server.observability import initialize_laminar, shutdown_laminar
from server.services.convex_client import convex_client

initialize_laminar()

from server.routes import patients, eligibility, pa_requests, agents, memory, intake, ehr_integration

app = FastAPI(
    title="PriorFlow API",
    description="Prior Authorization Agent Orchestration Server",
    version="0.1.0",
)

_origins = [
    f"http://localhost:{settings.FRONTEND_PORT}",
    "http://localhost:3000",
    "http://localhost:5173",
    "http://localhost:5174",
]
if settings.FRONTEND_URL:
    _origins.append(settings.FRONTEND_URL)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(
    SecurityHeadersMiddleware,
    enable_hsts=settings.SECURITY_ENABLE_HSTS,
)
_hosts = [h.strip() for h in settings.ALLOWED_HOSTS.split(",") if h.strip()]
if _hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_hosts)

_auth = [Depends(require_api_key)]

app.include_router(patients.router, prefix="/api/patients", tags=["patients"], dependencies=_auth)
app.include_router(intake.router, prefix="/api/intake", tags=["intake"], dependencies=_auth)
app.include_router(eligibility.router, prefix="/api/eligibility", tags=["eligibility"], dependencies=_auth)
app.include_router(pa_requests.router, prefix="/api/pa", tags=["pa_requests"], dependencies=_auth)
app.include_router(agents.router, prefix="/api/agents", tags=["agents"], dependencies=_auth)
app.include_router(memory.router, prefix="/api/memory", tags=["memory"], dependencies=_auth)
app.include_router(ehr_integration.router, prefix="/api/v1", tags=["ehr_integration"], dependencies=_auth)


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "service": "priorflow",
        "convexEnabled": convex_client.enabled,
        "convexUrlConfigured": bool(settings.CONVEX_URL),
        "convexDeployKeyConfigured": bool(settings.CONVEX_DEPLOY_KEY),
    }


@app.get("/health", include_in_schema=False)
async def root_health_check():
    return await health_check()


@app.post("/api/webhooks/agentmail")
async def agentmail_webhook(request: Request, payload: dict = Body(...)):
    """Receive inbound email events from Agentmail.

    When a payer or CoverMyMeds sends an email to a PA inbox,
    this triggers a status check for the associated MRN.

    When AGENTMAIL_WEBHOOK_SECRET is configured, callers must send the same value in
    the X-Priorflow-Webhook-Secret header (constant-time verified).
    """
    import logging

    _logger = logging.getLogger(__name__)
    wh_secret = settings.AGENTMAIL_WEBHOOK_SECRET
    if wh_secret:
        presented = request.headers.get("X-Priorflow-Webhook-Secret", "")
        if not constant_time_compare_strings(presented, wh_secret):
            raise HTTPException(status_code=403, detail="Invalid webhook authentication")
    inbox_username = payload.get("inbox", {}).get("username", "")
    if inbox_username.startswith("pa-"):
        mrn = inbox_username[3:].upper()
        _logger.info("Agentmail webhook: inbound email for %s", mrn)
        try:
            from server.services import orchestrator
            await orchestrator.dispatch_status_check(mrn)
        except Exception:
            _logger.warning("Failed to dispatch status check from webhook", exc_info=True)
    return {"status": "ok"}


@app.on_event("shutdown")
async def on_shutdown():
    shutdown_laminar()
