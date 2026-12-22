from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .db import engine
from .routers import accounts, analysis, companies, library

app = FastAPI(title="Sales tax nexus and compliance API", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


@app.exception_handler(RequestValidationError)
async def bad_request(_: Request, exc: RequestValidationError):
    """One readable sentence for the form, plus the field it belongs to. Submitted values are never echoed."""
    fields = [{"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"].removeprefix("Value error, ")} for e in exc.errors()]
    first = fields[0]
    name = first["field"].replace("_", " ")
    return JSONResponse({"detail": f"{name.capitalize()}: {first['message']}." if name else f"{first['message']}.", "fields": fields}, 422)


for module in (accounts, companies, analysis, library):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    with engine.connect() as c:
        c.execute(text("select 1"))
    return {"ok": True}
