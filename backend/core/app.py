from fastapi import FastAPI
from fastapi.responses import Response
from contextlib import asynccontextmanager
import asyncio
import logging
import os

from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

from database.database import Database
from services.solution_engine import SolutionEngine
from services.websocket import WebSocketManager
from services.notification_service import NotificationService
from services.mirror_service import MirrorService
from services.topology_service import TopologyService
from services.advice.advice_engine import AdviceEngine
from services.advice.detector_settings import DetectorSettingsService
from services.advice.hubble import StubHubbleClient
from api.routes import create_api_router
from api.auth import get_service_token, get_session_secret
from api.middleware import configure_cors, configure_gzip, configure_exception_handlers

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application"""

    # Global instances
    db = Database()
    solution_engine = SolutionEngine(db=db)  # Pass db for LLM config loading
    websocket_manager = WebSocketManager()
    notification_service = NotificationService(db)
    mirror_service = MirrorService(
        db=db, solution_engine=solution_engine, websocket_manager=websocket_manager
    )
    topology_service = TopologyService()
    hubble_client = StubHubbleClient()
    detector_settings = DetectorSettingsService(db)
    advice_engine = AdviceEngine(
        db=db,
        topology_service=topology_service,
        # Lazy getter: returns ordered providers for target_llm_id or default with failover support
        llm_provider_getter=lambda target_llm_id=None: solution_engine.get_ordered_providers(target_llm_id=target_llm_id),
        hubble_client=hubble_client,
        detector_settings=detector_settings,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Startup
        await db.init_database()
        logger.info("Database initialized")
        # Expose db and websocket_manager on app state for middleware
        app.state.db = db
        app.state.websocket_manager = websocket_manager
        # Ensure auth bootstrap values exist (generates & persists on first boot)
        await get_session_secret(db)
        await get_service_token(db)
        logger.info("Auth bootstrap complete (session secret + service token ready)")
        # Apply optional Helm-configured bootstrap settings (LLMs, notifications, suppressions, teams, etc.)
        from services.helm_bootstrap import apply_helm_bootstrap
        await apply_helm_bootstrap(db, detector_settings=detector_settings)
        # Initialize solution engine (loads LLM config from db or env)
        await solution_engine.initialize()
        logger.info("Solution engine initialized")

        # Start mirror pod cleanup task
        await mirror_service.start_cleanup_task()

        # Start PostgreSQL LISTEN/NOTIFY pub/sub for multi-replica WS + config sync
        async def _on_config_reload(event: str):
            if event == "llm_reload":
                try:
                    await solution_engine.reload_providers()
                    logger.info("Reloaded LLM providers via cross-replica notification")
                except Exception as e:
                    logger.warning(f"Failed cross-replica LLM reload: {e}")

        await websocket_manager.start_pg_pubsub(db, on_config_reload=_on_config_reload)

        # Periodically prune resolved pod failures (>24h old) to prevent unbounded table growth
        async def _prune_resolved_loop():
            import asyncio
            while True:
                try:
                    deleted = await db.prune_resolved_pod_failures(max_age_hours=24)
                    if deleted:
                        logger.info(f"Pruned {deleted} resolved pod_failures older than 24h")
                    raw_ret = await db.get_app_setting("audit_log_retention_days")
                    from api.routes_audit import get_default_audit_retention_days
                    audit_days = int(raw_ret) if raw_ret is not None else get_default_audit_retention_days()
                    pruned_audit = await db.prune_audit_logs(retention_days=audit_days)
                    if pruned_audit:
                        logger.info(f"Pruned {pruned_audit} audit_logs older than {audit_days}d")
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.warning(f"Failed to prune resolved pod_failures: {e}")
                try:
                    await asyncio.sleep(3600)
                except asyncio.CancelledError:
                    break

        import asyncio
        prune_task = asyncio.create_task(_prune_resolved_loop())

        yield

        # Shutdown
        await websocket_manager.stop_pg_pubsub()
        prune_task.cancel()
        try:
            await prune_task
        except asyncio.CancelledError:
            pass
        await mirror_service.stop_cleanup_task()
        # Close shared aiohttp sessions held by long-lived services.
        try:
            await solution_engine.close()
        except Exception:
            logger.warning("solution_engine.close() failed", exc_info=True)
        try:
            await notification_service.close()
        except Exception:
            logger.warning("notification_service.close() failed", exc_info=True)
        await db.close()

    # Create FastAPI app
    app = FastAPI(title="Kure Backend", version="2.6.3", lifespan=lifespan)

    # Configure middleware and exception handlers
    configure_cors(app)
    configure_gzip(app)
    configure_exception_handlers(app)
    from services.audit_service import AuditMiddleware
    app.add_middleware(AuditMiddleware)

    # Health check endpoint (outside of API router for compatibility)
    @app.get("/health")
    async def health_check():
        """Health check endpoint"""
        return {"status": "healthy"}

    # Prometheus metrics endpoint
    @app.get("/metrics")
    async def prometheus_metrics():
        """Prometheus metrics endpoint"""
        return Response(
            content=generate_latest(),
            media_type=CONTENT_TYPE_LATEST,
        )

    # Include routers
    api_router = create_api_router(
        db,
        solution_engine,
        websocket_manager,
        notification_service,
        mirror_service,
        topology_service,
        advice_engine,
    )
    app.include_router(api_router)
    app.include_router(websocket_manager.router)

    return app
