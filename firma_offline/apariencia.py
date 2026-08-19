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

#: Texto del recuadro, copiado de un PDF firmado con FirmaEC 5.1.0. Ojo con dos
#: detalles: la leyenda va ARRIBA (no al pie) y dice "en FirmaEC." con punto,
#: no "con FirmaEC". La versión 4.2.0 de la librería lo tenía al revés, así que
#: no alcanza con mirar el JAR: hay que mirar lo que produce la versión que usa
#: el operador.
PIE_DEFAULT = "Validar únicamente en FirmaEC."
ENCABEZADO = "Firmado electrónicamente por:"

#: El nombre del firmante va en negrita y bastante más grande que las dos
#: líneas de arriba, para imitar el sello de FirmaEC.
PROPORCION_NOMBRE = 2.5

#: Milímetros por módulo, medido contra el firmador oficial. FirmaEC dibuja un
#: QR de 90 pt SIN zona de silencio (`MARGIN = 0` en las opciones de zxing), así
#: que ahí entran 41 módulos y cada uno mide ~0.78 mm. Con la zona de silencio
#: que pide la norma son 49 módulos, de modo que para igualar esa densidad el
#: QR tiene que ser algo más grande. El área oscura visible queda casi idéntica.
#: Por debajo de 0.5 mm hay que rasterizar a 300 dpi para leerlo; menos que eso
#: ya no es confiable.
MM_POR_MODULO_MINIMO = 0.50
MM_POR_MODULO_OBJETIVO = 0.75

#: Zona de silencio del QR (módulos en blanco alrededor). La norma recomienda
#: 4 módulos, pero el sello de FirmaEC pone el texto pegado al QR con apenas un
#: pequeño espacio. Se genera sin borde y se añade un margen reducido a píxeles
#: para controlar exactamente esa separación.
MODULOS_MARGEN = 0

#: Margen blanco que se deja alrededor del QR negro, en píxeles. Con 0 el
#: texto comienza exactamente donde terminan los módulos negros del QR.
_MARGEN_QR_PX = 0

#: Grosor del marco y separación interna del recuadro, en puntos. Sin marco,
#: como el firmador oficial: además de parecerse, evita que una línea pegada al
#: QR le coma la zona de silencio y estorbe al lector.
BORDE = 0
SEPARACION = 0

#: Píxeles por módulo del QR incrustado. Alto para que el escalado al tamaño
#: final no coma módulos.
_PIXELES_POR_MODULO = 8

_PT_POR_MM = 72.0 / 25.4


def fecha_para_qr(momento) -> str:
    """Fecha con el formato que escribe FirmaEC: ISO-8601 con huso `-05:00`.

    Verificado leyendo un QR generado por el firmador oficial. `strftime('%z')`
    daría `-0500` sin los dos puntos, que es parecido pero no igual.

    Sobre la fracción de segundo: FirmaEC escribe nueve dígitos porque Java
    guarda la hora con precisión de nanosegundo. Python llega a microsegundos,
    así que se escriben seis — rellenar tres ceros más sería fingir precisión.
    Y cuando la fracción es cero (una fecha declarada a mano, por ejemplo) no se
    escribe nada, en vez de un `.000000` que sugiere una exactitud inexistente.
    De eso se encarga `isoformat()` por defecto.
    """
    return momento.isoformat()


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


#: Validador oficial. Va en el QR porque es cierto y sirve: lo que produce este
#: programa es PAdES estándar firmado con un certificado de una CA acreditada, y
#: ese sitio lo valida igual que a un archivo de FirmaEC.
URL_VALIDACION = "https://www.firmadigital.gob.ec"


def linea_productor() -> str:
    """Última línea del QR: qué programa firmó, de verdad.

    FirmaEC 5.1.0 escribe acá "Firmado digitalmente con FirmaEC 5.1.0 <SO>".
    Copiar esa línea sería afirmar que el archivo lo hizo FirmaEC, y no es así:
    la firma es del certificado del operador, pero el programa es este. El
    formato se respeta; el contenido dice la verdad.
    """
    import platform

    from . import __version__

    sistema = f"{platform.system()} {platform.release()}".strip()
    return f"Firmado digitalmente con firma-offline {__version__} {sistema}".strip()


