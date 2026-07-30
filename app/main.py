import json
import shutil
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import agent, auth, config, ingest, llm, store

app = FastAPI(title="Local AI", version="0.1.0")
app.add_middleware(auth.AuthMiddleware)


class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[Message]
    model: str | None = None
    use_tools: bool = True


class LoginRequest(BaseModel):
    password: str


@app.get("/login")
async def login_page() -> FileResponse:
    return FileResponse(config.ROOT / "app" / "static" / "login.html")


@app.post("/api/login")
async def login(request: LoginRequest) -> JSONResponse:
    if not auth.enabled:
        return JSONResponse({"ok": True, "note": "no password configured"})
    if not auth.check_password(request.password):
        return JSONResponse({"detail": "wrong password"}, status_code=401)
    return auth.set_cookie(JSONResponse({"ok": True}))


@app.post("/api/logout")
async def logout() -> JSONResponse:
    response = JSONResponse({"ok": True})
    response.delete_cookie(auth.COOKIE)
    return response


@app.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    if auth.enabled and not auth.valid(request.cookies.get(auth.COOKIE)):
        return {"auth": "enabled", "authenticated": False}
    try:
        models = await llm.list_models()
        ollama = "up"
    except llm.OllamaError as exc:
        models, ollama = [], f"down ({exc})"
    return {
        "auth": "enabled" if auth.enabled else "disabled",
        "authenticated": True,
        "ollama": ollama,
        "ollama_url": config.OLLAMA_URL,
        "models": models,
        "chat_model": config.CHAT_MODEL,
        "embed_model": config.EMBED_MODEL,
        "vision_model": config.VISION_MODEL,
        "documents": len(store.list_documents()),
    }


@app.get("/api/documents")
async def documents() -> list[dict[str, Any]]:
    return store.list_documents()


@app.delete("/api/documents/{doc_id}")
async def remove_document(doc_id: int) -> dict[str, bool]:
    if not store.delete_document(doc_id):
        raise HTTPException(status_code=404, detail="document not found")
    return {"deleted": True}


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)) -> dict[str, Any]:
    name = Path(file.filename or "upload.bin").name
    target = config.UPLOAD_DIR / f"{int(time.time())}-{name}"
    with target.open("wb") as handle:
        shutil.copyfileobj(file.file, handle)
    try:
        return await ingest.ingest_file(target, original_name=name)
    except ingest.UnsupportedFile as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except llm.OllamaError as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/files/{name}")
async def output_file(name: str) -> FileResponse:
    path = config.OUTPUT_DIR / Path(name).name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="file not found")
    return FileResponse(path)


@app.post("/api/chat")
async def chat(request: ChatRequest) -> StreamingResponse:
    history = [message.model_dump() for message in request.messages]

    async def events():
        try:
            async for event in agent.run(history, model=request.model, use_tools=request.use_tools):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except llm.OllamaError as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


app.mount("/", StaticFiles(directory=config.ROOT / "app" / "static", html=True), name="static")
