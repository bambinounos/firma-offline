"""Preferencias de apariencia que valen para todas las firmas."""

import pytest

from firma_offline import apariencia as ap
from firma_offline import preferencias


def test_sin_nada_guardado_usa_el_tamano_comodo(tmp_path):
    assert preferencias.leer(tmp_path)["tamano_qr"] == "comodo"


def test_guarda_y_recuerda_la_eleccion(tmp_path):
    preferencias.guardar(tmp_path, tamano_qr="firmaec")
    assert preferencias.leer(tmp_path)["tamano_qr"] == "firmaec"


def test_el_nombre_viejo_sigue_funcionando(tmp_path):
    """'estandar' era como se llamaba antes; no debe romper una configuración
    ya guardada."""
    preferencias.guardar(tmp_path, tamano_qr="estandar")
    assert preferencias.leer(tmp_path)["tamano_qr"] == "firmaec"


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


def test_el_modo_firmaec_usa_el_recuadro_del_firmador_oficial():
    """Medido sobre un PDF real firmado con FirmaEC 5.1.0: 110x36 pt.

    El tamaño del QR no lo decide una densidad, lo decide la caja: el del
    firmador oficial es chico porque su caja es chica y el QR la llena.
    """
    rect = preferencias.TAMANOS_QR["firmaec"]["rect"]
    assert (rect[2] - rect[0], rect[3] - rect[1]) == (110, 36)


def test_el_modo_comodo_da_un_sello_bastante_mayor():
    grande = preferencias.TAMANOS_QR["comodo"]["rect"]
    chico = preferencias.TAMANOS_QR["firmaec"]["rect"]
    area = lambda r: (r[2] - r[0]) * (r[3] - r[1])  # noqa: E731
    assert area(grande) > area(chico) * 5


def test_a_tamano_firmaec_el_qr_queda_decorativo(payload):
    """Es lo que pasa también con el QR del firmador oficial: en un recuadro de
    36 pt no se escanea. La opción existe igual, pero el programa lo advierte."""
    datos = preferencias.TAMANOS_QR["firmaec"]
    lado = ap.calcular_lado_qr(payload, datos["rect"], proporcion=datos["proporcion"])
    assert ap.evaluar_legibilidad_qr(payload, lado)["legible"] is False


def test_el_qr_ocupa_casi_todo_el_alto_del_recuadro(payload):
    """El QR debe llenar el recuadro, no quedar a media caja. Era el síntoma de
    que pyHanko reescalaba el bloque entero por unos pocos puntos de más."""
    for alto in (40, 60, 112):
        caja = (0, 0, 400, alto)
        lado = ap.calcular_lado_qr(payload, caja)
        assert lado / alto > 0.75, f"QR a {lado:.0f} pt en una caja de {alto}"


def test_un_recuadro_mas_grande_da_un_qr_mas_grande(payload):
    chico = ap.calcular_lado_qr(payload, (0, 0, 200, 50))
    grande = ap.calcular_lado_qr(payload, (0, 0, 400, 120))
    assert grande > chico * 2


def test_en_un_recuadro_chico_igual_avisa_que_no_se_lee(payload):
    lado = ap.calcular_lado_qr(payload, (0, 0, 400, 40))
    assert ap.evaluar_legibilidad_qr(payload, lado)["legible"] is False
