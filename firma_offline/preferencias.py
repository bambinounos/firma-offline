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

#: Tamaño del QR. La clave es el nombre, el valor los milímetros por módulo a
#: los que se apunta; `None` significa "que llene el recuadro", que es lo que
#: hace el firmador oficial.
#:
#: Los números no son gustos: a 0.75 mm el QR se decodifica rasterizando la
#: página a 100 dpi, a 0.50 mm hace falta llegar a 300 dpi —resolución de
#: impresión— y por debajo deja de ser confiable. Medido comparando contra
#: FirmaEC.
TAMANOS_QR = {
    "comodo": 0.75,
    "estandar": 0.50,
    "caja": None,
}
TAMANO_QR_DEFECTO = "comodo"

DESCRIPCIONES_QR = {
    "comodo": "Grande. Se escanea de lejos y en pantalla, sin acercar el teléfono.",
    "estandar": "Del tamaño que dibuja FirmaEC (unos 90 pt). Ocupa menos; para "
                "escanearlo conviene imprimirlo o ampliarlo.",
    "caja": "Que llene el recuadro que dibujes, sin más. Es el comportamiento del "
            "firmador oficial: si el recuadro es chico el QR queda chico y puede "
            "no leerse — el programa avisa cuando pasa.",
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
    tamano = datos.get("tamano_qr")
    if tamano not in TAMANOS_QR:
        tamano = TAMANO_QR_DEFECTO
    return {"tamano_qr": tamano}


def guardar(estado_dir: str | Path, tamano_qr: str | None = None) -> dict:
    actuales = leer(estado_dir)
    if tamano_qr in TAMANOS_QR:
        actuales["tamano_qr"] = tamano_qr
    ruta = _ruta(estado_dir)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(
        json.dumps(actuales, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return actuales
