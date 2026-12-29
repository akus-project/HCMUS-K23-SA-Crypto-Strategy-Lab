"""Explicit loopback-only launcher for the trusted, non-deployed demo."""

from __future__ import annotations

import os

import uvicorn

from lab.api import app
from lab.config import ConfigurationError


def main() -> None:
    if os.environ.get("LAB_AUTH_MODE") != "trusted-demo" or os.environ.get("LAB_DEPLOYED"):
        raise ConfigurationError("trusted demo requires explicit local mode")
    app.state.trusted_demo_launcher = True
    uvicorn.run(app, host="127.0.0.1", port=8000, proxy_headers=False)


if __name__ == "__main__":
    main()
