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
ARCHIVO_TSA = "tsa.json"

#: Autoridad de sellado de ejemplo, la misma que trae configurada la librería
#: oficial de FirmaEC. Sirve para probar, pero **no está acreditada en Ecuador**.
#:
#: Las autoridades acreditadas —Uanataca, Security Data, ANF— no publican un
#: endpoint abierto: su declaración de prácticas dice que el acceso va con
#: credenciales, y la dirección, el usuario y la clave se entregan al contratar
#: el paquete de sellos. Por eso el programa no trae ninguna cableada: se
#: configura una vez con `configurar_tsa()` y queda guardada.
TSA_EJEMPLO = "https://freetsa.org/tsr"
TSA_DEFECTO = TSA_EJEMPLO  # compatibilidad con el nombre anterior


def _ruta_tsa(estado_dir: str | Path) -> Path:
    return Path(estado_dir) / ARCHIVO_TSA


def configuracion_tsa(estado_dir: str | Path) -> dict:
    """Datos de la autoridad de sellado: variables de entorno o lo guardado.

    La clave nunca se guarda en disco. Puede venir por entorno
    (`FIRMA_TSA_CLAVE`) o escribirse en cada uso; es el mismo criterio que con
    la clave del certificado.
    """
    import os

    guardado = {}
    ruta = _ruta_tsa(estado_dir)
    if ruta.is_file():
        try:
            guardado = json.loads(ruta.read_text(encoding="utf-8")) or {}
        except (ValueError, OSError):
            guardado = {}

    return {
        "url": os.environ.get("FIRMA_TSA_URL") or guardado.get("url") or "",
        "usuario": os.environ.get("FIRMA_TSA_USUARIO") or guardado.get("usuario") or "",
        "clave": os.environ.get("FIRMA_TSA_CLAVE") or "",
    }


def configurar_tsa(estado_dir: str | Path, url: str, usuario: str = "") -> dict:
    """Guarda la dirección y el usuario de la autoridad de sellado.

    No guarda la clave: esa se pide cada vez o se inyecta por entorno.
    """
    ruta = _ruta_tsa(estado_dir)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    datos = {"url": (url or "").strip(), "usuario": (usuario or "").strip()}
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return datos


def validar_url_tsa(url: str) -> str:
    """Valida que la dirección de la TSA sea una URL HTTP(S) pública válida.

    Impide usar el motor de firma como vector de SSRF hacia loopback, redes
    privadas RFC1918, metadatos cloud (169.254.169.254) o nombres internos de
    contenedores Docker sin dominio.
    """
    import ipaddress
    from urllib.parse import urlparse

    limpia = (url or "").strip()
    if not limpia:
        raise SelloError("La dirección de la autoridad de sellado está vacía.")
    parsed = urlparse(limpia)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SelloError(
            "La dirección de la autoridad de sellado debe empezar con http:// o https://."
        )
    if parsed.username or parsed.password:
        raise SelloError(
            "No incluyas usuario ni contraseña dentro de la URL de la TSA; "
            "usa los campos separados."
        )
    host = parsed.hostname.lower().rstrip(".")
    if host in ("localhost", "firma", "datos-hellbam", "firma-offline-web") or host.endswith(
        (".local", ".internal", ".docker", ".lan")
    ):
        raise SelloError(
            "La dirección de la autoridad de sellado no puede apuntar a un host local o interno."
        )
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if "." not in host:
            raise SelloError(
                "La dirección de la autoridad de sellado debe tener un dominio público válido."
            )
    else:
        if (
            ip.is_loopback
            or ip.is_private
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_unspecified
            or ip.is_reserved
        ):
            raise SelloError(
                "La dirección de la autoridad de sellado no puede ser una IP privada o local."
            )
    return limpia


def construir_sellador(url: str, usuario: str = "", clave: str = ""):
    """Arma el cliente RFC-3161, con credenciales si la autoridad las pide."""
    from pyhanko.sign.timestamps import HTTPTimeStamper

    url_valida = validar_url_tsa(url)
    autenticacion = None
    if usuario:
        import aiohttp

        autenticacion = aiohttp.BasicAuth(usuario, clave or "")
    return HTTPTimeStamper(url_valida, auth=autenticacion)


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
    url_tsa: str = TSA_EJEMPLO,
    salida: str | Path | None = None,
    md_algorithm: str = "sha256",
    usuario: str = "",
    clave: str = "",
) -> dict:
    """Agrega un sello de tiempo a un PDF ya firmado.

    Si no se indica `salida`, el sello se anexa al mismo archivo. Es seguro:
    la actualización incremental sólo agrega bytes al final, no reescribe lo
    anterior.
    """
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign.signers import PdfTimeStamper

    entrada = Path(ruta_pdf)
    if not entrada.is_file():
        raise ArchivoError(f"No encuentro el PDF: {entrada}")
    if not (url_tsa or "").strip():
        raise SelloError(
            "No hay ninguna autoridad de sellado configurada. Las autoridades "
            "acreditadas entregan la dirección junto con el usuario y la clave "
            "al contratar el paquete de sellos."
        )

    sellador = PdfTimeStamper(construir_sellador(url_tsa, usuario, clave))
    destino = Path(salida) if salida else entrada
    en_sitio = destino.resolve() == entrada.resolve()

    try:
        if en_sitio:
            with open(entrada, "r+b") as fh:
                escritor = IncrementalPdfFileWriter(fh, strict=False)
                sellador.timestamp_pdf(escritor, md_algorithm, in_place=True)
        else:
            destino.parent.mkdir(parents=True, exist_ok=True)
            with open(entrada, "rb") as fh_in, open(destino, "wb") as fh_out:
                escritor = IncrementalPdfFileWriter(fh_in, strict=False)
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
    if any(p in bajo for p in ("401", "403", "unauthorized", "forbidden",
                               "authentication")):
        return (
            f"La autoridad de sellado ({url}) rechazó las credenciales. Revisa "
            f"el usuario y la clave que te entregaron al contratar el paquete."
        )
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
    url_tsa: str = "",
    limite: int | None = None,
    usuario: str = "",
    clave: str = "",
) -> list[dict]:
    """Recorre la cola y sella lo que pueda.

    Un fallo no aborta el resto: si la TSA responde a medias, se sella lo que se
    pueda y lo demás queda en la cola para la próxima.
    """
    ajustes = configuracion_tsa(estado_dir)
    url_tsa = url_tsa or ajustes["url"]
    usuario = usuario or ajustes["usuario"]
    clave = clave or ajustes["clave"]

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
            resultado = sellar(
                archivo, url_tsa=url_tsa, usuario=usuario, clave=clave
            )
            quitar_de_cola(estado_dir, archivo)
            resultado["firmante"] = item.get("firmante")
            resultados.append(resultado)
        except SelloError as exc:
            resultados.append({"archivo": archivo, "error": str(exc)})
    return resultados
