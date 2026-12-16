import email
import email.message
import email.policy

import httpx
import pytest

from app import db
from app.distancia import buscar_municipio
from app.fuentes import ErrorFuente, adzuna, base, buscar_todo, correo, infojobs, jooble
from app.puntuacion import es_remota


def respuesta(datos, codigo=200):
    return httpx.Response(codigo, json=datos)


@pytest.fixture
def red(monkeypatch):
    """Sustituye la red: cada petición queda apuntada y responde lo que diga `contestar`."""
    estado = {"peticiones": [], "contestar": lambda m, u, x: respuesta({})}

    def falsa(metodo, url, **x):
        estado["peticiones"].append((metodo, url, x))
        return estado["contestar"](metodo, url, x)
    monkeypatch.setattr(base.httpx, "request", falsa)
    return estado


OFERTA_IJ = {"id": "abc123", "title": "Técnico de sistemas", "city": "Jerez", "province": {"id": 11, "value": "Cádiz"},
             "link": "https://www.infojobs.net/x/of-iabc123", "contractType": {"value": "Indefinido"}, "author": {"name": "ACME"},
             "experienceMin": {"value": "No Requerida"}, "teleworking": {"value": "Solo teletrabajo"}, "published": "2026-12-10T10:00:00.000Z",
             "requirementMin": "Linux", "salaryDescription": "18.000 €"}


def test_infojobs(red, claves):
    claves(INFOJOBS_CLIENT_ID="a", INFOJOBS_CLIENT_SECRET="b")
    red["contestar"] = lambda m, u, x: respuesta(
        {"offers": [OFERTA_IJ]} if u.endswith("/9/offer") else {"description": "<p>Soporte con Linux</p>", "externalUrlForm": "https://acme.example/empleo"})
    o, = infojobs.buscar(db.AJUSTES)
    assert o["remoto"] and o["descripcion"] == "Soporte con Linux" and o["publicada"] == "2026-12-10"
    assert o["url_externa"] == "https://acme.example/empleo"
    assert red["peticiones"][0][2]["params"]["province"] == "cadiz"
    assert red["peticiones"][0][2]["headers"]["Authorization"].startswith("Basic ")


def test_infojobs_permiso(red, claves):
    claves(INFOJOBS_CLIENT_ID="a", INFOJOBS_CLIENT_SECRET="b")
    with pytest.raises(ErrorFuente):
        infojobs.recibir_codigo("codigo", "estado-inventado")
    estado = httpx.URL(infojobs.url_permiso()).params["state"]
    red["contestar"] = lambda m, u, x: respuesta({"access_token": "T1", "refresh_token": "R1", "expires_in": 1})
    infojobs.recibir_codigo("codigo", estado)
    assert infojobs.conectada()
    with pytest.raises(ErrorFuente):
        infojobs.recibir_codigo("codigo", estado)  # cada permiso vale una sola vez
    red["contestar"] = lambda m, u, x: respuesta({"access_token": "T2", "expires_in": 43199})
    infojobs.inscribir("abc", "Hola", [{"id": 1, "answerId": 2}], [])
    _, url, x = red["peticiones"][-1]
    assert url.endswith("/4/offer/abc/application") and x["headers"]["Authorization"].endswith(",Bearer T2")
    assert x["json"]["coverLetter"]["text"] == "Hola" and x["json"]["offerKillerQuestions"] == [{"id": 1, "answerId": 2}]


def test_adzuna(red, claves):
    claves(ADZUNA_APP_ID="a", ADZUNA_APP_KEY="b")
    red["contestar"] = lambda m, u, x: respuesta({"results": [{
        "id": 7, "title": "Técnico <strong>helpdesk</strong>", "company": {"display_name": "ACME"}, "location": {"display_name": "Rota, Cádiz"},
        "description": "Soporte", "redirect_url": "https://www.adzuna.es/x", "created": "2026-12-01T00:00:00Z", "salary_min": 18000,
        "salary_max": 20000, "salary_is_predicted": "0"}]})
    o, = adzuna.buscar(db.AJUSTES)
    assert o["titulo"].split() == ["Técnico", "helpdesk"] and o["salario"] == "18.000 - 20.000 €/año"


def test_jooble(red, claves):
    claves(JOOBLE_API_KEY="secreta")
    red["contestar"] = lambda m, u, x: respuesta({"jobs": [{"id": -5, "title": "Soporte", "company": "ACME", "location": "Cádiz",
                                                          "snippet": "Linux&nbsp;y redes", "link": "https://es.jooble.org/x", "updated": "2026-12-01T00"}]})
    o, = jooble.buscar({**db.AJUSTES, "radio": 60})
    assert o["descripcion"] == "Linux y redes" and red["peticiones"][0][2]["json"]["radius"] == "80"


def test_errores_sin_claves_y_aislados(red, claves, monkeypatch):
    monkeypatch.setattr("app.fuentes.CONECTORES", {"adzuna": adzuna, "jooble": jooble})
    claves(JOOBLE_API_KEY="secreta", ADZUNA_APP_ID="a", ADZUNA_APP_KEY="b")
    red["contestar"] = lambda m, u, x: respuesta({}, 403) if "jooble" in u else respuesta(
        {"results": [{"id": 1, "title": "Soporte", "redirect_url": "https://www.adzuna.es/1"}]})
    informe = {r["nombre"]: r for r in buscar_todo(db.AJUSTES)}
    assert informe["Adzuna"]["nueva"] == 1 and informe["Jooble"]["error"] and "secreta" not in informe["Jooble"]["error"]


