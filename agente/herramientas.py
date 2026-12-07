"""Herramienta del agente: el clasificador del primer parcial.

Se llama por HTTP a la API original (POST /api/predict/lote) para que el agente
use el resultado REAL del modelo y para que, si ese servicio se cae, el agente
lo detecte y se lo diga al usuario.
"""
import time
from typing import Any, Dict, List, Optional

import httpx

from agente.config import MAX_LLAMADAS_HERRAMIENTAS, TIMEOUT_CLASIFICADOR, ConfigAgente
from agente.registro import Traza


class ServicioNoDisponible(RuntimeError):
    """La API de clasificación no respondió o devolvió un error."""


class ResenaRechazada(ValueError):
    """El clasificador funciona pero rechazó alguna reseña (422)."""


class LimiteHerramientas(RuntimeError):
    """Se superó el máximo de llamadas a herramientas permitido por ejecución."""


# Definición de la herramienta: nombre, para qué sirve y qué argumentos recibe.
DEFINICION = {
    "nombre": "clasificar_resenas",
    "descripcion": "Clasifica reseñas en español como positivas o negativas con el modelo del primer parcial.",
    "argumentos": {"textos": "lista de 1 a 20 reseñas (texto)"},
}


def clasificar_resenas(textos: List[str], config: ConfigAgente, traza: Traza,
                       http: Optional[httpx.Client] = None) -> Dict[str, Any]:
    if traza.llamadas_herramientas >= MAX_LLAMADAS_HERRAMIENTAS:
        raise LimiteHerramientas(
            f"Se alcanzó el máximo de {MAX_LLAMADAS_HERRAMIENTAS} llamadas a herramientas."
        )
    traza.llamadas_herramientas += 1

    nombre = DEFINICION["nombre"]
    entrada = {"textos": textos}
    inicio = time.perf_counter()
    cliente = http or httpx.Client(timeout=TIMEOUT_CLASIFICADOR)
    try:
        r = cliente.post(f"{config.clasificador_url}/api/predict/lote", json=entrada)
    except httpx.HTTPError as exc:
        error = f"No hay conexión con el clasificador en {config.clasificador_url} ({type(exc).__name__})."
        traza.paso("herramienta", nombre, entrada, inicio=inicio, error=error)
        raise ServicioNoDisponible(error) from None

    if r.status_code != 200:
        try:
            detalle = r.json().get("error", r.text)
        except ValueError:
            detalle = r.text
        error = f"El clasificador respondió {r.status_code}: {detalle}"
        traza.paso("herramienta", nombre, entrada, inicio=inicio, error=error)
        # 422 = el servicio funciona pero rechazó una reseña (p. ej. solo signos).
        raise (ResenaRechazada(detalle) if r.status_code == 422 else ServicioNoDisponible(error))

    datos = r.json()
    # En el registro va solo lo que usa el agente (sin texto procesado ni ids).
    salida = {
        "total": datos["total"],
        "resumen": datos["resumen"],
        "predicciones": [
            {"n": i, "sentimiento": p["sentimiento"], "confianza": p["confianza"]}
            for i, p in enumerate(datos["predicciones"], start=1)
        ],
    }
    traza.paso("herramienta", nombre, entrada, salida, inicio=inicio)
    return datos