def construir_payload_qr(
    firmante: str,
    razon: str = RAZON_DEFAULT,
    ubicacion: str = UBICACION_DEFAULT,
    fecha: str = "",
    extra: str = "",
    validar_con: str = URL_VALIDACION,
) -> str:
    """Arma el contenido del QR con el formato de FirmaEC 5.1.0.

    Son seis campos, no cuatro: la versión 4.2.0 que traía el JAR no tenía
    "VALIDAR CON" ni la línea del programa. Se comprobó decodificando el QR de
    un PDF firmado con la 5.1.0.
    """
    lineas = [
        f"FIRMADO POR: {firmante}",
        f"RAZON: {razon}",
        f"LOCALIZACION: {ubicacion}",
        f"FECHA: {fecha}",
    ]
    if validar_con:
        lineas.append(f"VALIDAR CON: {validar_con}")
    lineas.append(extra or linea_productor())
    return a_ascii("\n".join(lineas))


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
        "VALIDAR CON:": "validar_con",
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
    """El texto del recuadro, en el mismo orden que FirmaEC 5.1.0."""
    return f"{pie}\n{ENCABEZADO}\n{firmante}"


def partir_nombre(nombre: str, maximo: int = 15) -> list[str]:
    """Parte el nombre en líneas por palabras, como hace el firmador oficial.

    Se corta por palabra y no por carácter: "WILSON EDMUNDO / MONTERO QUIROZ"
    se lee; "WILSON EDMUND / O MONTERO QUI" no.
    """
    palabras = (nombre or "").split()
    if not palabras:
        return [""]
    lineas, actual = [], ""
    for palabra in palabras:
        candidato = f"{actual} {palabra}".strip()
        if actual and len(candidato) > maximo:
            lineas.append(actual)
            actual = palabra
        else:
            actual = candidato
    if actual:
        lineas.append(actual)
    return lineas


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


def lado_qr_ideal(payload: str, mm_por_modulo: float | None = None) -> float:
    """Lado en puntos para que cada módulo mida los milímetros pedidos."""
    objetivo = MM_POR_MODULO_OBJETIVO if mm_por_modulo is None else mm_por_modulo
    return modulos_qr(payload) * objetivo * _PT_POR_MM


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



#: Proporción entre el lado del QR y el ancho del bloque de texto.
#:
#: Éste es el único parámetro que controla de verdad cómo se ve el sello, y
#: costó llegar: pyHanko arma el contenido en tamaño natural y después lo escala
#: ENTERO para que entre en el recuadro. Por eso los tamaños absolutos que se le
#: pidan dan igual —el recuadro sólo fija la escala final— y lo que decide si el
#: QR se ve grande o chico es su tamaño RELATIVO al texto que tiene al lado.
#:
#: Medido sobre el firmador oficial: QR de 36 pt junto a un texto de 57.6 pt,
#: o sea 0.63. Con 0.85 el QR domina el bloque, que es como se veía el sello
#: grande y lo que prefiere el operador.
PROPORCION_QR_DEFECTO = 0.85
PROPORCION_QR_FIRMAEC = 0.63


def ancho_texto(cuerpo: float = None, pie: str = PIE_DEFAULT) -> float:
    """Ancho del bloque de texto en su tamaño natural.

    Courier es monoespaciada, así que es exactamente caracteres x 0.6 x cuerpo.
    """
    cuerpo = cuerpo or TAMANO_TEXTO
    return max(len(pie), len(ENCABEZADO)) * _ANCHO_CARACTER * cuerpo


def lado_qr_para(proporcion: float = PROPORCION_QR_DEFECTO, cuerpo: float = None) -> float:
    """Lado natural del QR para la proporción pedida."""
    return max(1.0, proporcion * ancho_texto(cuerpo))


