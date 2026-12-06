import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1.agent import router as agent_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.applications import router as applications_router
from app.api.v1.inbox import router as inbox_router
from app.api.v1.integrations import oauth_router
from app.api.v1.integrations import router as integrations_router
from app.api.v1.operations import router as operations_router
from app.api.v1.resumes import router as resumes_router
from app.api.v1.routes import router
from app.api.v1.search import router as search_router
from app.core.config import ROOT, Settings
from app.core.secrets import DPAPISecretStore
from app.db.database import make_engine, migrate, sessions
from app.integrations.hh.client import FakeHHClient
from app.integrations.hh.real import HHConnection
from app.integrations.llm.chatgpt import ChatGPTConnection
from app.integrations.llm.provider import MockLLMProvider
from app.services.catalog import initialize, refresh_demo
from app.services.jobs import tick
from app.services.search import initialize_profiles


def create_app(settings: Settings | None = None, *, serve_ui: bool = True) -> FastAPI:
    config = settings or Settings()
    hh = FakeHHClient(ROOT / "fixtures" / "hh" / "vacancies.json")
    llm = MockLLMProvider()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(config.db_path)
        scheduler = None
        try:
            migrate(engine)
            app.state.sessions = sessions(engine)
            app.state.refresh_lock = asyncio.Lock()
            app.state.hh_lock = asyncio.Lock()
            app.state.llm_lock = asyncio.Lock()
            app.state.config = config
            app.state.secret_store = DPAPISecretStore(config.db_path.parent / "secrets")
            app.state.chatgpt = ChatGPTConnection(app.state.secret_store, f"http://127.0.0.1:{config.port}/auth/callback")
            app.state.hh_real = HHConnection(app.state.secret_store, f"http://127.0.0.1:{config.port}/api/v1/integrations/hh/callback")
            app.state.hh = hh
            app.state.llm = llm
            with app.state.sessions() as db:
                initialize(db, config.timezone)
                await refresh_demo(db, hh, llm)
                initialize_profiles(db)
            try:
                from apscheduler.schedulers.asyncio import AsyncIOScheduler
                scheduler = AsyncIOScheduler(timezone=config.timezone)
                scheduler.add_job(tick, "interval", seconds=30, args=[app.state.sessions, config.db_path], max_instances=1, coalesce=True)
                scheduler.start()
                app.state.scheduler_available = True
            except ImportError:
                app.state.scheduler_available = False
            yield
        finally:
            if scheduler is not None and scheduler.running:
                scheduler.shutdown(wait=True)
            engine.dispose()

    app = FastAPI(title="CareerPilot Agent", version="3.0.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def local_only(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        origin = request.headers.get("origin")
        if origin and origin not in config.origins:
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if request.headers.get("x-careerpilot-client") != "local":
                return JSONResponse({"detail": "Local client header required"}, status_code=403)
        return await call_next(request)

    app.include_router(router)
    app.include_router(integrations_router)
    app.include_router(oauth_router)
    app.include_router(search_router)
    app.include_router(resumes_router)
    app.include_router(applications_router)
    app.include_router(analytics_router)
    app.include_router(inbox_router)
    app.include_router(operations_router)
    app.include_router(agent_router)
    dist = ROOT / "frontend" / "dist"
    fallback = ROOT / "frontend" / "offline"
    if serve_ui:
        # The agent workspace is implemented in the dependency-free interface.
        # Keep it primary until React feature parity is verified.
        ui = fallback if (fallback / "index.html").is_file() else dist
        if (ui / "index.html").is_file():
            app.mount("/", StaticFiles(directory=ui, html=True), name="frontend")
    return app


app = create_app()
