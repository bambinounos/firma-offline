"""
Lectura de certificados .p12 y de los datos del firmante.

Solo `.p12` (PKCS#12). Los tokens USB quedaron fuera a propósito: pasarlos a un
contenedor funciona en Linux y prácticamente no funciona en Docker Desktop de
Windows o Mac, así que sostener esa vía rompería la portabilidad que es la razón
de ser de este programa.

La clave del certificado nunca se imprime, ni se guarda, ni se registra en logs.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import ArchivoError, CertificadoError

#: Autoridades de certificación acreditadas en Ecuador, tal como aparecen en el
#: emisor del certificado. La clave es un fragmento que se busca sin distinguir
#: mayúsculas; el valor es el nombre con el que se muestra.
#:
#: La lista sale de las entidades que reconoce la librería oficial de FirmaEC.
#: Es un blanco móvil: cuando se acredite una nueva, se agrega acá y se suma su
#: raíz con `confianza-actualizar`.
AUTORIDADES_EC = {
    "banco central": "Banco Central del Ecuador",
    "bce": "Banco Central del Ecuador",
    "security data": "Security Data",
    "securitydata": "Security Data",
    "anf": "ANF AC Ecuador",
    "uanataca": "Uanataca",
    "consejo de la judicatura": "Consejo de la Judicatura",
    "judicatura": "Consejo de la Judicatura",
    "digercic": "DIGERCIC",
    "datil": "Datil",
    "dátil": "Datil",
    "eclipsoft": "Eclipsoft",
    "firmasegura": "FirmaSegura",
    "lazzate": "Lazzate",
    "letmi": "Letmi",
    "argosdata": "ArgosData",
    "alphatechnologies": "Alpha Technologies",
    "alpha technologies": "Alpha Technologies",
    "appfirmas": "AppFirmas",
    "corpnewbest": "CorpNewBest",
    "darkcam": "Darkcam",
    "primecorelat": "PrimeCoreLat",
}

#: A partir de acá se avisa que el certificado está por vencer.
DIAS_AVISO_VENCIMIENTO = 30


@dataclass(frozen=True)
class DatosCertificado:
    """Lo que hay que saber del firmante antes de firmar."""

    ruta: str
    titular: str
    documento: str
    organizacion: str
    emisor: str
    autoridad: str
    serie: str
    desde: datetime
    hasta: datetime
    aviso_extra: str = ""

    @property
    def dias_restantes(self) -> int:
        return (self.hasta - datetime.now(timezone.utc)).days

    @property
    def vigente(self) -> bool:
        return self.desde <= datetime.now(timezone.utc) <= self.hasta

    @property
    def autoridad_reconocida(self) -> bool:
        return self.autoridad != "desconocida"

    def avisos(self) -> list[str]:
        """Advertencias que el operador debería ver antes de firmar."""
        salida: list[str] = []
        ahora = datetime.now(timezone.utc)
        if ahora > self.hasta:
            salida.append(
                f"El certificado VENCIÓ el {self.hasta.date()}. La firma se va a "
                f"producir igual, pero cualquiera que la valide la va a rechazar."
            )
        elif ahora < self.desde:
            salida.append(
                f"El certificado todavía no entra en vigencia (desde {self.desde.date()})."
            )
        elif self.dias_restantes <= DIAS_AVISO_VENCIMIENTO:
            salida.append(
                f"El certificado vence en {self.dias_restantes} días "
                f"({self.hasta.date()}). Conviene renovarlo."
            )
        if not self.autoridad_reconocida:
            salida.append(
                f"No reconozco la autoridad emisora ('{self.emisor}'). Puede ser "
                f"una CA nueva o un certificado de pruebas; revísalo antes de usarlo "
                f"en un trámite real."
            )
        if self.aviso_extra:
            salida.append(self.aviso_extra)
        return salida

    def a_dict(self) -> dict:
        return {
            "titular": self.titular,
            "documento": self.documento,
            "organizacion": self.organizacion,
            "emisor": self.emisor,
            "autoridad": self.autoridad,
            "serie": self.serie,
            "desde": self.desde.isoformat(),
            "hasta": self.hasta.isoformat(),
            "dias_restantes": self.dias_restantes,
            "vigente": self.vigente,
            "avisos": self.avisos(),
        }


def identificar_autoridad(emisor: str) -> str:
    """Traduce el emisor del certificado al nombre de la CA, si la conocemos."""
    texto = (emisor or "").lower()
    for fragmento, nombre in AUTORIDADES_EC.items():
        if fragmento in texto:
            return nombre
    return "desconocida"


def _texto_nombre(nombre) -> str:
    """Arma un texto legible desde un Name de asn1crypto."""
    try:
        nativo = nombre.native or {}
    except Exception:  # pragma: no cover - certificados exóticos
        return str(nombre)
    for campo in ("common_name", "organization_name", "organizational_unit_name"):
        valor = nativo.get(campo)
        if valor:
            return str(valor)
    return ", ".join(f"{k}={v}" for k, v in nativo.items())


def _campo(nombre, clave: str, defecto: str = "") -> str:
    try:
        return str((nombre.native or {}).get(clave) or defecto)
    except Exception:  # pragma: no cover
        return defecto


def datos_desde_certificado(cert, ruta: str = "") -> DatosCertificado:
    """Extrae los datos del firmante de un certificado x509 de asn1crypto."""
    sujeto = cert.subject
    emisor_txt = _texto_nombre(cert.issuer)
    validez = cert["tbs_certificate"]["validity"]

    documento = _campo(sujeto, "serial_number")
    if not documento:
        # Varias CAs ecuatorianas ponen la cédula/RUC en el pseudónimo o en la UO.
        documento = _campo(sujeto, "pseudonym") or _campo(
            sujeto, "organizational_unit_name"
        )

    return DatosCertificado(
        ruta=ruta,
        titular=_campo(sujeto, "common_name", "(sin nombre común)"),
        documento=documento,
        organizacion=_campo(sujeto, "organization_name"),
        emisor=emisor_txt,
        autoridad=identificar_autoridad(emisor_txt),
        serie=str(cert.serial_number),
        desde=validez["not_before"].native,
        hasta=validez["not_after"].native,
    )


#: Usos de llave que habilitan a firmar y a cifrar, respectivamente.
USOS_FIRMA = ("digital_signature", "content_commitment")
USOS_CIFRADO = ("key_encipherment", "data_encipherment", "key_agreement")


def _publica(objeto) -> bytes:
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    return objeto.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)


def _llaves_privadas(crudo: bytes, clave: bytes) -> list:
    """Todas las llaves privadas del .p12, no sólo la primera.

    Hace falta porque los certificados que emite el Banco Central del Ecuador
    vienen en pares: uno "Encryption Certificate" y otro "Verification
    Certificate", cada uno con su llave. `load_pkcs12` de cryptography devuelve
    únicamente la primera, que es la de cifrado — firmar con esa produce un
    documento que un validador estricto rechaza. FirmaEC resuelve lo mismo con
    `KeyStoreUtilities.getSigningAliases`.
    """
    from asn1crypto import pkcs12 as asn1_pkcs12
    from cryptography.hazmat.primitives.serialization import load_der_private_key

    llaves = []
    try:
        pfx = asn1_pkcs12.Pfx.load(crudo)
        contenedor = asn1_pkcs12.AuthenticatedSafe.load(
            pfx["auth_safe"]["content"].native
        )
    except Exception:
        return llaves

    for parte in contenedor:
        if parte["content_type"].native != "data":
            continue  # las bolsas cifradas guardan certificados, no llaves
        try:
            bolsas = asn1_pkcs12.SafeContents.load(parte["content"].native)
        except Exception:
            continue
        for bolsa in bolsas:
            if bolsa["bag_id"].native != "pkcs8_shrouded_key_bag":
                continue
            try:
                # untag() quita la etiqueta de contexto de la bolsa; sin eso
                # cryptography no reconoce el PKCS#8.
                llaves.append(
                    load_der_private_key(bolsa["bag_value"].untag().dump(), clave)
                )
            except Exception:
                continue
    return llaves


def _pares_del_p12(ruta: Path, clave: str | None) -> list[dict]:
    """Devuelve los pares (certificado, llave privada) utilizables del archivo."""
    from cryptography import x509 as cx509
    from cryptography.hazmat.primitives.serialization import pkcs12

    crudo = ruta.read_bytes()
    bytes_clave = (clave or "").encode("utf-8")

    try:
        paquete = pkcs12.load_pkcs12(crudo, bytes_clave)
    except Exception as exc:
        raise CertificadoError(_diagnosticar(ruta, clave, exc)) from exc

    llaves = _llaves_privadas(crudo, bytes_clave)
    if paquete.key is not None and not llaves:
        llaves = [paquete.key]

    indice = {_publica(k.public_key()): k for k in llaves}
    pares = []
    for entrada in [paquete.cert] + list(paquete.additional_certs or []):
        if entrada is None:
            continue
        cert = entrada.certificate
        llave = indice.get(_publica(cert.public_key()))
        if llave is None:
            continue  # es un certificado de la cadena, sin llave privada acá
        try:
            uso = cert.extensions.get_extension_for_class(cx509.KeyUsage).value
            usos = {
                nombre
                for nombre in (
                    "digital_signature", "content_commitment", "key_encipherment",
                    "data_encipherment", "key_agreement",
                )
                if getattr(uso, nombre, False)
            }
        except Exception:
            usos = set()
        pares.append({"cert": cert, "llave": llave, "usos": usos})
    return pares


def _elegir(pares: list[dict], preferidos: tuple[str, ...]) -> dict | None:
    for par in pares:
        if par["usos"] & set(preferidos):
            return par
    return pares[0] if pares else None


def _a_firmante_pyhanko(par: dict, cadena: list):
    from asn1crypto import keys as asn1_keys
    from asn1crypto import x509 as asn1_x509
    from cryptography.hazmat.primitives.serialization import (
        Encoding, NoEncryption, PrivateFormat,
    )
    from pyhanko.sign import signers
    from pyhanko_certvalidator.registry import SimpleCertificateStore

    cert = asn1_x509.Certificate.load(par["cert"].public_bytes(Encoding.DER))
    llave = asn1_keys.PrivateKeyInfo.load(
        par["llave"].private_bytes(
            Encoding.DER, PrivateFormat.PKCS8, NoEncryption()
        )
    )
    registro = SimpleCertificateStore()
    registro.register_multiple(cadena)
    return signers.SimpleSigner(
        signing_cert=cert, signing_key=llave, cert_registry=registro
    )


def cargar(ruta_p12: str | Path, clave: str | None):
    """Abre un .p12 y devuelve `(firmante_pyhanko, DatosCertificado)`.

    Cuando el archivo trae varios certificados —el caso de las CA ecuatorianas—
    elige el que está habilitado para firmar, no el primero que aparece.
    """
    from asn1crypto import x509 as asn1_x509
    from cryptography.hazmat.primitives.serialization import Encoding, pkcs12

    ruta = Path(ruta_p12)
    if not ruta.is_file():
        raise ArchivoError(f"No encuentro el certificado: {ruta}")

    pares = _pares_del_p12(ruta, clave)
    if not pares:
        raise CertificadoError(_diagnosticar(ruta, clave, None))

    elegido = _elegir(pares, USOS_FIRMA)
    paquete = pkcs12.load_pkcs12(ruta.read_bytes(), (clave or "").encode("utf-8"))
    cadena = [
        asn1_x509.Certificate.load(e.certificate.public_bytes(Encoding.DER))
        for e in ([paquete.cert] + list(paquete.additional_certs or []))
        if e is not None
    ]

    firmante = _a_firmante_pyhanko(elegido, cadena)
    datos = datos_desde_certificado(firmante.signing_cert, str(ruta))
    if not (elegido["usos"] & set(USOS_FIRMA)):
        datos = dataclasses.replace(
            datos,
            aviso_extra=(
                f"El certificado no declara un uso de llave que habilite a firmar "
                f"(tiene: {', '.join(sorted(elegido['usos'])) or 'ninguno'}). La "
                f"firma se produce igual y FirmaEC hace lo mismo, pero un "
                f"validador estricto podría rechazarla."
            ),
        )
    return firmante, datos


def cargar_para_descifrar(ruta_p12: str | Path, clave: str | None):
    """Devuelve el par (certificado, llave) que sirve para descifrar.

    Es el complementario de `cargar`: acá interesa el certificado de cifrado,
    no el de firma.
    """
    ruta = Path(ruta_p12)
    if not ruta.is_file():
        raise ArchivoError(f"No encuentro el certificado: {ruta}")
    pares = _pares_del_p12(ruta, clave)
    if not pares:
        raise CertificadoError(_diagnosticar(ruta, clave, None))
    elegido = _elegir(pares, USOS_CIFRADO)
    return elegido["cert"], elegido["llave"]


def exportar_publico_por_uso(
    ruta_p12: str | Path, clave: str | None, destino: str | Path, uso: str = "cifrado"
) -> Path:
    """Exporta el certificado público de firma o el de cifrado.

    La distinción importa: para cifrarte un archivo hace falta el de cifrado;
    para comprobar tus firmas, el de firma. Entregar el equivocado hace fallar
    la operación con un mensaje que no ayuda.
    """
    from cryptography.hazmat.primitives.serialization import Encoding

    ruta = Path(ruta_p12)
    pares = _pares_del_p12(ruta, clave)
    if not pares:
        raise CertificadoError(_diagnosticar(ruta, clave, None))
    preferidos = USOS_FIRMA if uso == "firma" else USOS_CIFRADO
    elegido = _elegir(pares, preferidos)
    salida = Path(destino)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_bytes(elegido["cert"].public_bytes(Encoding.DER))
    return salida


def _diagnosticar(ruta: Path, clave: str | None, exc: Exception | None) -> str:
    """Averigua por qué no se pudo abrir el .p12 y lo dice en castellano."""
    from cryptography.hazmat.primitives.serialization import pkcs12

    try:
        llave, cert, _ = pkcs12.load_key_and_certificates(
            ruta.read_bytes(), (clave or "").encode("utf-8")
        )
    except Exception:
        return (
            f"No pude abrir '{ruta.name}': la clave es incorrecta o el archivo "
            f"está dañado. Revisa la clave (distingue mayúsculas) y que el "
            f"archivo sea el .p12 completo."
        )

    if llave is None:
        return (
            f"'{ruta.name}' se abrió bien, pero no contiene una clave privada. "
            f"Parece ser sólo un certificado público: para firmar hace falta el "
            f".p12 con la clave."
        )
    if cert is None:
        return f"'{ruta.name}' trae clave privada pero ningún certificado asociado."
    return (
        f"No pude usar '{ruta.name}' para firmar"
        + (f": {type(exc).__name__}" if exc else ".")
    )


def leer_datos(ruta_p12: str | Path, clave: str | None) -> DatosCertificado:
    """Solo los datos del titular, sin quedarse con la clave privada."""
    return cargar(ruta_p12, clave)[1]


def exportar_publico(
    ruta_p12: str | Path, clave: str | None, destino: str | Path, uso: str = "cifrado"
) -> Path:
    """Escribe el certificado público (.cer DER) de un .p12, sin clave privada.

    Por defecto exporta el de cifrado, que es el que necesita quien te vaya a
    mandar un archivo cifrado. Con `uso="firma"` exporta el de firma.
    """
    return exportar_publico_por_uso(ruta_p12, clave, destino, uso=uso)


def cargar_publico(ruta_cer: str | Path):
    """Lee un certificado público en DER o PEM y devuelve el x509 de asn1crypto."""
    from asn1crypto import pem, x509

    ruta = Path(ruta_cer)
    if not ruta.is_file():
        raise ArchivoError(f"No encuentro el certificado: {ruta}")
    crudo = ruta.read_bytes()
    try:
        if pem.detect(crudo):
            _, _, crudo = pem.unarmor(crudo)
        return x509.Certificate.load(crudo)
    except Exception as exc:
        raise CertificadoError(
            f"'{ruta.name}' no parece un certificado X.509 (DER ni PEM)."
        ) from exc
