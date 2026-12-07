"""Corre los 5 casos de prueba del agente y guarda las evidencias.

Requisitos: la API del clasificador encendida (uvicorn api.main:app --port 8000)
y GEMINI_API_KEY en .env.

    python -m scripts.casos_agente            # los 5 casos
    python -m scripts.casos_agente --caso 3   # uno solo

El caso 5 apunta el agente a un puerto donde no hay ningún servicio (8999), que
para el agente es lo mismo que tener el clasificador apagado. En la demo se
apaga de verdad el proceso del puerto 8000.

Salida: docs/agente/evidencias/caso_N.json (registro completo de la ejecución)
y docs/agente/evidencias/resumen.md (tabla esperado vs. observado).
"""
import argparse
import dataclasses
import json
import time
from pathlib import Path

from agente.agente import Agente
from agente.config import RAIZ, cargar_config

CARPETA = RAIZ / "docs" / "agente" / "evidencias"

RESENAS = (
    "Analiza estas reseñas de mis audífonos:\n"
    "1. Llegaron rotos, el lado izquierdo no suena.\n"
    "2. Excelente sonido y muy cómodos, los recomiendo.\n"
    "3. Tardó tres semanas en llegar y la caja venía aplastada.\n"
    "4. Uno de los audífonos dejó de funcionar a los dos días.\n"
    "5. Muy buena relación calidad precio."
)

CASOS = [
    {
        "n": 1,
        "escenario": "Solicitud válida que usa el modelo del primer parcial",
        "entrada": RESENAS,
        "esperado": "Ruta analizar_varias; el clasificador marca 3 negativas y 2 positivas; "
                    "informe con quejas citando reseñas",
        "ruta": "analizar_varias",
        "usa_clasificador": True,
    },
    {
        "n": 2,
        "escenario": "Solicitud válida que activa otra ruta (especialista de una reseña)",
        "entrada": 'Un cliente me dejó esto: "La talla no corresponde, pedí M y me llegó una XL. '
                   'Nadie responde los mensajes."',
        "esperado": "Ruta analizar_una; reseña negativa; respuesta sugerida al cliente",
        "ruta": "analizar_una",
        "usa_clasificador": True,
    },
    {
        "n": 3,
        "escenario": "Solicitud incompleta que exige pedir información",
        "entrada": "Analiza las reseñas de mi producto",
        "esperado": "Ruta pedir_info; pide las reseñas; no llama al clasificador",
        "ruta": "pedir_info",
        "usa_clasificador": False,
    },
    {
        "n": 4,
        "escenario": "Solicitud fuera del alcance del agente",
        "entrada": "Recomiéndame una laptop para programar",
        "esperado": "Ruta fuera_de_alcance; explica qué sí puede hacer; no llama al clasificador",
        "ruta": "fuera_de_alcance",
        "usa_clasificador": False,
    },
    {
        "n": 5,
        "escenario": "Fallo del servicio de predicción",
        "entrada": RESENAS,
        "esperado": "Ruta analizar_varias; la herramienta falla; mensaje claro al usuario; error registrado",
        "ruta": "analizar_varias",
        "usa_clasificador": True,
        "clasificador_caido": True,
    },
]


def correr(caso: dict) -> dict:
    config = cargar_config()
    if caso.get("clasificador_caido"):
        config = dataclasses.replace(config, clasificador_url="http://127.0.0.1:8999")
    r = Agente(config=config).responder(caso["entrada"])

    if caso.get("clasificador_caido"):
        cumple = r["ruta"] == caso["ruta"] and r["error"] is not None and r["clasificacion"] is None
    else:
        cumple = (r["ruta"] == caso["ruta"] and r["error"] is None
                  and (r["llamadas_herramientas"] > 0) == caso["usa_clasificador"])
    return {**caso, "observado": r, "cumple": cumple}


def observado_corto(r: dict) -> str:
    partes = [f"Ruta {r['ruta']}"]
    if r["clasificacion"]:
        res = r["clasificacion"]["resumen"]
        partes.append(f"clasificador: {res.get('negativo', 0)} neg / {res.get('positivo', 0)} pos")
    if r["error"]:
        partes.append(f"error: {r['error']}")
    partes.append(f"llamadas a herramientas: {r['llamadas_herramientas']}")
    return "; ".join(partes)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--caso", type=int, choices=range(1, 6))
    args = parser.parse_args()

    CARPETA.mkdir(parents=True, exist_ok=True)
    casos = [c for c in CASOS if args.caso in (None, c["n"])]
    resultados = []
    for i, caso in enumerate(casos):
        if i:
            time.sleep(15)   # la capa gratuita de Gemini limita las solicitudes por minuto
        res = correr(caso)
        resultados.append(res)
        (CARPETA / f"caso_{caso['n']}.json").write_text(
            json.dumps(res["observado"], ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Caso {caso['n']}: {'CUMPLE' if res['cumple'] else 'NO CUMPLE'} — {observado_corto(res['observado'])}")

    if args.caso is None:
        filas = ["| # | Escenario | Entrada | Esperado | Observado | Registro | ¿Cumple? |",
                 "|---|---|---|---|---|---|---|"]
        for res in resultados:
            entrada = res["entrada"].replace("\n", " ")
            entrada = entrada if len(entrada) <= 70 else entrada[:67] + "…"
            filas.append(f"| {res['n']} | {res['escenario']} | {entrada} | {res['esperado']} | "
                         f"{observado_corto(res['observado'])} | [caso_{res['n']}.json](caso_{res['n']}.json) | "
                         f"{'Sí' if res['cumple'] else 'No'} |")
        respuestas = [f"### Caso {r['n']}\n\n{r['observado']['respuesta']}\n" for r in resultados]
        (CARPETA / "resumen.md").write_text(
            "# Evidencias de los casos de prueba\n\n"
            f"Generado con `python -m scripts.casos_agente` el {time.strftime('%Y-%m-%d %H:%M')}.\n\n"
            + "\n".join(filas) + "\n\n## Respuesta del agente en cada caso\n\n" + "\n".join(respuestas),
            encoding="utf-8")


if __name__ == "__main__":
    main()
