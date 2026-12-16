// Versión web: ejecuta la misma app de Python dentro del navegador (Pyodide).
// Los enlaces y formularios no van a ningún servidor: se pasan a la app en memoria.
const CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
let pedir, py, cola = Promise.resolve();

const estado = (texto) => { const e = document.querySelector("#estado"); if (e) e.textContent = texto; };
const guardar = (leer = false) => new Promise((bien, mal) => py.FS.syncfs(leer, (e) => (e ? mal(e) : bien())));

function fallo(e) {
  console.error(e);
  document.body.innerHTML = '<main class="carga"><h1>No se ha podido abrir la app</h1><p>Recarga la página. Si sigue igual, prueba con otro navegador actualizado.</p></main>';
}

async function arrancar() {
  // Con dos pestañas abiertas, una pisaría los datos de la otra.
  const libre = await new Promise((r) => {
    if (!navigator.locks) return r(true);
    navigator.locks.request("rastreador-ofertas", { ifAvailable: true }, (candado) => { r(!!candado); return candado && new Promise(() => {}); });
  });
  if (!libre) {
    document.body.innerHTML = '<main class="carga"><h1>Ya está abierta</h1><p>Tienes el rastreador en otra pestaña. Usa esa, o ciérrala y recarga esta.</p></main>';
    return;
  }
  py = await loadPyodide({ indexURL: CDN });
  estado("Preparando las librerías…");
  await py.loadPackage(["fastapi", "jinja2", "beautifulsoup4", "httpx", "tzdata"]);
  py.FS.mkdir("/datos");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/datos");
  await guardar(true);
  estado("Abriendo tus datos…");
  const zip = await fetch("app.zip", { cache: "no-cache" });
  if (!zip.ok) throw new Error("app.zip " + zip.status);
  py.unpackArchive(await zip.arrayBuffer(), "zip", { extractDir: "/programa" });
  pedir = await py.runPythonAsync("import sys; sys.path.insert(0, '/programa'); import puente; puente.pedir");
  await guardar();
  await ir(location.hash.startsWith("#/") ? location.hash.slice(1) : "/", { historial: "replace" });
}

async function llamar(metodo, url, tipo = "", cuerpo = new Uint8Array()) {
  const r = await pedir(metodo, url, tipo, cuerpo);
  const datos = { estado: r.get(0), cabeceras: r.get(1).toJs({ dict_converter: Object.fromEntries }), cuerpo: r.get(2).toJs() };
  r.destroy();
  return datos;
}

function pintar(html, ancla) {
  const pagina = new DOMParser().parseFromString(html, "text/html");
  document.title = pagina.title || "Rastreador de ofertas";
  document.body.replaceChildren(...pagina.body.childNodes);
  const destino = ancla && document.getElementById(ancla);
  if (destino) destino.scrollIntoView(); else scrollTo(0, 0);
}

function imprimir(html) {
  document.querySelector("iframe.impresion")?.remove();
  const marco = document.createElement("iframe");
  marco.className = "impresion";
  marco.style.cssText = "position:fixed;left:-9999px;top:0;width:794px;height:1123px;border:0";
  marco.srcdoc = html;
  marco.onload = () => {
    const doc = marco.contentDocument;
    // Si no cabe en un A4 se reduce un poco, como en la app de PC.
    const alto = doc.querySelector("main")?.getBoundingClientRect().bottom || 1;
    doc.body.style.zoom = Math.max(0.72, Math.min(1, 1110 / alto));
    const titulo = document.title;
    document.title = doc.title;  // es el nombre que propone al guardar
    marco.contentWindow.print();
    document.title = titulo;
  };
  document.body.append(marco);
}

// Una petición detrás de otra: la app solo tiene un usuario y una base de datos.
function ir(url, opciones = {}) {
  cola = cola.then(() => visitar(url, opciones)).catch((e) => {
    console.error(e);
    document.querySelector("main")?.insertAdjacentHTML("afterbegin", '<p class="aviso error" role="alert">Algo ha fallado. Recarga la página y prueba otra vez.</p>');
  });
  return cola;
}

async function visitar(url, { metodo = "GET", tipo, cuerpo, historial = "push" }) {
  let r = await llamar(metodo, url.split("#")[0], tipo, cuerpo);
  for (let i = 0; i < 5 && r.cabeceras.location; i++) {
    url = r.cabeceras.location;
    if (!url.startsWith("/") || url.startsWith("//")) return;
    r = await llamar("GET", url.split("#")[0]);
  }
  if (metodo !== "GET") await guardar();
  if (url !== "/perfil" && metodo === "POST") navigator.storage?.persist?.();  // pide al navegador que no borre los datos
  const texto = new TextDecoder().decode(r.cuerpo);
  const [ruta, ancla] = url.split("#");
  if (/\/cv\.pdf|^\/enviado\//.test(ruta) && r.estado === 200) return imprimir(texto);
  if ((r.cabeceras["content-disposition"] || "").startsWith("attachment")) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([r.cuerpo], { type: r.cabeceras["content-type"] }));
    a.download = /filename="([^"]+)"/.exec(r.cabeceras["content-disposition"])?.[1] || "archivo";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    return;
  }
  if (r.estado >= 400) {
    pintar('<main class="carga"><h1>No encuentro esa página</h1><p><a href="/">Volver a las ofertas</a></p></main>');
    return;
  }
  if (historial !== "no") history[historial + "State"](null, "", "#" + ruta);
  pintar(texto, ancla);
}

document.addEventListener("click", (e) => {
  const a = e.target.closest("a[href]");
  const destino = a?.getAttribute("href");
  if (!destino || e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey) return;
  if (destino.startsWith("/") && !destino.startsWith("//")) { e.preventDefault(); ir(destino); }
});

document.addEventListener("submit", async (e) => {
  if (e.defaultPrevented) return;
  e.preventDefault();
  const datos = new FormData(e.target, e.submitter);
  const accion = e.target.getAttribute("action") || "/";
  if (e.target.method === "get") return ir(accion + "?" + new URLSearchParams(datos));
  const multiparte = e.target.enctype === "multipart/form-data";
  const cuerpo = new Response(multiparte ? datos : new URLSearchParams(datos));
  const tipo = cuerpo.headers.get("content-type");
  ir(accion, { metodo: "POST", tipo, cuerpo: new Uint8Array(await cuerpo.arrayBuffer()) });
});

addEventListener("popstate", () => { if (pedir) ir(location.hash.startsWith("#/") ? location.hash.slice(1) : "/", { historial: "no" }); });
arrancar().catch(fallo);
