from contextlib import asynccontextmanager
from fastapi import FastAPI
from src.services.dependencies import init_app_db
from src.services.courses import router as courses_router
from src.api.admin_routes import router as admin_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_app_db()
    yield


app = FastAPI(
    title="Course Registration System API",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(courses_router)
app.include_router(admin_router)

@app.get("/health")
def health_check():
    return {"status": "ok"}