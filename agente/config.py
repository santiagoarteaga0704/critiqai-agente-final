"""Configuración del agente, leída de variables de entorno o del archivo .env.

Variables (hace falta al menos una de las dos claves):
  GROQ_API_KEY      clave de Groq (si está, Groq es el modelo principal)
  GROQ_MODELO       modelo de Groq (por defecto openai/gpt-oss-120b)
  GEMINI_API_KEY    clave de Google AI Studio (respaldo si Groq falla, o principal si no hay Groq)
  GEMINI_MODELO     modelo de lenguaje (por defecto gemini-3.5-flash-lite)
  GEMINI_RAZONAMIENTO  nivel de razonamiento interno: minimal, low, medium o high (por defecto low)
  CLASIFICADOR_URL  dónde corre la API del primer parcial (por defecto http://127.0.0.1:8000)
"""
import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

# Límites del agente (requisito "Límites y registro").
MAX_CARACTERES_SOLICITUD = 8000   # texto que escribe el usuario
MAX_RESENAS = 20                  # reseñas por solicitud
MAX_LLAMADAS_HERRAMIENTAS = 2     # llamadas al clasificador por ejecución
TIMEOUT_CLASIFICADOR = 10.0       # segundos
TIMEOUT_LLM = 60.0


def _cargar_env(ruta: Path) -> None:
    """Lee un .env sencillo (CLAVE=valor) sin pisar variables ya definidas."""
    if not ruta.is_file():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip("\"'"))


@dataclass(frozen=True)
class ConfigAgente:
    gemini_api_key: str
    gemini_modelo: str
    gemini_razonamiento: str
    clasificador_url: str
    carpeta_registros: Path
    groq_api_key: str = ""
    groq_modelo: str = "openai/gpt-oss-120b"


def cargar_config() -> ConfigAgente:
    _cargar_env(RAIZ / ".env")
    return ConfigAgente(
        gemini_api_key=os.environ.get("GEMINI_API_KEY", ""),
        gemini_modelo=os.environ.get("GEMINI_MODELO", "gemini-3.5-flash-lite"),
        gemini_razonamiento=os.environ.get("GEMINI_RAZONAMIENTO", "low"),
        clasificador_url=os.environ.get("CLASIFICADOR_URL", "http://127.0.0.1:8000").rstrip("/"),
        carpeta_registros=Path(os.environ.get("AGENTE_REGISTROS", RAIZ / "registros")),
        groq_api_key=os.environ.get("GROQ_API_KEY", ""),
        groq_modelo=os.environ.get("GROQ_MODELO", "openai/gpt-oss-120b"),
    )
