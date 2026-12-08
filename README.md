# CritiqAI — Clasificador de sentimientos de reseñas en español

Aplicación web que clasifica reseñas de productos en español como **positivas** o
**negativas**, muestra cómo el pipeline de NLP transforma el texto y explica qué palabras
pesaron en la decisión.

Proyecto integrador del primer parcial de **Tópicos y Programación Avanzada**.

## Proyecto final: agente de IA

Este repositorio individual agrega un **agente de IA** sobre CritiqAI. El vendedor pega las
reseñas de un producto y el agente devuelve un informe con cuántas son negativas (según el
modelo del primer parcial), las quejas y los elogios citando cada reseña y una recomendación.
Con una sola reseña, sugiere qué responderle al cliente.

- **Proyecto base:** tag [`entrega-final`](https://github.com/NowIose/Proyecto-Topicos-modelo-de-lenguaje-que-clasificador-de-emociones/tree/entrega-final)
  (commit `3045eda`) del repositorio grupal del primer parcial. El primer commit de este
  repositorio importa esa versión tal cual; todos los commits posteriores son del agente.
- **Patrones:** 7 · Router y especialistas (`agente/router.py`) y 4 · Prompt chaining (`agente/cadena.py`).
- **Herramienta:** la API del parcial (`POST /api/predict/lote`), llamada por HTTP desde `agente/herramientas.py`.
- **Modelo de lenguaje:** `openai/gpt-oss-120b` en **Groq** (principal) y **Gemini 3.5 Flash-Lite**
  como respaldo automático: si Groq falla o llega a su límite, la misma llamada se repite con Gemini.
  Basta con una de las dos claves; ambas son gratuitas.
- **Informe técnico:** [`docs/agente/informe_agente.md`](docs/agente/informe_agente.md), con el diagrama,
  la justificación de los patrones, la matriz de pruebas y la declaración de uso de IA.

```
React (pestaña «Agente IA») ──► Agente, puerto 8001 ──► Groq, o Gemini de respaldo (router + cadena)
                                        └──────────► API del parcial, puerto 8000 ──► modelo .joblib
```

### Configurar y ejecutar el agente

Después de la [instalación](#instalación-desde-cero):

1. Saca una clave gratis de Groq en <https://console.groq.com/keys> (no pide tarjeta) y, si
   quieres el respaldo, otra de Gemini en <https://aistudio.google.com/apikey>.
2. Copia `.env.example` a `.env` y pega las claves en `GROQ_API_KEY` y `GEMINI_API_KEY`.
   Con una sola de las dos también funciona.
3. Levanta los tres procesos, cada uno en su terminal:

```bash
uvicorn api.main:app --port 8000          # 1. clasificador del primer parcial
uvicorn agente.main:app --port 8001       # 2. agente
cd frontend && npm run dev                # 3. frontend -> http://localhost:5173/?vista=agente
```

En la pestaña **Agente IA** están los botones de los casos de prueba. A la derecha del chat se ve
la traza: la ruta que eligió el router, cada llamada al modelo y a la herramienta, sus resultados y
el archivo de registro (`registros/*.json`). Para el caso de fallo, cierra la terminal 1 y vuelve a
enviar las reseñas.

```bash
python -m scripts.casos_agente     # corre los 5 casos y guarda docs/agente/evidencias/
pytest tests/agente                # pruebas del agente (sin internet: el LLM y la API simulados)
curl http://localhost:8001/agente/salud   # modelo en uso, respaldo y si hay clave configurada
```

| Variable (`.env`) | Por defecto | Para qué |
|---|---|---|
| `GROQ_API_KEY` | — | Clave de Groq (modelo principal) |
| `GROQ_MODELO` | `openai/gpt-oss-120b` | Modelo de Groq |
| `GEMINI_API_KEY` | — | Clave de Google AI Studio (respaldo, o principal si no hay clave de Groq) |
| `GEMINI_MODELO` | `gemini-3.5-flash-lite` | Modelo de Gemini |
| `GEMINI_RAZONAMIENTO` | `low` | Razonamiento interno del modelo: `minimal`, `low`, `medium` o `high` |
| `CLASIFICADOR_URL` | `http://127.0.0.1:8000` | Dónde está la API del primer parcial |

Hace falta al menos una de las dos claves. Límites gratuitos aproximados: Groq, 1000 solicitudes
por día y 8000 tokens por minuto; Gemini Flash-Lite, 15 solicitudes por minuto. Cada informe usa
3 llamadas al modelo.

#### Endpoints del agente (puerto 8001)

| Método | Ruta | Qué hace |
|---|---|---|
| POST | `/agente/consultar` | `{"solicitud": "..."}` devuelve la respuesta, la ruta elegida y la traza completa |
| GET | `/agente/registros` | Últimas ejecuciones guardadas en `registros/` |
| GET | `/agente/salud` | Modelo de lenguaje en uso, respaldo, clave configurada y URL del clasificador |

#### Casos de prueba

| # | Escenario | Entrada | Ruta | Qué se ve |
|---|---|---|---|---|
| 1 | Válida, usa el modelo del parcial | 5 reseñas de audífonos | `analizar_varias` | Informe: 3 negativas, quejas y elogios citando reseñas, recomendación |
| 2 | Válida, otra ruta | 1 reseña de una talla equivocada | `analizar_una` | Sentimiento con confianza y respuesta sugerida al cliente |
| 3 | Incompleta | «Analiza las reseñas de mi producto» | `pedir_info` | Pide las reseñas, no llama al clasificador |
| 4 | Fuera de alcance | «Recomiéndame una laptop para programar» | `fuera_de_alcance` | Explica qué sí hace, no llama al clasificador |
| 5 | Falla el servicio de predicción | Caso 1 con el puerto 8000 apagado | `analizar_varias` | Mensaje claro y el error en el registro |

El detalle (entrada, esperado, observado y registro de cada caso) está en el
[informe del agente](docs/agente/informe_agente.md#6-matriz-de-pruebas) y en
[`docs/agente/evidencias/`](docs/agente/evidencias/).

| Capa | Tecnología | Dónde |
|---|---|---|
| Datos y EDA | pandas, notebook | `data/`, `notebooks/`, `scripts/` |
| Pipeline de NLP | NLTK (Snowball), spaCy, scikit-learn (TF-IDF) | `src/nlp/` |
| Modelos | Regresión Logística y Naive Bayes Multinomial | `src/models/` |
| Backend | FastAPI | `api/` |
| Frontend | React + Vite | `frontend/` |

**Resultado en prueba (32 000 reseñas no vistas):** Regresión Logística F1 macro **0,911**,
Naive Bayes 0,890, línea base 0,333. El detalle está en [`docs/informe_tecnico.md`](docs/informe_tecnico.md).

## Arquitectura

```
Entrenamiento (python -m src.models.entrenar)
  train_binario.csv ──► PreprocesadorNLP ──► TF-IDF ──► Regresión Logística ──► artifacts/
                       (limpieza, tokens,                                       modelo_sentimientos.joblib
                        stopwords, stemming)                                    metricas_modelo.json

Uso (cada consulta)
  Frontend React ──HTTP──► FastAPI ──► modelo_sentimientos.joblib.predict(texto crudo)
                                 └──► metricas_modelo.json
```

El modelo guardado es **un solo pipeline de scikit-learn** con tres pasos:
`preprocessor` (el `PipelineNLP` del Módulo 1), `vectorizer` (TF-IDF) y `classifier`.
La API lo carga y le pasa el texto tal como lo escribe el usuario, así que el
preprocesamiento en producción es exactamente el del entrenamiento: el backend no
reimplementa ningún paso.

## Instalación desde cero

Requisitos: **Python 3.11** y **Node.js 18 o superior**.

```bash
git clone https://github.com/santiagoarteaga0704/critiqai-agente-final.git
cd critiqai-agente-final

# Entorno de Python
python -m venv .venv
# Windows:      .venv\Scripts\activate
# Linux/macOS:  source .venv/bin/activate
pip install -r requirements.txt          # incluye el modelo es_core_news_sm de spaCy

# Frontend
cd frontend
npm install
cd ..
```

## Levantar el sistema

El repositorio ya trae el modelo entrenado en `artifacts/`, así que no hace falta
entrenar para usar la app.

**Opción A: todo en un puerto** (lo que se usa en la presentación)

```bash
cd frontend && npm run build && cd ..
uvicorn api.main:app --port 8000
```

Abre <http://localhost:8000>. La documentación interactiva de la API está en
<http://localhost:8000/docs>.

**Opción B: modo desarrollo** (el frontend se recarga solo al editar)

```bash
uvicorn api.main:app --reload --port 8000     # terminal 1
cd frontend && npm run dev                    # terminal 2 -> http://localhost:5173
```

**Opción C: Docker**

```bash
docker compose up --build                     # -> http://localhost:8000
docker compose run --rm entrenar              # reentrena dentro del contenedor
```

## Reentrenar

```bash
python -m src.models.entrenar            # dataset completo, ~9 minutos
python -m src.models.entrenar --rapido   # 8 000 reseñas, ~40 segundos
```

Hace todo con un solo comando y semilla fija (42): compara stemming, lematización y
sin reducción; compara línea base, Regresión Logística y Naive Bayes con unigramas y
con bigramas; ajusta hiperparámetros con `GridSearchCV`; elige el modelo por F1 de
validación cruzada; lo evalúa una sola vez en prueba y guarda el pipeline y las
métricas. Después de reentrenar, reinicia `uvicorn` para que cargue el modelo nuevo.

## Pruebas

```bash
pytest
```

Hay 250 pruebas: NLP (`tests/test_nlp.py`, `tests/test_preprocesador.py`), ML
(`tests/ml/`, incluido el entrenamiento de punta a punta), API (`tests/api/`) y agente
(`tests/agente/`).

## Endpoints

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/api/health` | Estado del servicio y del modelo cargado |
| POST | `/api/predict` | `{"texto": "..."}` devuelve sentimiento, confianza, probabilidades y términos clave |
| POST | `/api/predict/lote` | `{"textos": [...]}` hasta 500 reseñas, con resumen por clase |
| POST | `/api/predict/archivo` | Archivo `.txt` (una reseña por línea) o `.csv` con columna `texto`, máx. 1 MB |
| POST | `/api/preprocess` | Cada paso del NLP: normalizado, tokens, stopwords quitadas, raíces y términos del vocabulario |
| GET | `/api/metrics` | Métricas, comparación de modelos, matriz de confusión y análisis de errores |

Errores: `422` con `{"error": "...", "detalle": [...]}` si el texto está vacío, supera
5000 caracteres, tiene un tipo incorrecto o no deja palabras tras el preprocesamiento;
`503` si no hay modelo entrenado.

```bash
curl -X POST http://localhost:8000/api/predict \
  -H "Content-Type: application/json" \
  -d '{"texto": "Llegó roto y el vendedor no responde"}'
```

## Dónde cambiar cada cosa

| Quiero… | Archivo | Después |
|---|---|---|
| Cambiar stemming por lematización | `config/ml.yaml` → `nlp.metodo_morfologico` | reentrenar |
| Cambiar el rango de n-gramas o el vocabulario | `config/ml.yaml` → `nlp.ngram_range`, `max_features`, `min_df`, `max_df` | reentrenar |
| Agregar o quitar una stop word | `src/nlp/stopwords.py` (`NEGACIONES_Y_MODIFICADORES` son las que se conservan) | reentrenar |
| Cambiar los hiperparámetros explorados | `src/models/entrenar.py` → `GRILLAS` | reentrenar |
| Agregar una validación de entrada | `api/esquemas.py` → `_validar_texto` | reiniciar la API |
| Agregar un endpoint | `api/main.py` | reiniciar la API |
| Mostrar otro dato en la interfaz | `frontend/src/componentes/` | `npm run build` |

## Estructura

```
├── agente/              # agente de IA: router, cadena, herramienta, clientes de Groq/Gemini, registro
├── api/                 # FastAPI: main.py (endpoints), esquemas.py (validación), servicio.py (modelo)
├── artifacts/           # modelo_sentimientos.joblib, metricas_modelo.json, comparacion_modelos.csv
├── db/                  # SQLite para historial persistente y feedback (database.py)
├── config/ml.yaml       # rutas, semilla, parámetros de NLP y TF-IDF
├── data/                # raw/ (Hugging Face), processed/ (train/test 80/20), features/
├── docs/                # informe técnico, planes de cada módulo y docs/agente/ (informe del agente)
├── frontend/            # React + Vite
├── notebooks/           # análisis exploratorio
├── scripts/             # preparación del dataset y extracción de features
├── src/nlp/             # limpieza, tokenización, stopwords, stemming, lematización, TF-IDF
├── src/models/          # entrenamiento, validación cruzada, evaluación, inferencia
└── tests/
```

## Autoría

- **Agente de IA (proyecto final, individual):** Santiago Arteaga (`santiagoarteaga0704`).
- **Proyecto base (primer parcial, grupal):** ver [`CONTRIBUCIONES.md`](CONTRIBUCIONES.md) y el
  historial del [repositorio grupal](https://github.com/NowIose/Proyecto-Topicos-modelo-de-lenguaje-que-clasificador-de-emociones).
