from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import ai, auth, calendars, employees, organization, overview, rosters, search
from app.core.config import settings

app = FastAPI(
    title="RosterFlow API",
    description="Intelligent Workforce Planning & Operations Management",
    version="1.0.0",
)

allowed_origins = [
    origin.strip()
    for origin in settings.CORS_ORIGINS.split(",")
    if origin.strip() and origin.strip() != "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Never expose internal database errors or stack traces to clients."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An unexpected internal error occurred."},
    )


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api/v1")
app.include_router(overview.router, prefix="/api/v1")
app.include_router(employees.router, prefix="/api/v1")
app.include_router(organization.router, prefix="/api/v1")
app.include_router(calendars.router, prefix="/api/v1")
app.include_router(rosters.router, prefix="/api/v1")
app.include_router(ai.router, prefix="/api/v1")
app.include_router(search.router, prefix="/api/v1")
