"""Firma de archivos que no son PDF, y cifrado para un destinatario."""

import pytest

from firma_offline import ArchivoError, CifradoError
from firma_offline import certificados, cifrado, p7m, reloj, verificacion


@pytest.fixture
def firmante_y_datos(p12_prueba, clave_p12):
    return certificados.cargar(p12_prueba, clave_p12)


@pytest.fixture
def planilla(tmp_path):
    ruta = tmp_path / "planilla.xlsx"
    ruta.write_bytes(b"PK\x03\x04contenido de prueba de una planilla")
    return ruta


# --- .p7m ----------------------------------------------------------------


def test_firma_adjunta_lleva_el_archivo_adentro(tmp_path, planilla, firmante_y_datos):
    firmante, datos = firmante_y_datos
    resultado = p7m.firmar_archivo(
        planilla, firmante, datos, reloj.resolver(estado_dir=tmp_path)
    )
    salida = tmp_path / "planilla.xlsx.p7m"
    assert salida.is_file()
    assert resultado["separada"] is False

    recuperado = p7m.extraer_contenido(salida, tmp_path / "recuperado.xlsx")
    assert recuperado.read_bytes() == planilla.read_bytes()


def test_firma_separada_no_lleva_el_archivo(tmp_path, planilla, firmante_y_datos):
    firmante, datos = firmante_y_datos
    resultado = p7m.firmar_archivo(
        planilla, firmante, datos, reloj.resolver(estado_dir=tmp_path), separada=True
    )
    salida = tmp_path / "planilla.xlsx.p7s"
    assert salida.is_file()
    assert salida.stat().st_size < planilla.stat().st_size + 4000
    assert any("junto al archivo original" in a for a in resultado["avisos"])

    with pytest.raises(ArchivoError, match="firma separada"):
        p7m.extraer_contenido(salida)


def test_la_firma_adjunta_se_verifica(tmp_path, planilla, firmante_y_datos):
    firmante, datos = firmante_y_datos
    p7m.firmar_archivo(planilla, firmante, datos, reloj.resolver(estado_dir=tmp_path))
    informe = verificacion.verificar_p7m(tmp_path / "planilla.xlsx.p7m")
    assert informe["integridad"] is True


def test_la_firma_separada_se_verifica_con_el_original(
    tmp_path, planilla, firmante_y_datos
):
    firmante, datos = firmante_y_datos
    p7m.firmar_archivo(
        planilla, firmante, datos, reloj.resolver(estado_dir=tmp_path), separada=True
    )
    informe = verificacion.verificar_p7m(
        tmp_path / "planilla.xlsx.p7s", ruta_original=planilla
    )
    assert informe["integridad"] is True


def test_si_el_original_cambio_la_firma_separada_no_cierra(
    tmp_path, planilla, firmante_y_datos
):
    firmante, datos = firmante_y_datos
    p7m.firmar_archivo(
        planilla, firmante, datos, reloj.resolver(estado_dir=tmp_path), separada=True
    )
    planilla.write_bytes(b"PK\x03\x04contenido ALTERADO despues de firmar")
    informe = verificacion.verificar_p7m(
        tmp_path / "planilla.xlsx.p7s", ruta_original=planilla
    )
    assert informe["integridad"] is False


def test_la_fecha_declarada_tambien_vale_para_p7m(
    tmp_path, planilla, firmante_y_datos
):
    from asn1crypto import cms

    firmante, datos = firmante_y_datos
    marca = reloj.resolver("manual", "2026-07-28T09:15:00-05:00", estado_dir=tmp_path)
    p7m.firmar_archivo(planilla, firmante, datos, marca)

    contenido = cms.ContentInfo.load((tmp_path / "planilla.xlsx.p7m").read_bytes())
    firmado = contenido["content"]["signer_infos"][0]
    momentos = [
        a["values"][0].native
        for a in firmado["signed_attrs"]
        if a["type"].native == "signing_time"
    ]
    assert momentos and momentos[0] == marca.momento.astimezone(momentos[0].tzinfo)


def test_no_deja_pisar_el_original(tmp_path, planilla, firmante_y_datos):
    firmante, datos = firmante_y_datos
    with pytest.raises(ArchivoError, match="original"):
        p7m.firmar_archivo(
            planilla, firmante, datos, reloj.resolver(estado_dir=tmp_path),
            salida=planilla,
        )


# --- cifrado --------------------------------------------------------------


def test_cifrar_y_descifrar_devuelve_el_mismo_archivo(
    tmp_path, planilla, p12_prueba, clave_p12
):
    destino = certificados.exportar_publico(
        p12_prueba, clave_p12, tmp_path / "publico.cer"
    )
    cifrado.cifrar(planilla, [certificados.cargar_publico(destino)])
    cifrada = tmp_path / "planilla.xlsx.p7e"
    assert cifrada.is_file()
    assert b"planilla" not in cifrada.read_bytes()

    original = planilla.read_bytes()
    planilla.unlink()
    cifrado.descifrar(cifrada, p12_prueba, clave_p12, salida=tmp_path / "abierto.xlsx")
    assert (tmp_path / "abierto.xlsx").read_bytes() == original


def test_otro_certificado_no_puede_abrirlo(
    tmp_path, planilla, p12_prueba, clave_p12, tmp_path_factory
):
    """El punto entero del cifrado: que sólo el destinatario lo abra."""

    destino = certificados.exportar_publico(
        p12_prueba, clave_p12, tmp_path / "publico.cer"
    )
    cifrado.cifrar(planilla, [certificados.cargar_publico(destino)])

    ajeno = _generar_p12_ajeno(tmp_path)
    with pytest.raises(CifradoError, match="otro destinatario"):
        cifrado.descifrar(tmp_path / "planilla.xlsx.p7e", ajeno, "otra")


def test_sin_destinatarios_avisa(tmp_path, planilla):
    with pytest.raises(CifradoError, match="destinatario"):
        cifrado.cifrar(planilla, [])


def _generar_p12_ajeno(carpeta):
    import datetime

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID

    llave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "OTRA PERSONA")])
    ahora = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(nombre)
        .issuer_name(nombre)
        .public_key(llave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(ahora - datetime.timedelta(days=1))
        .not_valid_after(ahora + datetime.timedelta(days=30))
        .sign(llave, hashes.SHA256())
    )
    ruta = carpeta / "ajeno.p12"
    ruta.write_bytes(
        pkcs12.serialize_key_and_certificates(
            name=b"ajeno", key=llave, cert=cert, cas=None,
            encryption_algorithm=serialization.BestAvailableEncryption(b"otra"),
        )
    )
    return ruta
