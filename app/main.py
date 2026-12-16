"""Rastreador de ofertas: app web local."""
import json
import re
import uuid
from collections import Counter
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import aplicar, config, db, ia, perfil as mod_perfil
from .cv import crear_basico, crear_pdf, no_demostrados, nombre_pdf, texto_cv
from .distancia import MUNICIPIOS, buscar_municipio
from .fuentes import CONECTORES, NOMBRES, ErrorFuente, buscar_todo, correo, demo, infojobs
from .puntuacion import VEREDICTOS, puntuar
from .texto import normalizar, url_segura

app = FastAPI(title="Rastreador de ofertas", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.mount("/static", StaticFiles(directory=config.RAIZ / "app" / "static"), name="static")
plantillas = Jinja2Templates(directory=config.RAIZ / "app" / "templates")
METODOS = {"infojobs": "InfoJobs", "email": "Email", "asistido": "A mano"}
TIPO_CV = "text/html; charset=utf-8" if config.WEB else "application/pdf"
CONTESTADAS = {"entrevista", "aceptada", "rechazada"}
_avisos: list[tuple[str, str]] = []  # mensajes para la siguiente página (solo hay un usuario)
db.iniciar()


@app.middleware("http")
async def seguridad(request: Request, siguiente):
    """Impide que otra web abierta en el navegador dé órdenes a la app."""
    if request.method not in ("GET", "HEAD"):
        if request.headers.get("origin") != f"http://{request.headers.get('host')}":
            return PlainTextResponse("Petición rechazada: no viene de la app.", status_code=403)
    r = await siguiente(request)
    r.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
                                            "base-uri 'none'; form-action 'self' https://www.infojobs.net")
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "same-origin"
    r.headers["Cache-Control"] = "no-store"
    return r


def avisar(texto: str, tipo: str = "ok"):
    _avisos.append((tipo, texto))


def pagina(request: Request, nombre: str, **datos):
    avisos = _avisos[:]
    _avisos.clear()
    return plantillas.TemplateResponse(request, nombre, {
        "avisos": avisos, "ajustes": db.leer_ajustes(), "NOMBRES": NOMBRES, "ESTADOS": db.ESTADOS,
        "VEREDICTOS": VEREDICTOS, "METODOS": METODOS, "ruta": request.url.path,
        "WEB": config.WEB, "de_ejemplo": bool(mod_perfil.leer().get("ejemplo")), **datos})


def ir(url: str):
    return RedirectResponse(url, status_code=303)


def buscar_oferta(oferta_id: int) -> dict:
    o = db.oferta(oferta_id)
    if not o:
        raise HTTPException(404, "Esa oferta no existe.")
    return o


def estadisticas_portal() -> list[dict]:
    reales = [c for c in db.candidaturas() if not c["simulada"]]
    salida = []
    for fuente in NOMBRES:
        suyas = [c for c in reales if c["fuente"] == fuente]
        if suyas:
            respuestas = sum(c["estado"] in CONTESTADAS for c in suyas)
            entrevistas = sum(c["estado"] in ("entrevista", "aceptada") for c in suyas)
            salida.append({"fuente": fuente, "total": len(suyas), "respuestas": respuestas, "entrevistas": entrevistas,
                           "tasa": round(100 * entrevistas / len(suyas))})
    return salida


def orden_portales() -> dict[str, float]:
    """Desempate entre ofertas con la misma nota: primero el orden inicial; con 5 o más candidaturas, tus resultados."""
    orden = {f: float(i) for i, f in enumerate(NOMBRES)}
    for e in estadisticas_portal():
        if e["total"] >= 5:
            orden[e["fuente"]] = -e["tasa"] / 100
    return orden


