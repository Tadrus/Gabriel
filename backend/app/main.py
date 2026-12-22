"""Application factory."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import worker as worker_module
from app.config import get_settings
from app.errors import install_error_handlers
from app.services import Services, build_services


def _include_routers(app: FastAPI) -> None:
    from app.auth.routes import router as auth_router
    from app.calendar_routes import router as calendar_router
    from app.chat.routes import router as chat_router
    from app.evaluations.routes import router as evaluations_router
    from app.memory.routes import router as memory_router
    from app.public.routes import router as public_router
    from app.quota_routes import router as quota_router
    from app.rujukan.routes import router as rujukan_router
    from app.sessions.routes import router as sessions_router
    from app.sources.routes import router as sources_router
    from app.billing.routes import router as billing_router

    for router in (
        auth_router,
        evaluations_router,
        chat_router,
        sessions_router,
        rujukan_router,
        memory_router,
        billing_router,
        public_router,
        calendar_router,
        sources_router,
        quota_router,
    ):
        app.include_router(router)


def create_app(*, worker: bool | None = None, services: Services | None = None) -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Gabriel API")
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    _include_routers(app)
    app.state.services = services or build_services(settings)

    run_worker = worker is not False and settings.worker_enabled

    @app.on_event("startup")
    def _startup() -> None:
        if run_worker:
            worker_module.start_worker(app)

    @app.on_event("shutdown")
    def _shutdown() -> None:
        if run_worker:
            worker_module.stop_worker(app)

    @app.get("/health")
    def _health() -> dict:
        return {"ok": True}

    return app


def __getattr__(name: str):
    """Lazily build the ASGI app so ``from app.main import create_app`` never
    instantiates the real services (uvicorn ``app.main:app`` still works)."""
    if name == "app":
        instance = create_app()
        globals()["app"] = instance
        return instance
    raise AttributeError(name)