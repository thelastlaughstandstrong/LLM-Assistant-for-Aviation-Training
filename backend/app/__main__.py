"""Run the backend: python -m backend.app"""

from __future__ import annotations

import logging

import uvicorn

from backend.app.config import LOOPBACK_HOSTS, load_settings
from backend.app.main import create_app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")
    settings = load_settings()
    if settings.backend_host not in LOOPBACK_HOSTS:
        logging.warning("Listening on %s: other computers may reach this API, "
                        "which has no login.", settings.backend_host)
    uvicorn.run(create_app(settings), host=settings.backend_host, port=settings.backend_port)


if __name__ == "__main__":
    main()