# ---------- Ofertas ----------
@app.get("/")
def ver_ofertas(request: Request, v: str = "", portal: str = "", estado: str = "", remotas: int = 0, fuera: int = 0):
    perfil, ajustes, orden = mod_perfil.leer(), db.leer_ajustes(), orden_portales()
    todas = [{**o, "p": puntuar(o, perfil, ajustes)} for o in db.ofertas()]
    visibles = [o for o in todas if (o["estado"] == estado if estado else o["estado"] != "descartada")
                and (fuera or not o["p"]["fuera"]) and (not portal or o["fuente"] == portal)
                and (not remotas or o["p"]["remota"])]
    cuenta = Counter(o["p"]["veredicto"] for o in visibles)
    lista = sorted((o for o in visibles if not v or o["p"]["veredicto"] == v),
                   key=lambda o: (-o["p"]["nota"], orden.get(o["fuente"], 99)))
    return pagina(request, "ofertas.html", ofertas=lista, cuenta=cuenta, total=len(visibles), hay=len(todas),
                  ocultas=sum(o["p"]["fuera"] and o["estado"] != "descartada" for o in todas) if not fuera else 0,
                  f={"v": v, "portal": portal, "estado": estado, "remotas": remotas, "fuera": fuera},
                  configurados=[c.NOMBRE for c in CONECTORES.values() if c.configurada()],
                  busquedas=busquedas(ajustes), insistir=[c for c in db.candidaturas() if c["insistir"]])


@app.post("/buscar")
def buscar():
    informe = buscar_todo(db.leer_ajustes())
    if not informe:
        avisar("Todavía no hay ningún portal conectado. En Ajustes ves cómo activar cada uno.", "aviso")
    for r in informe:
        if r["error"]:
            avisar(f"{r['nombre']}: {r['error']}", "error")
        if not r["error"] or r["nueva"]:
            avisar(f"{r['nombre']}: {r['nueva']} nuevas, {r['duplicada']} ya estaban en otro portal.")
    return ir("/")


def busquedas(ajustes: dict) -> list[dict]:
    """Enlaces para abrir tú la búsqueda en los portales que no admiten robots."""
    salida, lugar = [], f"{ajustes['base']}, España"
    millas = next((m for m in (5, 10, 25, 50) if m * 1.6 >= ajustes["radio"]), 100)
    radio = next((r for r in (5, 10, 15, 25, 35, 50) if r >= ajustes["radio"]), 100)
    for t in ajustes["terminos"]:
        salida.append({"termino": t, "enlaces": [
            ("InfoJobs", "https://www.infojobs.net/jobsearch/search-results/list.xhtml?" + urlencode({"keyword": t})),
            ("LinkedIn", "https://www.linkedin.com/jobs/search/?" + urlencode({"keywords": t, "location": lugar, "distance": millas})),
            ("Indeed", "https://es.indeed.com/jobs?" + urlencode({"q": t, "l": ajustes["base"], "radius": radio}))]})
    return salida


@app.post("/ofertas/pegar")
async def pegar_resultados(request: Request):
    """Ofertas de una página de resultados que has copiado tú en el navegador."""
    html = str((await request.form()).get("html", ""))
    if len(html) > 8_000_000:
        avisar("Es demasiado texto. Copia una sola página de resultados.", "error")
        return ir("/")
    halladas = correo.extraer(html)
    cuenta = Counter(db.guardar_oferta(fuente, o)[0] for fuente, o in halladas)
    if halladas:
        avisar(f"He leído {len(halladas)} ofertas: {cuenta['nueva']} nuevas y {cuenta['repetida'] + cuenta['duplicada']} que ya tenías.")
    else:
        avisar("No encuentro ofertas en lo que has pegado. Copia la página de resultados entera (Ctrl+A y Ctrl+C).", "error")
    return ir("/")


@app.post("/ofertas/nueva")
async def nueva_oferta(request: Request):
    d = {c: str(x).strip() for c, x in (await request.form()).items()}
    if not d.get("titulo"):
        avisar("La oferta necesita al menos un título.", "error")
        return ir("/")
    correo = d.get("email", "")
    if not correo:
        hallado = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", d.get("descripcion", ""))
        correo = hallado.group() if hallado else ""
    resultado, oferta_id = db.guardar_oferta("manual", {
        "externo_id": url_segura(d.get("url")) or uuid.uuid4().hex, "titulo": d["titulo"], "empresa": d.get("empresa", ""),
        "ubicacion": d.get("ubicacion", ""), "url": d.get("url", ""), "descripcion": d.get("descripcion", "")[:20000],
        "email": correo, "remoto": "remoto" in d})
    if resultado != "nueva":
        avisar("Esa oferta ya la tenías guardada.", "aviso")
    return ir(f"/oferta/{oferta_id}")


