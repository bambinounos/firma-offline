"""Preferencias de apariencia que valen para todas las firmas."""

import pytest

from firma_offline import apariencia as ap
from firma_offline import preferencias


def test_sin_nada_guardado_usa_el_tamano_comodo(tmp_path):
    assert preferencias.leer(tmp_path)["tamano_qr"] == "comodo"


def test_guarda_y_recuerda_la_eleccion(tmp_path):
    preferencias.guardar(tmp_path, tamano_qr="estandar")
    assert preferencias.leer(tmp_path)["tamano_qr"] == "estandar"


def test_un_valor_raro_no_rompe_nada(tmp_path):
    preferencias.guardar(tmp_path, tamano_qr="gigantesco")
    assert preferencias.leer(tmp_path)["tamano_qr"] == "comodo"


def test_un_archivo_corrupto_no_impide_firmar(tmp_path):
    (tmp_path / preferencias.ARCHIVO).write_text("{ esto no es json", encoding="utf-8")
    assert preferencias.leer(tmp_path)["tamano_qr"] == "comodo"


@pytest.fixture
def payload():
    return ap.construir_payload_qr(
        "WILSON EDMUNDO MONTERO QUIROZ",
        "Firma de oferta de contratacion publica",
        "Ecuador",
        "2026-07-28T17:02:03-05:00",
    )


def test_comodo_da_un_qr_mas_grande_que_estandar(payload):
    """Es la razón de la opción: uno prioriza que se escanee cómodo, el otro que
    ocupe poco."""
    caja = (0, 0, 400, 300)
    comodo = ap.calcular_lado_qr(payload, caja, mm_por_modulo=preferencias.TAMANOS_QR["comodo"])
    estandar = ap.calcular_lado_qr(payload, caja, mm_por_modulo=preferencias.TAMANOS_QR["estandar"])
    assert comodo > estandar


def test_estandar_ronda_el_tamano_que_dibuja_firmaec(payload):
    """FirmaEC dibuja el QR a unos 90 pt de lado; medido sobre un PDF real."""
    lado = ap.calcular_lado_qr(
        payload, (0, 0, 400, 300), mm_por_modulo=preferencias.TAMANOS_QR["estandar"]
    )
    assert 75 <= lado <= 105


def test_el_modo_caja_llena_el_recuadro(payload):
    """Es el comportamiento del firmador oficial: el tamaño lo decide la caja."""
    caja = (0, 0, 400, 60)
    lado = ap.calcular_lado_qr(payload, caja, mm_por_modulo=None)
    disponible = (caja[3] - caja[1]) - 2 * (ap.BORDE + ap.SEPARACION)
    assert lado == disponible


def test_el_modo_caja_igual_avisa_cuando_queda_ilegible(payload):
    lado = ap.calcular_lado_qr(payload, (0, 0, 400, 40), mm_por_modulo=None)
    assert ap.evaluar_legibilidad_qr(payload, lado)["legible"] is False
