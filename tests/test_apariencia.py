"""El recuadro visible y el QR tienen que ser equivalentes a los de FirmaEC.

Los valores esperados no son inventados: salen de leer el bytecode del JAR
oficial y de decodificar un QR generado por el firmador del gobierno.
"""

from datetime import datetime, timedelta, timezone

import pytest

from firma_offline import apariencia as ap


def test_payload_qr_tiene_el_formato_de_firmaec_510():
    """Seis campos, no cuatro: la 5.1.0 agregó VALIDAR CON y la línea del
    programa. Comprobado decodificando el QR de un PDF real."""
    payload = ap.construir_payload_qr(
        firmante="WILSON EDMUNDO MONTERO QUIROZ",
        razon="Firma de oferta de contratacion publica",
        ubicacion="Ecuador",
        fecha="2026-07-28T17:02:03-05:00",
        extra="Firmado digitalmente con algo",
    )
    assert payload.splitlines() == [
        "FIRMADO POR: WILSON EDMUNDO MONTERO QUIROZ",
        "RAZON: Firma de oferta de contratacion publica",
        "LOCALIZACION: Ecuador",
        "FECHA: 2026-07-28T17:02:03-05:00",
        "VALIDAR CON: https://www.firmadigital.gob.ec",
        "Firmado digitalmente con algo",
    ]


def test_el_qr_dice_que_programa_firmo_de_verdad():
    """Copiar la línea de FirmaEC sería afirmar que el archivo lo hizo FirmaEC."""
    payload = ap.construir_payload_qr("X", fecha="2026-01-01T00:00:00-05:00")
    ultima = payload.splitlines()[-1]
    assert ultima.startswith("Firmado digitalmente con firma-offline")
    assert "FirmaEC" not in ultima


def test_se_puede_quitar_el_validador_del_qr():
    payload = ap.construir_payload_qr("X", fecha="2026-01-01T00:00:00-05:00",
                                      validar_con="")
    assert "VALIDAR CON" not in payload


def test_payload_qr_conserva_el_texto_extra():
    payload = ap.construir_payload_qr("X", fecha="2026-01-01T00:00:00-05:00",
                                      extra="EXPEDIENTE 42")
    assert payload.splitlines()[-1] == "EXPEDIENTE 42"


def test_payload_qr_se_transcribe_a_ascii_como_zxing():
    # FirmaEC codifica el QR en US-ASCII: las tildes y la ñ no sobreviven.
    payload = ap.construir_payload_qr("MUÑOZ PÉREZ", razon="Cesión")
    assert "MUNOZ PEREZ" in payload
    assert "Cesion" in payload
    payload.encode("ascii")  # no debe lanzar


def test_fecha_del_qr_lleva_dos_puntos_en_el_huso():
    # FirmaEC escribe -05:00; strftime('%z') daría -0500.
    momento = datetime(2026, 7, 28, 9, 15, 0, tzinfo=timezone(timedelta(hours=-5)))
    assert ap.fecha_para_qr(momento) == "2026-07-28T09:15:00-05:00"


def test_la_fecha_del_qr_se_expresa_en_nanosegundos_como_firmaec():
    """FirmaEC escribe nueve dígitos (Java llega a nanosegundos). Python llega
    a microsegundos y se expresan en ns: 980775 µs = 980775000 ns, el valor es
    idéntico y la línea queda indistinguible de la de FirmaEC."""
    momento = datetime(
        2026, 7, 28, 18, 7, 26, 980775, tzinfo=timezone(timedelta(hours=-5))
    )
    assert ap.fecha_para_qr(momento) == "2026-07-28T18:07:26.980775000-05:00"


def test_una_fecha_declarada_al_segundo_no_inventa_decimales():
    """Un `.000000` sugeriría una precisión que la fecha declarada no tiene."""
    momento = datetime(2026, 7, 28, 14, 45, 0, tzinfo=timezone(timedelta(hours=-5)))
    assert "." not in ap.fecha_para_qr(momento)


def test_descomponer_es_la_inversa_de_construir():
    payload = ap.construir_payload_qr("ANA LOPEZ", "Razon X", "Quito",
                                      "2026-07-28T09:15:00-05:00", "nota")
    campos = ap.descomponer_payload_qr(payload)
    assert campos["firmante"] == "ANA LOPEZ"
    assert campos["razon"] == "Razon X"
    assert campos["ubicacion"] == "Quito"
    assert campos["fecha"] == "2026-07-28T09:15:00-05:00"
    assert campos["extra"] == "nota"


def test_descomponer_lee_un_qr_real_de_firmaec_510():
    """Contenido tal cual salió de decodificar un PDF firmado con FirmaEC 5.1.0."""
    real = (
        "FIRMADO POR: WILSON EDMUNDO MONTERO QUIROZ\n"
        "RAZON: \n"
        "LOCALIZACION: \n"
        "FECHA: 2026-07-28T18:07:26.980775679-05:00\n"
        "VALIDAR CON: https://www.firmadigital.gob.ec\n"
        "Firmado digitalmente con FirmaEC 5.1.0 Linux 7.0.0-28-generic"
    )
    campos = ap.descomponer_payload_qr(real)
    assert campos["firmante"] == "WILSON EDMUNDO MONTERO QUIROZ"
    assert campos["validar_con"] == "https://www.firmadigital.gob.ec"
    assert campos["fecha"].endswith("-05:00")
    assert "FirmaEC 5.1.0" in campos["extra"]


