"""InfoJobs por su API oficial (developer.infojobs.net)."""
import json
import secrets
import time
from urllib.parse import urlencode

from .. import config, db
from ..distancia import MUNICIPIOS, buscar_municipio
from ..texto import normalizar
from .base import ErrorFuente, pedir, sin_html

NOMBRE = "InfoJobs"
API = "https://api.infojobs.net/api"
RETORNO = f"{config.ORIGEN}/infojobs/callback"
MAX_DETALLES = 25  # ofertas nuevas de las que se pide la descripción en cada búsqueda
_estado_oauth: dict[str, float] = {}


def configurada() -> bool:
    return bool(config.clave("INFOJOBS_CLIENT_ID") and config.clave("INFOJOBS_CLIENT_SECRET"))


def _basica() -> str:
    import base64
    par = f"{config.clave('INFOJOBS_CLIENT_ID')}:{config.clave('INFOJOBS_CLIENT_SECRET')}"
    return "Basic " + base64.b64encode(par.encode()).decode()


def _valor(x) -> str:
    v = x.get("value") if isinstance(x, dict) else x
    return "" if v in (None, "-", "(Seleccionar)") else str(v)


def _convertir(o: dict) -> dict:
    modalidad = normalizar(_valor(o.get("teleworking")))
    return {
        "externo_id": o["id"], "titulo": o.get("title"), "empresa": (o.get("author") or {}).get("name", ""),
        "ubicacion": ", ".join(x for x in (o.get("city"), _valor(o.get("province"))) if x),
        "descripcion": sin_html(o.get("requirementMin")), "url": o.get("link"),
        "remoto": "solo teletrabajo" in modalidad, "contrato": _valor(o.get("contractType")),
        "salario": o.get("salaryDescription") or "", "publicada": (o.get("published") or "")[:10],
        "experiencia": "Experiencia: " + _valor(o.get("experienceMin")) if _valor(o.get("experienceMin")) else "",
    }


def detalle(externo_id: str) -> dict:
    return pedir("GET", f"{API}/7/offer/{externo_id}", NOMBRE, headers={"Authorization": _basica()})


def buscar(ajustes: dict) -> list[dict]:
    municipio = buscar_municipio(ajustes["base"]) or "Sanlúcar de Barrameda"
    provincia = normalizar(MUNICIPIOS[municipio][2]).replace(" ", "-")
    consultas = [{"province": provincia}]
    if ajustes["radio"] >= 70 and provincia == "cadiz":
        consultas.append({"province": "sevilla"})
    if ajustes["teletrabajo"]:
        consultas.append({"teleworking": "solo-teletrabajo"})
    encontradas = {}
    for extra in consultas:
        datos = pedir("GET", f"{API}/9/offer", NOMBRE, headers={"Authorization": _basica()},
                      params={"category": "informatica-telecomunicaciones", "sinceDate": "_15_DAYS",
                              "order": "updated-desc", "maxResults": 50, "page": 1, **extra})
        for o in datos.get("offers") or datos.get("items") or []:
            encontradas[o["id"]] = _convertir(o)
    pendientes = [i for i in encontradas if not db.existe("infojobs", i)][:MAX_DETALLES]
    for i in pendientes:
        try:
            d = detalle(i)
        except ErrorFuente:
            break  # se quedan con el resumen; no merece la pena fallar por esto
        o = encontradas[i]
        o["descripcion"] = "\n\n".join(x for x in (sin_html(d.get("description")), sin_html(d.get("minRequirements")),
                                                   sin_html(d.get("desiredRequirements"))) if x) or o["descripcion"]
        o["url_externa"] = d.get("externalUrlForm") or ""
        if d.get("latitude") and d.get("longitude"):
            o["lat"], o["lon"] = d["latitude"], d["longitude"]
    return list(encontradas.values())


# ---------- Permiso para inscribirte (OAuth2) ----------
def _archivo():
    return config.DATOS / "infojobs_token.json"


