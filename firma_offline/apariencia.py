"""
Bloque visible de la firma: el recuadro con el QR, igual al de FirmaEC.

El formato no está inventado: sale de leer `QrAppereance.class` dentro del JAR
oficial (`firmador-jar-with-dependencies.jar` v4.2.0). El QR lleva este texto,
codificado en US-ASCII:

    FIRMADO POR: <CN del certificado>\\n
    RAZON: <razón>\\n
    LOCALIZACION: <ubicación>\\n
    FECHA: <fecha ISO-8601>\\n
    <texto adicional>

y el recuadro muestra "Firmado electrónicamente por: / <NOMBRE> / <pie>" en
tipografía Courier.

Sobre el pie de página: el default conserva la leyenda de FirmaEC porque sigue
siendo una instrucción cierta —la firma es PAdES estándar con un certificado de
una CA acreditada, y el validador oficial la lee— pero es configurable con
`--pie`, y el README aclara que el archivo lo produjo este programa.
"""

from __future__ import annotations

import unicodedata

#: Recuadro por defecto, en puntos PDF (x1, y1, x2, y2) con origen abajo a la
#: izquierda, sobre una página A4 (595x842).
#:
#: El tamaño sale de una medición, no de un gusto: el contenido del QR ronda
#: los 145 caracteres, que con corrección de nivel L son 41x41 módulos, 49 con
#: la zona de silencio. A la densidad del firmador oficial eso da un QR de
#: ~104 pt de lado (de los cuales ~87 pt son el área oscura visible, contra los
#: 90 pt de FirmaEC), y el recuadro tiene que contenerlo junto al texto.
RECT_DEFAULT = (265, 20, 555, 132)

RAZON_DEFAULT = "Firma electronica de documento"
UBICACION_DEFAULT = "Ecuador"
PIE_DEFAULT = "Validar únicamente con FirmaEC"
ENCABEZADO = "Firmado electrónicamente por:"

#: Milímetros por módulo, medido contra el firmador oficial. FirmaEC dibuja un
#: QR de 90 pt SIN zona de silencio (`MARGIN = 0` en las opciones de zxing), así
#: que ahí entran 41 módulos y cada uno mide ~0.78 mm. Con la zona de silencio
#: que pide la norma son 49 módulos, de modo que para igualar esa densidad el
#: QR tiene que ser algo más grande. El área oscura visible queda casi idéntica.
#: Por debajo de 0.5 mm hay que rasterizar a 300 dpi para leerlo; menos que eso
#: ya no es confiable.
MM_POR_MODULO_MINIMO = 0.50
MM_POR_MODULO_OBJETIVO = 0.75

#: Zona de silencio del QR (módulos en blanco alrededor), que es lo que usa la
#: librería `qrcode` por defecto y exige la norma.
MODULOS_MARGEN = 4

#: Grosor del marco y separación interna del recuadro, en puntos. Sin marco,
#: como el firmador oficial: además de parecerse, evita que una línea pegada al
#: QR le coma la zona de silencio y estorbe al lector.
BORDE = 0
SEPARACION = 3

#: Píxeles por módulo del QR incrustado. Alto para que el escalado al tamaño
#: final no coma módulos.
_PIXELES_POR_MODULO = 8

_PT_POR_MM = 72.0 / 25.4


def fecha_para_qr(momento) -> str:
    """Fecha con el formato que escribe FirmaEC: ISO-8601 con huso `-05:00`.

    Verificado leyendo un QR generado por el firmador oficial. `strftime('%z')`
    daría `-0500` sin los dos puntos, que es parecido pero no igual.
    """
    return momento.isoformat(timespec="seconds")


def a_ascii(texto: str) -> str:
    """Transcribe a US-ASCII, como hace zxing dentro de FirmaEC.

    El QR de FirmaEC se genera con charset US-ASCII: las tildes y la ñ no
    sobreviven. Se transcriben (á→a, ñ→n) en vez de dejar que se conviertan en
    símbolos ilegibles.
    """
    if not texto:
        return ""
    descompuesto = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return sin_tildes.encode("ascii", "replace").decode("ascii")