def escala_en_recuadro(
    rect: tuple[int, int, int, int],
    lado_qr: float,
    lineas_nombre: int = 2,
    cuerpo: float = None,
    posicion_qr: str = "izquierda",
) -> float:
    """Cuánto va a encoger o agrandar pyHanko el bloque al meterlo en la caja.

    Replica el cálculo de `QRStamp._inner_layout_natural_size`: el QR va rodeado
    de `innsep`, el texto se pone al lado (o encima), y el conjunto se escala.
    Saberlo es lo que permite decir el tamaño REAL del QR en el documento y no
    el que se pidió.
    """
    cuerpo = cuerpo or TAMANO_TEXTO
    ancho_txt = ancho_texto(cuerpo)
    alto_txt = cuerpo * (2 + lineas_nombre * PROPORCION_NOMBRE)
    qr_con_margen = lado_qr + 2 * SEPARACION
    if posicion_qr in ("izquierda", "derecha"):
        interno_ancho = qr_con_margen + ancho_txt
        interno_alto = max(qr_con_margen, alto_txt)
    else:
        interno_ancho = max(qr_con_margen, ancho_txt)
        interno_alto = qr_con_margen + alto_txt
    caja_ancho = (rect[2] - rect[0]) - 2 * BORDE
    caja_alto = (rect[3] - rect[1]) - 2 * BORDE
    return min(caja_ancho / interno_ancho, caja_alto / interno_alto)


def calcular_lado_qr(
    payload: str,
    rect: tuple[int, int, int, int],
    posicion_qr: str = "izquierda",
    proporcion: float = PROPORCION_QR_DEFECTO,
    lineas_nombre: int = 2,
) -> float:
    """Lado del QR TAL COMO va a quedar dibujado en el documento.

    Se pide en tamaño natural según la proporción, y después se aplica la escala
    con que pyHanko lo va a meter en el recuadro.
    """
    natural = lado_qr_para(proporcion)
    escala = escala_en_recuadro(rect, natural, lineas_nombre, None, posicion_qr)
    return max(1.0, natural * escala)


#: Alto aproximado de las tres líneas del bloque de texto, en puntos.
_ALTO_TEXTO_ESTIMADO = 34


