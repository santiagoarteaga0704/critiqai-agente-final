import { useState } from "react";
import { api, porcentaje } from "../api.js";

// Las mismas solicitudes que la matriz de pruebas del informe (docs/agente/).
const EJEMPLOS = [
  {
    nombre: "Varias reseñas",
    texto:
      "Analiza estas reseñas de mis audífonos:\n" +
      "1. Llegaron rotos, el lado izquierdo no suena.\n" +
      "2. Excelente sonido y muy cómodos, los recomiendo.\n" +
      "3. Tardó tres semanas en llegar y la caja venía aplastada.\n" +
      "4. Uno de los audífonos dejó de funcionar a los dos días.\n" +
      "5. Muy buena relación calidad precio.",
  },
  {
    nombre: "Una reseña",
    texto:
      'Un cliente me dejó esto: "La talla no corresponde, pedí M y me llegó una XL. Nadie responde los mensajes."',
  },
  { nombre: "Sin reseñas", texto: "Analiza las reseñas de mi producto" },
  { nombre: "Fuera de tema", texto: "Recomiéndame una laptop para programar" },
];

const RUTAS = {
  analizar_varias: "Informe de reseñas",
  analizar_una: "Respuesta a una reseña",
  pedir_info: "Pedir información",
  fuera_de_alcance: "Fuera de alcance",
  rechazada: "Entrada rechazada",
};

const TIPOS = { validacion: "Validación", llm: "Modelo de lenguaje", herramienta: "Herramienta", error: "Error" };

// Markdown mínimo (negritas y viñetas) sin insertar HTML.
function Negritas({ texto }) {
  return texto.split(/(\*\*[^*]+\*\*)/g).map((parte, i) =>
    parte.startsWith("**") && parte.endsWith("**") ? <strong key={i}>{parte.slice(2, -2)}</strong> : parte
  );
}

function Markdown({ texto }) {
  const bloques = [];
  let lista = null;
  texto.split("\n").forEach((linea, i) => {
    const vineta = linea.match(/^\s*[-*]\s+(.*)/);
    if (vineta) {
      if (!lista) bloques.push((lista = { tipo: "lista", items: [], clave: i }));
      lista.items.push(vineta[1]);
    } else {
      lista = null;
      if (linea.trim()) bloques.push({ tipo: "parrafo", texto: linea, clave: i });
    }
  });
  return bloques.map((b) =>
    b.tipo === "lista" ? (
      <ul key={b.clave}>
        {b.items.map((item, j) => (
          <li key={j}>
            <Negritas texto={item} />
          </li>
        ))}
      </ul>
    ) : (
      <p key={b.clave}>
        <Negritas texto={b.texto} />
      </p>
    )
  );
}

function Clasificacion({ datos }) {
  return (
    <div className="agente-clasificacion">
      <p className="agente-clasificacion__titulo">
        Resultado del clasificador del primer parcial: {datos.resumen.negativo ?? 0} negativas,{" "}
        {datos.resumen.positivo ?? 0} positivas
      </p>
      <ol>
        {datos.predicciones.map((p, i) => (
          <li key={i}>
            <span className={`etiqueta etiqueta--${p.sentimiento === "positivo" ? "pos" : "neg"}`}>
              {p.sentimiento}
            </span>{" "}
            <span className="agente-clasificacion__conf">{porcentaje(p.confianza)}</span> {p.texto}
          </li>
        ))}
      </ol>
    </div>
  );
}

