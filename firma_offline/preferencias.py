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
    return {"tamano_qr": tamano}


def ajustes_qr(estado_dir: str | Path) -> dict:
    """Densidad y recuadro por defecto del modo elegido."""
    return TAMANOS_QR[leer(estado_dir)["tamano_qr"]]


def guardar(estado_dir: str | Path, tamano_qr: str | None = None) -> dict:
    actuales = leer(estado_dir)
    tamano_qr = ALIAS_TAMANOS.get(tamano_qr, tamano_qr)
    if tamano_qr in TAMANOS_QR:
        actuales["tamano_qr"] = tamano_qr
    ruta = _ruta(estado_dir)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(
        json.dumps(actuales, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return actuales