@app.get("/oferta/{oferta_id}")
def ver_oferta(request: Request, oferta_id: int):
    o, perfil, ajustes = buscar_oferta(oferta_id), mod_perfil.leer(), db.leer_ajustes()
    doc, via, preguntas = db.documento(oferta_id), aplicar.metodo(o), None
    simulacro = aplicar.es_simulacro(o, ajustes)
    if doc and via == "infojobs" and not simulacro and not db.candidatura(oferta_id):
        try:
            preguntas = infojobs.preguntas(o["externo_id"])
            if preguntas["externa"]:
                db.cambiar_oferta(oferta_id, url_externa=url_segura(preguntas["externa"]))
                o, via = buscar_oferta(oferta_id), "asistido"
        except ErrorFuente as e:
            avisar(str(e), "error")
            via = "asistido"
    return pagina(request, "oferta.html", o=o, p=puntuar(o, perfil, ajustes), doc=doc, via=via, simulacro=simulacro,
                  preguntas=preguntas, cand=db.candidatura(oferta_id), ia=ia.disponible(),
                  extra=no_demostrados(texto_cv(doc["cv"]), perfil) if doc else [],
                  respuestas=[r for r in perfil["respuestas"] if r["respuesta"]])


@app.post("/oferta/{oferta_id}/estado")
async def cambiar_estado(request: Request, oferta_id: int):
    buscar_oferta(oferta_id)
    d = await request.form()
    estado = str(d.get("estado"))
    if estado not in db.ESTADOS:
        raise HTTPException(400, "Estado no válido.")
    db.cambiar_oferta(oferta_id, estado=estado)
    destino = str(d.get("volver") or "")
    return ir(destino if destino in ("/", "/seguimiento") else f"/oferta/{oferta_id}")


@app.post("/oferta/{oferta_id}/descripcion")
async def guardar_descripcion(request: Request, oferta_id: int):
    buscar_oferta(oferta_id)
    texto = str((await request.form()).get("descripcion", "")).strip()
    db.cambiar_oferta(oferta_id, descripcion=texto[:20000])
    avisar("Descripción guardada. La nota se ha vuelto a calcular.")
    return ir(f"/oferta/{oferta_id}")


# ---------- CV y carta ----------
@app.post("/oferta/{oferta_id}/cv")
def generar_cv(oferta_id: int):
    o = buscar_oferta(oferta_id)
    db.guardar_documento(oferta_id, *crear_basico(mod_perfil.leer(), o), "basico")
    if o["estado"] == "nueva":
        db.cambiar_oferta(oferta_id, estado="interesa")
    return ir(f"/oferta/{oferta_id}#cv")


@app.post("/oferta/{oferta_id}/cv/ia")
def generar_cv_ia(oferta_id: int):
    o = buscar_oferta(oferta_id)
    try:
        cv, carta, avisos = ia.mejorar(mod_perfil.leer(), o)
        db.guardar_documento(oferta_id, cv, carta, "ia")
        avisar("CV y carta mejorados con IA. Léelos antes de usarlos.")
        for a in avisos:
            avisar(a, "aviso")
    except ia.ErrorIA as e:
        avisar(str(e), "error")
    return ir(f"/oferta/{oferta_id}#cv")


def separar(texto: str) -> list[str]:
    """Separa por comas, sin romper las que van entre paréntesis."""
    return [x.strip() for x in re.split(r",(?![^()]*\))", texto) if x.strip()]


def lineas(texto) -> list[str]:
    return [x.strip().lstrip("•-").strip() for x in str(texto or "").splitlines() if x.strip()]


