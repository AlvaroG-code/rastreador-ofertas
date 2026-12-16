import pytest

from app import aplicar, config, db, perfil
from app.fuentes import ErrorFuente, correo, infojobs


def nueva(web, **x):
    r = web.post("/ofertas/nueva", data={"titulo": "Helpdesk", "empresa": "ACME", "ubicacion": "Rota", "url": "https://acme.example/1",
                                         "descripcion": "Soporte con Linux y Windows. " * 8, **x}, follow_redirects=False)
    return int(r.headers["location"].split("/")[-1])


def real():
    db.guardar_ajustes({"modo_prueba": False})


def test_paginas_vacias_y_con_ejemplos(web):
    rutas = ("/", "/seguimiento", "/estadisticas", "/perfil", "/ajustes")
    assert all(web.get(r).status_code == 200 for r in rutas)
    web.post("/ejemplos", data={"accion": "cargar"})
    assert all(web.get(r).status_code == 200 for r in rutas)
    inicio = web.get("/").text
    assert "Helpdesk junior N1" in inicio and "Técnico de redes" not in inicio  # Huelva queda fuera del radio
    assert "Técnico de redes" in web.get("/?fuera=1").text
    for o in db.ofertas():
        assert web.get(f"/oferta/{o['id']}").status_code == 200


def test_seguridad(web):
    assert web.post("/buscar", headers={"Origin": "https://malo.example"}).status_code == 403
    assert web.get("/", headers={"Host": "malo.example"}).status_code == 400
    i = nueva(web, titulo="<script>alert(1)</script>", url="javascript:alert(1)")
    pagina = web.get(f"/oferta/{i}").text
    assert "<script>alert" not in pagina and "javascript:" not in pagina
    r = web.post(f"/oferta/{i}/estado", data={"estado": "interesa", "volver": "https://malo.example"}, follow_redirects=False)
    assert r.headers["location"] == f"/oferta/{i}"


def test_recorrido_en_modo_prueba(web, monkeypatch):
    def prohibido(*_, **__):
        raise AssertionError("El modo prueba ha intentado enviar algo")
    monkeypatch.setattr(infojobs, "pedir", prohibido)
    monkeypatch.setattr(correo, "crear_borrador", prohibido)
    i = nueva(web)
    web.post(f"/oferta/{i}/cv")
    web.post(f"/oferta/{i}/cv/guardar", data={"titular": "Mi titular", "resumen": "Hola", "conocimientos": "Sistemas: Linux (Debian, Ubuntu), Cisco",
                                              "puntos_0": "Uno\nDos", "carta": "Mi carta"})
    doc = db.documento(i)
    assert doc["cv"]["conocimientos"][0]["items"] == ["Linux (Debian, Ubuntu)", "Cisco"] and doc["carta"] == "Mi carta"
    assert "menciona Cisco" in web.get(f"/oferta/{i}").text
    assert web.get(f"/oferta/{i}/cv.pdf").content.startswith(b"%PDF")
    for via, accion in (("infojobs", "infojobs"), ("email", "borrador"), ("asistido", "hecho")):
        monkeypatch.setattr(aplicar, "metodo", lambda o, via=via: via)
        web.post(f"/oferta/{i}/aplicar", data={"accion": accion, "confirmo": "si"})
        c = db.candidatura(i)
        assert c["simulada"] == 1 and c["metodo"] == via and (config.DATOS / "enviados" / c["pdf"]).exists()
    assert "Simulacro" in web.get("/seguimiento").text
    assert web.get(f"/enviado/{i}").content.startswith(b"%PDF")
    assert "Todavía no hay candidaturas reales" in web.get("/estadisticas").text
    web.post(f"/oferta/{i}/deshacer")
    assert db.candidatura(i) is None


def test_infojobs_real_pide_confirmacion(web, monkeypatch):
    real()
    _, i = db.guardar_oferta("infojobs", {"externo_id": "abc", "titulo": "Soporte", "empresa": "ACME"})
    envios = []
    monkeypatch.setattr(infojobs, "conectada", lambda: True)
    monkeypatch.setattr(infojobs, "preguntas", lambda _: {"externa": "", "abiertas": [{"id": 5, "question": "¿Por qué?"}],
                                                         "cerradas": [{"id": 1, "question": "¿Años?", "answers": [{"id": 2, "answer": "Menos de 1"}]}]})
    monkeypatch.setattr(infojobs, "inscribir", lambda *x: envios.append(x))
    web.post(f"/oferta/{i}/cv")
    assert "¿Años?" in web.get(f"/oferta/{i}").text
    web.post(f"/oferta/{i}/aplicar", data={"accion": "infojobs"})
    assert not envios and db.candidatura(i) is None
    datos = {"accion": "infojobs", "confirmo": "si", "k_1": "2", "a_5": "Porque sí"}
    web.post(f"/oferta/{i}/aplicar", data=datos)
    web.post(f"/oferta/{i}/aplicar", data=datos)  # un doble clic no envía dos veces
    assert len(envios) == 1 and envios[0][2:] == ([{"id": 1, "answerId": 2}], [{"id": 5, "answer": "Porque sí"}])
    assert db.candidatura(i)["simulada"] == 0


def test_si_infojobs_falla_no_se_apunta(web, monkeypatch):
    real()
    _, i = db.guardar_oferta("infojobs", {"externo_id": "abc", "titulo": "Soporte"})

    def falla(*_):
        raise ErrorFuente("InfoJobs ha devuelto un error 500.")
    monkeypatch.setattr(infojobs, "conectada", lambda: True)
    monkeypatch.setattr(infojobs, "preguntas", lambda _: {"externa": "", "abiertas": [], "cerradas": []})
    monkeypatch.setattr(infojobs, "inscribir", falla)
    web.post(f"/oferta/{i}/cv")
    assert "error 500" in web.post(f"/oferta/{i}/aplicar", data={"accion": "infojobs", "confirmo": "si"}).text
    assert db.candidatura(i) is None


