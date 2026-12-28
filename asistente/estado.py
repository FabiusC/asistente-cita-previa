"""Estado persistente en un archivo JSON local."""
import json
import os
from pathlib import Path

INICIAL = {
    "offset": 0,
    "chat": None,
    "vinculado": None,
    "ultimo_recordatorio": None,
    "ultimo_informe": None,
    "pausado": False,
    "esperando_cita": False,
    "intentos": [],
    "cita": None,
}


class Estado(dict):
    def __init__(self, ruta):
        super().__init__(json.loads(json.dumps(INICIAL)))
        self.ruta = Path(ruta)
        if self.ruta.exists():
            self.update(json.loads(self.ruta.read_text(encoding="utf-8")))

    def guardar(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = self.ruta.with_suffix(".tmp")
        temporal.write_text(json.dumps(self, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporal, self.ruta)
