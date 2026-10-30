"""
Firma CAdES de cualquier archivo: `.p7m` (adjunta) y `.p7s` (separada).

Es el equivalente de la opción "otros documentos" de FirmaEC. Sirve para XLSX,
ZIP, DWG, imágenes — lo que sea que no es PDF y por lo tanto no admite una firma
incrustada.

Dos formas:
    adjunta   El .p7m contiene el archivo original adentro. Cómodo: un solo
              archivo lleva todo, pero sólo lo abre quien tenga un lector CMS.
    separada  El .p7s lleva sólo la firma y viaja al lado del original. El
              archivo original se sigue abriendo con cualquier programa.
"""

from __future__ import annotations

from pathlib import Path

from . import ArchivoError, FirmaError
from .certificados import DatosCertificado
from .reloj import Marca

EXT_ADJUNTA = ".p7m"
EXT_SEPARADA = ".p7s"


def firmar_archivo(
    ruta: str | Path,
    firmante,
    datos: DatosCertificado,
    marca: Marca,
    *,
    salida: str | Path | None = None,
    separada: bool = False,
    timestamper=None,
) -> dict:
    """Firma cualquier archivo y devuelve el detalle de lo hecho."""
    entrada = Path(ruta)
    if not entrada.is_file():
        raise ArchivoError(f"No encuentro el archivo: {entrada}")

    extension = EXT_SEPARADA if separada else EXT_ADJUNTA
    destino = Path(salida) if salida else entrada.with_name(entrada.name + extension)
    if destino.resolve() == entrada.resolve():
        raise ArchivoError(
            "La salida no puede ser el mismo archivo de entrada: se perdería el "
            "original."
        )

    contenido = entrada.read_bytes()
    try:
        if hasattr(firmante, "sign_general_data"):
            firma = firmante.sign_general_data(
                contenido,
                "sha256",
                detached=separada,
                timestamp=marca.momento,
                timestamper=timestamper,
            )
        else:
            import asyncio
            from pyhanko.sign.signers.pdf_cms import PdfCMSSignedAttributes

            firma = asyncio.run(
                firmante.async_sign_general_data(
                    contenido,
                    "sha256",
                    detached=separada,
                    timestamper=timestamper,
                    signed_attr_settings=PdfCMSSignedAttributes(
                        signing_time=marca.momento
                    ),
                )
            )
    except Exception as exc:
        raise FirmaError(
            f"No pude firmar '{entrada.name}': {type(exc).__name__}: {exc}"
        ) from exc

    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(firma.dump())

    return {
        "entrada": str(entrada),
        "salida": str(destino),
        "separada": separada,
        "firmante": datos.titular,
        "documento": datos.documento,
        "autoridad": datos.autoridad,
        "sellada_por_tsa": timestamper is not None,
        "fecha": marca.a_dict(),
        "avisos": list(marca.avisos)
        + datos.avisos()
        + (
            [
                f"Es una firma separada: '{destino.name}' sólo sirve junto al "
                f"archivo original '{entrada.name}'. Hay que entregar los dos."
            ]
            if separada
            else []
        ),
    }


def extraer_contenido(ruta_p7m: str | Path, salida: str | Path | None = None) -> Path:
    """Saca el archivo original de un `.p7m` adjunto.

    No valida la firma: para eso está `verificar`. Son cosas distintas y
    conviene no dar a entender que extraer equivale a comprobar.
    """
    from asn1crypto import cms

    entrada = Path(ruta_p7m)
    if not entrada.is_file():
        raise ArchivoError(f"No encuentro el archivo: {entrada}")

    try:
        contenido = cms.ContentInfo.load(entrada.read_bytes())
        encapsulado = contenido["content"]["encap_content_info"]
        datos = encapsulado["content"].native
    except Exception as exc:
        raise ArchivoError(
            f"'{entrada.name}' no parece una firma CMS válida."
        ) from exc

    if datos is None:
        raise ArchivoError(
            f"'{entrada.name}' es una firma separada: no lleva el archivo "
            f"adentro, así que no hay nada que extraer."
        )

    destino = Path(salida) if salida else entrada.with_suffix("")
    if destino.resolve() == entrada.resolve():
        destino = entrada.with_name(f"{entrada.stem}_extraido")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    return destino
