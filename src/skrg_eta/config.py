"""Constantes del dominio: aeropuerto, área de interés y conversiones de unidades."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Airport:
    icao: str
    iata: str
    name: str
    lat: float
    lon: float
    elevation_m: float


# Punto de referencia del aeródromo (ARP) aproximado. Elevación ~7.028 ft.
# TODO: validar contra el AIP de Colombia (Aerocivil) y agregar umbrales de pista 01/19.
SKRG = Airport(
    icao="SKRG",
    iata="MDE",
    name="Aeropuerto Internacional José María Córdova",
    lat=6.1645,
    lon=-75.4231,
    elevation_m=2142.0,
)

# Caja de ~180 km alrededor de SKRG. Área < 25 grados² => OpenSky cobra 1 crédito por llamada.
# Con 4.000 créditos/día, consultar cada 30 s gasta ~2.880 créditos/día.
BBOX = {"lamin": 4.6, "lamax": 7.8, "lomin": -77.0, "lomax": -73.8}

# Radio para APIs tipo readsb (adsb.lol / airplanes.live), en millas náuticas.
POINT_RADIUS_NM = 100

FT_TO_M = 0.3048
KT_TO_MS = 0.514444
FPM_TO_MS = 0.00508
EARTH_RADIUS_KM = 6371.0088
