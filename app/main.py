from fastapi import FastAPI

from app.api.routes.auth import router as auth_router
from app.api.routes.cart import router as cart_router
from app.api.routes.discovery import router as discovery_router
from app.api.routes.eval import router as evaluator_router
from app.api.routes.health import router as health_router
from app.api.routes.orders import router as orders_router


app = FastAPI(title="Twiggy Genie API")
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(evaluator_router)
app.include_router(discovery_router)
app.include_router(cart_router)
app.include_router(orders_router)