def test_ejemplos_siempre_simulados(web):
    real()
    web.post("/ejemplos", data={"accion": "cargar"})
    i = db.ofertas()[0]["id"]
    web.post(f"/oferta/{i}/cv")
    web.post(f"/oferta/{i}/aplicar", data={"accion": "hecho"})
    assert db.candidatura(i)["simulada"] == 1


def test_guardar_perfil_sin_cambios_no_pierde_nada(web, datos):
    from bs4 import BeautifulSoup
    form = BeautifulSoup(web.get("/perfil").text, "html.parser").find("form", class_="formulario")
    envio = {}
    for c in form.find_all(["input", "textarea"]):
        if c.get("type") == "checkbox":
            if c.has_attr("checked"):
                envio[c["name"]] = "on"
        else:
            envio[c["name"]] = c.get("value", "") if c.name == "input" else c.text
    web.post("/perfil", data=envio)
    from app import perfil
    assert perfil.leer() == datos


def test_ajustes(web):
    base = {"base": "jerez", "radio": "40", "modo": "empleo", "terminos": "soporte\nredes", "teletrabajo": "on"}
    web.post("/ajustes", data=base)
    a = db.leer_ajustes()
    assert (a["base"], a["radio"], a["modo"], a["terminos"]) == ("Jerez de la Frontera", 40, "empleo", ["soporte", "redes"])
    assert a["teletrabajo"] and not a["modo_prueba"]
    r = web.post("/ajustes", data={**base, "base": "Narnia", "radio": "x", "base_lat": "99", "base_lon": "1", "modo_prueba": "on"})
    assert "No conozco ese municipio" in r.text and "coordenadas no son válidas" in r.text
    assert db.leer_ajustes()["base"] == "Jerez de la Frontera" and db.leer_ajustes()["base_lat"] == ""


def test_buscar_sin_red(web):
    texto = web.post("/buscar").text
    assert all(f"No se puede conectar con {p}" in texto for p in ("Tecnoempleo", "Infoempleo", "Ticjob"))


def test_exportar_e_importar_perfil(web, datos):
    copia = web.get("/perfil/exportar")
    assert copia.headers["content-disposition"].startswith("attachment") and copia.json()["perfil"]["nombre"] == "Ana Prueba"
    perfil.guardar(perfil.VACIO)
    web.post("/perfil/importar", files={"archivo": ("perfil.json", copia.content)})
    assert perfil.leer() == datos
    for malo in (b"hola", b"[1]", b"{}", b'{"nombre": ""}'):
        assert "no es una copia" in web.post("/perfil/importar", files={"archivo": ("x.json", malo)}).text
    web.post("/perfil/importar", files={"archivo": ("x.json", b'{"nombre": "B", "experiencia": [1, {"puntos": "x"}], "cursos": {"a": 1}}')})
    assert web.get("/perfil").status_code == 200 and web.get("/").status_code == 200


def test_version_web(web, monkeypatch):
    monkeypatch.setattr(config, "WEB", True)
    perfil.guardar(perfil.EJEMPLO)
    web.post("/ejemplos", data={"accion": "cargar"})
    inicio = web.get("/").text
    assert "Buscar ofertas" not in inicio and "Empezar de cero" in inicio
    oferta = nueva(web)
    web.post(f"/oferta/{oferta}/cv")
    assert "<h1>Ana Ejemplo</h1>" in web.get(f"/oferta/{oferta}/cv.pdf").text
    assert "Empezar de cero" not in web.post("/empezar").text
    assert not perfil.leer()["nombre"] and all(not o["demo"] for o in db.ofertas())
    perfil.guardar({**perfil.VACIO, "nombre": "Real"})
    web.post("/empezar")  # con un perfil real no borra nada
    assert perfil.leer()["nombre"] == "Real"


def test_copia_completa(web):
    a, b = nueva(web), nueva(web, titulo="Operador de redes", url="https://acme.example/2")
    web.post(f"/oferta/{a}/cv")
    db.guardar_candidatura(a, "asistido", False, "x.pdf", "Hola")
    db.guardar_notas(a, "llamar")
    db.cambiar_oferta(b, estado="interesa")
    db.guardar_ajustes({"radio": 45})
    (config.DATOS / "foto.jpg").write_bytes(b"\xff\xd8foto")
    copia = web.get("/perfil/exportar").content
    antes = {o["titulo"]: o["estado"] for o in db.ofertas()}
    cv = db.documento(a)["cv"]
    with db.conectar() as con:
        con.execute("DELETE FROM ofertas")
        con.execute("DELETE FROM ajustes")
    (config.DATOS / "foto.jpg").unlink()
    perfil.guardar(perfil.EJEMPLO)
    for vez in ("2 ofertas nuevas", "0 ofertas nuevas"):
        assert vez in web.post("/perfil/importar", files={"archivo": ("c.json", copia)}).text
    assert {o["titulo"]: o["estado"] for o in db.ofertas()} == antes and perfil.leer()["nombre"] == "Ana Prueba"
    ident = next(o["id"] for o in db.ofertas() if o["estado"] == "aplicada")
    assert db.documento(ident)["cv"] == cv and db.candidatura(ident)["notas"] == "llamar"
    assert db.leer_ajustes()["radio"] == 45 and (config.DATOS / "foto.jpg").exists()