def conectada() -> bool:
    return configurada() and _archivo().exists()


def url_permiso() -> str:
    estado = secrets.token_urlsafe(24)
    _estado_oauth.clear()
    _estado_oauth[estado] = time.time() + 600
    return "https://www.infojobs.net/api/oauth/user-authorize/index.xhtml?" + urlencode({
        "scope": "MY_APPLICATIONS", "client_id": config.clave("INFOJOBS_CLIENT_ID"), "redirect_uri": RETORNO,
        "response_type": "code", "state": estado})


def _guardar_token(datos: dict, anterior: str = ""):
    if not datos.get("access_token"):
        raise ErrorFuente("InfoJobs no ha dado el permiso. Vuelve a conectarlo.")
    _archivo().write_text(json.dumps({
        "access_token": datos["access_token"], "refresh_token": datos.get("refresh_token") or anterior,
        "caduca": time.time() + int(datos.get("expires_in", 3600)) - 120}), encoding="utf-8")


def recibir_codigo(codigo: str, estado: str):
    if _estado_oauth.pop(estado, 0) < time.time():
        raise ErrorFuente("El permiso ha caducado o no lo has pedido tú. Vuelve a conectarlo.")
    _guardar_token(pedir("POST", "https://www.infojobs.net/oauth/authorize", NOMBRE, data={
        "grant_type": "authorization_code", "client_id": config.clave("INFOJOBS_CLIENT_ID"),
        "client_secret": config.clave("INFOJOBS_CLIENT_SECRET"), "code": codigo, "redirect_uri": RETORNO}))


def _cabeceras_usuario() -> dict:
    if not conectada():
        raise ErrorFuente("Primero conecta tu cuenta de InfoJobs en Ajustes.")
    token = json.loads(_archivo().read_text(encoding="utf-8"))
    if token["caduca"] < time.time():
        _guardar_token(pedir("POST", "https://www.infojobs.net/oauth/authorize", NOMBRE, data={
            "grant_type": "refresh_token", "client_id": config.clave("INFOJOBS_CLIENT_ID"),
            "client_secret": config.clave("INFOJOBS_CLIENT_SECRET"), "refresh_token": token["refresh_token"],
            "redirect_uri": RETORNO}), token["refresh_token"])
        token = json.loads(_archivo().read_text(encoding="utf-8"))
    return {"Authorization": f"{_basica()},Bearer {token['access_token']}"}


def preguntas(externo_id: str) -> dict:
    """Preguntas que la empresa obliga a contestar para inscribirse."""
    cab = {"Authorization": _basica()}
    d = detalle(externo_id)
    cerradas = pedir("GET", f"{API}/1/offer/{externo_id}/killerquestion", NOMBRE, headers=cab) if d.get("hasKillerQuestions") else []
    abiertas = pedir("GET", f"{API}/1/offer/{externo_id}/openquestion", NOMBRE, headers=cab) if d.get("hasOpenQuestions") else []
    if isinstance(cerradas, dict):
        cerradas = cerradas.get("killerQuestions") or []
    if isinstance(abiertas, dict):
        abiertas = abiertas.get("openQuestions") or []
    return {"cerradas": cerradas, "abiertas": abiertas, "externa": d.get("externalUrlForm") or ""}


def inscribir(externo_id: str, carta: str, cerradas: list[dict], abiertas: list[dict]):
    """Inscribe de verdad con el CV principal que tienes en InfoJobs."""
    cuerpo = {"coverLetter": {"name": "Carta para esta oferta", "text": carta[:4000], "doSave": False}}
    if cerradas:
        cuerpo["offerKillerQuestions"] = cerradas
    if abiertas:
        cuerpo["offerOpenQuestions"] = abiertas
    pedir("POST", f"{API}/4/offer/{externo_id}/application", NOMBRE, headers=_cabeceras_usuario(), json=cuerpo)
