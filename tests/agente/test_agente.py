"""Pruebas del agente sin internet: Gemini y el clasificador se simulan.

El modelo de lenguaje falso devuelve respuestas guionadas en orden, y el
clasificador se simula con httpx.MockTransport (la misma interfaz HTTP real).
"""
import json
from pathlib import Path

import httpx
import pytest

from agente.agente import MENSAJE_SERVICIO_CAIDO, Agente
from agente.config import MAX_CARACTERES_SOLICITUD, MAX_RESENAS, ConfigAgente
from agente.cadena import corregir_plural
from agente.llm import ClienteConRespaldo, ErrorLLM

RESENAS = ["Llegó roto, no funciona.", "Excelente calidad, lo recomiendo.", "Tardó un mes en llegar."]
SOLICITUD = "Analiza estas reseñas:\n" + "\n".join(f"{i}. {r}" for i, r in enumerate(RESENAS, start=1))


class LLMFalso:
    """Devuelve las respuestas en orden y guarda lo que recibió cada llamada."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.llamadas = []

    def generar(self, instrucciones, mensaje, esquema=None):
        self.llamadas.append({"instrucciones": instrucciones, "mensaje": mensaje, "esquema": esquema})
        respuesta = self.respuestas.pop(0)
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


def router(ruta, resenas=(), mensaje=""):
    return {"ruta": ruta, "motivo": "prueba", "resenas": list(resenas), "mensaje": mensaje}


TEMAS = {"temas": [{"tema": "producto roto", "tipo": "queja", "resenas": [1, 99]},
                   {"tema": "buena calidad", "tipo": "elogio", "resenas": [2]}]}


def clasificador_ok(peticion: httpx.Request) -> httpx.Response:
    textos = json.loads(peticion.content)["textos"]
    preds = [{"texto": t, "sentimiento": "positivo" if "Excelente" in t else "negativo",
              "confianza": 0.95, "probabilidades": {}, "texto_procesado": t, "terminos_clave": []}
             for t in textos]
    resumen = {"negativo": sum(p["sentimiento"] == "negativo" for p in preds),
               "positivo": sum(p["sentimiento"] == "positivo" for p in preds)}
    return httpx.Response(200, json={"total": len(preds), "resumen": resumen, "predicciones": preds})


def clasificador_caido(peticion: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("conexión rechazada", request=peticion)


@pytest.fixture()
def config(tmp_path: Path) -> ConfigAgente:
    return ConfigAgente(gemini_api_key="falsa", gemini_modelo="falso", gemini_razonamiento="low",
                        clasificador_url="http://clasificador", carpeta_registros=tmp_path / "registros")


def crear(config, llm, manejador=clasificador_ok):
    http = httpx.Client(transport=httpx.MockTransport(manejador))
    return Agente(config=config, llm=llm, http_clasificador=http)


def tipos(resultado):
    return [(p["tipo"], p["nombre"]) for p in resultado["pasos"]]


# ------------------------------------------------- caso 1: usa el modelo del parcial
def test_varias_resenas_usa_clasificador_y_cadena(config):
    llm = LLMFalso(router("analizar_varias", RESENAS), TEMAS, "**Resultado:** 2 de 3 son negativas.")
    r = crear(config, llm).responder(SOLICITUD)

    assert r["ruta"] == "analizar_varias"
    assert r["clasificacion"]["resumen"] == {"negativo": 2, "positivo": 1}
    assert r["respuesta"].startswith("**Resultado:**")
    assert [t for t, _ in tipos(r)] == ["validacion", "llm", "validacion", "herramienta", "llm", "llm"]
    assert r["llamadas_herramientas"] == 1
    assert r["error"] is None


def test_cadena_pasa_la_salida_del_eslabon_1_al_2(config):
    llm = LLMFalso(router("analizar_varias", RESENAS), TEMAS, "informe")
    crear(config, llm).responder(SOLICITUD)

    eslabon1, eslabon2 = llm.llamadas[1], llm.llamadas[2]
    # El eslabón 1 recibe el sentimiento real del clasificador...
    assert "[negativo] Llegó roto" in eslabon1["mensaje"]
    # ...y el eslabón 2 recibe los temas que produjo el eslabón 1 (sin la reseña 99 inexistente).
    entrada2 = json.loads(eslabon2["mensaje"])
    assert entrada2["temas"][0] == {"tema": "producto roto", "tipo": "queja", "resenas": [1]}
    assert entrada2["conteos"] == {"negativo": 2, "positivo": 1}


# ------------------------------------------------- caso 2: otra ruta
def test_una_resena_va_al_especialista_de_respuesta(config):
    llm = LLMFalso(router("analizar_una", RESENAS[:1]), TEMAS, "**Respuesta sugerida al cliente:** ...")
    r = crear(config, llm).responder("Un cliente escribió: " + RESENAS[0])

    assert r["ruta"] == "analizar_una"
    assert ("llm", "cadena 2/2: redactar respuesta al cliente") in tipos(r)
    assert "confianza" in json.loads(llm.llamadas[2]["mensaje"])


def test_router_corrige_ruta_incoherente_con_la_cantidad(config):
    llm = LLMFalso(router("analizar_una", RESENAS), TEMAS, "informe")
    r = crear(config, llm).responder(SOLICITUD)
    assert r["ruta"] == "analizar_varias"


# ------------------------------------------------- caso 3: falta información
def test_sin_resenas_pide_informacion_sin_llamar_herramientas(config):
    llm = LLMFalso(router("pedir_info", mensaje="Pega las reseñas que quieres analizar."))
    r = crear(config, llm).responder("Analiza las reseñas de mi producto")

    assert r["ruta"] == "pedir_info"
    assert r["respuesta"] == "Pega las reseñas que quieres analizar."
    assert r["llamadas_herramientas"] == 0
    assert r["clasificacion"] is None


def test_resenas_inventadas_por_el_llm_se_descartan(config):
    llm = LLMFalso(router("analizar_varias", ["Esta reseña no está en el texto"]))
    r = crear(config, llm).responder("Analiza las reseñas de mi producto")
    assert r["ruta"] == "pedir_info"
    assert r["llamadas_herramientas"] == 0


def test_si_el_llm_altera_una_tilde_se_usa_el_texto_original(config):
    llm = LLMFalso(router("analizar_una", ["Pedi M y me llego una XL."]), TEMAS, "respuesta")
    r = crear(config, llm).responder('El cliente dijo: "Pedí M y me llegó una XL."')
    assert r["clasificacion"]["predicciones"][0]["texto"] == "Pedí M y me llegó una XL."


def test_solicitud_vacia_no_llama_al_llm(config):
    llm = LLMFalso()
    r = crear(config, llm).responder("   ")
    assert r["ruta"] == "pedir_info"
    assert llm.llamadas == []


# ------------------------------------------------- caso 4: fuera de alcance
def test_fuera_de_alcance(config):
    llm = LLMFalso(router("fuera_de_alcance", mensaje="Solo analizo reseñas de productos."))
    r = crear(config, llm).responder("Recomiéndame una laptop")
    assert r["ruta"] == "fuera_de_alcance"
    assert r["llamadas_herramientas"] == 0


def test_limites_de_entrada(config):
    r = crear(config, LLMFalso()).responder("a" * (MAX_CARACTERES_SOLICITUD + 1))
    assert r["ruta"] == "rechazada"

    muchas = [f"Reseña número {i} del producto." for i in range(MAX_RESENAS + 1)]
    r = crear(config, LLMFalso(router("analizar_varias", muchas))).responder("\n".join(muchas))
    assert r["llamadas_herramientas"] == 0
    assert str(MAX_RESENAS) in r["respuesta"]


# ------------------------------------------------- caso 5: falla el servicio
def test_clasificador_caido_responde_mensaje_claro(config):
    llm = LLMFalso(router("analizar_varias", RESENAS))
    r = crear(config, llm, clasificador_caido).responder(SOLICITUD)

    assert r["respuesta"] == MENSAJE_SERVICIO_CAIDO
    assert "No hay conexión con el clasificador" in r["error"]
    assert tipos(r)[-2:] == [("herramienta", "clasificar_resenas"), ("error", "respuesta de error al usuario")]
    assert len(llm.llamadas) == 1   # no se redacta nada sin el resultado del modelo


def test_clasificador_con_error_500(config):
    llm = LLMFalso(router("analizar_varias", RESENAS))
    r = crear(config, llm, lambda p: httpx.Response(503, json={"error": "sin modelo"})).responder(SOLICITUD)
    assert r["respuesta"] == MENSAJE_SERVICIO_CAIDO
    assert "503" in r["error"]


def test_falla_del_modelo_de_lenguaje(config):
    r = crear(config, LLMFalso(ErrorLLM("límite"))).responder(SOLICITUD)
    assert "modelo de lenguaje" in r["respuesta"]
    assert r["error"] == "límite"



def test_plural_de_resena_segun_cuantas_cita():
    texto = ("**Resultado:** 4 de 6 reseñas son negativas\n- tamaño (reseñas 2)\n- imán (reseña 1, 4)\n"
             "- belleza (reseñas 3, 5)\n- precio (reseña 1)\n- envío (reseña 2 y 3)")
    assert corregir_plural(texto) == ("**Resultado:** 4 de 6 reseñas son negativas\n- tamaño (reseña 2)\n"
                                      "- imán (reseñas 1, 4)\n- belleza (reseñas 3, 5)\n- precio (reseña 1)\n"
                                      "- envío (reseñas 2 y 3)")


# ------------------------------------------------- respaldo Groq -> Gemini
class ClienteFijo:
    def __init__(self, modelo, resultado):
        self.modelo, self.resultado, self.llamadas = modelo, resultado, 0

    def generar(self, instrucciones, mensaje, esquema=None):
        self.llamadas += 1
        if isinstance(self.resultado, Exception):
            raise self.resultado
        return self.resultado


def test_si_groq_falla_responde_gemini():
    groq, gemini = ClienteFijo("groq", ErrorLLM("Groq respondió 429")), ClienteFijo("gemini", "ok")
    assert ClienteConRespaldo([groq, gemini]).generar("i", "m") == "ok"
    assert (groq.llamadas, gemini.llamadas) == (1, 1)


def test_si_fallan_los_dos_se_informan_ambos_errores():
    cliente = ClienteConRespaldo([ClienteFijo("groq", ErrorLLM("A")), ClienteFijo("gemini", ErrorLLM("B"))])
    with pytest.raises(ErrorLLM, match="A / B"):
        cliente.generar("i", "m")

# ------------------------------------------------- registro
def test_cada_ejecucion_queda_registrada_en_json(config):
    llm = LLMFalso(router("analizar_varias", RESENAS), TEMAS, "informe")
    r = crear(config, llm).responder(SOLICITUD)

    archivo = config.carpeta_registros / r["registro"]
    guardado = json.loads(archivo.read_text(encoding="utf-8"))
    assert guardado["ruta"] == "analizar_varias"
    assert guardado["pasos"][3]["salida"]["resumen"] == {"negativo": 2, "positivo": 1}
