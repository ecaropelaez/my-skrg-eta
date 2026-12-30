"""Ingesta: polling de fuentes en vivo -> archivos JSON Lines en la zona de aterrizaje (landing).

Cada línea es un "sobre" con el payload crudo, sin transformar:
    {"source": "opensky_states", "fetched_at": 1765650000.123, "payload": {...}}

Estructura de archivos:
    <landing>/<source>/<YYYY-MM-DD>/<source>_<YYYYmmddTHHMMSS>_<id>.jsonl

Uso:
    skrg-ingest poll --sink local --target ./data/landing --duration-min 5
    skrg-ingest poll --sink volume --target /Volumes/workspace/skrg_eta/landing
    skrg-ingest arrivals --sink volume --target /Volumes/workspace/skrg_eta/landing
"""

import argparse
import json
import logging
import os
import signal
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from ..config import BBOX, POINT_RADIUS_NM, SKRG
from .http import RateLimited
from .metar import fetch_metar
from .opensky import OpenSkyClient
from .readsb import ReadsbClient
from .sinks import LocalSink, Sink, VolumeSink

log = logging.getLogger("skrg_eta.ingest")


class Batcher:
    """Acumula sobres por fuente y los escribe como un archivo por fuente en cada flush."""

    def __init__(self, sink: Sink, flush_every_s: float):
        self.sink = sink
        self.flush_every_s = flush_every_s
        self._buf: dict[str, list[str]] = defaultdict(list)
        self._last_flush = time.monotonic()

    def add(self, source: str, payload, fetched_at: float) -> None:
        env = {"source": source, "fetched_at": fetched_at, "payload": payload}
        self._buf[source].append(json.dumps(env, separators=(",", ":")))

    def pending(self) -> int:
        return sum(len(v) for v in self._buf.values())

    def maybe_flush(self) -> None:
        if time.monotonic() - self._last_flush >= self.flush_every_s:
            self.flush()

    def flush(self) -> None:
        now = datetime.now(UTC)
        for source in list(self._buf):
            lines = self._buf[source]
            if not lines:
                continue
            relpath = (
                f"{source}/{now:%Y-%m-%d}/"
                f"{source}_{now:%Y%m%dT%H%M%S}_{uuid.uuid4().hex[:8]}.jsonl"
            )
            try:
                self.sink.write(relpath, ("\n".join(lines) + "\n").encode())
                log.info("flush %s: %d líneas -> %s", source, len(lines), relpath)
                del self._buf[source]
            except Exception:
                # Conservamos el buffer y reintentamos en el próximo flush.
                log.exception("falló el flush de %s (%d líneas pendientes)", source, len(lines))
        self._last_flush = time.monotonic()


def make_sink(kind: str, target: str) -> Sink:
    return VolumeSink(target) if kind == "volume" else LocalSink(target)


def make_opensky() -> OpenSkyClient | None:
    cid, secret = os.getenv("OPENSKY_CLIENT_ID"), os.getenv("OPENSKY_CLIENT_SECRET")
    if not (cid and secret):
        log.warning("OPENSKY_CLIENT_ID/SECRET no definidos: se omite OpenSky")
        return None
    return OpenSkyClient(cid, secret)


def poll(args: argparse.Namespace) -> None:
    batcher = Batcher(make_sink(args.sink, args.target), args.flush_min * 60)
    opensky = make_opensky()
    readsb = None if args.no_readsb else ReadsbClient(args.readsb_url)

    stop = {"flag": False}

    def _stop(signum, _frame):
        log.info("señal %s recibida: terminando tras el ciclo actual", signum)
        stop["flag"] = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    deadline = time.monotonic() + args.duration_min * 60
    blocked_until: dict[str, float] = {}
    next_metar = 0.0

    def fetch(source: str, fn) -> None:
        if time.monotonic() < blocked_until.get(source, 0):
            return
        try:
            batcher.add(source, fn(), time.time())
        except RateLimited as e:
            wait = e.retry_after or 300
            blocked_until[source] = time.monotonic() + wait
            log.warning("%s: rate limited, pausa de %.0fs", source, wait)
        except Exception as e:  # una fuente caída no debe tumbar las demás
            log.warning("%s: error %s", source, e)

    try:
        while not stop["flag"] and time.monotonic() < deadline:
            t0 = time.monotonic()
            if opensky:
                fetch("opensky_states", lambda: opensky.states(BBOX))
            if readsb:
                fetch("readsb", lambda: readsb.point(SKRG.lat, SKRG.lon, POINT_RADIUS_NM))
            if t0 >= next_metar:
                fetch("metar", lambda: fetch_metar(SKRG.icao))
                next_metar = t0 + args.metar_every_min * 60
            batcher.maybe_flush()
            time.sleep(max(0.0, args.interval_s - (time.monotonic() - t0)))
    finally:
        batcher.flush()
        if batcher.pending():
            log.error("quedaron %d líneas sin escribir", batcher.pending())


def arrivals(args: argparse.Namespace) -> None:
    """Descarga las llegadas a SKRG del día UTC `days_back` días atrás (para validar etiquetas)."""
    opensky = make_opensky()
    if opensky is None:
        raise SystemExit("Se requieren credenciales de OpenSky")
    day = (datetime.now(UTC) - timedelta(days=args.days_back)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    begin, end = int(day.timestamp()), int((day + timedelta(days=1)).timestamp())
    flights = opensky.arrivals(SKRG.icao, begin, end)
    batcher = Batcher(make_sink(args.sink, args.target), 0)
    batcher.add("opensky_arrivals", {"airport": SKRG.icao, "begin": begin, "end": end,
                                     "flights": flights}, time.time())
    batcher.flush()
    log.info("llegadas %s: %d vuelos", day.date(), len(flights))


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="skrg-ingest")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--sink", choices=["local", "volume"], default="local")
        sp.add_argument("--target", default="./data/landing")

    sp = sub.add_parser("poll", help="polling continuo de fuentes en vivo")
    common(sp)
    sp.add_argument("--duration-min", type=float, default=55)
    sp.add_argument("--interval-s", type=float, default=30)
    sp.add_argument("--flush-min", type=float, default=10)
    sp.add_argument("--metar-every-min", type=float, default=10)
    sp.add_argument("--readsb-url", default="https://api.adsb.lol")
    sp.add_argument("--no-readsb", action="store_true")
    sp.set_defaults(func=poll)

    sa = sub.add_parser("arrivals", help="llegadas de OpenSky de un día anterior")
    common(sa)
    sa.add_argument("--days-back", type=int, default=1)
    sa.set_defaults(func=arrivals)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