def _clases_sello():
    """Sello y estilo con el nivel de corrección de FirmaEC.

    pyHanko fija el nivel M dentro de `QRStamp._qr_xobject`, sin punto de
    configuración, así que se extiende la clase. Es el único método que se
    redefine; el resto del dibujado queda igual.
    """
    import qrcode
    from pyhanko.pdf_utils.images import PdfImage
    from pyhanko.pdf_utils.layout import BoxConstraints
    from pyhanko.pdf_utils.text import TextBox
    from pyhanko.stamp import QRStamp, QRStampStyle
    from pyhanko.pdf_utils.font.basic import COURIER_META, SimpleFontEngineFactory
    from pyhanko.pdf_utils.content import ResourceType
    from pyhanko.pdf_utils.generic import pdf_name

    class _CajaCompuesta:
        """Lo mínimo que TextStamp necesita saber del bloque de texto."""

        def __init__(self, ancho, alto):
            self.box = BoxConstraints(width=ancho, height=alto)

    class SelloQrFirmaEc(QRStamp):
        def _text_layout(self):
            """Dibuja el bloque línea por línea, igual que FirmaEC.

            Las dos líneas de arriba van en Courier normal chico; el nombre va
            en Courier negrita grande. Se dibuja manualmente para controlar el
            interlineado y dejar todo el texto pegado, sin huecos entre líneas
            y centrado verticalmente junto al QR.
            """
            estilo = self.style
            params = self.get_default_text_params()
            params.update(self.text_params or {})

            cuerpo = estilo.text_box_style.font_size
            cuerpo_nombre = estilo.estilo_nombre.font_size

            fuente_normal = SimpleFontEngineFactory(
                "Courier", _ANCHO_CARACTER, COURIER_META
            ).create_font_engine(self.writer)
            fuente_negrita = SimpleFontEngineFactory(
                "Courier-Bold", _ANCHO_CARACTER, COURIER_META
            ).create_font_engine(self.writer)

            self.set_resource(
                category=ResourceType.FONT,
                name=pdf_name("/F1"),
                value=fuente_normal.as_resource(),
            )
            self.set_resource(
                category=ResourceType.FONT,
                name=pdf_name("/F2"),
                value=fuente_negrita.as_resource(),
            )

            lineas = [
                (params.get("pie", ""), cuerpo, "F1"),
                (params.get("encabezado", ""), cuerpo, "F1"),
            ]
            for ln in params.get("lineas_nombre") or [""]:
                lineas.append((ln, cuerpo_nombre, "F2"))

            ancho = 0.0
            for texto, tamano, fuente in lineas:
                engine = fuente_normal if fuente == "F1" else fuente_negrita
                ancho = max(ancho, len(texto) * engine.avg_width * tamano)

            # Dibujar desde arriba hacia abajo. Se calcula primero el alto total
            # y luego se posiciona cada línea con Tm (absoluto) para evitar que
            # el cursor relativo acumule desplazamientos indeseados.
            alto = 0
            for i, (texto, tamano, fuente) in enumerate(lineas):
                if not texto:
                    continue
                siguiente_tamano = lineas[i + 1][1] if i + 1 < len(lineas) else tamano
                if i == len(lineas) - 1:
                    alto += tamano
                else:
                    alto += (tamano + siguiente_tamano * 2) / 3

            y = alto
            comandos_texto = []
            for i, (texto, tamano, fuente) in enumerate(lineas):
                if not texto:
                    continue
                engine = fuente_normal if fuente == "F1" else fuente_negrita
                ops = engine.shape(texto).graphics_ops
                comandos_texto.append(
                    b"/%s %d Tf %d TL 1 0 0 1 0 %g Tm %s"
                    % (fuente.encode("latin1"), tamano, tamano, y, ops)
                )
                siguiente_tamano = lineas[i + 1][1] if i + 1 < len(lineas) else tamano
                y -= (tamano + siguiente_tamano * 2) / 3
            self.text_box = _CajaCompuesta(ancho, alto)

            # Fondo blanco que cubre exactamente el bloque de texto.
            comandos = [
                b"q 1 1 1 rg 0 0 %g %g re f Q" % (ancho, alto),
                b"BT",
            ]
            comandos.extend(comandos_texto)
            comandos.append(b"ET")
            return b" ".join(comandos)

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
                border=0,
                box_size=_PIXELES_POR_MODULO,
            )
            codigo.add_data(self.url)
            codigo.make()
            from pyhanko.pdf_utils.layout import BoxConstraints
            from PIL import Image as PILImage

            imagen = codigo.make_image(fill_color="black", back_color="white")
            # Escala de grises: pyHanko no sabe incrustar imágenes en modo "1",
            # y en "L" los módulos igual quedan en 0 y 255 puros.
            pil = imagen.get_image().convert("L")
            # El margen alrededor del QR negro se controla en píxeles para dejar
            # el texto pegado al código, con apenas un pequeño espacio blanco.
            if _MARGEN_QR_PX > 0:
                con_margen = PILImage.new(
                    "L",
                    (pil.width + 2 * _MARGEN_QR_PX, pil.height + 2 * _MARGEN_QR_PX),
                    255,
                )
                con_margen.paste(pil, (_MARGEN_QR_PX, _MARGEN_QR_PX))
                pil = con_margen
            contenido = PdfImage(
                pil,
                writer=self.writer,
                box=BoxConstraints(width=pil.width, height=pil.height),
            )
            return self.writer.add_object(contenido.as_form_xobject()), pil.width

    import dataclasses

    @dataclasses.dataclass(frozen=True)
    class EstiloQrFirmaEc(QRStampStyle):
        #: Tipografía y tamaño del nombre del firmante.
        estilo_nombre: object = None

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


#: Dónde va el QR respecto del texto dentro del recuadro. FirmaEC lo pone
#: siempre a la izquierda; acá se puede elegir porque según el documento
#: conviene una disposición u otra (por ejemplo, apaisada al pie de una tabla).
POSICIONES_QR = ("izquierda", "derecha", "arriba", "abajo")
POSICION_QR_DEFAULT = "izquierda"


def _a_posicion_qr(nombre: str):
    from pyhanko.stamp import QRPosition

    equivalencias = {
        "izquierda": QRPosition.LEFT_OF_TEXT,
        "derecha": QRPosition.RIGHT_OF_TEXT,
        "arriba": QRPosition.ABOVE_TEXT,
        "abajo": QRPosition.BELOW_TEXT,
    }
    if nombre not in equivalencias:
        raise ValueError(
            f"Posición de QR desconocida: '{nombre}'. "
            f"Opciones: {', '.join(POSICIONES_QR)}."
        )
    return equivalencias[nombre]


#: Cuerpo máximo de las dos líneas chicas del recuadro, en puntos. En un
#: recuadro chico se reduce: ver `tamano_texto_para`.
TAMANO_TEXTO = 7

