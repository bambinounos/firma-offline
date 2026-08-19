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
tipografía CourierPrime, igual que FirmaEC.

Sobre el pie de página: el default conserva la leyenda de FirmaEC porque sigue
siendo una instrucción cierta —la firma es PAdES estándar con un certificado de
una CA acreditada, y el validador oficial la lee— pero es configurable con
`--pie`, y el README aclara que el archivo lo produjo este programa.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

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

#: El nombre del firmante va en negrita y al doble de tamaño que las dos líneas
#: de arriba. Es lo que más se nota al comparar los dos recuadros.
PROPORCION_NOMBRE = 2.0

#: Milímetros por módulo, medido contra el firmador oficial. FirmaEC dibuja un
#: QR de 90 pt SIN zona de silencio (`MARGIN = 0` en las opciones de zxing), así
#: que ahí entran 41 módulos y cada uno mide ~0.78 mm. Con la zona de silencio
#: que pide la norma son 49 módulos, de modo que para igualar esa densidad el
#: QR tiene que ser algo más grande. El área oscura visible queda casi idéntica.
#: Por debajo de 0.5 mm hay que rasterizar a 300 dpi para leerlo; menos que eso
#: ya no es confiable.
MM_POR_MODULO_MINIMO = 0.50
MM_POR_MODULO_OBJETIVO = 0.75

#: Zona de silencio del QR: 0 como FirmaEC (MARGIN = 0 en zxing), para que
#: el patrón de módulos ocupe el 100% del área del QR de forma idéntica.
MODULOS_MARGEN = 0

#: Grosor del marco y separación interna del recuadro, en puntos. Sin marco,
#: como el firmador oficial: además de parecerse, evita que una línea pegada al
#: QR le coma la zona de silencio y estorbe al lector.
BORDE = 0
SEPARACION = 1

#: Píxeles por módulo del QR incrustado. Alto para que el escalado al tamaño
#: final no coma módulos.
_PIXELES_POR_MODULO = 8

_PT_POR_MM = 72.0 / 25.4

#: Ubicación de las fuentes empotradas para el sello. FirmaEC usa CourierPrime
#: en lugar de la Courier base del PDF, así que la empaquetamos con el programa.
_DIR_FUENTES = Path(__file__).resolve().parent.parent / "recursos" / "fuentes"
_FUENTE_REGULAR = _DIR_FUENTES / "CourierPrime-Regular.ttf"
_FUENTE_NEGRITA = _DIR_FUENTES / "CourierPrime-Bold.ttf"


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


def partir_nombre(nombre: str, maximo: int = 19) -> list[str]:
    """Parte el nombre en líneas (nombres arriba, apellidos abajo), como hace FirmaEC.

    En un recuadro estándar entran ~19 caracteres por línea en Courier-Bold de
    6.25 pt. Si el titular tiene 4 palabras (2 nombres y 2 apellidos) o 3
    (1 nombre y 2 apellidos), se agrupan ordenadamente en vez de cortar
    palabra por palabra.
    """
    palabras = (nombre or "").split()
    if not palabras:
        return [""]
    if len(palabras) == 4:
        nombres = f"{palabras[0]} {palabras[1]}"
        apellidos = f"{palabras[2]} {palabras[3]}"
        if len(nombres) <= maximo and len(apellidos) <= maximo:
            return [nombres, apellidos]
    elif len(palabras) == 3:
        nombres = palabras[0]
        apellidos = f"{palabras[1]} {palabras[2]}"
        if len(nombres) <= maximo and len(apellidos) <= maximo:
            return [nombres, apellidos]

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
    """Lado del QR TAL COMO va a quedar dibujado en el documento."""
    w = rect[2] - rect[0]
    h = rect[3] - rect[1]
    if posicion_qr in ("izquierda", "derecha"):
        return max(1.0, float(min(h, w / 3.0)))
    return max(1.0, float(min(w, h / 2.0)))


