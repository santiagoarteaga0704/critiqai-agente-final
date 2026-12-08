# Evidencias de los casos de prueba

Generado con `python -m scripts.casos_agente` el 2026-12-08 11:51.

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
- Producto llegó roto (reseña 1)  
- Envío lento (reseña 3)  
- Caja aplastada (reseña 3)  
- Audífono dejó de funcionar (reseña 4)  

**Lo que valoran:**  
- Excelente sonido y comodidad (reseña 2)  
- Buena relación calidad‑precio (reseña 5)  

**Recomendación:** Mejorar el embalaje y acelerar el proceso de envío para evitar productos dañados y demoras. Implementar controles de calidad antes del despacho.

### Caso 2

**Resultado:** reseña negativa – confianza 98.19%  
**De qué habla:** El cliente indica que recibió una talla incorrecta y que sus mensajes no fueron respondidos.  
**Respuesta sugerida al cliente:** Lamentamos mucho que haya recibido una talla equivocada y que no haya obtenido respuesta a sus consultas. Por favor, contáctenos a través de nuestro correo support@tienda.com o por teléfono +34 123 456 789 para gestionar el cambio por la talla correcta y asegurarnos de que reciba la atención que merece. Estamos aquí para ayudarle y mejorar su experiencia.

### Caso 3

Por favor, proporciona una o más reseñas del producto que deseas analizar.

### Caso 4

Solo puedo analizar reseñas de clientes y redactar informes o respuestas; no puedo recomendar productos.

### Caso 5

El servicio de clasificación de CritiqAI no está disponible en este momento, así que no puedo analizar las reseñas. Verifica que la API del clasificador esté encendida e inténtalo de nuevo.