#: Cuerpo mínimo. Por debajo el texto deja de leerse aunque entre.
TAMANO_TEXTO_MINIMO = 2.6

#: Cuánto del alto disponible puede ocupar el bloque de texto. Con 1.0 el texto
#: llena la altura del QR; con un valor menor se deja aire arriba y abajo para
#: que no quede cortado contra el borde del recuadro.
_PROPORCION_TEXTO = 0.80

#: Holgura sobre el espacio disponible. Si el contenido mide EXACTAMENTE lo que
#: la caja, cualquier redondeo del maquetador lo deja apenas afuera y pyHanko
#: reescala todo el bloque —QR incluido— para que entre. El síntoma es un QR a
#: media caja sin motivo aparente. Dejar un 10% libre lo evita.
_HOLGURA = 0.9


#: Ancho de un carácter de Courier, en múltiplos del cuerpo. Es monoespaciada,
#: así que el ancho de una línea es exactamente `caracteres * 0.6 * cuerpo`.
_ANCHO_CARACTER = 0.6


def tamano_texto_para(
    rect: tuple[int, int, int, int],
    lineas_nombre: list[str] | None = None,
    lado_qr: float = 0.0,
    posicion_qr: str = POSICION_QR_DEFAULT,
    pie: str = PIE_DEFAULT,
) -> float:
    """Cuerpo de la letra chica para que el bloque entre al lado del QR.

    Es la diferencia que más se nota al achicar el sello. pyHanko, si el
    contenido no entra, encoge TODO —el QR incluido— y el código queda a la
    mitad del recuadro. El firmador oficial hace lo otro: mantiene el QR grande
    y baja la letra (3.2 pt en un recuadro de 36 pt de alto).

    Hay que mirar los dos lados. El alto manda por el apilado de las líneas
    —el nombre va al doble de cuerpo—, pero en un recuadro apaisado el que
    aprieta es el ANCHO: "Validar únicamente en FirmaEC." son 30 caracteres, y
    al lado de un QR de 32 pt en una caja de 110 no entran a cualquier tamaño.
    """
    lineas_nombre = lineas_nombre or [""]
    alto = (rect[3] - rect[1]) - 2 * (BORDE + SEPARACION)
    ancho = (rect[2] - rect[0]) - 2 * (BORDE + SEPARACION)
    if posicion_qr in ("izquierda", "derecha"):
        ancho -= lado_qr + SEPARACION
    else:
        alto -= lado_qr + SEPARACION

    unidades = 2 + len(lineas_nombre) * PROPORCION_NOMBRE
    por_alto = (alto * _PROPORCION_TEXTO) / unidades

    chicas = max(len(pie), len(ENCABEZADO))
    nombre = max((len(linea) for linea in lineas_nombre), default=1) or 1
    util = ancho * _HOLGURA
    por_ancho = min(
        util / (chicas * _ANCHO_CARACTER),
        util / (nombre * _ANCHO_CARACTER * PROPORCION_NOMBRE),
    )

    return max(TAMANO_TEXTO_MINIMO, min(TAMANO_TEXTO, por_alto, por_ancho))


