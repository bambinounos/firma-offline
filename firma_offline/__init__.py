"""
firma-offline — firma electrónica y cifrado que funcionan sin internet.

Motivación: la librería oficial de FirmaEC (Rúbrica) le pide la hora a
`https://api.firmadigital.gob.ec/api/fecha-hora` antes de firmar. Sin esa
respuesta lanza `HoraServidorException` y no firma. Este paquete produce las
mismas firmas PAdES/CAdES con el mismo certificado, sin una sola llamada de red.

Convención heredada de ushay-intelligence: las excepciones se definen acá, la
librería las lanza, y sólo `main.py` llama a `sys.exit()`.
"""

__version__ = "0.1.0"


class FirmaError(Exception):
    """Error base de firma-offline."""


class CertificadoError(FirmaError):
    """El .p12 no se pudo abrir, la clave es incorrecta o no trae clave privada."""


class SelloError(FirmaError):
    """Falló el sellado de tiempo (TSA inalcanzable, respuesta inválida)."""


class RelojError(FirmaError):
    """La fecha indicada no es interpretable o el modo de reloj no existe."""


class ConfianzaError(FirmaError):
    """Problema con el almacén de certificados raíz o con las CRL cacheadas."""


class CifradoError(FirmaError):
    """Falló el cifrado o descifrado CMS."""


class ArchivoError(FirmaError):
    """El archivo de entrada no existe, no se puede leer o no es del tipo esperado."""
