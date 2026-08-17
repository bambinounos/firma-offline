"""
Autoridad de sellado interna: sella sin internet.

Por qué existe. El sello de tiempo es lo único que fija *cuándo* existió un
documento, y conseguirlo normalmente exige salir a la red — justo lo que este
programa evita. El sello diferido resuelve el caso del equipo que a veces tiene
internet; para el que nunca lo tiene, no sirve. Además, en el validador oficial
el sello se muestra, y un documento sin sello se ve distinto a uno con sello.

Qué es y qué no es. Esta autoridad corre en tu propia máquina y firma con un
certificado que se genera acá. Técnicamente produce un TimeStampToken RFC-3161
igual que cualquier otra, y los lectores de PDF lo muestran como sello. Pero lo
que certifica es el reloj de tu equipo, avalado por tu equipo: **no es una
autoridad acreditada y no le prueba la hora a un tercero que no confíe en ti.**

Por eso el programa deja rastro de qué clase de sello puso: el nombre de la
autoridad va en el certificado y se ve al inspeccionar la firma, el informe de
`verificar` lo distingue de un sello acreditado, y el resultado de firmar nunca
lo reporta como oponible a terceros. El texto de identificación es del operador
—se configura— porque es él quien responde por lo que dice.

El certificado se crea una sola vez y queda en `<estado>/tsa_interna/`.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ArchivoError, SelloError

DIRECTORIO = "tsa_interna"
ARCHIVO_CERT = "tsa.cer"
ARCHIVO_LLAVE = "tsa.key"
ARCHIVO_AJUSTES = "ajustes.json"

#: Cómo se identifica la autoridad interna por defecto. Es editable desde la
#: página de configuración: quien firma es quien responde por lo que dice.
NOMBRE_DEFECTO = "Sello de tiempo interno"
ORGANIZACION_DEFECTO = ""

#: Años de vigencia del certificado de la autoridad.
ANIOS_VIGENCIA = 10


def _carpeta(estado_dir: str | Path) -> Path:
    return Path(estado_dir) / DIRECTORIO


def ajustes(estado_dir: str | Path) -> dict:
    """Configuración de la autoridad interna."""
    ruta = _carpeta(estado_dir) / ARCHIVO_AJUSTES
    datos = {}
    if ruta.is_file():
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8")) or {}
        except (ValueError, OSError):
            datos = {}
    return {
        "nombre": datos.get("nombre") or NOMBRE_DEFECTO,
        "organizacion": datos.get("organizacion") or ORGANIZACION_DEFECTO,
        "pais": datos.get("pais") or "EC",
        "creada": datos.get("creada"),
    }


def guardar_ajustes(estado_dir: str | Path, **campos) -> dict:
    carpeta = _carpeta(estado_dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    actuales = ajustes(estado_dir)
    actuales.update({k: v for k, v in campos.items() if v is not None})
    (carpeta / ARCHIVO_AJUSTES).write_text(
        json.dumps(actuales, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return actuales


def existe(estado_dir: str | Path) -> bool:
    carpeta = _carpeta(estado_dir)
    return (carpeta / ARCHIVO_CERT).is_file() and (carpeta / ARCHIVO_LLAVE).is_file()


def crear(
    estado_dir: str | Path,
    nombre: str = NOMBRE_DEFECTO,
    organizacion: str = ORGANIZACION_DEFECTO,
    pais: str = "EC",
    rehacer: bool = False,
) -> dict:
    """Genera el certificado de la autoridad interna.

    Lleva `extendedKeyUsage = timeStamping` marcado como crítico, que es lo que
    exige la norma para que un verificador acepte el token como sello y no como
    una firma cualquiera.
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    carpeta = _carpeta(estado_dir)
    if existe(estado_dir) and not rehacer:
        return {**ajustes(estado_dir), "creada_ahora": False, "ruta": str(carpeta)}

    carpeta.mkdir(parents=True, exist_ok=True)
    llave = rsa.generate_private_key(public_exponent=65537, key_size=3072)

    atributos = [x509.NameAttribute(NameOID.COMMON_NAME, nombre or NOMBRE_DEFECTO)]
    if organizacion:
        atributos.append(x509.NameAttribute(NameOID.ORGANIZATION_NAME, organizacion))
    if pais:
        atributos.append(x509.NameAttribute(NameOID.COUNTRY_NAME, pais[:2].upper()))
    sujeto = x509.Name(atributos)

    ahora = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(sujeto)
        .issuer_name(sujeto)
        .public_key(llave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(ahora - timedelta(days=1))
        .not_valid_after(ahora + timedelta(days=365 * ANIOS_VIGENCIA))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=True,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        # Crítico y único, como pide el RFC 3161 para una TSA.
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.TIME_STAMPING]), critical=True
        )
        .sign(llave, hashes.SHA256())
    )

    (carpeta / ARCHIVO_CERT).write_bytes(cert.public_bytes(serialization.Encoding.DER))
    ruta_llave = carpeta / ARCHIVO_LLAVE
    ruta_llave.write_bytes(
        llave.private_bytes(
            serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    # La llave de la autoridad vale tanto como la del certificado: sólo su dueño.
    ruta_llave.chmod(0o600)

    datos = guardar_ajustes(
        estado_dir,
        nombre=nombre or NOMBRE_DEFECTO,
        organizacion=organizacion,
        pais=pais,
        creada=ahora.isoformat(),
    )
    return {**datos, "creada_ahora": True, "ruta": str(carpeta)}


def _registrar_oid_sello() -> None:
    """Hace que asn1crypto reconozca el nombre 'tst_info'.

    pyHanko arma el token pidiendo el tipo de contenido POR NOMBRE. Ese nombre
    lo registra el módulo `asn1crypto.tsp` al importarse, pero asn1crypto cachea
    la tabla inversa la primera vez que la usa: si alguien ya construyó un
    atributo CMS antes, el nombre nuevo no aparece y el error que sale es
    `invalid literal for int() with base 10: 'tst_info'`, que no dice nada.
    Por eso además de importar hay que invalidar la caché.
    """
    from asn1crypto import cms

    import asn1crypto.tsp  # noqa: F401  (el import es el que registra el OID)

    _ = asn1crypto.tsp

    inversa = getattr(cms.ContentType, "_reverse_map", None)
    if inversa is not None and "tst_info" not in inversa:
        # Se reconstruye, no se pone en None: asn1crypto la lee directamente y
        # con None revienta con otro error igual de opaco.
        cms.ContentType._reverse_map = {
            nombre: oid for oid, nombre in cms.ContentType._map.items()
        }


def construir_sellador(estado_dir: str | Path, momento: datetime | None = None):
    """Devuelve el sellador interno listo para usar en una firma.

    `momento` fija la hora del sello. Se le pasa la misma marca que usa la
    firma para que el sello y la firma no digan horas distintas — que era
    justamente el problema de sellar después.
    """
    from asn1crypto import keys as asn1_keys
    from asn1crypto import x509 as asn1_x509

    _registrar_oid_sello()
    from pyhanko.sign.timestamps import DummyTimeStamper
    from pyhanko_certvalidator.registry import SimpleCertificateStore

    carpeta = _carpeta(estado_dir)
    if not existe(estado_dir):
        raise SelloError(
            "No hay autoridad de sellado interna. Créala con "
            "`python main.py tsa-interna-crear`, o desde la página de "
            "configuración de la web."
        )
    try:
        cert = asn1_x509.Certificate.load((carpeta / ARCHIVO_CERT).read_bytes())
        llave = asn1_keys.PrivateKeyInfo.load((carpeta / ARCHIVO_LLAVE).read_bytes())
    except Exception as exc:
        raise ArchivoError(
            f"El certificado de la autoridad interna está dañado. Vuelve a "
            f"crearlo con `tsa-interna-crear --rehacer`. ({type(exc).__name__})"
        ) from exc

    almacen = SimpleCertificateStore()
    almacen.register(cert)
    return DummyTimeStamper(
        tsa_cert=cert,
        tsa_key=llave,
        certs_to_embed=almacen,
        fixed_dt=momento,
    )


def informacion(estado_dir: str | Path) -> dict:
    """Estado de la autoridad interna, para mostrarlo en la configuración."""
    datos = {**ajustes(estado_dir), "existe": existe(estado_dir)}
    if not datos["existe"]:
        return datos
    from asn1crypto import x509 as asn1_x509

    try:
        cert = asn1_x509.Certificate.load(
            (_carpeta(estado_dir) / ARCHIVO_CERT).read_bytes()
        )
        validez = cert["tbs_certificate"]["validity"]
        datos["vigente_hasta"] = validez["not_after"].native.isoformat()
        datos["titular"] = (cert.subject.native or {}).get("common_name", "")
    except Exception:
        pass
    return datos
