# Evidencias de los casos de prueba

Generado con `python -m scripts.casos_agente` el 2026-12-07 15:00.

| # | Escenario | Entrada | Esperado | Observado | Registro | ¿Cumple? |
|---|---|---|---|---|---|---|
| 1 | Solicitud válida que usa el modelo del primer parcial | Analiza estas reseñas de mis audífonos: 1. Llegaron rotos, el lado … | Ruta analizar_varias; el clasificador marca 3 negativas y 2 positivas; informe con quejas citando reseñas | Ruta analizar_varias; clasificador: 3 neg / 2 pos; llamadas a herramientas: 1 | [caso_1.json](caso_1.json) | Sí |
| 2 | Solicitud válida que activa otra ruta (especialista de una reseña) | Un cliente me dejó esto: "La talla no corresponde, pedí M y me lleg… | Ruta analizar_una; reseña negativa; respuesta sugerida al cliente | Ruta analizar_una; clasificador: 1 neg / 0 pos; llamadas a herramientas: 1 | [caso_2.json](caso_2.json) | Sí |
| 3 | Solicitud incompleta que exige pedir información | Analiza las reseñas de mi producto | Ruta pedir_info; pide las reseñas; no llama al clasificador | Ruta pedir_info; llamadas a herramientas: 0 | [caso_3.json](caso_3.json) | Sí |
| 4 | Solicitud fuera del alcance del agente | Recomiéndame una laptop para programar | Ruta fuera_de_alcance; explica qué sí puede hacer; no llama al clasificador | Ruta fuera_de_alcance; llamadas a herramientas: 0 | [caso_4.json](caso_4.json) | Sí |
| 5 | Fallo del servicio de predicción | Analiza estas reseñas de mis audífonos: 1. Llegaron rotos, el lado … | Ruta analizar_varias; la herramienta falla; mensaje claro al usuario; error registrado | Ruta analizar_varias; error: No hay conexión con el clasificador en http://127.0.0.1:8999 (ConnectError).; llamadas a herramientas: 1 | [caso_5.json](caso_5.json) | Sí |

## Respuesta del agente en cada caso

### Caso 1

**Resultado:** 3 de 5 reseñas son negativas.
**Quejas principales:**
* Producto defectuoso o roto (reseñas 1, 4)
* Envío lento o mal estado (reseña 3)
**Lo que valoran:**
* Excelente sonido y comodidad (reseña 2)
* Buena relación calidad precio (reseña 5)
**Recomendación:** Revisa los controles de calidad antes de empaquetar y cambia de proveedor de envíos para evitar que los productos lleguen rotos o tarde.

### Caso 2

**Resultado:** Reseña negativa (Confianza: 98.19%).
**De qué habla:** El cliente expresa su inconformidad por haber recibido una talla incorrecta y por la falta de respuesta a sus mensajes.
**Respuesta sugerida al cliente:** Lamentamos mucho los inconvenientes con tu pedido y la falta de comunicación previa. Nos importa mucho resolver esto, por favor contáctanos directamente para gestionar el cambio de talla de inmediato. ¡Estamos para ayudarte!

### Caso 3

Por favor, proporciona las reseñas de los clientes que deseas que analice para poder ayudarte.

### Caso 4

Lo siento, no puedo recomendar productos, pero sí puedo ayudarte a analizar reseñas de clientes sobre artículos específicos.

### Caso 5

El servicio de clasificación de CritiqAI no está disponible en este momento, así que no puedo analizar las reseñas. Verifica que la API del clasificador esté encendida e inténtalo de nuevo.