def construir_payload_qr(
    firmante: str,
    razon: str = RAZON_DEFAULT,
    ubicacion: str = UBICACION_DEFAULT,
    fecha: str = "",
    extra: str = "",
) -> str:
    """Arma el contenido del QR con el mismo formato que FirmaEC."""
    payload = (
        f"FIRMADO POR: {firmante}\n"
        f"RAZON: {razon}\n"
        f"LOCALIZACION: {ubicacion}\n"
        f"FECHA: {fecha}\n"
        f"{extra}"
    )
    return a_ascii(payload)


def descomponer_payload_qr(payload: str) -> dict:
    """Lee un QR de FirmaEC (o nuestro) y devuelve sus campos.

    Sirve para comparar lado a lado un PDF firmado con FirmaEC y uno firmado
    con este programa.
    """
    etiquetas = {
        "FIRMADO POR:": "firmante",
        "RAZON:": "razon",
        "LOCALIZACION:": "ubicacion",
        "FECHA:": "fecha",
    }
    campos: dict[str, str] = {}
    extra: list[str] = []
    for linea in (payload or "").splitlines():
        for etiqueta, clave in etiquetas.items():
            if linea.startswith(etiqueta):
                campos[clave] = linea[len(etiqueta) :].strip()
                break
        else:
            if linea.strip():
                extra.append(linea.strip())
    if extra:
        campos["extra"] = "\n".join(extra)
    return campos


def texto_visible(firmante: str, pie: str = PIE_DEFAULT) -> str:
    """El texto del recuadro, con los mismos saltos de línea que FirmaEC."""
    return f"{ENCABEZADO}\n{firmante}\n{pie}"


def parsear_rect(texto: str | None) -> tuple[int, int, int, int]:
    """Interpreta '280,35,410,90' como recuadro."""
    if not texto:
        return RECT_DEFAULT
    partes = [p.strip() for p in str(texto).split(",")]
    if len(partes) != 4:
        raise ValueError(
            f"La posición debe tener 4 números 'x1,y1,x2,y2'; recibí '{texto}'."
        )
    try:
        x1, y1, x2, y2 = (int(float(p)) for p in partes)
    except ValueError as exc:
        raise ValueError(
            f"La posición '{texto}' tiene valores que no son números."
        ) from exc
    if x2 <= x1 or y2 <= y1:
        raise ValueError(
            f"La posición '{texto}' está invertida: se espera x1<x2 e y1<y2 "
            f"con el origen abajo a la izquierda de la página."
        )
    return (x1, y1, x2, y2)


def _nivel_correccion():
    """Nivel de corrección de errores: L, igual que FirmaEC.

    Verificado en el bytecode de `ec.gob.firmadigital.libreria.utils.QRCode`:
    le pasa a zxing `ErrorCorrectionLevel.L`. pyHanko usa M por defecto, que
    para el mismo texto necesita 49x49 módulos en vez de 41x41 — módulos más
    chicos y por lo tanto un QR más difícil de escanear al mismo tamaño.
    Igualar el nivel no es cosmético: es la diferencia entre que se lea o no.
    """
    import qrcode

    return qrcode.constants.ERROR_CORRECT_L


def modulos_qr(payload: str) -> int:
    """Módulos por lado que necesita este contenido, incluida la zona de silencio.

    Un QR crece por saltos, así que conviene calcular el número exacto en vez de
    estimar el tamaño.
    """
    import qrcode

    codigo = qrcode.QRCode(error_correction=_nivel_correccion())
    codigo.add_data(payload)
    codigo.make(fit=True)
    return codigo.modules_count + 2 * MODULOS_MARGEN


def lado_qr_ideal(payload: str) -> float:
    """Lado en puntos para que cada módulo mida `MM_POR_MODULO_OBJETIVO`."""
    return modulos_qr(payload) * MM_POR_MODULO_OBJETIVO * _PT_POR_MM


def evaluar_legibilidad_qr(payload: str, lado_pt: float) -> dict:
    """¿Este QR se va a poder leer al tamaño en que se va a dibujar?

    Devuelve la medida y, si hace falta, una advertencia concreta con el tamaño
    que sí funcionaría. La idea es que el programa avise en vez de entregar en
    silencio un QR que nadie va a poder escanear.
    """
    modulos = modulos_qr(payload)
    mm_modulo = (lado_pt / modulos) / _PT_POR_MM
    aviso = None
    if mm_modulo < MM_POR_MODULO_MINIMO:
        alto_necesario = round(lado_qr_ideal(payload)) + 14
        aviso = (
            f"El QR queda a {mm_modulo:.2f} mm por módulo y por debajo de "
            f"{MM_POR_MODULO_MINIMO} mm un teléfono no lo lee. Amplía el recuadro "
            f"con --pos a por lo menos {alto_necesario} pt de alto, o acorta el "
            f"texto de --razon / --extra-qr."
        )
    return {
        "modulos": modulos,
        "lado_pt": round(lado_pt, 1),
        "mm_por_modulo": round(mm_modulo, 3),
        "legible": aviso is None,
        "aviso": aviso,
    }


