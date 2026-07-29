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


def calcular_lado_qr(
    payload: str,
    rect: tuple[int, int, int, int],
    posicion_qr: str = "izquierda",
    mm_por_modulo: float | None = None,
) -> float:
    """Cuánto QR entra en el recuadro, sin pasarse del tamaño necesario.

    La orientación cambia el lado que aprieta: con el QR al costado el límite es
    el alto del recuadro, y con el QR arriba o abajo pasa a serlo el ancho
    disponible menos lo que ocupa el texto.

    Con `mm_por_modulo=None` el QR llena el recuadro, que es lo que hace el
    firmador oficial: el tamaño lo decide quien dibuja la caja.
    """
    alto = (rect[3] - rect[1]) - 2 * (BORDE + SEPARACION)
    ancho = (rect[2] - rect[0]) - 2 * (BORDE + SEPARACION)
    if posicion_qr in ("arriba", "abajo"):
        # Apilado: el QR comparte el alto con el texto, así que se le reserva
        # sitio a las tres líneas del bloque.
        alto = alto - _ALTO_TEXTO_ESTIMADO
    disponible = min(alto, ancho)
    if mm_por_modulo is None:
        return max(1.0, disponible)
    return max(1.0, min(disponible, lado_qr_ideal(payload, mm_por_modulo)))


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

    class _CajaCompuesta:
        """Lo mínimo que TextStamp necesita saber del bloque de texto."""

        def __init__(self, ancho, alto):
            self.box = BoxConstraints(width=ancho, height=alto)

    class SelloQrFirmaEc(QRStamp):
        def _text_layout(self):
            """Dibuja el bloque con dos tipografías, como el firmador oficial.

            FirmaEC 5.1.0 pone la leyenda y el "Firmado electrónicamente por:"
            en Courier normal chico, y debajo el nombre en Courier negrita al
            doble de tamaño. pyHanko sólo sabe usar una fuente por caja de
            texto, así que se arman dos cajas y se apilan: la del nombre queda
            abajo, y la de las dos líneas se desplaza por encima.
            """
            estilo = self.style
            params = self.get_default_text_params()
            params.update(self.text_params or {})

            arriba = TextBox(
                estilo.text_box_style,
                writer=self.writer,
                resources=self.resources,
                box=None,
                font_name="F1",
            )
            arriba.content = "\n".join(
                [params.get("pie", ""), params.get("encabezado", "")]
            )
            comandos_arriba = arriba.render()

            nombre = TextBox(
                estilo.estilo_nombre,
                writer=self.writer,
                resources=self.resources,
                box=None,
                font_name="F2",
            )
            nombre.content = "\n".join(params.get("lineas_nombre") or [""])
            comandos_nombre = nombre.render()

            alto = arriba.box.height + nombre.box.height
            ancho = max(arriba.box.width, nombre.box.width)
            self.text_box = _CajaCompuesta(ancho, alto)

            # El origen de cada caja es su esquina inferior izquierda, así que
            # para poner las dos líneas arriba hay que subirlas la altura del
            # nombre.
            return b" ".join(
                [
                    b"q 1 0 0 1 0 %g cm" % nombre.box.height,
                    comandos_arriba,
                    b"Q",
                    comandos_nombre,
                ]
            )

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


#: Cuerpo de las dos líneas chicas del recuadro, en puntos.
TAMANO_TEXTO = 7


def estilo_qr(
    pie: str = PIE_DEFAULT,
    tamano_qr: float | None = None,
    posicion_qr: str = POSICION_QR_DEFAULT,
):
    """Construye el estilo de sello equivalente al de FirmaEC.

    Courier normal para las dos líneas de arriba y Courier negrita, al doble de
    cuerpo, para el nombre: es la proporción que usa el firmador oficial. Son
    tipografías estándar del PDF, así que no hace falta empotrar ningún archivo.
    """
    from pyhanko.pdf_utils.font.basic import COURIER_META, SimpleFontEngineFactory
    from pyhanko.pdf_utils.text import TextBoxStyle

    negrita = SimpleFontEngineFactory("Courier-Bold", 0.6, COURIER_META)
    return _clases_sello()(
        # El texto real lo compone el sello; esta plantilla queda como
        # descripción del bloque y para que el estilo siga siendo válido.
        stamp_text="%(pie)s\n%(encabezado)s\n%(firmante)s",
        text_box_style=TextBoxStyle(font_size=TAMANO_TEXTO),
        estilo_nombre=TextBoxStyle(
            font=negrita, font_size=int(TAMANO_TEXTO * PROPORCION_NOMBRE)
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
