"""
Firma PAdES de archivos PDF, sin red.

Usa pyHanko con el mismo subfiltro que la librería oficial: verifiqué en el
bytecode de `PadesBasic` que FirmaEC llama a iText con `CryptoStandard.CMS`, o
sea `/adbe.pkcs7.detached`, que es también el default de pyHanko. Así el archivo
que sale es del mismo tipo que el que produce el firmador del gobierno.

Cada firma se agrega por actualización incremental, de modo que un documento
puede llevar varias firmas encadenadas sin invalidar las anteriores.
"""

from __future__ import annotations

from pathlib import Path

from . import ArchivoError, FirmaError
from . import apariencia as ap
from .certificados import DatosCertificado
from .reloj import Marca

PREFIJO_CAMPO = "Firma"


def _firmador_con_fecha(momento):
    """Devuelve una subclase de PdfSigner que usa `momento` como hora de firma.

    pyHanko lee el reloj una sola vez, en `PdfSigningSession.system_time`, y de
    ahí salen TRES cosas: el atributo CMS `signing_time`, la entrada `/M` del
    diccionario de firma y la fecha del recuadro visible. Hay que intervenir ahí
    y no en cada una por separado — si se cambiara sólo una, el documento
    mostraría dos fechas distintas y cualquiera que lo revise lo notaría.
    """
    from pyhanko.sign import signers

    class FirmadorConFecha(signers.PdfSigner):
        def init_signing_session(self, pdf_out, existing_fields_only=False):
            sesion = super().init_signing_session(pdf_out, existing_fields_only)
            sesion.system_time = momento
            return sesion

    return FirmadorConFecha


def campos_existentes(ruta_pdf: str | Path) -> list[str]:
    """Nombres de los campos de firma que ya tiene el PDF."""
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign import fields

    with open(ruta_pdf, "rb") as fh:
        lector = PdfFileReader(fh)
        return [nombre for nombre, _, _ in fields.enumerate_sig_fields(lector)]


def _siguiente_campo(existentes: list[str]) -> str:
    usados = set(existentes)
    indice = 1
    while f"{PREFIJO_CAMPO}{indice}" in usados:
        indice += 1
    return f"{PREFIJO_CAMPO}{indice}"


def _ruta_salida(entrada: Path, salida: str | Path | None) -> Path:
    if salida:
        return Path(salida)
    return entrada.with_name(f"{entrada.stem}_firmado{entrada.suffix}")