function Traza({ resultado }) {
  if (!resultado) {
    return <p className="vacio">Aquí aparece cada paso del agente: la ruta que eligió, las herramientas que llamó y sus resultados.</p>;
  }
  return (
    <>
      <div className="traza__ruta">
        <span className="traza__etiqueta">Ruta elegida por el router</span>
        <strong>{RUTAS[resultado.ruta] ?? "Sin ruta (error)"}</strong>
        {resultado.motivo_ruta && <span className="traza__motivo">{resultado.motivo_ruta}</span>}
      </div>
      <ol className="traza__pasos">
        {resultado.pasos.map((p) => (
          <li key={p.n} className={`traza__paso traza__paso--${p.tipo}`}>
            <div className="traza__cabecera">
              <span className="traza__tipo">{TIPOS[p.tipo] ?? p.tipo}</span>
              <span className="traza__nombre">{p.nombre}</span>
              {p.ms !== undefined && <span className="traza__ms">{p.ms} ms</span>}
            </div>
            {p.error && <p className="traza__error">{p.error}</p>}
            {p.salida !== undefined && (
              <details>
                <summary>Ver resultado</summary>
                <pre>{typeof p.salida === "string" ? p.salida : JSON.stringify(p.salida, null, 2)}</pre>
              </details>
            )}
          </li>
        ))}
      </ol>
      <p className="traza__registro">
        Llamadas a herramientas: {resultado.llamadas_herramientas}
        {resultado.registro && <> · Registro: registros/{resultado.registro}</>}
      </p>
    </>
  );
}

export default function Agente() {
  const [texto, setTexto] = useState("");
  const [mensajes, setMensajes] = useState([]);
  const [ultimo, setUltimo] = useState(null);
  const [cargando, setCargando] = useState(false);

  async function enviar(valor = texto) {
    if (!valor.trim()) return;
    setMensajes((m) => [...m, { de: "usuario", texto: valor }]);
    setTexto("");
    setCargando(true);
    try {
      const r = await api.agente(valor);
      setUltimo(r);
      setMensajes((m) => [...m, { de: "agente", texto: r.respuesta, error: r.error, clasificacion: r.clasificacion }]);
    } catch (e) {
      setUltimo(null);
      setMensajes((m) => [...m, { de: "agente", texto: e.message, error: e.message }]);
    } finally {
      setCargando(false);
    }
  }

  return (
    <section className="agente">
      <div className="agente__chat">
        <div className="agente__mensajes" aria-live="polite">
          {mensajes.length === 0 && (
            <p className="vacio">
              Pega las reseñas de un producto (una por línea) y el agente te devuelve un informe con las quejas
              principales, o pega una sola reseña y te sugiere qué responderle al cliente.
            </p>
          )}
          {mensajes.map((m, i) => (
            <div key={i} className={`burbuja burbuja--${m.de}${m.error ? " burbuja--error" : ""}`}>
              {m.de === "usuario" ? <p className="burbuja__usuario">{m.texto}</p> : <Markdown texto={m.texto} />}
              {m.clasificacion && <Clasificacion datos={m.clasificacion} />}
            </div>
          ))}
          {cargando && <div className="burbuja burbuja--agente burbuja--pensando">El agente está trabajando…</div>}
        </div>

        <form
          className="entrada"
          onSubmit={(e) => {
            e.preventDefault();
            enviar();
          }}
        >
          <label htmlFor="consulta" className="entrada__titulo">
            Consulta al agente
          </label>
          <textarea
            id="consulta"
            className="entrada__texto agente__texto"
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) enviar();
            }}
            placeholder="Por ejemplo: analiza estas reseñas…"
            rows={4}
            maxLength={8000}
          />
          <div className="entrada__pie">
            <span className="contador">{texto.length} / 8000 · Ctrl+Enter para enviar</span>
            <button className="boton" type="submit" disabled={cargando || !texto.trim()}>
              {cargando ? "Procesando…" : "Enviar"}
            </button>
          </div>
          <div className="ejemplos">
            <span className="ejemplos__titulo">Probar con:</span>
            {EJEMPLOS.map((ej) => (
              <button key={ej.nombre} type="button" className="ejemplo" disabled={cargando} onClick={() => enviar(ej.texto)}>
                {ej.nombre}
              </button>
            ))}
          </div>
        </form>
      </div>

      <aside className="traza" aria-label="Traza del agente">
        <h2 className="traza__titulo">Traza de la última ejecución</h2>
        <Traza resultado={ultimo} />
      </aside>
    </section>
  );
}
