"""Servicio web del agente (FastAPI, puerto 8001).

Corre aparte de la API del clasificador (puerto 8000): el agente la consume por
HTTP como herramienta, así que si se apaga el clasificador el agente sigue
respondiendo y avisa del fallo.

Levantar:  uvicorn agente.main:app --port 8001
"""
import json
from typing import List

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from agente.agente import Agente
from agente.config import MAX_CARACTERES_SOLICITUD, cargar_config

app = FastAPI(
    title="CritiqAI — Agente",
    description="Agente que analiza reseñas con el clasificador del primer parcial. "
                "Patrones: Router y especialistas + Prompt chaining.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    # 5173: Vite en desarrollo. 8000: frontend compilado servido por la API del clasificador.
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

agente = Agente()


class Consulta(BaseModel):
    # El límite de caracteres lo valida el agente para responderlo con un mensaje claro.
    mensaje: str = Field(..., max_length=MAX_CARACTERES_SOLICITUD * 2)


@app.get("/agente/salud", tags=["Agente"])
def salud():
    config = cargar_config()
    return {
        "estado": "ok",
        "modelo_lenguaje": config.groq_modelo if config.groq_api_key else config.gemini_modelo,
        "respaldo": config.gemini_modelo if config.groq_api_key and config.gemini_api_key else None,
        "clave_configurada": bool(config.groq_api_key or config.gemini_api_key),
        "clasificador_url": config.clasificador_url,
    }


@app.post("/agente/consultar", tags=["Agente"])
async def consultar(consulta: Consulta):
    # Las llamadas a Gemini y al clasificador son bloqueantes: se ejecutan en un hilo.
    return await run_in_threadpool(agente.responder, consulta.mensaje)


@app.get("/agente/registros", tags=["Agente"])
def registros(limite: int = 20) -> List[dict]:
    carpeta = agente.config.carpeta_registros
    if not carpeta.is_dir():
        return []
    archivos = sorted(carpeta.glob("*.json"), reverse=True)[: max(1, min(limite, 100))]
    salida = []
    for a in archivos:
        datos = json.loads(a.read_text(encoding="utf-8"))
        salida.append({"archivo": a.name, "fecha": datos["fecha"], "solicitud": datos["solicitud"][:80],
                       "ruta": datos["ruta"], "error": datos["error"]})
    return salida


@app.get("/agente/registros/{archivo}", tags=["Agente"])
def registro(archivo: str):
    carpeta = agente.config.carpeta_registros
    ruta = (carpeta / archivo).resolve()
    if ruta.parent != carpeta.resolve() or ruta.suffix != ".json" or not ruta.is_file():
        raise HTTPException(404, "Registro no encontrado.")
    return json.loads(ruta.read_text(encoding="utf-8"))
