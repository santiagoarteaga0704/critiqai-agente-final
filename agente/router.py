"""Patrón 7 · Router y especialistas: identificar la intención de la solicitud.

El modelo de lenguaje lee lo que escribió el usuario y elige UNA ruta:

  analizar_varias   -> especialista "informe de reseñas" (2 o más reseñas)
  analizar_una      -> especialista "respuesta a una reseña"
  pedir_info        -> falta información: se le pide al usuario
  fuera_de_alcance  -> no tiene que ver con reseñas de productos

Después el código revisa lo que devolvió el modelo (que las reseñas existan de
verdad en el texto, que no pasen del máximo y que la ruta sea coherente).
"""
import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import List, Optional

from agente.config import MAX_RESENAS
from agente.llm import ClienteConRespaldo
from agente.registro import Traza

RUTAS = ("analizar_varias", "analizar_una", "pedir_info", "fuera_de_alcance")

INSTRUCCIONES = """Eres el router de CritiqAI, un asistente para vendedores de una tienda en línea.
El asistente SOLO sabe analizar reseñas de clientes sobre productos (si son positivas o negativas,
de qué se quejan o qué elogian) y redactar un informe o una respuesta al cliente.

Lee la solicitud y elige UNA ruta:
- "analizar_varias": la solicitud trae DOS o más reseñas de clientes para analizar.
- "analizar_una": la solicitud trae exactamente UNA reseña de un cliente.
- "pedir_info": el usuario quiere analizar reseñas pero no incluyó ninguna, o el texto es tan
  vago que no se puede saber qué analizar.
- "fuera_de_alcance": la solicitud no tiene relación con reseñas de productos (recomendaciones
  de compra, preguntas generales, tareas, programación, etc.).

Reglas:
- En "resenas" copia cada reseña TEXTUALMENTE, sin corregirla ni resumirla, sin el número o viñeta
  inicial. Si la ruta no es de análisis, deja la lista vacía.
- En "mensaje" escribe, en español y en una o dos oraciones, lo que se le dirá al usuario si la ruta
  es "pedir_info" (qué información falta) o "fuera_de_alcance" (qué sí puedes hacer). Para las rutas
  de análisis deja "mensaje" vacío.
- En "motivo" explica en una oración por qué elegiste la ruta."""

ESQUEMA = {
    "type": "OBJECT",
    "properties": {
        "ruta": {"type": "STRING", "enum": list(RUTAS)},
        "motivo": {"type": "STRING"},
        "resenas": {"type": "ARRAY", "items": {"type": "STRING"}},
        "mensaje": {"type": "STRING"},
    },
    "required": ["ruta", "motivo", "resenas", "mensaje"],
}

MENSAJES_POR_DEFECTO = {
    "pedir_info": "Pega las reseñas que quieres analizar (una por línea) y te preparo el informe.",
    "fuera_de_alcance": "Solo puedo analizar reseñas de productos: pégalas y te digo si son positivas "
                        "o negativas, de qué se quejan los clientes y qué hacer.",
}


@dataclass
class Decision:
    ruta: str
    motivo: str
    resenas: List[str] = field(default_factory=list)
    mensaje: str = ""


def _normalizar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip()


def _ubicar_en_solicitud(resena: str, solicitud: str) -> Optional[str]:
    """Devuelve el tramo ORIGINAL de la solicitud que corresponde a la reseña del modelo.

    Así al clasificador le llega lo que escribió el usuario aunque el modelo haya
    cambiado una tilde o un signo. Si no se parece al menos en un 90 %, se descarta.
    """
    texto, buscada = solicitud.lower(), resena.lower()
    posicion = texto.find(buscada)
    if posicion >= 0:
        return solicitud[posicion:posicion + len(resena)]
    bloques = [b for b in SequenceMatcher(None, texto, buscada, autojunk=False).get_matching_blocks() if b.size]
    if not bloques:
        return None
    inicio, fin = bloques[0].a, bloques[-1].a + bloques[-1].size
    coincidencia = sum(b.size for b in bloques) / len(buscada)
    if coincidencia < 0.9 or fin - inicio > len(buscada) * 1.2:
        return None
    return solicitud[inicio:fin].strip(" \"'“”«»")


def decidir_ruta(solicitud: str, llm: ClienteConRespaldo, traza: Traza) -> Decision:
    inicio = time.perf_counter()
    salida = llm.generar(INSTRUCCIONES, solicitud, ESQUEMA)
    traza.paso("llm", "router: identificar intención", salida=salida, inicio=inicio)

    ruta = salida.get("ruta")
    if ruta not in RUTAS:
        ruta = "pedir_info"
    decision = Decision(ruta=ruta, motivo=salida.get("motivo", ""), mensaje=salida.get("mensaje", ""))

    if ruta in ("analizar_varias", "analizar_una"):
        texto = _normalizar(solicitud)
        propuestas = [_normalizar(r) for r in salida.get("resenas", []) if r and r.strip()]
        # Solo se aceptan reseñas que están en la solicitud: el modelo no puede
        # inventar ni reescribir lo que se le manda al clasificador.
        ubicadas = [_ubicar_en_solicitud(r, texto) for r in propuestas]
        reales = [r for r in ubicadas if r]
        descartadas = [p for p, u in zip(propuestas, ubicadas) if not u]
        correcciones = []
        if descartadas:
            correcciones.append(f"se descartaron {len(descartadas)} reseñas que no estaban en el texto")
        if not reales:
            decision.ruta = "pedir_info"
            decision.mensaje = MENSAJES_POR_DEFECTO["pedir_info"]
            correcciones.append("no quedó ninguna reseña válida: se pide información")
        elif len(reales) > MAX_RESENAS:
            decision.ruta = "fuera_de_alcance"
            decision.mensaje = (f"Recibí {len(reales)} reseñas y el máximo por consulta es {MAX_RESENAS}. "
                                "Divídelas en varias consultas.")
            correcciones.append(f"más de {MAX_RESENAS} reseñas")
        else:
            esperada = "analizar_una" if len(reales) == 1 else "analizar_varias"
            if esperada != ruta:
                correcciones.append(f"ruta corregida de {ruta} a {esperada} por la cantidad de reseñas")
                decision.ruta = esperada
            decision.resenas = reales
        traza.paso("validacion", "validar decisión del router",
                   salida={"ruta_final": decision.ruta, "resenas_aceptadas": len(decision.resenas),
                           "correcciones": correcciones})
    elif not decision.mensaje.strip():
        decision.mensaje = MENSAJES_POR_DEFECTO[ruta]

    return decision