def ajustar_layout_sello(
    rect: tuple[int, int, int, int],
    lineas_nombre: list[str],
    pie: str = PIE_DEFAULT,
    proporcion_nombre: float = PROPORCION_NOMBRE,
    posicion_qr: str = POSICION_QR_DEFAULT,
) -> tuple[float, float]:
    """Calcula el tamaño del QR y del texto para un sello equilibrado.

    El objetivo es que el bloque de texto quede centrado verticalmente junto al
    QR, con las líneas pegadas (interlineado cero) y sin dejar mucho espacio
    vacío arriba ni abajo. Para eso se busca el QR más grande posible tal que
    el texto, al ocupar toda la altura del QR, quepa en el ancho disponible.

    Devuelve ``(tamano_qr, tamano_texto)`` en puntos.
    """
    ancho_recuadro = (rect[2] - rect[0]) - 2 * (BORDE + SEPARACION)
    alto_recuadro = (rect[3] - rect[1]) - 2 * (BORDE + SEPARACION)

    if posicion_qr not in ("izquierda", "derecha"):
        # Layout vertical: usar el cálculo clásico por ahora.
        tamano_texto = tamano_texto_para(rect, lineas_nombre, 0.0, posicion_qr, pie)
        return alto_recuadro, tamano_texto

    max_caracteres_chico = max(len(pie), len(ENCABEZADO))
    max_caracteres_nombre = max((len(ln) for ln in lineas_nombre), default=1) or 1

    # Probar tamaños de QR decrecientes desde llenar el recuadro.
    # Queremos que el bloque de texto ocupe casi toda la altura del QR, pero
    # dejando un pequeño margen arriba y abajo para que no quede cortado.
    #     alto_texto = 2*cuerpo + 2*(proporcion_nombre*cuerpo)
    #                = 2*cuerpo*(1 + proporcion_nombre) = qr_size * _PROPORCION_TEXTO
    # El ancho del texto no debe exceder el ancho disponible.
    for paso in range(100):
        qr_size = alto_recuadro - paso
        if qr_size <= 0:
            break
        ancho_texto_disp = ancho_recuadro - qr_size - SEPARACION
        if ancho_texto_disp <= 0:
            continue
        # cuerpo necesario para que el texto ocupe el porcentaje pedido del QR
        cuerpo = (qr_size * _PROPORCION_TEXTO) / (2 * (1 + proporcion_nombre))
        ancho_chico = max_caracteres_chico * _ANCHO_CARACTER * cuerpo
        ancho_nombre = max_caracteres_nombre * _ANCHO_CARACTER * cuerpo * proporcion_nombre
        if max(ancho_chico, ancho_nombre) <= ancho_texto_disp and cuerpo >= TAMANO_TEXTO_MINIMO:
            return qr_size, cuerpo

    # Fallback: QR que llene el recuadro y texto que quepa.
    return alto_recuadro, tamano_texto_para(rect, lineas_nombre, alto_recuadro, posicion_qr, pie)


def estilo_qr(
    pie: str = PIE_DEFAULT,
    tamano_qr: float | None = None,
    posicion_qr: str = POSICION_QR_DEFAULT,
    tamano_texto: float | None = None,
):
    """Construye el estilo de sello equivalente al de FirmaEC.

    Courier normal para las dos líneas de arriba y Courier negrita, bastante
    más grande, para el nombre: es la proporción que usa el firmador oficial.
    Son tipografías estándar del PDF, así que no hace falta empotrar ningún
    archivo.
    """
    from pyhanko.pdf_utils.font.basic import COURIER_META, SimpleFontEngineFactory
    from pyhanko.pdf_utils.text import TextBoxStyle

    negrita = SimpleFontEngineFactory("Courier-Bold", 0.6, COURIER_META)
    # pyHanko escribe el cuerpo y el interlineado con %d en el flujo PDF, así
    # que tienen que ser enteros; con un float revienta con un error que no
    # menciona la tipografía por ningún lado.
    cuerpo = max(2, int(round(tamano_texto or TAMANO_TEXTO)))
    # El interlineado apenas por encima del cuerpo: con el default (igual al
    # cuerpo) queda un hueco visible entre las dos líneas chicas y el nombre.
    return _clases_sello()(
        # El texto real lo compone el sello; esta plantilla queda como
        # descripción del bloque y para que el estilo siga siendo válido.
        stamp_text="%(pie)s\n%(encabezado)s\n%(firmante)s",
        text_box_style=TextBoxStyle(font_size=cuerpo, leading=cuerpo),
        estilo_nombre=TextBoxStyle(
            font=negrita,
            font_size=int(cuerpo * PROPORCION_NOMBRE),
            leading=int(cuerpo * PROPORCION_NOMBRE),
        ),
        qr_position=_a_posicion_qr(posicion_qr),
        qr_inner_size=int(tamano_qr) if tamano_qr else None,
        border_width=BORDE,
        innsep=SEPARACION,
    )


def params_apariencia(firmante: str, payload_qr: str, pie: str = PIE_DEFAULT) -> dict:
    """Parámetros que consume el estilo. pyHanko toma 'url' como contenido del QR."""
    return {
        "url": payload_qr,
        "firmante": firmante,
        "pie": pie,
        "encabezado": ENCABEZADO,
        "lineas_nombre": partir_nombre(firmante),
    }
