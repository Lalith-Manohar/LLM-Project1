"""NEXORA - AI-Powered Retail Management & Intelligence System
FastAPI Application Entry Point
"""

import asyncio
from contextlib import asynccontextmanager
import logging
import threading
from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError as SQLAlchemyOperationalError
from app.core.config import settings
from app.api.routes import api_router
from app.db.session import get_session_factory
from app.schemas.forecast import ReadinessResponse, ComponentReadiness
from app.services.alert_service import alert_service
from app.services.audit_service import outbox_worker
from app.services.prediction_service import prediction_service
from app.services.historical_data_service import historical_data_service
from app.services.experimental_prediction_service import experimental_prediction_service
from app.services.setup_service import get_db_readiness

logger = logging.getLogger(__name__)
_outbox_thread_lock = threading.Lock()
_outbox_thread: threading.Thread | None = None
_outbox_stop_event: threading.Event | None = None
_alert_monitor_task: asyncio.Task[None] | None = None
_alert_monitor_stop_event: asyncio.Event | None = None


def _execute_alert_monitoring_cycle() -> dict[str, int]:
    """Run one synchronous SYS-03 monitoring cycle using an isolated DB session."""
    session_factory = get_session_factory()
    with session_factory() as db:
        return alert_service.run_monitoring_cycle(db)


async def _run_alert_monitor_loop(
    stop_event: asyncio.Event,
    interval_seconds: int,
    initial_delay_seconds: int | None = None,
) -> None:
    """Async periodic SYS-03 alert monitoring loop (single-process Uvicorn setup)."""
    interval = max(1, int(interval_seconds))
    initial_delay = min(5, interval) if initial_delay_seconds is None else max(0, int(initial_delay_seconds))
    logger.info("[SYS-03 Alert Monitor] Started (interval=%ss)", interval)
    try:
        if initial_delay > 0:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=initial_delay)
                return
            except asyncio.TimeoutError:
                pass
        while not stop_event.is_set():
            try:
                counts = await asyncio.to_thread(_execute_alert_monitoring_cycle)
                logger.info(
                    "[SYS-03 Alert Monitor] Cycle completed: inventory_created=%s, procurement_created=%s",
                    counts["inventory_created"],
                    counts["procurement_created"],
                )
            except Exception as exc:
                logger.warning("[SYS-03 Alert Monitor] Cycle failed: %s", exc)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                continue
    finally:
        logger.info("[SYS-03 Alert Monitor] Stopped cleanly.")


