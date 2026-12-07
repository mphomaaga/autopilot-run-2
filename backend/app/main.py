from fastapi import FastAPI

from app import config  # noqa: F401  (refuses to start without JWT_SECRET)
from app.api import admin, auth, bookings, labs
from app.api.errors import register_error_handlers

app = FastAPI(title="Lab booking")
register_error_handlers(app)

app.include_router(auth.router)
app.include_router(labs.router)
app.include_router(bookings.router)
app.include_router(admin.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
