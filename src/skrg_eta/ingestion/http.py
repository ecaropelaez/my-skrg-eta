"""Utilidades HTTP compartidas por los clientes de ingesta."""

import requests

USER_AGENT = "skrg-eta/0.1 (aviation data learning project)"
DEFAULT_TIMEOUT = 20


class RateLimited(Exception):
    """La API respondió 429. `retry_after` en segundos (si la API lo indicó)."""

    def __init__(self, source: str, retry_after: float | None):
        super().__init__(f"{source}: rate limited (retry after {retry_after}s)")
        self.source = source
        self.retry_after = retry_after


def new_session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s