def firmar(
    ruta_pdf: str | Path,
    firmante,
    datos: DatosCertificado,
    marca: Marca,
    *,
    salida: str | Path | None = None,
    pagina: int = 1,
    rect: tuple[int, int, int, int] = ap.RECT_DEFAULT,
    razon: str = ap.RAZON_DEFAULT,
    ubicacion: str = ap.UBICACION_DEFAULT,
    pie: str = ap.PIE_DEFAULT,
    extra_qr: str = "",
    validar_con: str = ap.URL_VALIDACION,
    visible: bool = True,
    posicion_qr: str = ap.POSICION_QR_DEFAULT,
    proporcion_qr: float = ap.PROPORCION_QR_DEFECTO,
    timestamper=None,
) -> dict:
    """Firma un PDF y devuelve el detalle de lo que hizo.

    `pagina` es 1-based; -1 es la última.
    `rect` va en puntos PDF con el origen abajo a la izquierda.
    """
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import fields, signers

    entrada = Path(ruta_pdf)
    if not entrada.is_file():
        raise ArchivoError(f"No encuentro el PDF: {entrada}")
    destino = _ruta_salida(entrada, salida)
    if destino.resolve() == entrada.resolve():
        raise ArchivoError(
            "La salida no puede ser el mismo archivo de entrada: se perdería el "
            "original. Indica otra ruta con -o."
        )

    try:
        previos = campos_existentes(entrada)
    except Exception as exc:
        # Los PDF con xref híbrida (los que genera Word) los abre PyMuPDF pero
        # no pyHanko. Se reescriben una vez y se reintenta.
        if _es_error_hybrid_xrefs(exc):
            temporal = _reparar_pdf(entrada)
            try:
                return firmar(
                    temporal,
                    firmante,
                    datos,
                    marca,
                    salida=destino,
                    pagina=pagina,
                    rect=rect,
                    razon=razon,
                    ubicacion=ubicacion,
                    pie=pie,
                    extra_qr=extra_qr,
                    validar_con=validar_con,
                    visible=visible,
                    posicion_qr=posicion_qr,
                    proporcion_qr=proporcion_qr,
                    timestamper=timestamper,
                )
            finally:
                temporal.unlink(missing_ok=True)
        # Leer el PDF ya puede fallar (archivo corrupto, no es un PDF). Se
        # traduce acá para que un lote no se caiga por un archivo malo.
        raise FirmaError(_mensaje_error_firma(exc, entrada, pagina)) from exc
    campo = _siguiente_campo(previos)

    payload = ap.construir_payload_qr(
        firmante=datos.titular,
        razon=razon,
        ubicacion=ubicacion,
        fecha=ap.fecha_para_qr(marca.momento),
        extra=extra_qr,
        validar_con=validar_con,
    )

    legibilidad = None
    if visible:
        indice_pagina = pagina - 1 if pagina > 0 else pagina
        spec = fields.SigFieldSpec(
            sig_field_name=campo, on_page=indice_pagina, box=rect
        )
        lineas = ap.partir_nombre(datos.titular)
        # `lado_qr` es el tamaño FINAL, ya con la escala del recuadro; es el que
        # importa para saber si se va a poder escanear.
        lado_qr = ap.calcular_lado_qr(
            payload, rect, posicion_qr, proporcion_qr, len(lineas)
        )
        legibilidad = ap.evaluar_legibilidad_qr(payload, lado_qr)
        estilo = ap.estilo_qr(
            pie=pie,
            tamano_qr=ap.lado_qr_para(proporcion_qr),
            posicion_qr=posicion_qr,
        )
        params = ap.params_apariencia(datos.titular, payload, pie=pie)
    else:
        spec = fields.SigFieldSpec(sig_field_name=campo)
        estilo = None
        params = None

    meta = signers.PdfSignatureMetadata(
        field_name=campo,
        reason=razon,
        location=ubicacion,
        name=datos.titular,
    )
    pdf_signer = _firmador_con_fecha(marca.momento)(
        meta,
        signer=firmante,
        stamp_style=estilo,
        new_field_spec=spec,
        timestamper=timestamper,
    )

    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(entrada, "rb") as fh_in, open(destino, "wb") as fh_out:
            escritor = IncrementalPdfFileWriter(fh_in)
            pdf_signer.sign_pdf(
                escritor, output=fh_out, appearance_text_params=params
            )
    except Exception as exc:
        if destino.exists():
            destino.unlink(missing_ok=True)
        if _es_error_hybrid_xrefs(exc):
            temporal = _reparar_pdf(entrada)
            try:
                return firmar(
                    temporal,
                    firmante,
                    datos,
                    marca,
                    salida=destino,
                    pagina=pagina,
                    rect=rect,
                    razon=razon,
                    ubicacion=ubicacion,
                    pie=pie,
                    extra_qr=extra_qr,
                    validar_con=validar_con,
                    visible=visible,
                    posicion_qr=posicion_qr,
                    proporcion_qr=proporcion_qr,
                    timestamper=timestamper,
                )
            finally:
                temporal.unlink(missing_ok=True)
        raise FirmaError(_mensaje_error_firma(exc, entrada, pagina)) from exc

    return {
        "entrada": str(entrada),
        "salida": str(destino),
        "campo": campo,
        "firmas_previas": len(previos),
        "visible": visible,
        "pagina": pagina if visible else None,
        "rect": list(rect) if visible else None,
        "posicion_qr": posicion_qr if visible else None,
        "firmante": datos.titular,
        "documento": datos.documento,
        "autoridad": datos.autoridad,
        "razon": razon,
        "ubicacion": ubicacion,
        "qr": payload,
        "legibilidad_qr": legibilidad,
        "sellada_por_tsa": timestamper is not None,
        "fecha": marca.a_dict(),
        "avisos": (
            list(marca.avisos)
            + datos.avisos()
            + ([legibilidad["aviso"]] if legibilidad and legibilidad["aviso"] else [])
        ),
    }


