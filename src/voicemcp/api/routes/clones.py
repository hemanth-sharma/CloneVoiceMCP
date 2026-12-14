"""Clone submission and job polling."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response

from voicemcp.api.deps import Container, get_container
from voicemcp.api.presenters import job_out
from voicemcp.api.schemas import CloneIn, JobOut, SubmitOut
from voicemcp.domain.errors import JobNotFoundError, RateLimitedError

router = APIRouter(prefix="/v1", tags=["clones"])

ContainerDep = Annotated[Container, Depends(get_container)]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]


@router.post("/clones", status_code=202, response_model=SubmitOut)
def submit_clone(
    body: CloneIn,
    response: Response,
    request: Request,
    container: ContainerDep,
    idempotency_key: IdempotencyKey = None,
) -> SubmitOut:
    # token bucket per client IP; the queue's own bound is the backstop
    client_ip = request.client.host if request.client else "unknown"
    if not container.rate_limiter.acquire(client_ip):
        raise RateLimitedError("too many submissions; retry shortly")

    result = container.clone_service.submit(body.text, idempotency_key=idempotency_key)
    # a replay already exists; 200 instead of 202 signals "nothing new"
    if result.replayed:
        response.status_code = 200
    response.headers["Location"] = f"/v1/jobs/{result.job.id}"
    return SubmitOut(
        job_id=result.job.id,
        status=result.job.status.value,
        replayed=result.replayed,
        idempotency_key=result.job.idempotency_key,
        poll_url=f"/v1/jobs/{result.job.id}",
    )


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, container: ContainerDep) -> JobOut:
    try:
        job = container.clone_service.get_job(job_id)
    except KeyError:
        raise JobNotFoundError(f"no job with id {job_id!r}") from None
    return job_out(job)
