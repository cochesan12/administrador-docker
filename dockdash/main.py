"""API REST y servidor de la interfaz web."""
from __future__ import annotations

import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

import docker
from docker.errors import APIError, NotFound
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .service import parse_stats, summarize_container, summarize_image

STATIC_DIR = Path(__file__).resolve().parent / "static"
CONTAINER_ID = PathParam(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$", description="ID o nombre del contenedor")

app = FastAPI(title="Docker Dashboard", version=__version__,
              description="Contenedores, imágenes, consumo de recursos y registros de Docker, con inicio, parada y reinicio.")
_client = None


def get_client():
    global _client
    if _client is None:
        try:
            client = docker.from_env()
            client.ping()
            _client = client
        except Exception as exc:  # socket ausente, sin permisos, demonio apagado…
            raise HTTPException(503, f"No se pudo conectar con Docker: {exc}")
    return _client


def require_token(authorization: str | None = Header(default=None)) -> None:
    """Si DOCKDASH_TOKEN está definido, exige `Authorization: Bearer <token>`."""
    token = os.environ.get("DOCKDASH_TOKEN")
    if token:
        given = (authorization or "").removeprefix("Bearer ").strip()
        if not secrets.compare_digest(given.encode(), token.encode()):
            raise HTTPException(401, "Token inválido o ausente")


@app.exception_handler(NotFound)
async def not_found_handler(_, exc: NotFound):
    return JSONResponse({"detail": exc.explanation or "No encontrado"}, status_code=404)


@app.exception_handler(APIError)
async def docker_error_handler(_, exc: APIError):
    return JSONResponse({"detail": exc.explanation or str(exc)}, status_code=502)


api = APIRouter(prefix="/api", dependencies=[Depends(require_token)])


@api.get("/info", tags=["Sistema"])
def info(client=Depends(get_client)):
    containers = client.containers.list(all=True)
    return {"docker_version": client.version().get("Version"), "containers": len(containers),
            "running": sum(c.status == "running" for c in containers), "images": len(client.images.list()),
            "auth_required": bool(os.environ.get("DOCKDASH_TOKEN"))}


@api.get("/containers", tags=["Contenedores"])
def list_containers(all: bool = True, client=Depends(get_client)):
    return [summarize_container(c) for c in client.containers.list(all=all)]


@api.get("/stats", tags=["Contenedores"])
def container_stats(client=Depends(get_client)):
    """Consumo de CPU, memoria y red de los contenedores en ejecución (id → métricas)."""
    def one(c):
        try:
            return c.short_id, parse_stats(c.stats(stream=False))
        except APIError:
            return c.short_id, None
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(one, client.containers.list()))


@api.get("/containers/{cid}/logs", tags=["Contenedores"])
def container_logs(cid: str = CONTAINER_ID, tail: int = Query(200, ge=1, le=2000), client=Depends(get_client)):
    container = client.containers.get(cid)
    return {"id": container.short_id, "logs": container.logs(tail=tail, timestamps=True).decode("utf-8", "replace")}


@api.post("/containers/{cid}/{action}", tags=["Contenedores"])
def container_action(action: Literal["start", "stop", "restart"], cid: str = CONTAINER_ID, client=Depends(get_client)):
    container = client.containers.get(cid)
    container.start() if action == "start" else getattr(container, action)(timeout=10)
    container.reload()
    return summarize_container(container)


@api.get("/images", tags=["Imágenes"])
def list_images(client=Depends(get_client)):
    return [summarize_image(i) for i in client.images.list()]


app.include_router(api)
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
