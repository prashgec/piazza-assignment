from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Callable

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database import Base, make_engine
from app.rules import utc_now


def create_app(settings: Settings, clock: Callable[[], datetime] = utc_now) -> FastAPI:
    """Create a FastAPI application with the given settings and clock function."""
    engine = make_engine(settings.database_url)
    sessions = sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app):
        Base.metadata.create_all(engine)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Piazza API", version=settings.version, lifespan=lifespan,
                  description="Authenticated discussion posts, topic browsing, reactions and comments. All dates use UTC.")
    app.state.engine = engine
    app.state.sessions = sessions
    app.state.settings = settings
    app.state.clock = clock


    # Add middleware, routes, and other configurations here
    # For example:
    # app.add_middleware(SomeMiddleware)
    # app.include_router(some_router)

    return app