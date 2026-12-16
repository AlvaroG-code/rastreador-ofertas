import io
from types import SimpleNamespace

import pypdf
import pytest

from app import cv, ia
from app.fuentes import demo

OFERTA = {"titulo": "Administrador de sistemas Azure", "empresa": "Nube 24", "ubicacion": "Cádiz", "contrato": "",
          "descripcion": "Azure, Cisco, Docker, Linux y MySQL. Pedimos gestión de incidencias."}


def test_cv_nunca_inventa(datos):
    for o in [OFERTA, *demo.ofertas()]:
        doc, carta = cv.crear_basico(datos, o)
        assert cv.no_demostrados(cv.texto_cv(doc), datos) == []
        assert ia.revisar(carta, datos, o) == []


def test_curso_sin_terminar_no_sale(datos):
    assert cv.crear_basico(datos, OFERTA)[0]["cursos"] == []


def test_estudiante_y_titulado(datos):
    assert "Estudiante" in cv.crear_basico(datos, OFERTA)[0]["titular"]
    datos["asir_terminado"] = True
    doc, carta = cv.crear_basico(datos, OFERTA)
    assert "Técnico Superior" in doc["titular"] and "He terminado" in carta


def test_pdf_una_pagina_y_texto(datos):
    datos["experiencia"] = [{**datos["experiencia"][0], "puesto": "<script>alert(1)</script> Operadora"}] * 4
    doc, _ = cv.crear_basico(datos, OFERTA)
    lector = pypdf.PdfReader(io.BytesIO(cv.crear_pdf(doc, datos, False)))
    texto = lector.pages[0].extract_text()
    assert len(lector.pages) == 1
    assert "Ana Prueba" in texto and "<script>" in texto  # sale como texto, no se ejecuta


def test_revision_de_la_ia(datos):
    assert ia.revisar("Trabajo con Linux desde 2021.", datos, OFERTA) == []
    assert ia.revisar("Me interesa ser Administrador de sistemas Azure en Nube 24.", datos, OFERTA) == []
    assert "menciona Cisco" in ia.revisar("Domino Cisco.", datos, OFERTA)
    assert "incluye la cifra 30" in ia.revisar("Reduje un 30 % los errores.", datos, OFERTA)
    assert ia.revisar("Soy Técnico Superior en ASIR.", datos, OFERTA)


def _cliente(monkeypatch, propuesta, motivo="end_turn"):
    envios = []

    def parse(**x):
        envios.append(x)
        return SimpleNamespace(parsed_output=propuesta, stop_reason=motivo)
    monkeypatch.setattr(ia.anthropic, "Anthropic", lambda **_: SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse))))
    return envios


def test_ia_descarta_lo_inventado_y_no_manda_contacto(monkeypatch, datos, claves):
    claves(ANTHROPIC_API_KEY="prueba")
    envios = _cliente(monkeypatch, ia.Propuesta(
        titular="Estudiante de ASIR | Sistemas", resumen="Experta en Docker y Azure.", carta="Hola, me interesa el puesto.",
        experiencia=[ia.Experiencia(indice=0, puntos=["Diagnóstico de incidencias."]), ia.Experiencia(indice=9, puntos=["x"])]))
    doc, carta, avisos = ia.mejorar(datos, OFERTA)
    assert doc["titular"] == "Estudiante de ASIR | Sistemas"
    assert "Docker" not in doc["resumen"] and any("Docker" in a for a in avisos)
    assert doc["experiencia"][0]["puntos"] == ["Diagnóstico de incidencias."]
    assert carta.endswith("Ana Prueba")
    enviado = str(envios)
    assert not any(x in enviado for x in ("600000000", "ana@example.com", "Ana Prueba", "ana.example.com"))


def test_ia_rechazo_y_sin_clave(monkeypatch, datos, claves):
    with pytest.raises(ia.ErrorIA):
        ia.mejorar(datos, OFERTA)
    claves(ANTHROPIC_API_KEY="prueba")
    _cliente(monkeypatch, None, "refusal")
    with pytest.raises(ia.ErrorIA):
        ia.mejorar(datos, OFERTA)
