import httpx
import pytest
from bs4 import BeautifulSoup

from app import db
from app.fuentes import ErrorFuente, buscar_todo, webs

ROBOTS = "User-agent: Malo\nDisallow: /\n\nUser-agent: *\nDisallow: /privado/\nDisallow: /*/pagina_*\nAllow: /privado/si\n"
TE = """<div class="row"><h3><a href="https://www.tecnoempleo.com/tecnico-pulsia/hardware/rf-55bc168f02b2a310444c">Técnico informática</a></h3>
<a href="/pulsia-trabajo">Pulsia</a><span class="d-block d-lg-none"><b>Cádiz</b> (Presencial) - 14/12/2026</span>
<span class="hidden-md-down">Empresa ubicada en Sanlúcar de Barrameda, busca técnico.</span></div>
<div class="row"><h3><a href="https://www.tecnoempleo.com/x/y/rf-aaaaaaaaaaaaaaaa">Soporte</a></h3><a href="/z">Zeta</a>
<span class="d-lg-none"><b>100% remoto</b> - 15/12/2026</span><span class="hidden-md-down">Tickets</span></div>"""
IE = """<li class="offerblock job-offer-card"><h2><a href="/ofertasdetrabajo/junior-sistemas/san-fernando/3199038/"> Junior Sistemas </a></h2>
<p class="company-name">ACME</p><p class="offer-location"><span>San Fernando (Cádiz)</span></p><p class="offer-contract-fact"><span>Indefinido</span></p>
<p class="offer-description">Linux</p></li><li class="offerblock">Máster anuncio</li>"""
TJ = """<div class="job-card" data-url="https://ticjob.es/esp/busqueda/trabajo/soporte/70001"><h2 class="job-title">Soporte</h2>
<div class="job-card-label-header"><h3>Beta</h3></div><div class="date-field">11/12/2026</div><div class="location-field">%s</div><div class="job-description">Windows</div></div>"""
LD = '<script type="application/ld+json">{"@type":"JobPosting","description":"<p>Texto completo con Linux</p>","datePosted":"2026-12-15"}</script>'


def sopa(html):
    return BeautifulSoup(html, "html.parser")


@pytest.fixture
def web_falsa(monkeypatch):
    estado = {"urls": [], "contestar": lambda u: httpx.Response(200, text="")}

    def falsa(metodo, url, **x):
        estado["urls"].append(url)
        return httpx.Response(200, text=ROBOTS) if url.endswith("/robots.txt") else estado["contestar"](url)
    monkeypatch.setattr(webs.httpx, "request", falsa)
    monkeypatch.setattr(webs, "PAUSA", 0)
    return estado


def test_robots():
    assert webs.permitida(ROBOTS, "https://x.es/trabajo/en_cadiz/")
    assert not webs.permitida(ROBOTS, "https://x.es/privado/a")
    assert webs.permitida(ROBOTS, "https://x.es/privado/si")
    assert not webs.permitida(ROBOTS, "https://x.es/trabajo/pagina_2/")
    assert not webs.permitida("User-agent: *\nDisallow: /", "https://x.es/")


def test_provincias():
    assert webs.provincias({**db.AJUSTES, "radio": 30}) == ["Cádiz"] or "Cádiz" == webs.provincias({**db.AJUSTES, "radio": 30})[0]
    assert "Huelva" not in webs.provincias({**db.AJUSTES, "radio": 60})


def test_leer_listados():
    a, b = webs.leer_tecnoempleo(sopa(TE))
    webs._afinar_lugar(a)
    assert a["empresa"] == "Pulsia" and a["ubicacion"] == "Sanlúcar de Barrameda, Cádiz" and a["publicada"] == "2026-12-14"
    assert b["remoto"] and b["ubicacion"] == "Teletrabajo"
    o, = webs.leer_infoempleo(sopa(IE))
    assert (o["externo_id"], o["titulo"], o["contrato"]) == ("3199038", "Junior Sistemas", "Indefinido") and "San Fernando" in o["ubicacion"]
    o, = webs.leer_ticjob(sopa(TJ % "Remoto"))
    assert o["remoto"] and o["descripcion"] == "Windows" and o["empresa"] == "Beta"


def test_busca_solo_lo_cercano_y_completa(web_falsa):
    web_falsa["contestar"] = lambda u: httpx.Response(200, text=LD if "/ofertasdetrabajo/" in u else IE)
    o, = webs.Infoempleo.buscar(db.AJUSTES)
    assert o["descripcion"] == "Texto completo con Linux"
    fuera = LD.replace('"datePosted"', '"jobLocation":{"address":{"addressLocality":"Mykonos"}},"datePosted"')
    web_falsa["contestar"] = lambda u: httpx.Response(200, text=fuera if "/ofertasdetrabajo/" in u else IE)
    assert webs.Infoempleo.buscar(db.AJUSTES) == []
    web_falsa["contestar"] = lambda u: httpx.Response(200, text=TJ % "Madrid")
    assert webs.Ticjob.buscar(db.AJUSTES) == []
    web_falsa["contestar"] = lambda u: httpx.Response(200, text=TJ % "Andalucía")
    assert len(webs.Ticjob.buscar(db.AJUSTES)) == 1


def test_bloqueo_y_cambio_se_avisan(web_falsa):
    web_falsa["contestar"] = lambda u: httpx.Response(403)
    with pytest.raises(ErrorFuente, match="bloqueado"):
        webs.Ticjob.buscar(db.AJUSTES)
    n = len(web_falsa["urls"])
    assert n == 2  # robots + una página: no insiste
    web_falsa["contestar"] = lambda u: httpx.Response(200, text="<p>Diseño nuevo</p>")
    with pytest.raises(ErrorFuente, match="cambiado"):
        webs.Ticjob.buscar(db.AJUSTES)


def test_pegar_resultados(web):
    html = """<ul><li><a href="https://www.linkedin.com/jobs/view/4012345678/?x=1">Técnico de sistemas</a><p>ACME</p><p>Jerez de la Frontera</p></li>
    <li><a href="https://www.infojobs.net/rota/helpdesk/of-i258eae420249ffa67cf64681a2ef80">Helpdesk</a><p>Beta</p><p>Rota</p></li></ul><script>alert(1)</script>"""
    r = web.post("/ofertas/pegar", data={"html": html})
    assert "He leído 2 ofertas" in r.text and {o["fuente"] for o in db.ofertas()} == {"linkedin", "infojobs"}
    assert "No encuentro ofertas" in web.post("/ofertas/pegar", data={"html": "hola"}).text
    assert len(db.ofertas()) == 2
