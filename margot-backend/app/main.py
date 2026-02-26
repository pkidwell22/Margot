"""Main FastAPI application entry point."""

import asyncio
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import (
    health,
    chat,
    search,
    auth,
    tts,
    conversations,
    admin,
    google_cloud_connections,
    uploads,
    images,
    coding_practices,
    coding_agent,
    specialized_research,
    light_research,
    deep_research_v2,
    devices,
    skills,
    browser,
    notifications_ws,
    generated_skills,
    recording,
    flows,
    scheduled_tasks,
)

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for FastAPI application."""
    # Force print to console (uvicorn sometimes suppresses logger.info)
    print("\n" + "=" * 80)
    print("MARGOT BACKEND STARTING")
    print("=" * 80)

    logger.info("=" * 80)
    logger.info("MARGOT BACKEND STARTING")
    logger.info("=" * 80)
    logger.info(f"Server: {settings.api_host}:{settings.api_port}")
    logger.info(f"Environment: {settings.environment}")

    # API Key Diagnostics
    logger.info("[API] Checking API keys...")
    if settings.openrouter_api_key:
        masked_key = (
            f"{settings.openrouter_api_key[:10]}...{settings.openrouter_api_key[-10:]}"
        )
        print(f"[OK] OpenRouter API key loaded: {masked_key}")
        logger.info(f"   [OK] OpenRouter API key loaded: {masked_key}")
    else:
        print(f"[ERROR] OpenRouter API key is EMPTY!")
        logger.error(f"   [ERROR] OpenRouter API key is EMPTY!")
        logger.error(f"      Check .env file has OPENROUTER_API_KEY set")

    print(f"[MODEL] Coordinator: {settings.coordinator_model}")
    print(f"[MODEL] Writer: {settings.writer_model}")
    print(f"[MODEL] Fast: {settings.fast_model}")
    print("=" * 80 + "\n")

    logger.info(f"[MODEL] Coordinator: {settings.coordinator_model}")
    logger.info(f"[MODEL] Writer: {settings.writer_model}")
    logger.info(f"[MODEL] Fast: {settings.fast_model}")

    # ElevenLabs TTS Diagnostics
    logger.info("[TTS] ElevenLabs Configuration:")
    if settings.elevenlabs_api_key:
        masked_key = (
            f"{settings.elevenlabs_api_key[:10]}...{settings.elevenlabs_api_key[-10:]}"
            if len(settings.elevenlabs_api_key) > 20
            else "***"
        )
        logger.info(f"   [OK] API key configured: {masked_key}")
        print(f"[TTS] ElevenLabs API key configured: {masked_key}")
    else:
        logger.warning(
            "   [WARNING] ElevenLabs API key not set (TTS will use browser fallback)"
        )
        print("[TTS] ElevenLabs API key not configured - browser TTS will be used")

    if settings.elevenlabs_voice_id:
        logger.info(f"   [OK] Voice ID: {settings.elevenlabs_voice_id}")
    else:
        logger.warning("   [WARNING] Voice ID not configured")

    logger.info("[CORS] CORS Configuration:")
    for origin in settings.cors_origins:
        logger.info(f"   {origin}")
    if settings.allow_all_localhost:
        logger.info(f"   All localhost/* origins (allow_all_localhost=True)")

    # Initialize MCP clients with timeouts to prevent blocking startup
    logger.info("[MCP] Initializing MCP clients (with 30s timeout each)...")
    MCP_INIT_TIMEOUT = 30  # seconds

    # Initialize Desktop Commander
    try:
        from app.mcp.desktop_commander_client import get_desktop_commander_client

        dc_client = await asyncio.wait_for(
            get_desktop_commander_client(), timeout=MCP_INIT_TIMEOUT
        )
        logger.info(
            f"[MCP] Desktop Commander initialized ({len(dc_client.available_tools)} tools)"
        )
        print(
            f"[MCP] Desktop Commander initialized ({len(dc_client.available_tools)} tools)"
        )
    except asyncio.TimeoutError:
        logger.warning(
            f"[MCP] Desktop Commander initialization timed out after {MCP_INIT_TIMEOUT}s - will initialize on first use"
        )
        print(f"[MCP] Desktop Commander timed out - will initialize lazily")
    except Exception as e:
        logger.warning(f"[MCP] Desktop Commander failed: {e}")
        print(f"[MCP] Desktop Commander failed: {e}")

    # Initialize GitHub MCP
    try:
        from app.mcp.github_client import get_github_client

        github_client = await asyncio.wait_for(
            get_github_client(), timeout=MCP_INIT_TIMEOUT
        )
        logger.info(
            f"[MCP] GitHub MCP initialized ({len(github_client.available_tools)} tools)"
        )
        print(
            f"[MCP] GitHub MCP initialized ({len(github_client.available_tools)} tools)"
        )
    except asyncio.TimeoutError:
        logger.warning(
            f"[MCP] GitHub MCP initialization timed out after {MCP_INIT_TIMEOUT}s - will initialize on first use"
        )
        print(f"[MCP] GitHub MCP timed out - will initialize lazily")
    except Exception as e:
        logger.warning(f"[MCP] GitHub MCP failed: {e}")
        print(f"[MCP] GitHub MCP failed: {e}")

    # Initialize Google Cloud MCP
    try:
        from app.mcp.google_cloud_client import get_google_cloud_client
        from app.services.google_oauth import get_oauth_service

        oauth_service = get_oauth_service()

        if oauth_service.is_authenticated():
            gcloud_client = await asyncio.wait_for(
                get_google_cloud_client(), timeout=MCP_INIT_TIMEOUT
            )
            logger.info(
                f"[MCP] Google Cloud initialized ({len(gcloud_client.available_tools)} tools)"
            )
            print(
                f"[MCP] Google Cloud initialized ({len(gcloud_client.available_tools)} tools)"
            )
        else:
            logger.info(
                "[MCP] Google Cloud not authenticated - run POST /api/auth/google/start"
            )
            print(
                "[MCP] Google Cloud not authenticated - run POST /api/auth/google/start"
            )
    except asyncio.TimeoutError:
        logger.warning(
            f"[MCP] Google Cloud initialization timed out after {MCP_INIT_TIMEOUT}s - will initialize on first use"
        )
        print(f"[MCP] Google Cloud timed out - will initialize lazily")
    except Exception as e:
        logger.warning(f"[MCP] Google Cloud initialization failed: {e}")
        logger.info("[MCP] Google Cloud will be available after OAuth authentication")
        print(f"[MCP] Google Cloud failed: {e}")

    # Initialize tool schemas cache (PERFORMANCE OPTIMIZATION)
    print("[CACHE] Initializing tool schemas cache...")
    logger.info("[CACHE] Initializing tool schemas cache...")
    try:
        from app.routers.chat import initialize_tools_cache

        await initialize_tools_cache()
    except Exception as e:
        print(f"[CACHE] Failed to initialize tool cache: {e}")
        logger.error(f"[CACHE] Failed to initialize tool cache: {e}")

    # Log Skills V2 configuration at startup
    logger.info(
        f"[SKILLS_V2] Enabled: {settings.enable_skills_v2} | Skills dir: {settings.skills_dir}"
    )
    print(
        f"[SKILLS_V2] Enabled: {settings.enable_skills_v2} | Skills dir: {settings.skills_dir}"
    )

    # Initialize Skills Manager
    try:
        from app.services.skills_manager import get_skills_manager

        skills_manager = get_skills_manager()
        all_names = list(skills_manager.skills.keys())
        browser_skills = [
            n for n, m in skills_manager.skills.items()
            if m.agent_types and "browser" in m.agent_types
        ]
        msg = (
            f"[SKILLS][STARTUP] skills_dir={settings.skills_dir} "
            f"discovered_total={len(all_names)} "
            f"browser_skill_count={len(browser_skills)}"
        )
        logger.info(msg)
        print(msg)
    except Exception as e:
        logger.warning(f"[SKILLS][STARTUP] Failed to initialize: {e}")

    # LOBSTER2 rollout flags event
    def _derive_lobster2_mode() -> str:
        unified = settings.enable_unified_skill_runtime
        healing = settings.enable_browser_self_healing
        upwork = settings.enable_upwork_adapter
        if not unified and not healing and not upwork:
            return "baseline"
        if unified and not healing and not upwork:
            return "staging"
        if unified and healing and not upwork:
            return "canary"
        if unified and healing and upwork:
            return "full"
        return "custom"

    _lobster2_event = {
        "event": "lobster2.rollout.flags",
        "enable_unified_skill_runtime": settings.enable_unified_skill_runtime,
        "enable_browser_self_healing": settings.enable_browser_self_healing,
        "enable_upwork_adapter": settings.enable_upwork_adapter,
        "mode": _derive_lobster2_mode(),
    }
    logger.info("[LOBSTER2] %s", json.dumps(_lobster2_event))
    print(f"[LOBSTER2] Rollout mode={_lobster2_event['mode']} unified={settings.enable_unified_skill_runtime} healing={settings.enable_browser_self_healing} upwork={settings.enable_upwork_adapter}")

    # Start reminder worker based on worker_mode config
    if settings.worker_mode == "colocated":
        try:
            from app.workers.reminder_worker import ReminderWorker

            reminder_worker = ReminderWorker()
            await reminder_worker.recover_expired_leases()
            await reminder_worker.start()
            app.state.reminder_worker = reminder_worker
            logger.info("[WORKER] Reminder worker started (co-located)")
            print("[WORKER] Reminder worker started (co-located)")
        except Exception as e:
            logger.error(f"[WORKER] Failed to start reminder worker: {e}")
            print(f"[WORKER] Failed to start reminder worker: {e}")
    elif settings.worker_mode == "dedicated":
        logger.info("[WORKER] Worker mode=dedicated; use: python -m app.workers.reminder_worker")
        print("[WORKER] Worker mode=dedicated; use: python -m app.workers.reminder_worker")
    elif settings.worker_mode != "off":
        logger.warning(f"[WORKER] Unknown worker_mode={settings.worker_mode!r}, expected off|colocated|dedicated")
        print(f"[WORKER] Unknown worker_mode={settings.worker_mode!r}")

    # Start periodic maintenance if enabled (Ticket 06)
    maintenance_task = None
    if settings.enable_periodic_maintenance:
        async def _periodic_maintenance():
            """Run registry maintenance on a timer."""
            while True:
                await asyncio.sleep(settings.periodic_maintenance_interval_seconds)
                try:
                    from app.services.deep_research_v2.main_orchestrator import get_main_orchestrator
                    orchestrator = get_main_orchestrator()
                    orchestrator._run_maintenance("periodic")
                    light_research._run_registry_maintenance("periodic")
                    specialized_research._run_registry_maintenance("periodic")
                    logger.info("[MAINTENANCE] Periodic cleanup completed")
                except Exception as e:
                    logger.warning(f"[MAINTENANCE] Periodic cleanup error: {e}")

        maintenance_task = asyncio.create_task(_periodic_maintenance())
        logger.info(
            "[MAINTENANCE] Periodic cleanup enabled (interval=%ds)",
            settings.periodic_maintenance_interval_seconds,
        )
        print(f"[MAINTENANCE] Periodic cleanup enabled (interval={settings.periodic_maintenance_interval_seconds}s)")

    # LOBSTER3-001: Start trace emitter periodic flush
    try:
        from app.services.learning.trace_emitter import start_periodic_flush
        await start_periodic_flush()
        logger.info("[TRACE] Periodic flush task started")
        print("[TRACE] Periodic flush task started")
    except Exception as e:
        logger.error(f"[TRACE] Failed to start periodic flush: {e}")
        print(f"[TRACE] Failed to start periodic flush: {e}")

    # LOBSTER3-007: Start diagnosis worker and digest scheduler
    try:
        from app.services.learning.worker import diagnosis_worker
        from app.services.learning.digest import digest_scheduler
        await diagnosis_worker.start()
        await digest_scheduler.start()
        logger.info("[LEARNING] DiagnosisWorker and DigestScheduler started")
        print("[LEARNING] DiagnosisWorker and DigestScheduler started")
    except Exception as e:
        logger.error(f"[LEARNING] Failed to start learning loop: {e}")
        print(f"[LEARNING] Failed to start learning loop: {e}")

    # Start heartbeat service if enabled
    if settings.heartbeat_enabled:
        try:
            from app.services.heartbeat_service import get_heartbeat_service

            heartbeat_svc = get_heartbeat_service()
            await heartbeat_svc.start()
            app.state.heartbeat_service = heartbeat_svc
            logger.info("[HEARTBEAT] Heartbeat service started")
            print("[HEARTBEAT] Heartbeat service started")
        except Exception as e:
            logger.error(f"[HEARTBEAT] Failed to start: {e}")
            print(f"[HEARTBEAT] Failed to start: {e}")

    # Start task executor if enabled
    if settings.task_executor_enabled:
        try:
            from app.workers.task_executor import TaskExecutor

            task_executor = TaskExecutor()
            await task_executor.start()
            app.state.task_executor = task_executor
            logger.info("[TASK_EXEC] Task executor started (co-located)")
            print("[TASK_EXEC] Task executor started (co-located)")
        except Exception as e:
            logger.error(f"[TASK_EXEC] Failed to start task executor: {e}")
            print(f"[TASK_EXEC] Failed to start task executor: {e}")

    yield

    # Cleanup on shutdown

    # Stop task executor
    if hasattr(app.state, "task_executor"):
        try:
            await app.state.task_executor.stop()
            logger.info("[TASK_EXEC] Task executor stopped")
        except Exception as e:
            logger.warning(f"[TASK_EXEC] Cleanup error: {e}")

    # LOBSTER3-007: Final flush → notify worker → stop worker → stop digest
    try:
        from app.services.learning.trace_emitter import flush_traces
        from app.services.learning.worker import diagnosis_worker
        from app.services.learning.digest import digest_scheduler

        flushed = await flush_traces()
        for conv_id in flushed:
            if conv_id is not None:
                diagnosis_worker.notify(conv_id)
        await diagnosis_worker.stop()
        await digest_scheduler.stop()
        logger.info("[LEARNING] DiagnosisWorker and DigestScheduler stopped")
    except Exception as e:
        logger.warning(f"[LEARNING] Cleanup error: {e}")

    # LOBSTER3-001: Stop trace emitter periodic flush and drain buffer
    try:
        from app.services.learning.trace_emitter import stop_periodic_flush
        await stop_periodic_flush()
        logger.info("[TRACE] Periodic flush stopped and buffer drained")
    except Exception as e:
        logger.warning(f"[TRACE] Cleanup error: {e}")

    # Stop periodic maintenance
    if maintenance_task:
        maintenance_task.cancel()
        logger.info("[MAINTENANCE] Periodic cleanup stopped")

    # Stop heartbeat service
    if hasattr(app.state, "heartbeat_service"):
        try:
            await app.state.heartbeat_service.stop()
            logger.info("[HEARTBEAT] Heartbeat service stopped")
        except Exception as e:
            logger.warning(f"[HEARTBEAT] Cleanup error: {e}")

    # Stop reminder worker
    if hasattr(app.state, "reminder_worker"):
        try:
            await app.state.reminder_worker.stop()
            logger.info("[WORKER] Reminder worker stopped")
        except Exception as e:
            logger.warning(f"[WORKER] Reminder worker cleanup error: {e}")

    # Close APNs HTTP client
    if settings.apns_enabled:
        try:
            from app.services.apns_service import ApnsService
            await ApnsService.get_instance().close()
        except Exception as e:
            logger.warning(f"[APNS] Cleanup error: {e}")

    logger.info("Shutting down Margot backend server...")

    # Close MCP connections
    try:
        from app.mcp.desktop_commander_client import close_desktop_commander_client

        await close_desktop_commander_client()
        logger.info("[MCP] Desktop Commander closed")
    except Exception as e:
        logger.warning(f"[MCP] Desktop Commander cleanup error: {e}")

    try:
        from app.mcp.github_client import close_github_client

        await close_github_client()
        logger.info("[MCP] GitHub MCP closed")
    except Exception as e:
        logger.warning(f"[MCP] GitHub MCP cleanup error: {e}")

    # Close Google Cloud MCP
    try:
        from app.mcp.google_cloud_client import close_google_cloud_client

        await close_google_cloud_client()
        logger.info("[MCP] Google Cloud MCP closed")
    except Exception as e:
        logger.warning(f"[MCP] Google Cloud cleanup error: {e}")


# Create FastAPI application
app = FastAPI(
    title="Margot AI Assistant API",
    description="Backend API for Margot - Your AI Desktop Assistant",
    version="0.1.0",
    lifespan=lifespan,
)


# Raw logging middleware - runs BEFORE CORS (add this middleware LAST so it runs FIRST)
from starlette.middleware.base import BaseHTTPMiddleware


class RawLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS":
            origin = request.headers.get("origin", "NOT SET")
            logger.info(f"[DEBUG] CORS PREFLIGHT: {request.method} {request.url.path}")
            logger.info(f"   Origin: {origin}")

            # Check if origin is allowed
            if origin and origin not in settings.cors_origins:
                if settings.allow_all_localhost and (
                    "localhost" in origin or "127.0.0.1" in origin
                ):
                    logger.info(
                        f"   [OK] Allowing localhost origin (allow_all_localhost=True)"
                    )
                else:
                    logger.warning(f"   [WARNING]  Origin NOT in allowed list!")
                    logger.warning(f"   Allowed origins: {settings.cors_origins}")

        response = await call_next(request)

        if request.method == "OPTIONS":
            logger.info(f"   Response: {response.status_code}")
            if response.status_code != 200:
                logger.error(
                    f"   [ERROR] CORS PREFLIGHT FAILED - Check origin configuration!"
                )

        return response


# Configure CORS (this processes OPTIONS automatically)
# In development, allow all localhost origins for flexibility
cors_origins = settings.cors_origins
if settings.allow_all_localhost and settings.environment == "development":
    # Add wildcard for localhost development (FastAPI will handle specific origins)
    logger.info("[CORS] CORS: Development mode - allowing all localhost origins")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)


# Add raw logging middleware LAST (so it runs FIRST)
app.add_middleware(RawLogMiddleware)

# Include routers
app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(chat.router, prefix="/api", tags=["chat"])
app.include_router(search.router, prefix="/api", tags=["search"])
app.include_router(auth.router, tags=["auth"])
app.include_router(
    google_cloud_connections.router, tags=["google-cloud"]
)  # Multi-connection management
app.include_router(tts.router, prefix="/api", tags=["tts"])
app.include_router(conversations.router, prefix="/api", tags=["conversations"])
app.include_router(admin.router, prefix="/api", tags=["admin"])
app.include_router(uploads.router, prefix="/api", tags=["files"])
app.include_router(images.router, tags=["images"])  # Nano Banana image generation
app.include_router(
    coding_practices.router, prefix="/api", tags=["coding-practices"]
)  # Freya RAG system
app.include_router(
    coding_agent.router, prefix="/api", tags=["coding-agent"]
)  # Freya coding subagent
app.include_router(
    specialized_research.router, tags=["specialized-research"]
)  # Legacy - backward compat
app.include_router(
    light_research.router, tags=["light-research"]
)  # Light Research (4-agent, fast, cheap)
app.include_router(
    deep_research_v2.router, tags=["deep-research-v2"]
)  # Deep Research V2 (coming soon)
app.include_router(
    devices.router, prefix="/api", tags=["devices"]
)  # iOS device registration
app.include_router(
    skills.router, prefix="/api", tags=["skills"]
)  # Agent Skills management
app.include_router(
    browser.router, prefix="/api", tags=["browser"]
)  # Browser control status
app.include_router(
    recording.router, prefix="/api", tags=["recording"]
)  # Teach Margot recording
app.include_router(
    flows.router, prefix="/api", tags=["flows"]
)  # Flow versioning (TEACH-004)
app.include_router(
    notifications_ws.router, tags=["notifications-ws"]
)  # WebSocket notifications (no prefix — path includes /api/ws/)
app.include_router(
    generated_skills.router, tags=["generated-skills"]
)  # Generated skills management (LOBSTER-05)
app.include_router(
    scheduled_tasks.router, prefix="/api", tags=["scheduled-tasks"]
)  # Scheduled tasks management


# Log all registered routes for debugging
logger.info("[ROUTES] Registered routes:")
for route in app.routes:
    if hasattr(route, "methods") and hasattr(route, "path"):
        methods = ", ".join(sorted(route.methods)) if route.methods else "N/A"
        logger.info(f"   {methods:30} {route.path}")


@app.get("/")
async def root():
    """Root endpoint."""
    return {"app": "Margot AI Assistant", "version": "0.1.0", "status": "running"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
    )
