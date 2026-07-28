"""
Almacén de certificados raíz y de CRL cacheadas.

Sin internet no se puede consultar si un certificado fue revocado, así que la
verificación se hace contra lo que haya en disco. La regla acá es no fingir: el
informe dice con qué CRL validó y de cuándo es, en vez de dar por buena una
respuesta que nadie pudo comprobar.

Las raíces de las CA ecuatorianas se pueden importar desde el JAR de FirmaEC,
donde están incrustadas como texto PEM dentro de clases Java. Se extraen leyendo
el formato `.class` —que es dato público, no código— sin ejecutar ni enlazar
nada de esa librería, que es AGPL.
"""

from __future__ import annotations

import re
import struct
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from . import ArchivoError, ConfianzaError

DIR_RAICES = "ca_ecuador"
DIR_CRL = "crl_cache"

_RE_PEM = re.compile(
    r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", re.DOTALL
)

# Etiquetas del pool de constantes de un .class y cuántos bytes ocupa cada una.
# Long y Double ocupan además una ranura extra, herencia de la JVM de 1996.
_TAMANOS = {
    3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 9: 4, 10: 4, 11: 4,
    12: 4, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2,
}
_DOBLE_RANURA = (5, 6)


def _textos_de_class(datos: bytes) -> list[str]:
    """Devuelve las cadenas del pool de constantes, en orden de aparición."""
    if datos[:4] != b"\xca\xfe\xba\xbe":
        raise ValueError("No es un archivo .class")
    total = struct.unpack(">H", datos[8:10])[0]
    pos = 10
    textos: list[str] = []
    indice = 1
    while indice < total:
        etiqueta = datos[pos]
        pos += 1
        if etiqueta == 1:  # CONSTANT_Utf8
            largo = struct.unpack(">H", datos[pos : pos + 2])[0]
            pos += 2
            textos.append(datos[pos : pos + largo].decode("utf-8", "replace"))
            pos += largo
        else:
            pos += _TAMANOS.get(etiqueta, 0)
            if etiqueta in _DOBLE_RANURA:
                indice += 1
        indice += 1
    return textos


_RE_BASE64 = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")
_ANCHO_PEM = 64


def _es_certificado(der: bytes) -> bool:
    """¿Estos bytes son realmente un certificado X.509 completo?"""
    from asn1crypto import x509

    try:
        cert = x509.Certificate.load(der)
        cert.subject.native  # fuerza el parseo, que asn1crypto hace perezoso
        return True
    except Exception:
        return False


def _certificados_en_class(datos: bytes) -> list[bytes]:
    """Reconstruye los certificados PEM partidos en varias cadenas.

    El compilador parte el PEM en un `append` por línea, y el pool de
    constantes ni respeta el orden del código ni distingue esas líneas de los
    nombres de método que hay alrededor ('append' también es base64 válido).

    Por eso la reconstrucción se valida a sí misma: se toman las líneas de 64
    caracteres —el ancho fijo del PEM, que ningún identificador de Java tiene—
    y después se prueba cada candidata a línea final, quedándose con la
    combinación que efectivamente parsea como certificado.
    """
    import base64

    completo = "\n".join(_textos_de_class(datos))
    salida: list[bytes] = []

    for cuerpo in _RE_PEM.findall(completo):
        lineas = [l.strip() for l in cuerpo.splitlines() if l.strip()]
        cuerpo_base = [l for l in lineas if len(l) == _ANCHO_PEM and _RE_BASE64.match(l)]
        if not cuerpo_base:
            continue

        candidatas = [
            l
            for l in lineas
            if 0 < len(l) < _ANCHO_PEM and len(l) % 4 == 0 and _RE_BASE64.match(l)
        ]
        for cola in candidatas + [""]:
            try:
                der = base64.b64decode("".join(cuerpo_base) + cola)
            except Exception:
                continue
            if _es_certificado(der):
                salida.append(der)
                break
    return salida


def extraer_raices_de_jar(ruta_jar: str | Path, destino: str | Path) -> list[Path]:
    """Importa los certificados raíz de las CA ecuatorianas desde el JAR oficial.

    Sólo lee datos. No importa ni ejecuta código de la librería.
    """
    jar = Path(ruta_jar)
    if not jar.is_file():
        raise ArchivoError(f"No encuentro el JAR: {jar}")

    carpeta = Path(destino)
    carpeta.mkdir(parents=True, exist_ok=True)
    escritos: list[Path] = []
    vistos: set[bytes] = set()

    with zipfile.ZipFile(jar) as z:
        nombres = [
            n
            for n in z.namelist()
            if n.endswith(".class")
            and "/certificate/ec/" in n
            and "Cert" in n.rsplit("/", 1)[-1]
        ]
        for nombre in sorted(nombres):
            try:
                for der in _certificados_en_class(z.read(nombre)):
                    if der in vistos or not _es_autoridad(der):
                        continue
                    vistos.add(der)
                    ruta = carpeta / f"{_nombre_archivo(der)}.cer"
                    ruta.write_bytes(der)
                    escritos.append(ruta)
            except Exception:
                continue

    if not escritos:
        raise ConfianzaError(
            f"No encontré certificados raíz dentro de '{jar.name}'. ¿Es el JAR "
            f"del firmador de FirmaEC?"
        )
    return escritos


