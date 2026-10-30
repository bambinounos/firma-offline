"""
Cifrado para un destinatario concreto (CMS EnvelopedData).

Es el "encriptar" que tiene sentido en este mundo: se cifra con el certificado
público de quien va a recibir el archivo, y solamente esa persona puede abrirlo
con su `.p12`. No hay contraseña que compartir por otro canal ni que se pueda
filtrar en un chat.

Cómo se usa en la práctica:
    1. El que recibe te manda su certificado público (`exportar-certificado`),
       o lo sacas de un PDF que él haya firmado.
    2. Tú ciframos el archivo para ese certificado.
    3. Él lo abre con su `.p12`.

Todo local, sin red.
"""

from __future__ import annotations

from pathlib import Path

from . import ArchivoError, CifradoError

EXTENSION = ".p7e"


def _a_cryptography(cert_asn1):
    """Traduce un certificado de asn1crypto al objeto que espera cryptography."""
    from cryptography import x509 as cx509

    return cx509.load_der_x509_certificate(cert_asn1.dump())


def cifrar(
    ruta: str | Path,
    destinatarios: list,
    salida: str | Path | None = None,
) -> dict:
    """Cifra un archivo para uno o varios destinatarios.

    Cada destinatario es un certificado público. Cualquiera de ellos puede
    descifrar con su propia llave; ninguno necesita la de los demás.
    """
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.hazmat.primitives.serialization import pkcs7

    entrada = Path(ruta)
    if not entrada.is_file():
        raise ArchivoError(f"No encuentro el archivo: {entrada}")
    if not destinatarios:
        raise CifradoError(
            "Hace falta al menos un destinatario: pásame su certificado "
            "público con --para archivo.cer"
        )

    destino = Path(salida) if salida else entrada.with_name(entrada.name + EXTENSION)
    if destino.resolve() == entrada.resolve():
        raise ArchivoError(
            "La salida no puede ser el mismo archivo de entrada: se perdería el "
            "original."
        )

    constructor = pkcs7.PKCS7EnvelopeBuilder().set_data(entrada.read_bytes())
    nombres = []
    for cert in destinatarios:
        try:
            cx = _a_cryptography(cert)
            constructor = constructor.add_recipient(cx)
            nombres.append(_nombre_de(cert))
        except Exception as exc:
            raise CifradoError(
                f"No pude usar el certificado de '{_nombre_de(cert)}' como "
                f"destinatario: {type(exc).__name__}. Puede que su llave no "
                f"sirva para cifrar (algunos certificados sólo firman)."
            ) from exc

    try:
        sobre = constructor.encrypt(Encoding.DER, [])
    except Exception as exc:
        raise CifradoError(f"Falló el cifrado: {type(exc).__name__}: {exc}") from exc

    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(sobre)

    return {
        "entrada": str(entrada),
        "salida": str(destino),
        "destinatarios": nombres,
        "avisos": [
            "Sólo quien tenga el .p12 correspondiente puede abrirlo. Si pierde "
            "ese certificado, el archivo no se recupera: no hay contraseña "
            "maestra."
        ],
    }


def descifrar(
    ruta_cifrada: str | Path,
    ruta_p12: str | Path,
    clave: str | None,
    salida: str | Path | None = None,
) -> dict:
    """Abre un archivo cifrado usando el `.p12` del destinatario."""
    from cryptography.hazmat.primitives.serialization import pkcs7

    from .certificados import cargar_para_descifrar

    entrada = Path(ruta_cifrada)
    if not entrada.is_file():
        raise ArchivoError(f"No encuentro el archivo cifrado: {entrada}")

    # Elige explícitamente el par de CIFRADO. En los .p12 ecuatorianos conviven
    # dos certificados y usar el de firma para descifrar no funciona.
    cert, llave = cargar_para_descifrar(ruta_p12, clave)


    try:
        contenido = pkcs7.pkcs7_decrypt_der(entrada.read_bytes(), cert, llave, [])
    except Exception as exc:
        raise CifradoError(
            f"No pude descifrar '{entrada.name}' con este certificado. Lo más "
            f"probable es que el archivo se haya cifrado para otro "
            f"destinatario. (detalle: {type(exc).__name__})"
        ) from exc

    destino = Path(salida) if salida else _quitar_extension(entrada)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return {"entrada": str(entrada), "salida": str(destino)}


def _quitar_extension(ruta: Path) -> Path:
    if ruta.suffix == EXTENSION:
        return ruta.with_suffix("")
    return ruta.with_name(f"{ruta.stem}_descifrado{ruta.suffix}")


def _nombre_de(cert) -> str:
    try:
        nativo = cert.subject.native or {}
        return str(nativo.get("common_name") or nativo.get("organization_name") or "?")
    except Exception:
        return "?"


def certificado_de_pdf_firmado(ruta_pdf: str | Path, destino: str | Path) -> Path:
    """Saca el certificado público del que firmó un PDF.

    Sirve para responderle cifrado a alguien que te mandó un documento firmado,
    sin tener que pedirle el certificado aparte.
    """
    from pyhanko.pdf_utils.reader import PdfFileReader

    ruta = Path(ruta_pdf)
    if not ruta.is_file():
        raise ArchivoError(f"No encuentro el PDF: {ruta}")

    with open(ruta, "rb") as fh:
        firmas = PdfFileReader(fh, strict=False).embedded_signatures
        if not firmas:
            raise ArchivoError(f"'{ruta.name}' no tiene ninguna firma.")
        cert = firmas[0].signer_cert

    salida = Path(destino)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_bytes(cert.dump())
    return salida
