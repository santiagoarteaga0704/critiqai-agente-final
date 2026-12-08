"""Patrón 4 · Prompt chaining: dos llamadas al modelo encadenadas.

  Eslabón 1  extraer_temas   reseñas + sentimiento del clasificador  ->  temas (JSON)
  Eslabón 2  redactar        temas del eslabón 1 + conteos            ->  texto final

La salida del eslabón 1 es la entrada del eslabón 2. Entre ambos el código
revisa que los temas citen reseñas que existen.
"""
import json
import re
import time
from typing import Any, Dict, List

from agente.llm import ClienteConRespaldo
from agente.registro import Traza

# ------------------------------------------------------------- eslabón 1
INSTRUCCIONES_TEMAS = """Analizas reseñas de clientes de una tienda en línea. Cada reseña viene numerada
y con el sentimiento que le asignó un clasificador automático (positivo o negativo).

Agrupa las reseñas por TEMA concreto (por ejemplo: "producto llegó roto", "envío lento",
"buena calidad", "talla incorrecta"). Para cada tema indica:
- "tema": nombre corto en español (máximo 6 palabras).
- "tipo": "queja" si los clientes se quejan, "elogio" si lo destacan como algo bueno.
- "resenas": números de las reseñas que mencionan ese tema.
Usa solo lo que dicen las reseñas, no inventes temas. Ordena los temas de más a menos reseñas."""

ESQUEMA_TEMAS = {
    "type": "OBJECT",
    "properties": {
        "temas": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "tema": {"type": "STRING"},
                    "tipo": {"type": "STRING", "enum": ["queja", "elogio"]},
                    "resenas": {"type": "ARRAY", "items": {"type": "INTEGER"}},
                },
                "required": ["tema", "tipo", "resenas"],
            },
        }
    },
    "required": ["temas"],
}

# ------------------------------------------------------------- eslabón 2
INSTRUCCIONES_INFORME = """Eres el asistente de CritiqAI. Redactas para un vendedor un informe breve en
español sobre las reseñas de su producto. Recibes los conteos del clasificador y los temas ya
identificados (con los números de reseña que los mencionan).

Formato (Markdown, máximo 150 palabras):
**Resultado:** X de N reseñas son negativas (usa exactamente los conteos recibidos).
**Quejas principales:** lista con cada queja y entre paréntesis las reseñas que la citan: (reseña 2) si es una sola, (reseñas 1, 4) si son varias.
**Lo que valoran:** lista breve de elogios con sus reseñas (si no hay, escribe "Sin elogios destacados").
**Recomendación:** una o dos acciones concretas para el vendedor según la queja más repetida.
No inventes datos que no estén en la entrada."""

INSTRUCCIONES_RESPUESTA = """Eres el asistente de CritiqAI. Un vendedor recibió UNA reseña de un cliente.
Recibes el sentimiento que asignó el clasificador, su confianza y los temas ya identificados.

Formato (Markdown, máximo 110 palabras):
**Resultado:** reseña positiva o negativa y la confianza del clasificador en porcentaje.
**De qué habla:** una oración con los temas recibidos.
**Respuesta sugerida al cliente:** un mensaje cordial de 2 a 3 oraciones que el vendedor puede
publicar; si es negativa, discúlpate y ofrece una solución concreta según la queja; si es positiva,
agradece. No prometas reembolsos ni datos que no estén en la entrada."""


def corregir_plural(texto: str) -> str:
    """El modelo a veces escribe "(reseñas 2)": con un solo número va en singular, y al revés."""
    texto = re.sub(r"\b([Rr])eseñas (\d+)\b(?!\s*(?:,|y\b|-|–))", r"\1eseña \2", texto)
    return re.sub(r"\b([Rr])eseña (\d+)(?=\s*(?:,|y\b|-|–)\s*\d)", r"\1eseñas \2", texto)


def _resenas_numeradas(resenas: List[str], predicciones: List[Dict[str, Any]]) -> str:
    return "\n".join(
        f"{i}. [{p['sentimiento']}] {texto}"
        for i, (texto, p) in enumerate(zip(resenas, predicciones), start=1)
    )


def extraer_temas(resenas: List[str], clasificacion: Dict[str, Any],
                  llm: ClienteConRespaldo, traza: Traza) -> List[Dict[str, Any]]:
    """Eslabón 1."""
    inicio = time.perf_counter()
    entrada = _resenas_numeradas(resenas, clasificacion["predicciones"])
    salida = llm.generar(INSTRUCCIONES_TEMAS, entrada, ESQUEMA_TEMAS)
    # Se descartan números de reseña que no existen.
    validos = range(1, len(resenas) + 1)
    temas = []
    for t in salida.get("temas", []):
        numeros = sorted({n for n in t.get("resenas", []) if n in validos})
        if numeros and t.get("tema"):
            temas.append({"tema": t["tema"], "tipo": t.get("tipo", "queja"), "resenas": numeros})
    traza.paso("llm", "cadena 1/2: extraer temas", salida={"temas": temas}, inicio=inicio)
    return temas


def redactar(ruta: str, clasificacion: Dict[str, Any], temas: List[Dict[str, Any]],
             llm: ClienteConRespaldo, traza: Traza) -> str:
    """Eslabón 2: recibe la salida del eslabón 1."""
    inicio = time.perf_counter()
    if ruta == "analizar_una":
        p = clasificacion["predicciones"][0]
        datos = {"sentimiento": p["sentimiento"], "confianza": p["confianza"], "temas": temas}
        instrucciones, nombre = INSTRUCCIONES_RESPUESTA, "cadena 2/2: redactar respuesta al cliente"
    else:
        datos = {"total": clasificacion["total"], "conteos": clasificacion["resumen"], "temas": temas}
        instrucciones, nombre = INSTRUCCIONES_INFORME, "cadena 2/2: redactar informe"
    texto = corregir_plural(llm.generar(instrucciones, json.dumps(datos, ensure_ascii=False)))
    traza.paso("llm", nombre, entrada=datos, salida=texto, inicio=inicio)
    return texto