def calcular_lado_qr(payload: str, rect: tuple[int, int, int, int]) -> float:
    """Cuánto QR entra en el recuadro, sin pasarse del tamaño necesario."""
    alto_disponible = (rect[3] - rect[1]) - 2 * (BORDE + SEPARACION)
    ancho_disponible = (rect[2] - rect[0]) - 2 * (BORDE + SEPARACION)
    return max(1.0, min(alto_disponible, ancho_disponible, lado_qr_ideal(payload)))


def _clases_sello():
    """Sello y estilo con el nivel de corrección de FirmaEC.

    pyHanko fija el nivel M dentro de `QRStamp._qr_xobject`, sin punto de
    configuración, así que se extiende la clase. Es el único método que se
    redefine; el resto del dibujado queda igual.
    """
    import qrcode
    from pyhanko.pdf_utils.images import PdfImage
    from pyhanko.stamp import QRStamp, QRStampStyle

    class SelloQrFirmaEc(QRStamp):
        def _qr_xobject(self):
            """Dibuja el QR como imagen, igual que FirmaEC.

            pyHanko lo dibuja con rectángulos vectoriales. Se ve bien, pero al
            rasterizar la página los bordes de cada módulo caen en fracciones de
            píxel y el suavizado los emborrona de forma despareja: medido contra
            el firmador oficial, el QR vectorial se decodifica de manera errática
            (sí a 150 dpi, no a 200, sí a 300) mientras que el de FirmaEC —que
            es un PNG incrustado— se lee a cualquier resolución. Se copia el
            método de dibujo, que es lo que da la equivalencia real.
            """
            codigo = qrcode.QRCode(
                error_correction=_nivel_correccion(),
                border=MODULOS_MARGEN,
                box_size=_PIXELES_POR_MODULO,
            )
            codigo.add_data(self.url)
            codigo.make()
            from pyhanko.pdf_utils.layout import BoxConstraints

            imagen = codigo.make_image(fill_color="black", back_color="white")
            # Escala de grises: pyHanko no sabe incrustar imágenes en modo "1",
            # y en "L" los módulos igual quedan en 0 y 255 puros.
            pil = imagen.get_image().convert("L")
            contenido = PdfImage(
                pil,
                writer=self.writer,
                box=BoxConstraints(width=pil.width, height=pil.height),
            )
            return self.writer.add_object(contenido.as_form_xobject()), pil.width

    class EstiloQrFirmaEc(QRStampStyle):
        def create_stamp(self, writer, box, text_params):
            url = text_params.pop("url", None)
            if url is None:
                raise ValueError(
                    "El sello con QR necesita el parámetro 'url' con su contenido."
                )
            return SelloQrFirmaEc(
                writer, style=self, url=url, text_params=text_params, box=box
            )

    return EstiloQrFirmaEc


def estilo_qr(pie: str = PIE_DEFAULT, tamano_qr: float | None = None):
    """Construye el estilo de sello equivalente al de FirmaEC.

    pyHanko usa Courier como tipografía por defecto, que es la misma que carga
    la librería oficial, así que no hace falta empotrar fuentes.
    """
    from pyhanko.stamp import QRPosition

    return _clases_sello()(
        stamp_text=f"{ENCABEZADO}\n%(firmante)s\n%(pie)s",
        qr_position=QRPosition.LEFT_OF_TEXT,
        qr_inner_size=int(tamano_qr) if tamano_qr else None,
        border_width=BORDE,
        innsep=SEPARACION,
    )


def params_apariencia(firmante: str, payload_qr: str, pie: str = PIE_DEFAULT) -> dict:
    """Parámetros que consume el estilo. pyHanko toma 'url' como contenido del QR."""
    return {"url": payload_qr, "firmante": firmante, "pie": pie}