def _mensaje_error_firma(exc: Exception, entrada: Path, pagina: int) -> str:
    """Traduce los fallos frecuentes a algo accionable."""
    texto = str(exc)
    bajo = texto.lower()
    if "page" in bajo and ("index" in bajo or "range" in bajo or "out of" in bajo):
        return (
            f"La página {pagina} no existe en '{entrada.name}'. Usa --pagina con un "
            f"número válido, o -1 para la última."
        )
    if "encrypt" in bajo or "password" in bajo:
        return (
            f"'{entrada.name}' está protegido con contraseña. Quítasela antes de "
            f"firmarlo."
        )
    if (
        "not a pdf" in bajo
        or "startxref" in bajo
        or "pdf header" in bajo
        or "xref" in bajo
    ):
        return f"'{entrada.name}' no parece un PDF válido."
    return f"No pude firmar '{entrada.name}': {type(exc).__name__}: {texto}"


def _es_error_hybrid_xrefs(exc: Exception) -> bool:
    """pyHanko rechaza por defecto los PDF con secciones híbridas de xref.

    Microsoft Word genera este tipo de PDF. La alternativa es reescribir el
    archivo con una biblioteca que sí los tolere (PyMuPDF) y volver a intentar
    la firma sobre la copia reparada.
    """
    return "hybrid cross-reference" in str(exc).lower()


def _reparar_pdf(ruta: Path) -> Path:
    """Reescribe un PDF con PyMuPDF para eliminar estructuras no soportadas."""
    import fitz

    temporal = ruta.with_name(f".{ruta.stem}_reparado{ruta.suffix}")
    with fitz.open(ruta) as doc:
        doc.save(temporal, garbage=4, deflate=True)
    return temporal


def firmar_lote(
    rutas: list[str | Path],
    firmante,
    datos: DatosCertificado,
    marca: Marca,
    *,
    directorio_salida: str | Path | None = None,
    **opciones,
) -> list[dict]:
    """Firma varios PDF con la misma posición y los mismos datos.

    Un archivo que falla no detiene a los demás: se anota el error y sigue. Al
    firmar veinte anexos, enterarte al final de cuál falló es más útil que
    quedarte a mitad de camino.
    """
    resultados: list[dict] = []
    for ruta in rutas:
        entrada = Path(ruta)
        salida = None
        if directorio_salida:
            salida = Path(directorio_salida) / f"{entrada.stem}_firmado{entrada.suffix}"
        try:
            resultados.append(
                firmar(entrada, firmante, datos, marca, salida=salida, **opciones)
            )
        except FirmaError as exc:
            resultados.append(
                {"entrada": str(entrada), "salida": None, "error": str(exc)}
            )
    return resultados


def listar_pdfs(directorio: str | Path, recursivo: bool = False) -> list[Path]:
    """PDFs de una carpeta, ordenados, salteando los que ya llevan `_firmado`."""
    base = Path(directorio)
    if not base.is_dir():
        raise ArchivoError(f"No es una carpeta: {base}")
    patron = "**/*.pdf" if recursivo else "*.pdf"
    return sorted(
        p
        for p in base.glob(patron)
        if p.is_file() and not p.stem.endswith("_firmado")
    )
