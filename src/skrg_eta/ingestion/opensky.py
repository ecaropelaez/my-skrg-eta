"""Cliente de la REST API de OpenSky Network (OAuth2 client credentials).

Docs: https://openskynetwork.github.io/opensky-api/rest.html
Licencia de datos: uso de investigación / no comercial. Para vender un producto
basado en estos datos se necesita un acuerdo comercial con OpenSky.
"""

import time

import requests

from .http import DEFAULT_TIMEOUT, RateLimited, new_session

TOKEN_URL = (
    "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
)
API_URL = "https://opensky-network.org/api"


class OpenSkyClient:
    def __init__(self, client_id: str, client_secret: str, session: requests.Session | None = None):
        self._client_id = client_id
        self._client_secret = client_secret
        self._session = session or new_session()
        self._token: str | None = None
        self._token_expires_at = 0.0

    def _auth_header(self) -> dict[str, str]:
        # Renovamos el token 60 s antes de que expire (dura ~30 min).
        if self._token is None or time.time() > self._token_expires_at - 60:
            r = self._session.post(
                TOKEN_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                },
                timeout=DEFAULT_TIMEOUT,
            )
            r.raise_for_status()
            body = r.json()
            self._token = body["access_token"]
            self._token_expires_at = time.time() + float(body.get("expires_in", 1800))
        return {"Authorization": f"Bearer {self._token}"}

    def _get(self, path: str, params: dict) -> requests.Response:
        r = self._session.get(
            f"{API_URL}{path}", params=params, headers=self._auth_header(), timeout=DEFAULT_TIMEOUT
        )
        if r.status_code == 429:
            retry = r.headers.get("X-Rate-Limit-Retry-After-Seconds")
            raise RateLimited("opensky", float(retry) if retry else None)
        return r

    def states(self, bbox: dict[str, float]) -> dict:
        """Vectores de estado actuales dentro de la caja. Cuesta créditos según el área."""
        r = self._get("/states/all", {**bbox, "extended": 1})
        r.raise_for_status()
        return r.json()

    def arrivals(self, airport_icao: str, begin: int, end: int) -> list[dict]:
        """Llegadas a un aeropuerto entre `begin` y `end` (epoch s).

        Se calculan en batch nocturno: consultar el día anterior. No gasta créditos.
        OpenSky responde 404 cuando no hay vuelos en el intervalo.
        """
        r = self._get("/flights/arrival", {"airport": airport_icao, "begin": begin, "end": end})
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return r.json()
