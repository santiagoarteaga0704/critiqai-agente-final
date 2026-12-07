"""Registro de cada ejecución del agente (requisito "Límites y registro").

Guarda la ruta elegida, cada paso (validación, modelo de lenguaje, herramienta),
sus resultados y los errores en registros/AAAAMMDD-HHMMSS-<id>.json, para poder
reproducir la demostración.
"""
import json
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


class Traza:
    def __init__(self, solicitud: str):
        self.id = uuid.uuid4().hex[:8]
        self.fecha = datetime.now()
        self.solicitud = solicitud
        self.ruta: Optional[str] = None
        self.motivo_ruta: Optional[str] = None
        self.pasos: List[Dict[str, Any]] = []
        self.llamadas_herramientas = 0
        self.respuesta: Optional[str] = None
        self.error: Optional[str] = None

    def paso(self, tipo: str, nombre: str, entrada: Any = None, salida: Any = None,
             inicio: Optional[float] = None, error: Optional[str] = None) -> None:
        """tipo: 'validacion', 'llm' o 'herramienta'."""
        registro: Dict[str, Any] = {"n": len(self.pasos) + 1, "tipo": tipo, "nombre": nombre}
        if entrada is not None:
            registro["entrada"] = entrada
        if salida is not None:
            registro["salida"] = salida
        if inicio is not None:
            registro["ms"] = round((time.perf_counter() - inicio) * 1000)
        if error is not None:
            registro["error"] = error
        self.pasos.append(registro)

    def como_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "fecha": self.fecha.isoformat(timespec="seconds"),
            "solicitud": self.solicitud,
            "ruta": self.ruta,
            "motivo_ruta": self.motivo_ruta,
            "llamadas_herramientas": self.llamadas_herramientas,
            "pasos": self.pasos,
            "respuesta": self.respuesta,
            "error": self.error,
        }

    def guardar(self, carpeta: Path) -> Path:
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / f"{self.fecha:%Y%m%d-%H%M%S}-{self.id}.json"
        ruta.write_text(json.dumps(self.como_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return ruta