def leer_grupos(texto) -> list[dict]:
    grupos = []
    for x in lineas(texto):
        grupo, dos_puntos, items = x.partition(":")
        grupos.append({"grupo": grupo.strip() if dos_puntos else "Otros", "items": separar(items if dos_puntos else x)})
    return [g for g in grupos if g["items"]]


@app.post("/oferta/{oferta_id}/cv/guardar")
async def guardar_cv(request: Request, oferta_id: int):
    buscar_oferta(oferta_id)
    d, doc = await request.form(), db.documento(oferta_id)
    if not doc:
        return ir(f"/oferta/{oferta_id}")
    cv = doc["cv"]
    cv["titular"], cv["resumen"] = str(d.get("titular", "")).strip(), str(d.get("resumen", "")).strip()
    cv["conocimientos"] = leer_grupos(d.get("conocimientos"))
    for i, e in enumerate(cv["experiencia"]):
        e["puntos"] = lineas(d.get(f"puntos_{i}"))
    db.guardar_documento(oferta_id, cv, str(d.get("carta", "")).replace("\r\n", "\n").strip(), doc["origen"])
    avisar("Cambios guardados.")
    return ir(f"/oferta/{oferta_id}#cv")


@app.get("/oferta/{oferta_id}/cv.pdf")
def descargar_cv(oferta_id: int, descargar: int = 0):
    o, doc, perfil = buscar_oferta(oferta_id), db.documento(oferta_id), mod_perfil.leer()
    if not doc:
        raise HTTPException(404, "Primero genera el CV.")
    pdf = crear_pdf(doc["cv"], perfil, db.leer_ajustes()["con_foto"])
    return Response(pdf, media_type=TIPO_CV, headers={
        "Content-Disposition": f'{"attachment" if descargar else "inline"}; filename="{nombre_pdf(perfil, o)}"'})


# ---------- Aplicar ----------
@app.post("/oferta/{oferta_id}/aplicar")
async def aplicar_oferta(request: Request, oferta_id: int):
    """`accion`: infojobs (inscribe), borrador (Gmail) o hecho (ya has aplicado tú)."""
    o, doc, d = buscar_oferta(oferta_id), db.documento(oferta_id), await request.form()
    perfil, ajustes, accion = mod_perfil.leer(), db.leer_ajustes(), d.get("accion")
    previa = db.candidatura(oferta_id)
    if not doc:
        avisar("Primero genera el CV.", "error")
    elif previa and not previa["simulada"]:
        avisar("Ya habías aplicado a esta oferta.", "aviso")
    else:
        try:
            if accion == "infojobs" and aplicar.metodo(o) == "infojobs":
                if d.get("confirmo") != "si":
                    raise ErrorFuente("Marca la casilla de confirmación para inscribirte.")
                cerradas = [{"id": int(c[2:]), "answerId": int(str(x))} for c, x in d.items() if re.fullmatch(r"k_\d+", c) and x]
                abiertas = [{"id": int(c[2:]), "answer": str(x).replace("\r\n", "\n")} for c, x in d.items()
                            if re.fullmatch(r"a_\d+", c) and x]
                avisar(await run_in_threadpool(aplicar.aplicar_infojobs, o, doc, perfil, ajustes, cerradas, abiertas))
            elif accion == "borrador" and aplicar.metodo(o) == "email":
                avisar(await run_in_threadpool(aplicar.crear_borrador, o, doc, perfil, ajustes))
            elif accion == "hecho":
                await run_in_threadpool(aplicar.registrar, o, doc, perfil, ajustes,
                                        "email" if aplicar.metodo(o) == "email" else "asistido")
                avisar("Simulacro guardado en Seguimiento." if aplicar.es_simulacro(o, ajustes)
                       else "Candidatura guardada en Seguimiento. ¡Suerte!")
            else:
                raise ErrorFuente("Esta oferta no se puede enviar de esa forma.")
        except (ErrorFuente, RuntimeError) as e:
            avisar(str(e), "error")
    return ir(f"/oferta/{oferta_id}#aplicar")


