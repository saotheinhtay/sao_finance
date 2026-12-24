from fastapi import FastAPI

app = FastAPI(
    title="SAO Finance API",
    version="0.1.0",
    description="Multi-tenant financial services platform API.",
)


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