def _run_outbox_worker_loop(stop_event: threading.Event) -> None:
    """Background loop delivering Tier 2 audit_outbox rows into audit_logs."""
    while not stop_event.is_set():
        claimed = 0
        try:
            session_factory = get_session_factory()
            result = outbox_worker.process_batch(
                session_factory,
                batch_size=50,
                stop_event=stop_event,
            )
            claimed = result.claimed
        except Exception as exc:
            logger.warning("SYS-02 outbox worker iteration failed: %s", exc)
        if claimed == 0:
            stop_event.wait(timeout=1.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager: independently initializes ML models and historical dataset."""
    print("[NEXORA Startup] Initializing application lifespan...")

    # 1. Independent ML model loading & verification
    try:
        prediction_service.load_models()
    except Exception as e:
        print(f"[NEXORA Startup ERROR] ML model initialization failed: {e}")

    # 2. Independent historical demand dataset indexing & schema validation
    try:
        historical_data_service.load_dataset()
    except Exception as e:
        print(f"[NEXORA Startup ERROR] Historical dataset initialization failed: {e}")

    # 3. Independent Task 12 experimental ML model loading & verification
    try:
        experimental_prediction_service.load_models()
    except Exception as e:
        print(f"[NEXORA Startup WARNING] Task 12 experimental ML model initialization failed: {e}")

    # 4. Independent point-in-time price service initialization
    try:
        from ml.src.point_in_time_price import pit_price_service
        pit_price_service.ensure_loaded()
    except Exception as e:
        print(f"[NEXORA Startup WARNING] Point-in-time price service initialization failed: {e}")

    # 5. Start coordinated SYS-02 Tier 2 audit_outbox delivery worker
    global _outbox_thread, _outbox_stop_event
    with _outbox_thread_lock:
        if _outbox_thread is None or not _outbox_thread.is_alive():
            _outbox_stop_event = threading.Event()
            _outbox_thread = threading.Thread(
                target=_run_outbox_worker_loop,
                args=(_outbox_stop_event,),
                name="nexora-outbox-worker",
                daemon=True,
            )
            _outbox_thread.start()

    # 6. Start single-process SYS-03 background smart alert monitoring task
    global _alert_monitor_task, _alert_monitor_stop_event
    if _alert_monitor_task is None or _alert_monitor_task.done():
        _alert_monitor_stop_event = asyncio.Event()
        _alert_monitor_task = asyncio.create_task(
            _run_alert_monitor_loop(_alert_monitor_stop_event, settings.ALERT_MONITOR_INTERVAL_SECONDS),
            name="nexora-sys03-alert-monitor",
        )

    yield
    if _alert_monitor_stop_event is not None:
        _alert_monitor_stop_event.set()
    if _alert_monitor_task is not None and not _alert_monitor_task.done():
        try:
            await asyncio.wait_for(_alert_monitor_task, timeout=3.0)
        except asyncio.TimeoutError:
            _alert_monitor_task.cancel()
    _alert_monitor_task = None
    _alert_monitor_stop_event = None
    with _outbox_thread_lock:
        if _outbox_stop_event is not None:
            _outbox_stop_event.set()
        if _outbox_thread is not None and _outbox_thread.is_alive():
            _outbox_thread.join(timeout=3.0)
        _outbox_thread = None
        _outbox_stop_event = None
    print("[NEXORA Shutdown] Application shutting down cleanly.")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Backend API services for demand forecasting, inventory management, and retail intelligence.",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS Middleware setup for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers under standard prefix /api/v1
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.exception_handler(SQLAlchemyOperationalError)
def handle_db_operational_error(_request: Request, _exc: SQLAlchemyOperationalError):
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": "Database is not configured or unavailable. Complete the MySQL setup wizard."
        },
    )


@app.get("/", tags=["General"], summary="Root endpoint")
def root():
    """Welcome endpoint providing service metadata."""
    return {
        "project": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "status": "online",
        "documentation": "/docs"
    }


@app.get("/health", tags=["General"], summary="Liveness check endpoint")
def health_check():
    """Service liveness check indicating that the FastAPI process is active.
    
    Returns 200 OK as long as the HTTP process is alive and responsive.
    Does not imply that machine learning models or inference datasets are loaded.
    """
    return {
        "status": "healthy",
        "service": "backend",
        "version": settings.VERSION
    }


@app.get(
    "/ready",
    response_model=ReadinessResponse,
    tags=["General"],
    summary="Readiness check endpoint",
    responses={
        200: {"description": "All inference services are ready"},
        503: {"description": "One or more critical inference subsystems are not ready"}
    }
)
def readiness_check(response: Response, require_db: bool = False) -> ReadinessResponse:
    """Service readiness probe verifying ML models, historical dataset, and optional DB readiness."""
    models_status = prediction_service.get_status()
    data_status = historical_data_service.get_status()
    exp_status = experimental_prediction_service.get_status()
    exp_component = ComponentReadiness(**exp_status) if (exp_status.get("models_count", 0) > 0 or exp_status.get("ready")) else None
    db_component = get_db_readiness()

    ml_ready = bool(models_status["ready"] and data_status["ready"])
    fully_ready = bool(ml_ready and db_component.ready)

    if not ml_ready or (require_db and not db_component.ready):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="not_ready",
            service="backend",
            version=settings.VERSION,
            models=ComponentReadiness(**models_status),
            historical_data=ComponentReadiness(**data_status),
            experimental_models=exp_component,
            database=db_component,
        )

    return ReadinessResponse(
        status="ready" if fully_ready else "degraded",
        service="backend",
        version=settings.VERSION,
        models=ComponentReadiness(**models_status),
        historical_data=ComponentReadiness(**data_status),
        experimental_models=exp_component,
        database=db_component,
    )


# API v1 route aliases for consistency
@app.get(f"{settings.API_V1_STR}/health", include_in_schema=False)
def api_v1_health():
    return health_check()


@app.get(f"{settings.API_V1_STR}/ready", include_in_schema=False)
def api_v1_ready(response: Response, require_db: bool = False):
    return readiness_check(response, require_db=require_db)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