@app.post("/oferta/{oferta_id}/deshacer")
def deshacer(oferta_id: int):
    buscar_oferta(oferta_id)
    db.borrar_candidatura(oferta_id)
    avisar("Candidatura quitada del seguimiento.")
    return ir(f"/oferta/{oferta_id}#aplicar")


@app.post("/oferta/{oferta_id}/notas")
async def notas(request: Request, oferta_id: int):
    buscar_oferta(oferta_id)
    db.guardar_notas(oferta_id, str((await request.form()).get("notas", ""))[:5000])
    avisar("Notas guardadas.")
    return ir("/seguimiento")


@app.get("/seguimiento")
def seguimiento(request: Request):
    return pagina(request, "seguimiento.html", candidaturas=db.candidaturas())


@app.get("/enviado/{oferta_id}")
def ver_enviado(oferta_id: int):
    c = db.candidatura(oferta_id)
    archivo = config.DATOS / "enviados" / c["pdf"] if c and c["pdf"] else None
    if not archivo or not archivo.is_file():
        raise HTTPException(404, "No hay copia de ese CV.")
    return Response(archivo.read_bytes(), media_type=TIPO_CV, headers={"Content-Disposition": "inline"})


# ---------- Estadísticas ----------
@app.get("/estadisticas")
def estadisticas(request: Request):
    perfil, ajustes = mod_perfil.leer(), db.leer_ajustes()
    todas = db.ofertas()
    reales = [o for o in todas if not o["demo"]]
    utiles = [p for o in (reales or todas) if (p := puntuar(o, perfil, ajustes))["puesto"] >= 0.4
              and not any(a["grave"] for a in p["alertas"])]
    faltan = Counter(c for p in utiles for c in p["faltan"]).most_common(12)
    tengo = Counter(c for p in utiles for c in p["coinciden"]).most_common(8)
    return pagina(request, "estadisticas.html", portales=estadisticas_portal(), faltan=faltan, tengo=tengo,
                  base=len(utiles), solo_demo=not reales and bool(todas))


# ---------- Perfil ----------
@app.get("/perfil")
def ver_perfil(request: Request):
    return pagina(request, "perfil.html", p=mod_perfil.leer(), foto=(config.DATOS / "foto.jpg").exists())


@app.post("/perfil")
async def guardar_perfil(request: Request):
    d = {c: str(x).strip() for c, x in (await request.form()).items()}

    def filas(prefijo, campos):
        indices = sorted({int(m.group(1)) for c in d if (m := re.fullmatch(rf"{prefijo}_(\d+)_{campos[0]}", c)) and d[c]})
        return [{campo: d.get(f"{prefijo}_{i}_{campo}", "") for campo in campos} for i in indices]

    mod_perfil.guardar({
        **{c: d.get(c, "") for c in ("nombre", "telefono", "email", "ciudad", "titulacion")},
        "asir_terminado": "asir_terminado" in d, "enlaces": lineas(d.get("enlaces")), "idiomas": lineas(d.get("idiomas")),
        "conocimientos": leer_grupos(d.get("conocimientos")),
        "experiencia": [{**e, "puntos": lineas(e["puntos"])} for e in filas("exp", ("puesto", "empresa", "fechas", "puntos"))],
        "formacion": filas("form", ("titulo", "centro", "fechas")),
        "cursos": [{"nombre": c["nombre"], "terminado": bool(c["terminado"])} for c in filas("curso", ("nombre", "terminado"))],
        "respuestas": filas("resp", ("pregunta", "respuesta"))})
    avisar("Perfil guardado. Los CV ya creados no cambian hasta que los vuelvas a generar.")
    return ir("/perfil")


