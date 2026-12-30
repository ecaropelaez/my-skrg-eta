"""METAR desde aviationweather.gov (NOAA). Gratis, sin autenticación.

Docs: https://aviationweather.gov/data/api/
"""

import requests

from .http import DEFAULT_TIMEOUT, new_session

METAR_URL = "https://aviationweather.gov/api/data/metar"


def fetch_metar(
    station: str, hours: int = 2, session: requests.Session | None = None
) -> list[dict]:
    s = session or new_session()
    r = s.get(
        METAR_URL,
        params={"ids": station, "format": "json", "hours": hours},
        timeout=DEFAULT_TIMEOUT,
    )
    r.raise_for_status()
    # 204 / cuerpo vacío cuando no hay reportes
    return r.json() if r.content else []
