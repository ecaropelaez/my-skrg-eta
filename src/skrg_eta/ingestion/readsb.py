"""Cliente para APIs con formato readsb v2 (adsb.lol, airplanes.live).

Las usamos como segunda fuente para comparar cobertura con OpenSky en el EDA.
Cerca de Rionegro la cobertura de receptores puede ser escasa, sobre todo a baja
altura por las montañas. Validarlo es una de las primeras preguntas del proyecto.
adsb.lol publica sus datos bajo licencia abierta (ODbL), lo que es relevante si
algún día se comercializa el producto.
"""

import requests

from .http import DEFAULT_TIMEOUT, RateLimited, new_session

ADSBLOL_URL = "https://api.adsb.lol"
AIRPLANESLIVE_URL = "https://api.airplanes.live"


class ReadsbClient:
    def __init__(self, base_url: str = ADSBLOL_URL, session: requests.Session | None = None):
        self._base_url = base_url.rstrip("/")
        self._session = session or new_session()

    def point(self, lat: float, lon: float, radius_nm: int) -> dict:
        r = self._session.get(
            f"{self._base_url}/v2/point/{lat}/{lon}/{radius_nm}", timeout=DEFAULT_TIMEOUT
        )
        if r.status_code == 429:
            raise RateLimited(self._base_url, None)
        r.raise_for_status()
        return r.json()