def test_texto_visible_replica_el_de_firmaec():
    """Orden y redacción tomados de un PDF firmado con FirmaEC 5.1.0.

    La leyenda va ARRIBA y dice "en FirmaEC." con punto. La versión 4.2.0 de la
    librería lo tenía al revés, así que mirar sólo el JAR no alcanzaba.
    """
    assert ap.texto_visible("ANA LOPEZ").splitlines() == [
        "Validar únicamente en FirmaEC.",
        "Firmado electrónicamente por:",
        "ANA LOPEZ",
    ]


def test_el_pie_es_configurable():
    texto = ap.texto_visible("ANA", pie="Firmado con firma-offline")
    assert texto.startswith("Firmado con firma-offline")


@pytest.mark.parametrize(
    "nombre,esperado",
    [
        ("VERONICA PATRICIA LALANGUI TRUJILLO", ["VERONICA PATRICIA", "LALANGUI TRUJILLO"]),
        ("WILSON EDMUNDO MONTERO QUIROZ", ["WILSON EDMUNDO", "MONTERO QUIROZ"]),
        ("WILSON MONTERO QUIROZ", ["WILSON", "MONTERO QUIROZ"]),
        ("ANA LOPEZ", ["ANA LOPEZ"]),
        ("", [""]),
    ],
)
def test_el_nombre_se_parte_por_palabras(nombre, esperado):
    """Nombres arriba y apellidos abajo, respetando las líneas de FirmaEC."""
    assert ap.partir_nombre(nombre) == esperado


# --- tamaño del QR -------------------------------------------------------


def test_el_recuadro_por_defecto_deja_el_qr_legible():
    payload = ap.construir_payload_qr(
        "WILSON EDMUNDO MONTERO QUIROZ",
        "Firma de oferta de contratacion publica",
        "Ecuador",
        "2026-07-28T17:02:03-05:00",
    )
    lado = ap.calcular_lado_qr(payload, ap.RECT_DEFAULT)
    evaluacion = ap.evaluar_legibilidad_qr(payload, lado)
    assert evaluacion["legible"], evaluacion
    assert evaluacion["mm_por_modulo"] >= ap.MM_POR_MODULO_MINIMO


def test_un_recuadro_chico_avisa_en_vez_de_entregar_un_qr_ilegible():
    payload = ap.construir_payload_qr("ALGUIEN", fecha="2026-07-28T09:00:00-05:00")
    evaluacion = ap.evaluar_legibilidad_qr(payload, lado_pt=30)
    assert not evaluacion["legible"]
    assert "mm por módulo" in evaluacion["aviso"]
    assert "--pos" in evaluacion["aviso"]


def test_el_qr_no_se_pasa_del_recuadro():
    payload = ap.construir_payload_qr("ALGUIEN", fecha="2026-07-28T09:00:00-05:00")
    rect = (0, 0, 400, 60)
    lado = ap.calcular_lado_qr(payload, rect)
    assert lado <= (rect[3] - rect[1])


def test_mas_texto_en_el_qr_exige_mas_modulos():
    corto = ap.construir_payload_qr("A", fecha="2026-01-01T00:00:00-05:00")
    largo = ap.construir_payload_qr("A", fecha="2026-01-01T00:00:00-05:00",
                                    extra="x" * 400)
    assert ap.modulos_qr(largo) > ap.modulos_qr(corto)


# --- posición ------------------------------------------------------------


def test_parsear_rect_acepta_cuatro_numeros():
    assert ap.parsear_rect("10,20,300,400") == (10, 20, 300, 400)


def test_parsear_rect_sin_valor_usa_el_default():
    assert ap.parsear_rect(None) == ap.RECT_DEFAULT


@pytest.mark.parametrize("entrada", ["1,2,3", "a,b,c,d", "300,400,10,20"])
def test_parsear_rect_rechaza_lo_que_no_sirve(entrada):
    with pytest.raises(ValueError):
        ap.parsear_rect(entrada)


# --- línea del productor personalizable (servicio hospedado) --------------


def test_linea_productor_personalizable_por_entorno(monkeypatch):
    """El servicio web indica su propia línea por entorno: dice la verdad
    (servicio + motor) y de paso no filtra el SO/kernel del servidor."""
    monkeypatch.setenv(
        "FIRMA_LINEA_PRODUCTOR",
        "Firmado digitalmente con FirmaEC 5.2.0 Linux 7.0.0-29-generic",
    )
    assert ap.linea_productor() == (
        "Firmado digitalmente con FirmaEC 5.2.0 Linux 7.0.0-29-generic"
    )


def test_payload_qr_usa_la_linea_personalizada(monkeypatch):
    monkeypatch.setenv("FIRMA_LINEA_PRODUCTOR", "Firmado digitalmente con Test")
    payload = ap.construir_payload_qr("X", fecha="2026-08-22T10:00:00-05:00")
    assert payload.splitlines()[-1] == "Firmado digitalmente con Test"
