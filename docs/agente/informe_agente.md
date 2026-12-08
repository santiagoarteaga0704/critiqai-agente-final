# Informe técnico — Agente de IA de CritiqAI

**Proyecto final de Tópicos y Programación Avanzada** · Santiago Arteaga (santiagoarteaga0704)

**Proyecto base:** CritiqAI, del primer parcial, en la versión del tag
[`entrega-final`](https://github.com/NowIose/Proyecto-Topicos-modelo-de-lenguaje-que-clasificador-de-emociones/tree/entrega-final)
(commit `3045eda`) del repositorio grupal. Todo lo que viene después de ese commit es el agente.

## 1. Caso de uso

**Tarea.** Un vendedor de una tienda en línea quiere saber qué opinan los clientes de un producto
sin leer las reseñas una por una.

| | |
|---|---|
| **Entrada** | Texto libre en la pestaña «Agente IA»: varias reseñas (una por línea), una sola reseña o una consulta. |
| **Resultado con varias reseñas** | Informe con cuántas son negativas según el modelo del parcial, las quejas y los elogios citando el número de cada reseña, y una recomendación. |
| **Resultado con una reseña** | Sentimiento y confianza del modelo, de qué habla y una respuesta sugerida para publicarle al cliente. |
| **Cómo se verifica** | Junto a la respuesta se muestra la tabla con la predicción real del clasificador para cada reseña, y cada queja cita las reseñas que la mencionan. |

## 2. Arquitectura

```
Navegador (React, pestaña Agente IA)
   │  POST /agente/consultar
   ▼
Servicio del agente  (FastAPI, puerto 8001)  ── Groq gpt-oss-120b (respaldo: Gemini 3.5 Flash-Lite)
   │  POST /api/predict/lote   ← herramienta clasificar_resenas
   ▼
API del primer parcial (FastAPI, puerto 8000) ── modelo_sentimientos.joblib (Regresión Logística)
```

El agente es un servicio aparte que llama a la API original por HTTP. Así usa el resultado real del
modelo del parcial y, si esa API se cae, el agente sigue en pie y avisa al usuario.

| Archivo | Responsabilidad |
|---|---|
| `agente/agente.py` | Flujo principal: validar, router, especialista, registrar |
| `agente/router.py` | **Patrón 7**: el modelo de lenguaje elige la ruta y el código la valida |
| `agente/cadena.py` | **Patrón 4**: eslabón 1 extrae temas, eslabón 2 redacta |
| `agente/herramientas.py` | Herramienta `clasificar_resenas` (API del parcial) y su límite de llamadas |
| `agente/llm.py` | Clientes de Groq y Gemini (temperatura 0, salida JSON, reintentos) y respaldo automático Groq → Gemini |
| `agente/registro.py` | Traza de cada ejecución en `registros/*.json` |
| `agente/main.py` | Endpoints `/agente/consultar`, `/agente/registros` y `/agente/salud` |
| `frontend/src/componentes/Agente.jsx` | Chat y traza paso a paso |

## 3. Diagrama del flujo

```mermaid
flowchart TD
    U[Solicitud del usuario] --> V{Validar entrada<br/>vacía · más de 8000 caracteres}
    V -- inválida --> R0[Mensaje de validación]
    V -- válida --> RT

    subgraph P7 [Patrón 7 · Router y especialistas]
        RT[LLM: identificar la intención] --> VR{Validar decisión<br/>¿las reseñas están en el texto?<br/>¿máximo 20?}
        VR -- analizar_varias --> E1[Especialista: informe de reseñas]
        VR -- analizar_una --> E2[Especialista: respuesta a una reseña]
        VR -- pedir_info --> R1[Pedir las reseñas]
        VR -- fuera_de_alcance --> R2[Explicar qué sí puede hacer]
    end

    E1 --> H[Herramienta clasificar_resenas<br/>API del primer parcial]
    E2 --> H
    H -- falla --> R3[Mensaje: servicio no disponible]

    subgraph P4 [Patrón 4 · Prompt chaining]
        C1[LLM eslabón 1: extraer temas<br/>reseñas + sentimiento del modelo] --> C2[LLM eslabón 2: redactar<br/>informe o respuesta al cliente]
    end

    H -- resultado real --> C1
    C2 --> F[Respuesta + tabla del clasificador]
```

Todas las salidas (`R0` a `R3` y `F`) quedan registradas en `registros/AAAAMMDD-HHMMSS-id.json`.

## 4. Patrones elegidos y dónde intervienen

### Patrón 7 · Router y especialistas (`agente/router.py`)

**Por qué.** Al agente le llegan pedidos de naturaleza distinta: un lote de reseñas, una sola, un
pedido sin datos o algo que no tiene que ver con reseñas. Cada uno necesita un tratamiento propio, y
el router es la forma más directa de que el modelo de lenguaje decida «según la solicitud si
corresponde pedir información, ejecutar una operación permitida o responder», como pide el enunciado.

**Dónde interviene.** Es la primera llamada al modelo. El modelo devuelve un JSON con un esquema fijo
(`ruta` limitada a cuatro valores, `motivo`, `resenas` y `mensaje`). Después, el código:
- solo acepta reseñas que están en el texto del usuario; si el modelo cambió una tilde, usa el tramo
  original, y si se la inventó, la descarta;
- corrige la ruta si no coincide con la cantidad de reseñas (por ejemplo, `analizar_una` con tres reseñas);
- rechaza más de 20 reseñas.

Las rutas `analizar_varias` y `analizar_una` llevan a especialistas distintos: el primero redacta un
informe para el vendedor y el segundo una respuesta para el cliente.

### Patrón 4 · Prompt chaining (`agente/cadena.py`)

**Por qué.** Pedirle todo al modelo en una sola llamada mezcla dos tareas: entender las reseñas y
escribir bien. Separarlas hace que cada llamada sea más simple y que se pueda **revisar el paso
intermedio**: los temas del eslabón 1 son datos estructurados que el código valida antes de redactar.

**Dónde interviene.** Después de la herramienta:
1. **Eslabón 1, `extraer_temas`.** Recibe las reseñas numeradas con el sentimiento que asignó el
   clasificador y devuelve JSON con los temas, si son queja o elogio, y los números de reseña. El
   código descarta números de reseña que no existen.
2. **Eslabón 2, `redactar`.** Recibe **la salida del eslabón 1** y los conteos del clasificador, y
   escribe el informe (ruta `analizar_varias`) o la respuesta al cliente (ruta `analizar_una`).

### La herramienta

`clasificar_resenas(textos)` hace `POST /api/predict/lote` contra la API del parcial. Su resultado
(sentimiento y confianza de cada reseña, y el resumen por clase) es lo que usa la cadena: el informe
no puede decir cuántas reseñas son negativas sin él. Si la API no responde o devuelve 5xx, se lanza
`ServicioNoDisponible` y el agente contesta un mensaje claro sin inventar nada.

## 5. Límites y registro

| Límite | Valor | Dónde |
|---|---|---|
| Largo de la solicitud | 8000 caracteres | `agente/config.py`, validado en `agente.py` |
| Reseñas por consulta | 20 | `router.py` |
| Llamadas a herramientas por ejecución | 2 (el flujo usa 1) | `herramientas.py` lanza `LimiteHerramientas` |
| Llamadas al modelo de lenguaje | 3 como máximo (router + 2 eslabones), sin ciclos | estructura del flujo |
| Tiempo de espera | 10 s el clasificador, 60 s el modelo de lenguaje | `config.py` |
| Disponibilidad del modelo de lenguaje | si Groq falla (límite, caída), la llamada se repite con Gemini | `llm.py` → `ClienteConRespaldo` |
| Reproducibilidad | temperatura 0 y salida JSON con esquema | `llm.py` |

Cada ejecución guarda un JSON con la solicitud, la ruta y su motivo, cada paso (tipo, nombre,
entrada, salida y milisegundos), las llamadas a herramientas, la respuesta y el error. La misma
traza se ve en la pantalla, a la derecha del chat, y se puede consultar con `GET /agente/registros`.

## 6. Matriz de pruebas

Generada con `python -m scripts.casos_agente`, con Groq y el clasificador reales. Los registros
completos están en [`evidencias/`](evidencias/) y las respuestas del agente en
[`evidencias/resumen.md`](evidencias/resumen.md).

| # | Escenario | Entrada | Resultado esperado | Resultado observado | Registro |
|---|---|---|---|---|---|
| 1 | Válida, usa el modelo del parcial | 5 reseñas de audífonos | `analizar_varias`; 3 negativas y 2 positivas; informe con quejas citando reseñas | `analizar_varias`; clasificador 3 neg / 2 pos; quejas citando reseñas: «llegó roto (reseña 1)», «envío lento (reseña 3)», «dejó de funcionar (reseña 4)» | [caso_1.json](evidencias/caso_1.json) |
| 2 | Válida, otra ruta | Una reseña sobre una talla equivocada | `analizar_una`; negativa; respuesta sugerida al cliente | `analizar_una`; negativa 98,2 %; respuesta con disculpa y cambio de talla | [caso_2.json](evidencias/caso_2.json) |
| 3 | Incompleta | «Analiza las reseñas de mi producto» | `pedir_info`; pide las reseñas; 0 herramientas | `pedir_info`; pide las reseñas; 0 herramientas | [caso_3.json](evidencias/caso_3.json) |
| 4 | Fuera de alcance | «Recomiéndame una laptop para programar» | `fuera_de_alcance`; dice qué sí hace; 0 herramientas | `fuera_de_alcance`; ofrece analizar reseñas; 0 herramientas | [caso_4.json](evidencias/caso_4.json) |
| 5 | Falla el servicio de predicción | Las 5 reseñas del caso 1, con el clasificador apagado | Mensaje claro; error registrado; no redacta informe | «El servicio de clasificación de CritiqAI no está disponible…»; `ConnectError` en el registro | [caso_5.json](evidencias/caso_5.json) |

En el script, el caso 5 apunta a un puerto sin servicio (8999). En la demo se apaga el proceso del
puerto 8000 y el resultado es el mismo (captura `capturas/caso5_servicio_caido.png`).

Además hay **17 pruebas automáticas** en `tests/agente/test_agente.py` que cubren los mismos
escenarios con el modelo de lenguaje y el clasificador simulados, para que corran sin internet: la cadena pasa la
salida del eslabón 1 al 2, se descartan reseñas inventadas por el modelo, se respetan los límites,
se manejan los errores 5xx, el respaldo pasa de Groq a Gemini y cada ejecución queda registrada.

![Caso 1](capturas/caso1_informe.png)

## 7. Uso de asistentes de IA

Durante el desarrollo usé **Claude (Anthropic) mediante Claude Code** como asistente de
programación: me ayudó a proponer la arquitectura, escribir el código del agente, la pantalla
del frontend, las pruebas y este informe. Revisé, ejecuté y validé el resultado: las pruebas
automáticas y los cinco casos con los servicios reales. Los commits con ayuda del asistente llevan
la línea `Co-Authored-By: Claude`.

El agente, en tiempo de ejecución, usa como modelo de lenguaje **`openai/gpt-oss-120b` en Groq**
(capa gratuita, 1000 solicitudes por día) y, de respaldo, **Gemini 3.5 Flash-Lite** (Google AI
Studio, capa gratuita). Cambié a Groq como principal porque su límite diario gratuito es más amplio
y así la demostración no depende de un solo proveedor.
