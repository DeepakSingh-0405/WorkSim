from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.learning import router as learning_router
from app.api.profiles import router as profiles_router
from app.api.scenarios import router as scenarios_router
from app.api.sessions import router as sessions_router
from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="WorkSim API", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(profiles_router)
    app.include_router(scenarios_router)
    app.include_router(sessions_router)
    app.include_router(learning_router)

    @app.get("/")
    async def root() -> dict[str, str]:
        return {"service": "worksim-backend", "status": "ok"}

    return app


app = create_app()
