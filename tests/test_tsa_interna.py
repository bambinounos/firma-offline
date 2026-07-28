"""Autoridad de sellado interna: sella sin red y con la hora de la firma."""

import pytest

from firma_offline import SelloError, certificados, pdf_firma, reloj, tsa_interna


def test_sin_crearla_lo_dice_con_la_salida(tmp_path):
    with pytest.raises(SelloError, match="tsa-interna-crear"):
        tsa_interna.construir_sellador(tmp_path)


def test_el_certificado_declara_que_sirve_para_sellar(tmp_path):
    """Sin extendedKeyUsage=timeStamping crítico, un verificador estricto no
    acepta el token como sello sino como una firma cualquiera."""
    from asn1crypto import x509

    tsa_interna.crear(tmp_path, nombre="Sello de prueba")
    cert = x509.Certificate.load(
        (tmp_path / tsa_interna.DIRECTORIO / tsa_interna.ARCHIVO_CERT).read_bytes()
    )
    assert list(cert.extended_key_usage_value.native) == ["time_stamping"]
    assert (cert.subject.native or {})["common_name"] == "Sello de prueba"


def test_el_texto_del_sello_es_configurable(tmp_path):
    tsa_interna.crear(tmp_path, nombre="Sello interno ACME", organizacion="ACME S.A.")
    info = tsa_interna.informacion(tmp_path)
    assert info["titular"] == "Sello interno ACME"
    assert info["organizacion"] == "ACME S.A."


def test_no_la_regenera_sin_pedirlo(tmp_path):
    primera = tsa_interna.crear(tmp_path, nombre="Uno")
    segunda = tsa_interna.crear(tmp_path, nombre="Dos")
    assert primera["creada_ahora"] is True
    assert segunda["creada_ahora"] is False
    assert tsa_interna.ajustes(tmp_path)["nombre"] == "Uno"


def test_la_llave_de_la_autoridad_no_queda_legible_por_otros(tmp_path):
    tsa_interna.crear(tmp_path)
    llave = tmp_path / tsa_interna.DIRECTORIO / tsa_interna.ARCHIVO_LLAVE
    assert (llave.stat().st_mode & 0o077) == 0


def test_el_sello_lleva_la_misma_hora_que_la_firma(
    tmp_path, pdf_prueba, p12_prueba, clave_p12
):
    """Era el motivo del pedido: sellar después deja la firma con una hora y el
    sello con otra. Sellando en el momento, hay una sola."""
    tsa_interna.crear(tmp_path, nombre="Sello de prueba")
    firmante, datos = certificados.cargar(p12_prueba, clave_p12)
    marca = reloj.resolver("manual", "2026-07-28 14:45:00", estado_dir=tmp_path)
    salida = tmp_path / "firmado.pdf"

    pdf_firma.firmar(
        pdf_prueba, firmante, datos, marca, salida=salida,
        timestamper=tsa_interna.construir_sellador(tmp_path, marca.momento),
    )

    from pyhanko.pdf_utils.reader import PdfFileReader

    tsa_interna._registrar_oid_sello()
    with open(salida, "rb") as fh:
        firma = PdfFileReader(fh).embedded_signatures[0]
        sellos = [
            a for a in (firma.signer_info["unsigned_attrs"] or [])
            if a["type"].native == "signature_time_stamp_token"
        ]
        assert sellos, "no se incrustó el sello de tiempo"
        contenido = sellos[0]["values"][0]["content"]
        info = contenido["encap_content_info"]["content"].parsed
        assert info["gen_time"].native == marca.momento.astimezone(
            info["gen_time"].native.tzinfo
        )


def test_el_sello_interno_no_se_reporta_como_oponible(
    tmp_path, pdf_prueba, p12_prueba, clave_p12
):
    """El documento lleva sello, pero el programa no puede afirmar que la hora
    sea oponible a un tercero: la emitió el propio equipo."""
    tsa_interna.crear(tmp_path)
    firmante, datos = certificados.cargar(p12_prueba, clave_p12)
    marca = reloj.resolver(estado_dir=tmp_path)
    resultado = pdf_firma.firmar(
        pdf_prueba, firmante, datos, marca, salida=tmp_path / "f.pdf",
        timestamper=tsa_interna.construir_sellador(tmp_path, marca.momento),
    )
    assert resultado["fecha"]["oponible"] is False
