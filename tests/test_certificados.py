"""Lectura del .p12 y de los datos del firmante."""

import pytest

from firma_offline import ArchivoError, CertificadoError, certificados


def test_lee_los_datos_del_titular(p12_prueba, clave_p12):
    datos = certificados.leer_datos(p12_prueba, clave_p12)
    assert datos.titular == "OPERADOR DE PRUEBA"
    assert datos.documento == "0102030405"
    assert datos.organizacion == "EMPRESA DE PRUEBA S.A."
    assert datos.vigente is True


def test_una_clave_equivocada_dice_que_es_la_clave(p12_prueba):
    """pyHanko sólo devuelve None ante una clave mala; sin diagnóstico propio
    el operador vería 'no trae clave privada' y buscaría el problema donde no
    está."""
    with pytest.raises(CertificadoError, match="clave es incorrecta"):
        certificados.leer_datos(p12_prueba, "esta-no-es")


def test_un_certificado_publico_no_sirve_para_firmar(tmp_path, p12_prueba, clave_p12):
    """Un .cer no tiene clave privada: el mensaje debe decir eso, no otra cosa."""
    from cryptography.hazmat.primitives.serialization import BestAvailableEncryption

    _, cert = certificados.cargar(p12_prueba, clave_p12)
    solo_cert = tmp_path / "solo_publico.p12"
    from cryptography.hazmat.primitives.serialization.pkcs12 import (
        serialize_key_and_certificates,
    )
    from cryptography import x509 as cx509

    publico = cx509.load_der_x509_certificate(
        certificados.cargar(p12_prueba, clave_p12)[0].signing_cert.dump()
    )
    solo_cert.write_bytes(
        serialize_key_and_certificates(
            name=b"solo", key=None, cert=None, cas=[publico],
            encryption_algorithm=BestAvailableEncryption(b"x"),
        )
    )
    with pytest.raises(CertificadoError, match="clave privada"):
        certificados.leer_datos(solo_cert, "x")


def test_un_p12_inexistente_lo_dice_claro(tmp_path):
    with pytest.raises(ArchivoError, match="No encuentro"):
        certificados.leer_datos(tmp_path / "fantasma.p12", "x")


@pytest.mark.parametrize(
    "emisor,esperado",
    [
        ("BANCO CENTRAL DEL ECUADOR", "Banco Central del Ecuador"),
        ("AC SECURITY DATA S.A. 2", "Security Data"),
        ("UANATACA CA2", "Uanataca"),
        ("CONSEJO DE LA JUDICATURA", "Consejo de la Judicatura"),
        ("ANF AC ECUADOR", "ANF AC Ecuador"),
        ("CA DE PRUEBA firma-offline", "desconocida"),
    ],
)
def test_reconoce_las_autoridades_ecuatorianas(emisor, esperado):
    assert certificados.identificar_autoridad(emisor) == esperado


def test_avisa_cuando_no_reconoce_la_autoridad(p12_prueba, clave_p12):
    datos = certificados.leer_datos(p12_prueba, clave_p12)
    assert datos.autoridad_reconocida is False
    assert any("autoridad emisora" in a for a in datos.avisos())


def test_exporta_el_certificado_publico_sin_la_clave_privada(
    tmp_path, p12_prueba, clave_p12
):
    from asn1crypto import x509

    destino = certificados.exportar_publico(
        p12_prueba, clave_p12, tmp_path / "publico.cer"
    )
    crudo = destino.read_bytes()
    assert x509.Certificate.load(crudo).subject.native["common_name"] == (
        "OPERADOR DE PRUEBA"
    )
    # el .p12 lleva la llave privada; el .cer exportado no debe pesar lo mismo
    assert len(crudo) < p12_prueba.stat().st_size


def test_carga_un_certificado_publico_exportado(tmp_path, p12_prueba, clave_p12):
    destino = certificados.exportar_publico(
        p12_prueba, clave_p12, tmp_path / "publico.cer"
    )
    cert = certificados.cargar_publico(destino)
    assert cert.subject.native["serial_number"] == "0102030405"


def test_un_archivo_que_no_es_certificado_lo_dice(tmp_path):
    basura = tmp_path / "basura.cer"
    basura.write_bytes(b"esto no es un certificado")
    with pytest.raises(CertificadoError, match="X.509"):
        certificados.cargar_publico(basura)