#: Alto aproximado de las tres líneas del bloque de texto, en puntos.
_ALTO_TEXTO_ESTIMADO = 34


def _escapar_pdf_winansi(s: str) -> bytes:
    """Codifica una cadena en WinAnsi (cp1252) con escapes PDF para caracteres especiales."""
    res = []
    for c in s:
        b = c.encode("cp1252", "replace")[0]
        if c == "\\":
            res.append(b"\\\\")
        elif c == "(":
            res.append(b"\\(")
        elif c == ")":
            res.append(b"\\)")
        elif 32 <= b <= 126:
            res.append(bytes([b]))
        else:
            res.append(b"\\%03o" % b)
    return b"".join(res)


def _clases_sello():
    """Sello y estilo con el formato y centrado idéntico a FirmaEC."""
    import dataclasses
    import qrcode
    from pyhanko.pdf_utils import content
    from pyhanko.pdf_utils.font.opentype import GlyphAccumulatorFactory
    from pyhanko.pdf_utils.images import PdfImage
    from pyhanko.pdf_utils.layout import BoxConstraints
    from pyhanko.pdf_utils.text import pdf_name
    from pyhanko.stamp import QRStamp, QRStampStyle

    class SelloQrFirmaEc(QRStamp):
        def _qr_xobject(self):
            """Dibuja el QR como imagen, igual que FirmaEC."""
            codigo = qrcode.QRCode(
                error_correction=_nivel_correccion(),
                border=MODULOS_MARGEN,
                box_size=_PIXELES_POR_MODULO,
            )
            codigo.add_data(self.url)
            codigo.make()
            imagen = codigo.make_image(fill_color="black", back_color="white")
            pil = imagen.get_image().convert("L")
            contenido = PdfImage(
                pil,
                writer=self.writer,
                box=BoxConstraints(width=pil.width, height=pil.height),
            )
            return self.writer.add_object(contenido.as_form_xobject()), pil.width

        def render(self):
            """Renderiza el QR y las líneas de texto con CourierPrime, igual que FirmaEC."""
            qr_ref, natural_qr_size = self._qr_xobject()
            self.set_resource(
                category=content.ResourceType.XOBJECT,
                name=pdf_name("/QR"),
                value=qr_ref,
            )

            W = float(self.box.width)
            H = float(self.box.height)

            params = self.get_default_text_params()
            params.update(self.text_params or {})
            pie = params.get("pie", PIE_DEFAULT)
            encabezado = params.get("encabezado", ENCABEZADO)
            firmante = params.get("firmante", "")
            lineas_nombre = params.get("lineas_nombre") or partir_nombre(firmante)
            num_name_lines = len(lineas_nombre)

            posicion_qr = getattr(self.style, "posicion_nombre", POSICION_QR_DEFAULT)

            if posicion_qr == "izquierda":
                qr_size = min(H, W / 3.0)
                qr_scale = qr_size / natural_qr_size
                qr_x = 0.0
                qr_y = (H - qr_size) / 2.0
                x_text = max(qr_size + 0.67, W / 3.0)
            elif posicion_qr == "derecha":
                qr_size = min(H, W / 3.0)
                qr_scale = qr_size / natural_qr_size
                qr_x = W - qr_size
                qr_y = (H - qr_size) / 2.0
                x_text = 0.67
            elif posicion_qr == "arriba":
                qr_size = min(W, H / 2.0)
                qr_scale = qr_size / natural_qr_size
                qr_x = (W - qr_size) / 2.0
                qr_y = H - qr_size
                x_text = 0.0
            else:  # abajo
                qr_size = min(W, H / 2.0)
                qr_scale = qr_size / natural_qr_size
                qr_x = (W - qr_size) / 2.0
                qr_y = 0.0
                x_text = 0.0

            if posicion_qr in ("izquierda", "derecha"):
                avail_w = max(10.0, W - x_text)
                scale = min(H / 36.0, avail_w / 71.25)
            elif posicion_qr == "arriba":
                avail_h = max(10.0, H - qr_size)
                scale = min(avail_h / 36.0, W / 71.25)
            else:  # abajo
                avail_h = max(10.0, H - qr_size)
                scale = min(avail_h / 36.0, W / 71.25)

            f1_size = 3.25 * scale
            f2_size = 6.25 * scale

            font1_factory = GlyphAccumulatorFactory(
                str(_FUENTE_REGULAR), font_size=f1_size
            )
            font2_factory = GlyphAccumulatorFactory(
                str(_FUENTE_NEGRITA), font_size=f2_size
            )
            font1 = font1_factory.create_font_engine(self.writer)
            font2 = font2_factory.create_font_engine(self.writer)
            self.set_resource(
                category=content.ResourceType.FONT,
                name=pdf_name("/F1"),
                value=font1.as_resource(),
            )
            self.set_resource(
                category=content.ResourceType.FONT,
                name=pdf_name("/F2"),
                value=font2.as_resource(),
            )

            dy_1_2 = 4.28 * scale
            dy_2_3 = 5.42 * scale
            dy_name = 4.94 * scale

            total_dy = dy_1_2 + dy_2_3 + max(0, num_name_lines - 1) * dy_name

            if posicion_qr in ("izquierda", "derecha"):
                y1 = (H + total_dy) / 2.0 - 1.11 * scale
            elif posicion_qr == "arriba":
                avail_h = max(10.0, H - qr_size)
                y1 = (avail_h + total_dy) / 2.0 - 1.11 * scale
            else:  # abajo
                avail_h = max(10.0, H - qr_size)
                y1 = qr_size + (avail_h + total_dy) / 2.0 - 1.11 * scale

            y2 = y1 - dy_1_2
            y3 = y2 - dy_2_3

            def _comando_texto(fuente, engine, tamano, x, y, texto):
                if not texto:
                    return b""
                return (
                    b"q BT /%s %g Tf 1 0 0 1 %g %g Tm %s ET Q"
                    % (
                        fuente,
                        tamano,
                        x,
                        y,
                        engine.shape(texto).graphics_ops,
                    )
                )

            cmds = [b"q"]
            cmds.append(
                b"q %g 0 0 %g %g %g cm /QR Do Q"
                % (qr_scale, qr_scale, qr_x, qr_y)
            )
            cmds.append(
                _comando_texto(b"F1", font1, f1_size, x_text, y1, pie)
            )
            cmds.append(
                _comando_texto(b"F1", font1, f1_size, x_text, y2, encabezado)
            )
            curr_y = y3
            for linea in lineas_nombre:
                cmds.append(
                    _comando_texto(b"F2", font2, f2_size, x_text, curr_y, linea)
                )
                curr_y -= dy_name
            cmds.append(b"Q")
            return b" ".join(cmds)

    @dataclasses.dataclass(frozen=True)
    class EstiloQrFirmaEc(QRStampStyle):
        #: Posición del QR en texto
        posicion_nombre: str = POSICION_QR_DEFAULT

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

#: Cuánto del alto disponible puede ocupar el bloque de texto. El resto es aire.
_PROPORCION_TEXTO = 0.92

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
    """Cuerpo de la letra chica para que el bloque entre al lado del QR."""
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


def estilo_qr(
    pie: str = PIE_DEFAULT,
    tamano_qr: float | None = None,
    posicion_qr: str = POSICION_QR_DEFAULT,
    tamano_texto: float | None = None,
):
    """Construye el estilo de sello equivalente al de FirmaEC."""
    return _clases_sello()(
        stamp_text="%(pie)s\n%(encabezado)s\n%(firmante)s",
        posicion_nombre=posicion_qr,
        qr_position=_a_posicion_qr(posicion_qr),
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