def test_duplicadas():
    a = {"externo_id": "1", "titulo": "Técnico de Redes", "empresa": "ACME", "ubicacion": "Jerez, Cádiz", "url": "https://a.es/1"}
    uno, id_uno = db.guardar_oferta("adzuna", a)
    dos, id_dos = db.guardar_oferta("linkedin", {**a, "externo_id": "2", "ubicacion": "Jerez de la Frontera", "descripcion": "Más texto"})
    assert (uno, dos, id_uno) == ("nueva", "duplicada", id_dos)
    o, = db.ofertas()
    assert o["otras"][0]["fuente"] == "linkedin" and o["descripcion"] == "Más texto"
    assert db.guardar_oferta("jooble", {**a, "empresa": ""})[0] == "nueva"  # sin empresa no se fusiona
    db.guardar_oferta("manual", {**a, "externo_id": "9", "titulo": "Otra", "url": "javascript:alert(1)"})
    assert db.ofertas()[0]["url"] == ""


HTML = """<style>a{}</style><table><tr><td>
<table><tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trk=x"><img></a><a href="https://www.linkedin.com/comm/jobs/view/4012345678/">Técnico de sistemas</a>
<p>ACME · Jerez de la Frontera (Presencial)</p><a href="https://www.linkedin.com/comm/jobs/view/4012345678/">Ver empleo</a></td></tr></table>
<table><tr><td><a href="https://es.indeed.com/rc/clk?jk=0123456789abcdef&x=1">Helpdesk N1</a><p>Beta SL</p><p>Cádiz</p></td></tr></table>
<table><tr><td><a href="https://www.infojobs.net/jerez/soporte/of-i258eae420249ffa67cf64681a2ef80?x=1">Soporte informático</a><p>Gamma</p></td></tr></table>
<a href="https://linkedin.com.malo.es/jobs/view/4012345670">Falsa</a><a href="https://www.linkedin.com/in/alguien">Perfil</a></td></tr></table>"""


def test_correo():
    ofertas = {p: o for p, o in correo.extraer(HTML, "2026-12-15")}
    assert set(ofertas) == {"linkedin", "indeed", "infojobs"}
    assert ofertas["linkedin"]["titulo"] == "Técnico de sistemas" and ofertas["linkedin"]["empresa"] == "ACME"
    assert "Jerez" in ofertas["linkedin"]["ubicacion"] and ofertas["linkedin"]["url"] == "https://www.linkedin.com/jobs/view/4012345678/"
    assert (ofertas["indeed"]["empresa"], ofertas["indeed"]["ubicacion"]) == ("Beta SL", "Cádiz")
    assert ofertas["infojobs"]["externo_id"] == "258eae420249ffa67cf64681a2ef80"


class Gmail:
    """Imita lo justo de Gmail para ver qué se le pide."""
    def __init__(self):
        self.abierta, self.borrador = None, None

    def select(self, carpeta, readonly=False):
        self.abierta = (carpeta, readonly)
        return "OK", [b"1"]

    def search(self, *_):
        return "OK", [b"1"]

    def fetch(self, *_):
        m = email.message.EmailMessage()
        m["Date"] = "Tue, 15 Dec 2026 10:00:00 +0100"
        m.set_content("x")
        m.add_alternative(HTML, subtype="html")
        return "OK", [(b"1", m.as_bytes()), b")"]

    def list(self):
        return "OK", [rb'(\HasNoChildren) "/" "INBOX"', rb'(\Drafts \HasNoChildren) "/" "[Gmail]/Borradores"']

    def append(self, carpeta, marca, fecha, datos):
        self.borrador = (carpeta, marca, email.message_from_bytes(datos, policy=email.policy.default))
        return "OK", [b""]

    def logout(self):
        pass


def test_gmail_solo_lectura_y_borrador(monkeypatch, claves):
    claves(GMAIL_USUARIO="ana@example.com", GMAIL_CLAVE_APP="x")
    g = Gmail()
    monkeypatch.setattr(correo, "_abrir", lambda: g)
    assert len(correo.buscar(db.AJUSTES)) == 3 and g.abierta == ('"Ofertas"', True)
    correo.crear_borrador("rrhh@example.com", "Candidatura:\r\nBcc: otro@example.com", "Hola", b"%PDF", "CV.pdf")
    carpeta, marca, m = g.borrador
    assert carpeta == '"[Gmail]/Borradores"' and "Draft" in marca
    assert m["To"] == "rrhh@example.com" and m["Bcc"] is None
    assert next(m.iter_attachments()).get_filename() == "CV.pdf"


def test_alerta_linkedin_lugar_y_teletrabajo():
    def leer(titulo, linea):
        html = f'<table><tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?x=1">{titulo}</a><p>{linea}</p></td></tr></table>'
        o = correo.extraer(html)[0][1]
        return o["empresa"], o["ubicacion"], es_remota(o)

    assert leer("Operador de sistemas", "ACME · España (En remoto)") == ("ACME", "España (En remoto)", True)
    assert leer("Operador de sistemas", "ACME | Smart · Murcia (En remoto)") == ("ACME | Smart", "Murcia (En remoto)", True)
    assert leer("Técnico N2 (remoto)", "ACME · España") == ("ACME", "España", True)
    assert leer("Técnico de redes", "ACME · Rota (Híbrido)") == ("ACME", "Rota (Híbrido)", False)
    assert leer("Técnico de redes", "ACME · Jerez de la Frontera y alrededores (Híbrido)")[1].startswith("Jerez")
    assert buscar_municipio("Jerez de la Frontera y alrededores (Híbrido)") == "Jerez de la Frontera"
