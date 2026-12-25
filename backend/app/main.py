from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.api.auth import router
from app.core.config import settings
from app.database import engine
from app.database import Base
from app.database import SessionLocal
from app.models import models as _models
from app.services.seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, settings.dataset_dir)
    finally:
        db.close()
    yield


app = FastAPI(title="TWIGGY GENIE Phase 1", lifespan=lifespan)
app.include_router(router)
