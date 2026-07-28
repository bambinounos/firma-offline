"""Utilidades compartidas por los tests: un .p12 y un PDF de juguete.

Todo se genera al vuelo. El repositorio nunca contiene material criptográfico
real, ni siquiera de pruebas.
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(scope="session")
def clave_p12() -> str:
    return "prueba123"


@pytest.fixture(scope="session")
def p12_prueba(tmp_path_factory, clave_p12) -> Path:
    """Genera un .p12 autofirmado imitando un certificado de persona natural.

    Incluye el `serialNumber` en el sujeto porque ahí es donde las CA
    ecuatorianas ponen la cédula o el RUC.
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID

    llave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    sujeto = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "OPERADOR DE PRUEBA"),
            x509.NameAttribute(NameOID.SERIAL_NUMBER, "0102030405"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "EMPRESA DE PRUEBA S.A."),
            x509.NameAttribute(NameOID.COUNTRY_NAME, "EC"),
        ]
    )
    emisor = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "CA DE PRUEBA firma-offline")]
    )
    ahora = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(sujeto)
        .issuer_name(emisor)
        .public_key(llave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(ahora - datetime.timedelta(days=1))
        .not_valid_after(ahora + datetime.timedelta(days=365))
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=True,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .sign(llave, hashes.SHA256())
    )

    destino = tmp_path_factory.mktemp("cert") / "prueba.p12"
    destino.write_bytes(
        pkcs12.serialize_key_and_certificates(
            name=b"prueba",
            key=llave,
            cert=cert,
            cas=None,
            encryption_algorithm=serialization.BestAvailableEncryption(
                clave_p12.encode()
            ),
        )
    )
    return destino


def construir_pdf(texto: str = "Documento de prueba firma-offline", paginas: int = 1) -> bytes:
    """Arma un PDF válido con su tabla xref, sin depender de otra librería.

    pyHanko exige un xref correcto para hacer actualización incremental, así que
    no alcanza con concatenar objetos: hay que calcular los desplazamientos.
    """
    flujo = f"BT /F1 12 Tf 72 760 Td ({texto}) Tj ET".encode("latin-1")

    objetos: list[bytes] = []
    refs_paginas = " ".join(f"{4 + i * 2} 0 R" for i in range(paginas))
    objetos.append(b"<</Type/Catalog/Pages 2 0 R>>")
    objetos.append(
        f"<</Type/Pages/Kids[{refs_paginas}]/Count {paginas}>>".encode("latin-1")
    )
    objetos.append(b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
    for i in range(paginas):
        num_contenido = 5 + i * 2
        objetos.append(
            f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]"
            f"/Resources<</Font<</F1 3 0 R>>>>/Contents {num_contenido} 0 R>>".encode(
                "latin-1"
            )
        )
        objetos.append(
            b"<</Length %d>>stream\n" % len(flujo) + flujo + b"\nendstream"
        )

    salida = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    desplazamientos: list[int] = []
    for numero, cuerpo in enumerate(objetos, start=1):
        desplazamientos.append(len(salida))
        salida += f"{numero} 0 obj\n".encode("latin-1") + cuerpo + b"\nendobj\n"

    inicio_xref = len(salida)
    total = len(objetos) + 1
    salida += f"xref\n0 {total}\n".encode("latin-1")
    salida += b"0000000000 65535 f \n"
    for desplazamiento in desplazamientos:
        salida += f"{desplazamiento:010d} 00000 n \n".encode("latin-1")
    salida += f"trailer\n<</Size {total}/Root 1 0 R>>\nstartxref\n{inicio_xref}\n%%EOF\n".encode(
        "latin-1"
    )
    return bytes(salida)


@pytest.fixture
def pdf_prueba(tmp_path) -> Path:
    """PDF válido de una página A4."""
    ruta = tmp_path / "documento.pdf"
    ruta.write_bytes(construir_pdf())
    return ruta


@pytest.fixture
def pdf_tres_paginas(tmp_path) -> Path:
    ruta = tmp_path / "documento3.pdf"
    ruta.write_bytes(construir_pdf(paginas=3))
    return ruta
