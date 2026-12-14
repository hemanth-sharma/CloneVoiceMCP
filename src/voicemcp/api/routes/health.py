"""Operational endpoints: liveness, readiness, metrics."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, PlainTextResponse

from voicemcp.api.deps import Container, get_container

router = APIRouter(tags=["ops"])

ContainerDep = Annotated[Container, Depends(get_container)]


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(container: ContainerDep) -> JSONResponse:
    try:
        # cheapest real probe: store round-trip
        key = container.store.save(b"probe", ext="wav")
        container.store.delete(key)
    except Exception:
        return JSONResponse(status_code=503, content={"status": "degraded"})
    return JSONResponse(content={"status": "ok", "queue_depth": container.queue.depth})


@router.get("/metrics", response_class=PlainTextResponse)
def metrics(container: ContainerDep) -> PlainTextResponse:
    container.metrics.gauge("voicemcp_queue_depth", container.queue.depth)
    return PlainTextResponse(container.metrics.render())
