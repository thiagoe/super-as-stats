from fastapi import APIRouter

from app.api import audit, auth, collector_listeners, health, links, routers, settings, traffic, users

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(settings.router)
api_router.include_router(links.router)
api_router.include_router(collector_listeners.router)
api_router.include_router(routers.router)
api_router.include_router(audit.router)
api_router.include_router(traffic.router)
