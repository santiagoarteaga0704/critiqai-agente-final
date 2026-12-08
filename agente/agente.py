"""Flujo principal del agente.

  1. Validar la entrada (código).
  2. Router (LLM) decide la ruta.                       <- Patrón 7
  3. Especialista:
       analizar_varias / analizar_una -> herramienta clasificar_resenas (modelo del parcial)
                                        -> cadena: temas -> informe/respuesta   <- Patrón 4
       pedir_info / fuera_de_alcance   -> responde el mensaje del router
  4. Registrar todo en registros/*.json.
"""
from typing import Any, Dict, Optional

import httpx

from agente.cadena import extraer_temas, redactar
from agente.config import MAX_CARACTERES_SOLICITUD, ConfigAgente, cargar_config
from agente.herramientas import (
    LimiteHerramientas,
    ResenaRechazada,
    ServicioNoDisponible,
    clasificar_resenas,
)
from agente.llm import ClienteConRespaldo, ErrorLLM, crear_cliente
from agente.registro import Traza
from agente.router import decidir_ruta

MENSAJE_SERVICIO_CAIDO = (
    "El servicio de clasificación de CritiqAI no está disponible en este momento, así que no puedo "
    "analizar las reseñas. Verifica que la API del clasificador esté encendida e inténtalo de nuevo."
)


class Agente:
    def __init__(self, config: Optional[ConfigAgente] = None, llm: Optional[ClienteConRespaldo] = None,
                 http_clasificador: Optional[httpx.Client] = None, guardar_registros: bool = True):
        self.config = config or cargar_config()
        self.llm = llm or crear_cliente(self.config)
        self.http_clasificador = http_clasificador
        self.guardar_registros = guardar_registros

    def responder(self, solicitud: str) -> Dict[str, Any]:
        traza = Traza(solicitud)
        clasificacion = None
        try:
            # 1. Validación de la entrada
            texto = (solicitud or "").strip()
            if not texto:
                traza.ruta = "pedir_info"
                traza.respuesta = "Escribe tu consulta o pega las reseñas que quieres analizar."
                traza.paso("validacion", "validar entrada", salida="solicitud vacía")
                return self._cerrar(traza, clasificacion)
            if len(texto) > MAX_CARACTERES_SOLICITUD:
                traza.ruta = "rechazada"
                traza.respuesta = (f"La consulta tiene {len(texto)} caracteres y el máximo es "
                                   f"{MAX_CARACTERES_SOLICITUD}. Envía menos reseñas por vez.")
                traza.paso("validacion", "validar entrada", salida="supera el máximo de caracteres")
                return self._cerrar(traza, clasificacion)
            traza.paso("validacion", "validar entrada", salida=f"ok ({len(texto)} caracteres)")

            # 2. Router
            decision = decidir_ruta(texto, self.llm, traza)
            traza.ruta, traza.motivo_ruta = decision.ruta, decision.motivo

            # 3. Especialistas
            if decision.ruta in ("pedir_info", "fuera_de_alcance"):
                traza.respuesta = decision.mensaje
                return self._cerrar(traza, clasificacion)

            clasificacion = clasificar_resenas(decision.resenas, self.config, traza, self.http_clasificador)
            temas = extraer_temas(decision.resenas, clasificacion, self.llm, traza)
            traza.respuesta = redactar(decision.ruta, clasificacion, temas, self.llm, traza)

        except ServicioNoDisponible as exc:
            traza.error = str(exc)
            traza.respuesta = MENSAJE_SERVICIO_CAIDO
        except ResenaRechazada as exc:
            traza.error = str(exc)
            traza.respuesta = f"El clasificador no pudo analizar una de las reseñas: {exc} Corrígela y vuelve a enviarla."
        except ErrorLLM as exc:
            traza.error = str(exc)
            traza.respuesta = f"No pude completar la consulta porque falló el modelo de lenguaje: {exc}"
        except LimiteHerramientas as exc:
            traza.error = str(exc)
            traza.respuesta = "La consulta superó el límite de operaciones permitido."
        return self._cerrar(traza, clasificacion)

    def _cerrar(self, traza: Traza, clasificacion: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if traza.error:
            traza.paso("error", "respuesta de error al usuario", salida=traza.respuesta, error=traza.error)
        archivo = traza.guardar(self.config.carpeta_registros) if self.guardar_registros else None
        resultado = traza.como_dict()
        resultado["registro"] = archivo.name if archivo else None
        # Resultado real del modelo del parcial, para mostrarlo tal cual en la web.
        resultado["clasificacion"] = None if clasificacion is None else {
            "total": clasificacion["total"],
            "resumen": clasificacion["resumen"],
            "predicciones": [
                {"texto": p["texto"], "sentimiento": p["sentimiento"], "confianza": p["confianza"]}
                for p in clasificacion["predicciones"]
            ],
        }
        return resultado
