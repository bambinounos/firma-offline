"""
Verificación de firmas, sin salir a la red.

Dos cosas distintas que conviene no mezclar:

1. **Integridad**: ¿los bytes que se firmaron son los que están en el archivo?
   Eso se comprueba con matemática pura y funciona perfecto sin internet.
2. **Confianza**: ¿el certificado lo emitió una autoridad reconocida y seguía
   vigente, sin estar revocado? Para lo último hace falta una CRL, que es
   información con fecha.

El informe siempre dice con qué información validó y de cuándo es. Decir
"válido" a secas cuando la lista de revocación es de hace tres meses sería
prometer más de lo que se comprobó.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import ArchivoError
from .certificados import datos_desde_certificado, identificar_autoridad


def _separar_por_tipo(certificados: list) -> tuple[list, list]:
    """Autofirmados van como raíz de confianza; el resto, como intermedios."""
    raices, intermedios = [], []
    for cert in certificados:
        if cert.subject == cert.issuer:
            raices.append(cert)
        else:
            intermedios.append(cert)
    return raices, intermedios


def verificar_pdf(
    ruta_pdf: str | Path,
    dir_raices: str | Path | None = None,
    dir_crls: str | Path | None = None,
) -> dict:
    """Revisa todas las firmas de un PDF y devuelve un informe por firma."""
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature

    from . import confianza

    ruta = Path(ruta_pdf)
    if not ruta.is_file():
        raise ArchivoError(f"No encuentro el PDF: {ruta}")

    certificados = confianza.cargar_raices(dir_raices) if dir_raices else []
    raices, intermedios = _separar_por_tipo(certificados)
    crls = confianza.cargar_crls(dir_crls) if dir_crls else []
    antiguedad = confianza.antiguedad_crls(dir_crls) if dir_crls else {"total": 0}

    firmas: list[dict] = []
    with open(ruta, "rb") as fh:
        lector = PdfFileReader(fh, strict=False)
        incrustadas = lector.embedded_signatures
        for firma in incrustadas:
            firmas.append(
                _informe_firma(
                    firma, validate_pdf_signature, raices, intermedios, crls
                )
            )

    return {
        "archivo": str(ruta),
        "firmas": firmas,
        "total_firmas": len(firmas),
        "confianza": {
            "autoridades_cargadas": len(certificados),
            "raices": len(raices),
            "intermedios": len(intermedios),
            "crls": antiguedad,
        },
        "advertencias": _advertencias_globales(firmas, certificados, antiguedad),
    }


#: Usos de llave con los que un certificado está habilitado para firmar.
USOS_DE_FIRMA = {"digital_signature", "non_repudiation"}


def _politica_uso_de_llave():
    """No se exige un uso de llave concreto; se informa aparte.

    Motivo medido: los certificados de persona natural del Banco Central del
    Ecuador declaran únicamente `key_encipherment`. Con la política estricta que
    trae pyHanko por defecto, TODAS las firmas hechas con esos certificados —
    incluidas las del propio FirmaEC— se rechazan. Rechazarlas sin explicación
    sería inútil, y aceptarlas en silencio sería engañoso: se valida el resto y
    se avisa del asunto en el informe.
    """
    from pyhanko.sign.validation.settings import KeyUsageConstraints

    # extd_key_usage=None desactiva la comprobación; con un conjunto vacío
    # pyHanko igual exige que la extensión exista, y estos certificados no la
    # traen.
    return KeyUsageConstraints(
        key_usage=set(),
        extd_key_usage=None,
        explicit_extd_key_usage_required=False,
    )


def _usos_de_llave(cert) -> list[str]:
    try:
        usos = cert.key_usage_value
        return sorted(usos.native) if usos else []
    except Exception:
        return []


def _informe_firma(firma, validar, raices, intermedios, crls) -> dict:
    from pyhanko_certvalidator import ValidationContext

    contexto = ValidationContext(
        trust_roots=raices or None,
        other_certs=intermedios or None,
        crls=crls or None,
        allow_fetching=False,
        revocation_mode="soft-fail",
    )

    informe: dict = {"campo": firma.field_name}
    try:
        datos = datos_desde_certificado(firma.signer_cert)
        informe["firmante"] = datos.titular
        informe["documento"] = datos.documento
        informe["autoridad"] = identificar_autoridad(datos.emisor)
    except Exception:
        informe["firmante"] = "(no pude leer el certificado)"

    informe["fecha_declarada"] = _fecha_firma(firma)
    informe["subfiltro"] = str(firma.sig_object.get("/SubFilter") or "")
    informe["usos_de_llave"] = _usos_de_llave(firma.signer_cert)
    informe["llave_habilitada_para_firmar"] = bool(
        set(informe["usos_de_llave"]) & USOS_DE_FIRMA
    )

    try:
        estado = validar(
            firma,
            signer_validation_context=contexto,
            key_usage_settings=_politica_uso_de_llave(),
        )
        informe.update(
            {
                "integridad": bool(estado.intact),
                "bytes_coinciden": bool(estado.valid),
                "cubre_todo_el_documento": bool(
                    getattr(estado, "coverage", None)
                    and estado.coverage.name == "ENTIRE_FILE"
                ),
                "cadena_confiable": bool(estado.trusted),
                "resumen": estado.summary(),
            }
        )
    except Exception as exc:
        informe["error"] = (
            f"No pude completar la validación: {type(exc).__name__}: {exc}"
        )
    return informe


def _fecha_firma(firma) -> str | None:
    """Fecha que declaran los atributos firmados del CMS."""
    try:
        for attr in firma.signer_info["signed_attrs"]:
            if attr["type"].native == "signing_time":
                return attr["values"][0].native.isoformat()
    except Exception:
        pass
    return None


def _advertencias_globales(firmas, certificados, antiguedad) -> list[str]:
    avisos: list[str] = []
    if not firmas:
        avisos.append("El archivo no tiene ninguna firma electrónica.")
        return avisos
    if not certificados:
        avisos.append(
            "No hay certificados de autoridades cargados, así que sólo pude "
            "comprobar la integridad, no de quién viene la firma. Corre "
            "`confianza-actualizar` para poblar el almacén."
        )
    if antiguedad.get("total"):
        avisos.append(
            f"La revocación se comprobó con {antiguedad['total']} lista(s) "
            f"guardada(s), la más reciente del "
            f"{str(antiguedad['mas_reciente'])[:10]}. Si el certificado se "
            f"revocó después de esa fecha, acá no aparece."
        )
    else:
        avisos.append(
            "No hay listas de revocación guardadas: no se pudo comprobar si el "
            "certificado fue revocado. Es lo esperable sin internet."
        )
    for firma in firmas:
        if firma.get("llave_habilitada_para_firmar") is False and firma.get(
            "usos_de_llave"
        ):
            avisos.append(
                f"El certificado de «{firma.get('firmante', '?')}» declara como uso "
                f"de llave sólo {', '.join(firma['usos_de_llave'])}, sin "
                f"'digital_signature' ni 'non_repudiation'. Es lo habitual en los "
                f"certificados de persona natural del Banco Central del Ecuador y "
                f"tanto FirmaEC como el portal los aceptan, pero un validador que "
                f"aplique la norma al pie de la letra rechazaría esta firma."
            )
        if firma.get("integridad") is False:
            avisos.append(
                f"La firma '{firma['campo']}' NO cierra: el documento cambió "
                f"después de firmarse."
            )
        elif firma.get("cubre_todo_el_documento") is False:
            avisos.append(
                f"La firma '{firma['campo']}' no cubre todo el archivo; hay "
                f"contenido agregado después. Puede ser legítimo (otra firma o "
                f"un sello de tiempo) o no."
            )
    return avisos


def _sin_contenido_incrustado(firmado):
    """Copia de la estructura CMS sin el contenido adentro."""
    from asn1crypto import cms

    copia = cms.ContentInfo.load(
        cms.ContentInfo(
            {"content_type": "signed_data", "content": firmado}
        ).dump()
    )["content"]
    del copia["encap_content_info"]["content"]
    return copia


def verificar_p7m(
    ruta_p7m: str | Path,
    ruta_original: str | Path | None = None,
    dir_raices: str | Path | None = None,
) -> dict:
    """Verifica una firma CAdES sobre un archivo cualquiera.

    Si la firma es separada (`.p7s`) hace falta pasar el archivo original.
    """
    from asn1crypto import cms
    from pyhanko.sign import validation as _pyhanko_val

    from . import confianza

    ruta = Path(ruta_p7m)
    if not ruta.is_file():
        raise ArchivoError(f"No encuentro el archivo firmado: {ruta}")

    contenido = cms.ContentInfo.load(ruta.read_bytes())
    firmado = contenido["content"]
    incrustado = firmado["encap_content_info"]["content"].native

    if ruta_original:
        datos, adjunta = Path(ruta_original).read_bytes(), False
    elif incrustado:
        datos, adjunta = incrustado, True
    else:
        raise ArchivoError(
            f"'{ruta.name}' es una firma separada: pásame también el archivo "
            f"original para poder comprobarla."
        )

    certificados = confianza.cargar_raices(dir_raices) if dir_raices else []
    raices, intermedios = _separar_por_tipo(certificados)

    from pyhanko_certvalidator import ValidationContext

    contexto = ValidationContext(
        trust_roots=raices or None,
        other_certs=intermedios or None,
        allow_fetching=False,
        revocation_mode="soft-fail",
    )

    if adjunta:
        # El validador de firmas separadas se niega a trabajar si encuentra el
        # contenido incrustado, así que se le entrega la misma estructura con
        # ese campo quitado. Los bytes ya se extrajeron y se validan igual: lo
        # que se saca es la copia del contenido, no nada de la firma.
        firmado = _sin_contenido_incrustado(firmado)

    if hasattr(_pyhanko_val, "validate_detached_cms"):
        estado = _pyhanko_val.validate_detached_cms(
            datos,
            firmado,
            signer_validation_context=contexto,
            key_usage_settings=_politica_uso_de_llave(),
        )
    else:
        import asyncio

        estado = asyncio.run(
            _pyhanko_val.async_validate_detached_cms(
                datos,
                firmado,
                signer_validation_context=contexto,
                key_usage_settings=_politica_uso_de_llave(),
            )
        )

    informe = {
        "archivo": str(ruta),
        "integridad": bool(estado.intact),
        "bytes_coinciden": bool(estado.valid),
        "cadena_confiable": bool(estado.trusted),
        "resumen": estado.summary(),
        "verificado_el": datetime.now(timezone.utc).isoformat(),
    }
    try:
        firmante = datos_desde_certificado(estado.signing_cert)
        informe["firmante"] = firmante.titular
        informe["documento"] = firmante.documento
        informe["autoridad"] = firmante.autoridad
    except Exception:
        pass
    return informe
