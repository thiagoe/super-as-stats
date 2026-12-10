from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import Base, SessionLocal, engine
from app.db.clickhouse import setup_clickhouse_tables
from app.db.timescale_setup import apply_timescale_setup
from app.jobs.as_info_refresh import run_as_info_refresh
from app.jobs.bucket_gap_detector import run_bucket_gap_detector
from app.jobs.retention_sync import run_retention_sync
from app.jobs.peeringdb_sync import run_peeringdb_sync
from app.jobs.traffic_rollup import run_traffic_rollup
from app.jobs import runner as job_runner
import app.models  # noqa: F401 — side-effect: registers all models with Base
from app.models import User
from app.services.settings import ensure_default_settings

settings = get_settings()


def bootstrap_admin():
    db = SessionLocal()
    try:
        ensure_default_settings(db)
        admin_exists = db.query(User).filter(User.role == "admin").count() > 0
        if not admin_exists and settings.bootstrap_admin_username and settings.bootstrap_admin_email:
            password = settings.read_bootstrap_password()
            if password:
                db.add(
                    User(
                        name="Bootstrap Admin",
                        username=settings.bootstrap_admin_username,
                        email=settings.bootstrap_admin_email,
                        password_hash=hash_password(password),
                        role="admin",
                        is_active=True,
                    )
                )
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    apply_timescale_setup(engine)
    setup_clickhouse_tables()
    bootstrap_admin()
    job_runner.register("as_info_refresh", 3600, run_as_info_refresh)
    job_runner.register("bucket_gap_detector", 300, run_bucket_gap_detector)
    job_runner.register("retention_sync", 3600, run_retention_sync)
    job_runner.register("traffic_rollup", 300, run_traffic_rollup)
    job_runner.register("peeringdb_sync", 86400, run_peeringdb_sync)
    job_runner.start_all()
    yield
    job_runner.stop_all()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router)
