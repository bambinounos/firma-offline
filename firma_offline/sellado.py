"""
Cola de sellado diferido.

Es la respuesta al problema de fondo: sin internet puedes firmar, pero no puedes
probar CUÁNDO firmaste. Entonces se firma igual, se anota el documento en una
cola, y cuando vuelve la red se le agrega el sello de tiempo por actualización
incremental — sin volver a firmar, sin volver a pedir la clave del .p12 y sin
invalidar la firma que ya tiene.

El sello se agrega como *document timestamp*, que es una firma aparte hecha por
la autoridad de tiempo sobre el documento entero. Por eso puede aplicarse
después: no toca los bytes ya firmados, se anexa al final.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import ArchivoError, SelloError

ARCHIVO_COLA = "sellos_pendientes.json"

#: Autoridad de sellado por defecto. Es la misma que trae configurada la
#: librería oficial de FirmaEC, así que no se introduce una dependencia nueva.
TSA_DEFECTO = "https://freetsa.org/tsr"


def _ruta_cola(estado_dir: str | Path) -> Path:
    return Path(estado_dir) / ARCHIVO_COLA


def leer_cola(estado_dir: str | Path) -> list[dict]:
    ruta = _ruta_cola(estado_dir)
    if not ruta.is_file():
        return []
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datos if isinstance(datos, list) else []
    except (ValueError, OSError):
        return []


def _guardar_cola(estado_dir: str | Path, cola: list[dict]) -> None:
    ruta = _ruta_cola(estado_dir)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(
        json.dumps(cola, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )


def anotar_pendiente(estado_dir: str | Path, resultado: dict) -> None:
    """Registra una firma que quedó sin sello de tiempo.

    Tolerante a fallos a propósito: que no se pueda escribir la cola no puede
    tumbar una firma que ya salió bien.
    """
    try:
        if resultado.get("error") or resultado.get("sellada_por_tsa"):
            return
        if (resultado.get("fecha") or {}).get("oponible"):
            return
        salida = resultado.get("salida")
        if not salida:
            return

        cola = leer_cola(estado_dir)
        cola = [item for item in cola if item.get("archivo") != salida]
        cola.append(
            {
                "archivo": salida,
                "campo": resultado.get("campo"),
                "firmante": resultado.get("firmante"),
                "firmado_el": (resultado.get("fecha") or {}).get("momento"),
                "modo_fecha": (resultado.get("fecha") or {}).get("modo"),
                "anotado_el": datetime.now().astimezone().isoformat(),
            }
        )
        _guardar_cola(estado_dir, cola)
    except Exception:
        pass


def quitar_de_cola(estado_dir: str | Path, archivo: str) -> None:
    cola = [i for i in leer_cola(estado_dir) if i.get("archivo") != archivo]
    _guardar_cola(estado_dir, cola)


def sellar(
    ruta_pdf: str | Path,
    url_tsa: str = TSA_DEFECTO,
    salida: str | Path | None = None,
    md_algorithm: str = "sha256",
) -> dict:
    """Agrega un sello de tiempo a un PDF ya firmado.

    Si no se indica `salida`, el sello se anexa al mismo archivo. Es seguro:
    la actualización incremental sólo agrega bytes al final, no reescribe lo
    anterior.
    """
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign.signers import PdfTimeStamper
    from pyhanko.sign.timestamps import HTTPTimeStamper

    entrada = Path(ruta_pdf)
    if not entrada.is_file():
        raise ArchivoError(f"No encuentro el PDF: {entrada}")

    sellador = PdfTimeStamper(HTTPTimeStamper(url_tsa))
    destino = Path(salida) if salida else entrada
    en_sitio = destino.resolve() == entrada.resolve()

    try:
        if en_sitio:
            with open(entrada, "r+b") as fh:
                escritor = IncrementalPdfFileWriter(fh)
                sellador.timestamp_pdf(escritor, md_algorithm, in_place=True)
        else:
            destino.parent.mkdir(parents=True, exist_ok=True)
            with open(entrada, "rb") as fh_in, open(destino, "wb") as fh_out:
                escritor = IncrementalPdfFileWriter(fh_in)
                sellador.timestamp_pdf(escritor, md_algorithm, output=fh_out)
    except Exception as exc:
        raise SelloError(_mensaje_error_sello(exc, url_tsa)) from exc

    return {
        "archivo": str(destino),
        "tsa": url_tsa,
        "sellado_el": datetime.now().astimezone().isoformat(),
    }


def _mensaje_error_sello(exc: Exception, url: str) -> str:
    texto = str(exc)
    bajo = texto.lower()
    if any(p in bajo for p in ("name or service", "resolve", "connection", "timed out",
                               "unreachable", "temporary failure")):
        return (
            f"No pude contactar la autoridad de sellado ({url}). Es normal si no "
            f"hay internet: el documento sigue firmado y sigue en la cola. Vuelve "
            f"a intentar con `sellar --pendientes` cuando haya red."
        )
    if "no signature" in bajo or "not signed" in bajo:
        return "Este PDF no tiene ninguna firma, así que no hay nada que sellar."
    return f"Falló el sellado con {url}: {type(exc).__name__}: {texto}"


def sellar_pendientes(
    estado_dir: str | Path,
    url_tsa: str = TSA_DEFECTO,
    limite: int | None = None,
) -> list[dict]:
    """Recorre la cola y sella lo que pueda.

    Un fallo no aborta el resto: si la TSA responde a medias, se sella lo que se
    pueda y lo demás queda en la cola para la próxima.
    """
    cola = leer_cola(estado_dir)
    if limite:
        cola = cola[:limite]

    resultados: list[dict] = []
    for item in cola:
        archivo = item.get("archivo")
        if not archivo or not Path(archivo).is_file():
            quitar_de_cola(estado_dir, archivo)
            resultados.append(
                {
                    "archivo": archivo,
                    "error": "El archivo ya no está en esa ruta; lo saco de la cola.",
                }
            )
            continue
        try:
            resultado = sellar(archivo, url_tsa=url_tsa)
            quitar_de_cola(estado_dir, archivo)
            resultado["firmante"] = item.get("firmante")
            resultados.append(resultado)
        except SelloError as exc:
            resultados.append({"archivo": archivo, "error": str(exc)})
    return resultados
