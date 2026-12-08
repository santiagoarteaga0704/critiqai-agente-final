"""Clientes mínimos de Groq y Gemini (API REST) con httpx.

Se llama por HTTP en vez de usar el SDK para no sumar dependencias: httpx ya
venía en requirements.txt por las pruebas de la API.
"""
import json
import time
from typing import Any, Dict, List, Optional

import httpx

from agente.config import TIMEOUT_LLM, ConfigAgente

URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
REINTENTOS = 2
ESPERA_MAXIMA = 20.0   # segundos por reintento


def _segundos_de_espera(r: httpx.Response) -> float:
    """Lee el retryDelay ("11s") que Gemini manda con el 429."""
    try:
        for d in r.json()["error"].get("details", []):
            if "retryDelay" in d:
                return min(float(d["retryDelay"].rstrip("s")) + 0.5, ESPERA_MAXIMA)
    except (ValueError, KeyError, AttributeError):
        pass
    return 5.0


def _es_limite_diario(r: httpx.Response) -> bool:
    """El límite por día no se arregla esperando unos segundos."""
    return "per day" in r.text.lower() or "PerDay" in r.text


class ErrorLLM(RuntimeError):
    """El modelo de lenguaje no respondió o respondió algo inutilizable."""


class ClienteGemini:
    def __init__(self, config: ConfigAgente, http: Optional[httpx.Client] = None):
        self.config = config
        self.modelo = config.gemini_modelo
        self.http = http or httpx.Client(timeout=TIMEOUT_LLM)

    def generar(self, instrucciones: str, mensaje: str,
                esquema: Optional[Dict[str, Any]] = None) -> Any:
        """Una llamada al modelo. Con `esquema` devuelve un dict (JSON); sin él, texto."""
        if not self.config.gemini_api_key:
            raise ErrorLLM("Falta GEMINI_API_KEY. Cópiala en el archivo .env (ver README).")

        generacion: Dict[str, Any] = {
            "temperature": 0,   # misma entrada -> misma respuesta
            # Poco razonamiento interno: las tareas son cortas y así responde más rápido.
            "thinkingConfig": {"thinkingLevel": self.config.gemini_razonamiento},
        }
        if esquema:
            generacion["responseMimeType"] = "application/json"
            generacion["responseSchema"] = esquema
        cuerpo = {
            "systemInstruction": {"parts": [{"text": instrucciones}]},
            "contents": [{"role": "user", "parts": [{"text": mensaje}]}],
            "generationConfig": generacion,
        }
        for intento in range(REINTENTOS + 1):
            try:
                r = self.http.post(
                    URL.format(modelo=self.config.gemini_modelo),
                    headers={"x-goog-api-key": self.config.gemini_api_key},
                    json=cuerpo,
                )
            except httpx.HTTPError as exc:
                raise ErrorLLM(f"No se pudo contactar a Gemini ({type(exc).__name__}).") from None
            if r.status_code not in (429, 500, 503) or intento == REINTENTOS or _es_limite_diario(r):
                break
            # 429: la capa gratuita limita las solicitudes por minuto (se espera lo que indica Gemini).
            # 500/503: saturación momentánea del modelo.
            time.sleep(_segundos_de_espera(r) if r.status_code == 429 else 2.0 * (intento + 1))

        if r.status_code == 429:
            if _es_limite_diario(r):
                raise ErrorLLM(f"Se agotó el límite diario gratuito de {self.config.gemini_modelo}. "
                               "Cambia GEMINI_MODELO en .env o usa otra clave.")
            raise ErrorLLM("Gemini alcanzó el límite de solicitudes por minuto. Espera unos segundos.")
        if r.status_code in (500, 503):
            raise ErrorLLM("Gemini está saturado en este momento. Inténtalo de nuevo en unos segundos.")
        if r.status_code != 200:
            try:
                detalle = r.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                detalle = r.text[:200]
            raise ErrorLLM(f"Gemini respondió {r.status_code}: {detalle}")

        try:
            partes = r.json()["candidates"][0]["content"]["parts"]
            texto = "".join(p.get("text", "") for p in partes if not p.get("thought")).strip()
        except (KeyError, IndexError, ValueError):
            raise ErrorLLM("Gemini devolvió una respuesta vacía.") from None

        if not esquema:
            return texto
        try:
            return json.loads(texto)
        except json.JSONDecodeError:
            raise ErrorLLM("Gemini no devolvió JSON válido.") from None


URL_GROQ = "https://api.groq.com/openai/v1/chat/completions"


class ClienteGroq:
    """Groq (API compatible con OpenAI). Mismo contrato que ClienteGemini.generar."""

    def __init__(self, config: ConfigAgente, http: Optional[httpx.Client] = None):
        self.config = config
        self.modelo = config.groq_modelo
        self.http = http or httpx.Client(timeout=TIMEOUT_LLM)

    def generar(self, instrucciones: str, mensaje: str,
                esquema: Optional[Dict[str, Any]] = None) -> Any:
        cuerpo: Dict[str, Any] = {"model": self.modelo, "temperature": 0}
        if esquema:
            # El modo JSON de Groq no recibe el esquema: se le describe en las instrucciones.
            instrucciones += ("\n\nResponde SOLO con un objeto JSON que siga este esquema: "
                              + json.dumps(esquema, ensure_ascii=False))
            cuerpo["response_format"] = {"type": "json_object"}
        cuerpo["messages"] = [{"role": "system", "content": instrucciones},
                              {"role": "user", "content": mensaje}]
        for intento in range(REINTENTOS + 1):
            try:
                r = self.http.post(URL_GROQ, json=cuerpo,
                                   headers={"Authorization": f"Bearer {self.config.groq_api_key}"})
            except httpx.HTTPError as exc:
                raise ErrorLLM(f"No se pudo contactar a Groq ({type(exc).__name__}).") from None
            if r.status_code not in (429, 500, 503) or intento == REINTENTOS:
                break
            time.sleep(2.0 * (intento + 1))
        if r.status_code != 200:
            raise ErrorLLM(f"Groq respondió {r.status_code}: {r.text[:200]}")
        try:
            texto = r.json()["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, ValueError, AttributeError):
            raise ErrorLLM("Groq devolvió una respuesta vacía.") from None
        if not esquema:
            return texto
        try:
            return json.loads(texto)
        except json.JSONDecodeError:
            raise ErrorLLM("Groq no devolvió JSON válido.") from None


class ClienteConRespaldo:
    """Prueba cada cliente en orden: si uno falla (límite, caída), pasa al siguiente."""

    def __init__(self, clientes: List[Any]):
        self.clientes = clientes
        self.modelo = clientes[0].modelo

    def generar(self, instrucciones: str, mensaje: str,
                esquema: Optional[Dict[str, Any]] = None) -> Any:
        errores = []
        for cliente in self.clientes:
            try:
                return cliente.generar(instrucciones, mensaje, esquema)
            except ErrorLLM as exc:
                errores.append(str(exc))
        raise ErrorLLM(" / ".join(errores))


def crear_cliente(config: ConfigAgente) -> ClienteConRespaldo:
    """Groq primero (si hay clave) y Gemini de respaldo."""
    clientes: List[Any] = []
    if config.groq_api_key:
        clientes.append(ClienteGroq(config))
    if config.gemini_api_key or not clientes:
        clientes.append(ClienteGemini(config))
    return ClienteConRespaldo(clientes)
