"""
Fuente de hora para la firma.

Este módulo existe porque es el punto exacto donde FirmaEC se rinde sin internet:
su librería llama a `https://api.firmadigital.gob.ec/api/fecha-hora` y si no hay
respuesta lanza `HoraServidorException`. Acá la hora se resuelve localmente y
siempre queda etiquetada con su procedencia, para no confundir una fecha de
reloj con un sello de tiempo acreditado.

Tres modos:
    sistema  reloj del equipo (default). Firma siempre, aislado.
    manual   fecha que declara el operador (--fecha). Útil cuando el equipo no
             tiene batería de RTC o el reloj está corrido. Queda marcada como
             DECLARADA y se avisa la diferencia contra el reloj.
    tsa      hay internet: el sello lo pone una autoridad RFC-3161. Es el único
             modo cuya hora es oponible a un tercero.

Además guarda la última hora conocida para detectar que el reloj retrocedió.
Avisa, no bloquea: en una máquina sin RTC el retroceso es real y frecuente, y
dejar al operador sin poder firmar sería peor que la advertencia.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import RelojError

MODO_SISTEMA = "sistema"
MODO_MANUAL = "manual"
MODO_TSA = "tsa"
MODOS = (MODO_SISTEMA, MODO_MANUAL, MODO_TSA)

#: Diferencia a partir de la cual se avisa que la fecha manual no coincide
#: con el reloj del equipo.
TOLERANCIA_DISCREPANCIA = timedelta(minutes=5)

#: Margen antes de considerar que el reloj retrocedió (evita ruido por NTP).
TOLERANCIA_RETROCESO = timedelta(minutes=5)

ARCHIVO_ESTADO = "reloj.json"


@dataclass(frozen=True)
class Marca:
    """Una marca de tiempo resuelta, con su procedencia a la vista."""

    momento: datetime
    modo: str
    declarada: bool = False
    avisos: tuple[str, ...] = field(default_factory=tuple)

    @property
    def oponible(self) -> bool:
        """¿Esta hora se le puede oponer a un tercero?

        Solo si la puso una autoridad de sellado. Un reloj local —por bien que
        ande— no prueba nada frente a alguien que no confía en tu equipo.
        """
        return self.modo == MODO_TSA

    @property
    def iso(self) -> str:
        return self.momento.isoformat()

    def descripcion(self) -> str:
        if self.modo == MODO_TSA:
            return "sellada por autoridad de tiempo"
        if self.declarada:
            return "declarada por el operador"
        return "reloj del equipo"

    def a_dict(self) -> dict:
        return {
            "momento": self.iso,
            "modo": self.modo,
            "declarada": self.declarada,
            "oponible": self.oponible,
            "descripcion": self.descripcion(),
            "avisos": list(self.avisos),
        }


def ahora() -> datetime:
    """Hora del equipo, siempre con zona horaria explícita."""
    return datetime.now().astimezone()


def parsear_fecha(texto: str, huso_minutos: int | None = None) -> datetime:
    """Interpreta una fecha ISO-8601.

    Si la fecha no trae zona horaria hay que decidir cuál es, y esa decisión
    importa: el operador escribe la hora de su reloj de pared. Cuando el
    programa corre en un contenedor —que casi siempre está en UTC— asumir "la
    zona del equipo" desplaza la hora cinco horas sin que nadie lo note.

    Por eso `huso_minutos` permite indicar el desfase real del operador (lo que
    devuelve el navegador). Sin ese dato se usa la zona del equipo, que es lo
    correcto para el uso directo desde la terminal.
    """
    if not texto or not texto.strip():
        raise RelojError("La fecha indicada está vacía.")
    crudo = texto.strip().replace("Z", "+00:00")
    try:
        momento = datetime.fromisoformat(crudo)
    except ValueError as exc:
        raise RelojError(
            f"No entiendo la fecha '{texto}'. Usa formato de 24 horas, "
            f"por ejemplo 2026-07-28 09:15:00 o 2026-07-28T09:15:00-05:00."
        ) from exc
    if momento.tzinfo is None:
        if huso_minutos is not None:
            momento = momento.replace(
                tzinfo=timezone(timedelta(minutes=huso_minutos))
            )
        else:
            momento = momento.astimezone()
    return momento


def _ruta_estado(estado_dir: str | Path | None) -> Path | None:
    if estado_dir is None:
        return None
    return Path(estado_dir) / ARCHIVO_ESTADO


def _leer_ultima_hora(ruta: Path | None) -> datetime | None:
    if ruta is None or not ruta.is_file():
        return None
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datetime.fromisoformat(datos["ultima_hora_vista"])
    except (ValueError, KeyError, OSError):
        # Un estado corrupto no puede impedir firmar; se regenera solo.
        return None


def _guardar_ultima_hora(ruta: Path | None, momento: datetime) -> None:
    if ruta is None:
        return
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(
            json.dumps(
                {"ultima_hora_vista": momento.isoformat()},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


def _formato_delta(delta: timedelta) -> str:
    segundos = int(abs(delta).total_seconds())
    dias, resto = divmod(segundos, 86400)
    horas, resto = divmod(resto, 3600)
    minutos = resto // 60
    partes = []
    if dias:
        partes.append(f"{dias} día{'s' if dias != 1 else ''}")
    if horas:
        partes.append(f"{horas} h")
    if minutos or not partes:
        partes.append(f"{minutos} min")
    return " ".join(partes)


def resolver(
    modo: str = MODO_SISTEMA,
    fecha_manual: str | datetime | None = None,
    estado_dir: str | Path | None = None,
    huso_minutos: int | None = None,
) -> Marca:
    """Devuelve la marca de tiempo a usar, con sus advertencias.

    En modo `tsa` la hora que devuelve es la del equipo: sirve para el bloque
    visible, mientras que el sello real lo pone la autoridad durante la firma.
    """
    if modo not in MODOS:
        raise RelojError(
            f"Modo de reloj desconocido: '{modo}'. Opciones: {', '.join(MODOS)}."
        )

    reloj_equipo = ahora()
    avisos: list[str] = []

    ruta_estado = _ruta_estado(estado_dir)
    ultima = _leer_ultima_hora(ruta_estado)
    if ultima is not None and reloj_equipo < ultima - TOLERANCIA_RETROCESO:
        avisos.append(
            f"El reloj del equipo retrocedió {_formato_delta(ultima - reloj_equipo)} "
            f"respecto de la última vez que se usó ({ultima.isoformat()}). "
            f"Si la máquina no tiene batería de reloj, corrige la fecha o usa "
            f"--fecha para declararla."
        )

    if modo == MODO_MANUAL:
        if fecha_manual is None:
            raise RelojError(
                "El modo manual necesita una fecha: usa --fecha "
                "'2026-07-28T09:15:00-05:00'."
            )
        momento = (
            fecha_manual
            if isinstance(fecha_manual, datetime)
            else parsear_fecha(fecha_manual, huso_minutos=huso_minutos)
        )
        if momento.tzinfo is None:
            momento = momento.astimezone()
        diferencia = momento - reloj_equipo
        if abs(diferencia) > TOLERANCIA_DISCREPANCIA:
            sentido = "adelante" if diferencia > timedelta(0) else "atrás"
            avisos.append(
                f"La fecha declarada está {_formato_delta(diferencia)} {sentido} "
                f"del reloj del equipo ({reloj_equipo.isoformat()}). Queda "
                f"registrada como declarada por el operador, no como sello de tiempo."
            )
        marca = Marca(
            momento=momento, modo=MODO_MANUAL, declarada=True, avisos=tuple(avisos)
        )
    else:
        momento = reloj_equipo
        if huso_minutos is not None:
            # Mismo instante, expresado en la zona del operador. El contenedor
            # corre en UTC y sin esto la firma queda con "+00:00": el instante
            # es correcto, pero quien lea el documento ve una hora que no es la
            # de su reloj y parece un error.
            momento = momento.astimezone(timezone(timedelta(minutes=huso_minutos)))
        marca = Marca(momento=momento, modo=modo, avisos=tuple(avisos))

    _guardar_ultima_hora(ruta_estado, max(reloj_equipo, ultima or reloj_equipo))
    return marca
