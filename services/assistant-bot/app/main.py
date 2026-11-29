from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from .backend_client import BackendClient
from .handlers import handle_update


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.backend = BackendClient()
    yield
    await app.state.backend.aclose()


app = FastAPI(title="Green Novo Assistant Bot", lifespan=lifespan)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.post("/webhook/max")
async def max_webhook(request: Request):
    """
    Приём webhook-событий Max.

    TODO(команда 4): проверка подписи запроса и сверка схемы с Bot API Max;
    при необходимости — отправка ответа через API, а не в теле ответа.
    """
    payload = await request.json()
    reply = await handle_update(payload, request.app.state.backend)
    if reply:
        return {"text": reply}
    return {"ok": True}
