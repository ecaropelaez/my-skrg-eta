"""Destinos para los archivos crudos (JSON Lines).

- LocalSink: escribe en disco. Dentro de Databricks también sirve para /Volumes/...
  porque los Volumes están montados como sistema de archivos.
- VolumeSink: sube a un Volume de Unity Catalog desde fuera de Databricks
  (GitHub Actions o tu portátil) usando la Files API. Requiere DATABRICKS_HOST y
  DATABRICKS_TOKEN en el entorno.
"""

import io
from pathlib import Path
from typing import Protocol


class Sink(Protocol):
    def write(self, relpath: str, data: bytes) -> None: ...


class LocalSink:
    def __init__(self, root: str):
        self.root = Path(root)

    def write(self, relpath: str, data: bytes) -> None:
        path = self.root / relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.rename(path)  # escritura atómica: Auto Loader nunca ve archivos a medias


class VolumeSink:
    def __init__(self, volume_path: str):
        from databricks.sdk import WorkspaceClient  # import perezoso: dependencia opcional

        if not volume_path.startswith("/Volumes/"):
            raise ValueError(f"volume_path debe empezar por /Volumes/: {volume_path}")
        self.volume_path = volume_path.rstrip("/")
        self._w = WorkspaceClient()

    def write(self, relpath: str, data: bytes) -> None:
        self._w.files.upload(f"{self.volume_path}/{relpath}", io.BytesIO(data), overwrite=True)