@app.get("/perfil/exportar")
def exportar_perfil():
    return Response(json.dumps(mod_perfil.leer(), ensure_ascii=False, indent=2), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="perfil.json"'})


@app.post("/perfil/importar")
async def importar_perfil(request: Request):
    archivo = (await request.form()).get("archivo")
    try:
        crudo = await archivo.read(1_000_001)
        if len(crudo) > 1_000_000:
            raise ValueError("demasiado grande")
        mod_perfil.guardar(mod_perfil.importar(json.loads(crudo.decode("utf-8-sig"))))
        avisar("Perfil importado.")
    except (ValueError, AttributeError, RecursionError):
        avisar("Ese archivo no es un perfil exportado desde esta app.", "error")
    return ir("/perfil")


@app.post("/empezar")
def empezar():
    """Quita el perfil y las ofertas de ejemplo de la versión web."""
    if mod_perfil.leer().get("ejemplo"):
        mod_perfil.guardar(mod_perfil.VACIO)
        db.borrar_demo()
        avisar("Listo. Rellena tu perfil o importa el que ya tengas.")
    return ir("/perfil")


# ---------- Ajustes ----------
@app.get("/ajustes")
def ver_ajustes(request: Request):
    return pagina(request, "ajustes.html", municipios=sorted(MUNICIPIOS, key=normalizar),
                  estado={c: x.configurada() for c, x in CONECTORES.items()}, conectada=infojobs.conectada(), retorno=infojobs.RETORNO,
                  ia=ia.disponible(), hay_demo=any(o["demo"] for o in db.ofertas()))


@app.post("/ajustes")
async def guardar_ajustes(request: Request):
    d = await request.form()
    actuales, cambios = db.leer_ajustes(), {}

    def numero(nombre, minimo, maximo, defecto):
        try:
            return max(minimo, min(maximo, int(float(str(d.get(nombre))))))
        except ValueError:
            return defecto

    municipio = buscar_municipio(str(d.get("base", "")))
    if municipio:
        cambios["base"] = municipio
    else:
        avisar("No conozco ese municipio. Elige uno de la lista o pon sus coordenadas.", "error")
    try:
        lat, lon = (str(d.get(c, "")).replace(",", ".").strip() for c in ("base_lat", "base_lon"))
        if bool(lat) != bool(lon) or (lat and not (27 <= float(lat) <= 44 and -19 <= float(lon) <= 5)):
            raise ValueError
        cambios |= {"base_lat": lat, "base_lon": lon}
    except ValueError:
        avisar("Las coordenadas no son válidas. Se mantienen las anteriores.", "error")
    cambios["radio"] = numero("radio", 1, 1000, actuales["radio"])
    cambios["modo"] = "empleo" if d.get("modo") == "empleo" else "practicas"
    cambios["terminos"] = lineas(d.get("terminos"))[:8] or actuales["terminos"]
    cambios["pesos"] = {c: numero(f"peso_{c}", 0, 100, v) for c, v in actuales["pesos"].items()}
    if not sum(cambios["pesos"].values()):
        cambios["pesos"] = actuales["pesos"]
    for c in ("teletrabajo", "practicas", "modo_prueba", "con_foto"):
        cambios[c] = c in d
    db.guardar_ajustes(cambios)
    avisar("Ajustes guardados.")
    return ir("/ajustes")


@app.post("/ejemplos")
async def ejemplos(request: Request):
    if (await request.form()).get("accion") == "borrar":
        db.borrar_demo()
        avisar("Ofertas de ejemplo borradas.")
        return ir("/ajustes")
    for o in demo.ofertas():
        db.guardar_oferta("demo", o)
    avisar("Ofertas de ejemplo añadidas. Son inventadas, para que pruebes la app.")
    return ir("/")


@app.post("/infojobs/conectar")
def conectar_infojobs():
    if not infojobs.configurada():
        avisar("Primero pon tus claves de InfoJobs en el archivo .env.", "error")
        return ir("/ajustes")
    return ir(infojobs.url_permiso())


@app.get("/infojobs/callback")
def callback_infojobs(code: str = "", state: str = ""):
    try:
        if not code:
            raise ErrorFuente("No has dado permiso en InfoJobs.")
        infojobs.recibir_codigo(code, state)
        avisar("Cuenta de InfoJobs conectada.")
    except ErrorFuente as e:
        avisar(str(e), "error")
    return ir("/ajustes")