def _es_autoridad(der: bytes) -> bool:
    """¿Es el certificado de una CA, o el de una persona?

    Dentro del JAR también hay certificados personales de ejemplo. Uno de ellos
    en un almacén de confianza sería un agujero: cualquier firma hecha con esa
    llave pasaría como si viniera de una autoridad.
    """
    from asn1crypto import x509

    try:
        cert = x509.Certificate.load(der)
    except Exception:
        return False
    restricciones = cert.basic_constraints_value
    if restricciones is not None:
        return bool(restricciones["ca"].native)
    # Sin la extensión, se acepta sólo si el uso de la llave habilita a firmar
    # otros certificados.
    usos = cert.key_usage_value
    return bool(usos and "key_cert_sign" in usos.native)


def _nombre_archivo(der: bytes) -> str:
    """Nombre estable y único: titular + inicio de la huella.

    El sufijo importa porque varias CA reutilizan el mismo nombre común entre
    su raíz y sus subordinadas; sin él se pisarían los archivos entre sí.
    """
    import hashlib

    from asn1crypto import x509

    try:
        cert = x509.Certificate.load(der)
        nativo = cert.subject.native or {}
        base = (
            nativo.get("common_name")
            or nativo.get("organization_name")
            or "certificado"
        )
    except Exception:
        base = "certificado"
    limpio = re.sub(r"[^A-Za-z0-9]+", "_", str(base)).strip("_").lower()[:60]
    huella = hashlib.sha256(der).hexdigest()[:8]
    return f"{limpio or 'certificado'}_{huella}"


def cargar_raices(directorio: str | Path) -> list:
    """Lee todos los .cer/.crt/.pem del almacén."""
    from asn1crypto import pem, x509

    carpeta = Path(directorio)
    if not carpeta.is_dir():
        return []
    raices = []
    for ruta in sorted(carpeta.iterdir()):
        if ruta.suffix.lower() not in (".cer", ".crt", ".pem", ".der"):
            continue
        try:
            crudo = ruta.read_bytes()
            if pem.detect(crudo):
                _, _, crudo = pem.unarmor(crudo)
            raices.append(x509.Certificate.load(crudo))
        except Exception:
            continue
    return raices


def estado(directorio: str | Path) -> dict:
    """Resumen del almacén: cuántas raíces hay y si alguna ya venció."""
    raices = cargar_raices(directorio)
    ahora = datetime.now(timezone.utc)
    detalle = []
    vencidas = 0
    for cert in raices:
        validez = cert["tbs_certificate"]["validity"]
        hasta = validez["not_after"].native
        if hasta < ahora:
            vencidas += 1
        nativo = cert.subject.native or {}
        detalle.append(
            {
                "titular": nativo.get("common_name")
                or nativo.get("organization_name", ""),
                "hasta": hasta.isoformat(),
                "vencida": hasta < ahora,
            }
        )
    return {
        "directorio": str(directorio),
        "total": len(raices),
        "vencidas": vencidas,
        "certificados": detalle,
    }


def cargar_crls(directorio: str | Path) -> list:
    """CRL guardadas en disco, para poder verificar revocación sin internet."""
    from asn1crypto import crl as asn1_crl
    from asn1crypto import pem

    carpeta = Path(directorio)
    if not carpeta.is_dir():
        return []
    listas = []
    for ruta in sorted(carpeta.iterdir()):
        if ruta.suffix.lower() not in (".crl", ".der", ".pem"):
            continue
        try:
            crudo = ruta.read_bytes()
            if pem.detect(crudo):
                _, _, crudo = pem.unarmor(crudo)
            listas.append(asn1_crl.CertificateList.load(crudo))
        except Exception:
            continue
    return listas


def antiguedad_crls(directorio: str | Path) -> dict:
    """Fecha de la CRL más vieja y de la más nueva que hay guardadas.

    Es lo que permite decir "validé con información del 12 de julio" en vez de
    dar a entender que se consultó recién.
    """
    fechas = []
    for lista in cargar_crls(directorio):
        try:
            fechas.append(lista["tbs_cert_list"]["this_update"].native)
        except Exception:
            continue
    if not fechas:
        return {"total": 0, "mas_antigua": None, "mas_reciente": None}
    return {
        "total": len(fechas),
        "mas_antigua": min(fechas).isoformat(),
        "mas_reciente": max(fechas).isoformat(),
    }
