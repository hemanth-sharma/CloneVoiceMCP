"""API entrypoint: python -m voicemcp.api"""

import uvicorn

from voicemcp.api.app import create_app
from voicemcp.config import Settings
from voicemcp.logging import setup_logging


def main() -> None:
    settings = Settings()
    setup_logging(settings.log_level)
    app = create_app(settings=settings)
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        access_log=False,
        log_config=None,
    )


if __name__ == "__main__":
    main()
