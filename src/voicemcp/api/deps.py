"""API-side dependency access. The container itself is built in
voicemcp.bootstrap so the worker process can share the exact same wiring."""

from starlette.requests import Request

# re-exported: routes and tests have historically imported these from here
from voicemcp.bootstrap import Container, build_container  # noqa: F401


def get_container(request: Request) -> Container:
    return request.app.state.container
