"""
Preferencias de apariencia que valen para todas las firmas.

Van aparte de lo que se elige documento a documento (dónde va el sello, qué
fecha, si lleva sello de tiempo) porque son decisiones de estilo que se toman
una vez: cómo se quiere que se vea el sello de esta empresa.
"""

from __future__ import annotations

import json
from pathlib import Path

ARCHIVO = "preferencias.json"

#: El sello no tiene un "tamaño de FirmaEC". En la versión 5.1.0 el operador
#: arrastra el recuadro y el sello lo llena, así que el tamaño es el que cada
#: quien dibuje: en el mismo PDF de referencia conviven una firma de 110x36 pt
#: y otra de 290x112. Por eso lo que se guarda acá es el tamaño QUE TÚ ELIGES,
#: y los modos de abajo son sólo atajos que lo rellenan.
#:
#: Tamaño del sello. Cada modo trae dos cosas:
#:
#:   mm_por_modulo  a cuántos milímetros por módulo se apunta; `None` significa
#:                  "que el QR llene el recuadro", que es lo que hace FirmaEC.
#:   rect           el recuadro por defecto, en puntos PDF sobre A4.
#:
#: El recuadro importa tanto como la densidad, y es lo que se pasó por alto la
#: primera vez: el QR del firmador oficial no es chico por una configuración,
#: es chico porque la caja que dibuja el operador es chica y el QR la llena.
#: Medido sobre un PDF real firmado con FirmaEC 5.1.0, esa caja era de
#: 110x36 pt, contra los 290x112 de acá.
#:
#: Los números salen de medir, no de gustos: a 0.75 mm por módulo el QR se
#: decodifica rasterizando la página a 100 dpi; a 0.50 mm hace falta llegar a
#: 300 —resolución de impresión—; por debajo deja de ser confiable.
TAMANOS_QR = {
    "comodo": {"mm_por_modulo": 0.75, "rect": (265, 20, 555, 132)},
    "firmaec": {"mm_por_modulo": None, "rect": (445, 30, 555, 66)},
    # En "caja" manda lo que dibuje el operador; este recuadro es sólo el punto
    # de partida del primer clic, y se elige intermedio para no imponer ni el
    # grande ni el diminuto.
    "caja": {"mm_por_modulo": None, "rect": (375, 25, 555, 95)},
}
TAMANO_QR_DEFECTO = "comodo"

#: Límites de lo que se puede pedir a mano, en puntos.
ANCHO_MINIMO, ANCHO_MAXIMO = 60, 560
ALTO_MINIMO, ALTO_MAXIMO = 24, 300

#: Esquina donde se ancla el recuadro por defecto (abajo a la derecha de A4).
#: Sólo importa cuando se firma por consola sin indicar --pos; en la web el
#: recuadro va donde se haga clic.
_ANCLA_X, _ANCLA_Y = 555, 20

#: Nombre viejo, por si quedó guardado o en un guion.
ALIAS_TAMANOS = {"estandar": "firmaec"}

DESCRIPCIONES_QR = {
    "comodo": "Grande (290x112 pt). Se escanea de lejos y en pantalla, sin "
              "acercar el teléfono.",
    "firmaec": "Igual al del firmador oficial (110x36 pt). Discreto, pero a ese "
               "tamaño el QR queda decorativo: ni el de FirmaEC se puede escanear "
               "sin ampliarlo mucho.",
    "caja": "Tú decides el tamaño arrastrando. El QR llena el recuadro que "
            "dibujes y los clics siguientes reutilizan esa medida. Recuadro "
            "chico, QR chico: el programa avisa cuando queda ilegible.",
}


def _ruta(estado_dir: str | Path) -> Path:
    return Path(estado_dir) / ARCHIVO


def leer(estado_dir: str | Path) -> dict:
    datos = {}
    ruta = _ruta(estado_dir)
    if ruta.is_file():
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8")) or {}
        except (ValueError, OSError):
            datos = {}
    tamano = ALIAS_TAMANOS.get(datos.get("tamano_qr"), datos.get("tamano_qr"))
    if tamano not in TAMANOS_QR:
        tamano = TAMANO_QR_DEFECTO

    base = TAMANOS_QR[tamano]["rect"]
    ancho = _acotar(datos.get("ancho_pt"), base[2] - base[0], ANCHO_MINIMO, ANCHO_MAXIMO)
    alto = _acotar(datos.get("alto_pt"), base[3] - base[1], ALTO_MINIMO, ALTO_MAXIMO)
    return {"tamano_qr": tamano, "ancho_pt": ancho, "alto_pt": alto}


def _acotar(valor, defecto: int, minimo: int, maximo: int) -> int:
    try:
        numero = int(round(float(valor)))
    except (TypeError, ValueError):
        return defecto
    return max(minimo, min(maximo, numero))


def ajustes_qr(estado_dir: str | Path) -> dict:
    """Densidad y recuadro que se van a usar.

    El recuadro sale del tamaño elegido, anclado abajo a la derecha de la hoja.
    """
    prefs = leer(estado_dir)
    ancho, alto = prefs["ancho_pt"], prefs["alto_pt"]
    return {
        "mm_por_modulo": TAMANOS_QR[prefs["tamano_qr"]]["mm_por_modulo"],
        "rect": (_ANCLA_X - ancho, _ANCLA_Y, _ANCLA_X, _ANCLA_Y + alto),
        "ancho_pt": ancho,
        "alto_pt": alto,
    }


def guardar(
    estado_dir: str | Path,
    tamano_qr: str | None = None,
    ancho_pt=None,
    alto_pt=None,
) -> dict:
    """Guarda el modo y, si vienen, las medidas exactas.

    Cambiar de modo sin dar medidas adopta las del modo: así los atajos siguen
    sirviendo. Dar medidas manda sobre el atajo.
    """
    actuales = leer(estado_dir)
    tamano_qr = ALIAS_TAMANOS.get(tamano_qr, tamano_qr)
    if tamano_qr in TAMANOS_QR and tamano_qr != actuales["tamano_qr"]:
        base = TAMANOS_QR[tamano_qr]["rect"]
        actuales["ancho_pt"] = base[2] - base[0]
        actuales["alto_pt"] = base[3] - base[1]
    if tamano_qr in TAMANOS_QR:
        actuales["tamano_qr"] = tamano_qr
    if ancho_pt is not None:
        actuales["ancho_pt"] = _acotar(
            ancho_pt, actuales["ancho_pt"], ANCHO_MINIMO, ANCHO_MAXIMO
        )
    if alto_pt is not None:
        actuales["alto_pt"] = _acotar(
            alto_pt, actuales["alto_pt"], ALTO_MINIMO, ALTO_MAXIMO
        )
    ruta = _ruta(estado_dir)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(
        json.dumps(actuales, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return actuales
