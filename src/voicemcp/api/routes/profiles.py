"""Profile endpoints: create from upload, read the active one."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from voicemcp.api.deps import Container, get_container
from voicemcp.api.presenters import profile_out
from voicemcp.api.schemas import ProfileOut
from voicemcp.api.uploads import read_limited
from voicemcp.domain.errors import NoActiveProfileError

router = APIRouter(prefix="/v1", tags=["profiles"])

ContainerDep = Annotated[Container, Depends(get_container)]


@router.post("/profiles", status_code=201, response_model=ProfileOut)
async def create_profile(
    file: Annotated[UploadFile, File(...)],
    consent: Annotated[bool, Form(...)],
    container: ContainerDep,
) -> ProfileOut:
    content = await read_limited(file, container.settings.max_upload_bytes)
    profile = container.profile_service.create_from_upload(content, consent=consent)
    return profile_out(profile)


@router.get("/profiles/active", response_model=ProfileOut)
def get_active_profile(container: ContainerDep) -> ProfileOut:
    try:
        profile = container.profile_service.get_active()
    except KeyError:
        raise NoActiveProfileError(
            "no active voice profile; record or upload a sample first"
        ) from None
    return profile_out(profile)
