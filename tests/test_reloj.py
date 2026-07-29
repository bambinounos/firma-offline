"""La hora es el punto donde FirmaEC se rinde sin internet, así que su
comportamiento tiene que estar clavado: que nunca bloquee, que nunca mienta
sobre de dónde salió la fecha, y que avise cuando algo no cuadra.
"""

from datetime import datetime, timedelta, timezone

import pytest

from firma_offline import RelojError
from firma_offline import reloj


def test_modo_sistema_no_declara_ni_es_oponible(tmp_path):
    marca = reloj.resolver(estado_dir=tmp_path)
    assert marca.modo == reloj.MODO_SISTEMA
    assert marca.declarada is False
    assert marca.oponible is False
    assert marca.descripcion() == "reloj del equipo"


def test_modo_manual_usa_la_fecha_declarada(tmp_path):
    marca = reloj.resolver("manual", "2026-07-28T09:15:00-05:00", estado_dir=tmp_path)
    assert marca.momento == datetime(
        2026, 7, 28, 9, 15, tzinfo=timezone(timedelta(hours=-5))
    )
    assert marca.declarada is True
    assert marca.descripcion() == "declarada por el operador"


def test_solo_el_sello_de_una_autoridad_es_oponible(tmp_path):
    assert reloj.resolver("tsa", estado_dir=tmp_path).oponible is True
    assert reloj.resolver("manual", "2026-07-28T09:15:00-05:00",
                          estado_dir=tmp_path).oponible is False


def test_una_fecha_manual_lejana_avisa_la_diferencia(tmp_path):
    lejana = (reloj.ahora() - timedelta(days=3)).isoformat()
    marca = reloj.resolver("manual", lejana, estado_dir=tmp_path)
    assert marca.avisos
    aviso = marca.avisos[0]
    assert "declarada" in aviso
    assert "atrás" in aviso


def test_una_fecha_manual_cercana_no_molesta(tmp_path):
    cercana = (reloj.ahora() + timedelta(minutes=1)).isoformat()
    assert reloj.resolver("manual", cercana, estado_dir=tmp_path).avisos == ()


def test_el_modo_manual_exige_fecha(tmp_path):
    with pytest.raises(RelojError, match="--fecha"):
        reloj.resolver("manual", None, estado_dir=tmp_path)


def test_modo_inexistente_lo_dice_con_las_opciones(tmp_path):
    with pytest.raises(RelojError, match="sistema"):
        reloj.resolver("magico", estado_dir=tmp_path)


@pytest.mark.parametrize(
    "texto", ["2026-07-28T09:15:00-05:00", "2026-07-28 09:15", "2026-07-28T14:15:00Z"]
)
def test_parsear_fecha_acepta_las_formas_usuales(texto):
    assert reloj.parsear_fecha(texto).tzinfo is not None


@pytest.mark.parametrize("texto", ["", "   ", "28/07/2026", "ayer"])
def test_parsear_fecha_rechaza_lo_que_no_entiende(texto):
    with pytest.raises(RelojError):
        reloj.parsear_fecha(texto)


def test_un_reloj_que_retrocede_avisa_pero_deja_firmar(tmp_path):
    futuro = reloj.ahora() + timedelta(days=10)
    (tmp_path / reloj.ARCHIVO_ESTADO).write_text(
        f'{{"ultima_hora_vista": "{futuro.isoformat()}"}}', encoding="utf-8"
    )
    marca = reloj.resolver(estado_dir=tmp_path)
    assert marca.momento is not None  # firmó igual
    assert any("retrocedió" in a for a in marca.avisos)


def test_un_estado_corrupto_no_impide_firmar(tmp_path):
    (tmp_path / reloj.ARCHIVO_ESTADO).write_text("{esto no es json", encoding="utf-8")
    marca = reloj.resolver(estado_dir=tmp_path)
    assert marca.avisos == ()


def test_la_ultima_hora_vista_no_retrocede(tmp_path):
    reloj.resolver(estado_dir=tmp_path)
    guardado = (tmp_path / reloj.ARCHIVO_ESTADO).read_text(encoding="utf-8")
    primera = reloj.datetime.fromisoformat(
        __import__("json").loads(guardado)["ultima_hora_vista"]
    )
    # una fecha manual vieja no debe pisar el máximo histórico
    reloj.resolver("manual", "2020-01-01T00:00:00-05:00", estado_dir=tmp_path)
    segunda = reloj.datetime.fromisoformat(
        __import__("json").loads(
            (tmp_path / reloj.ARCHIVO_ESTADO).read_text(encoding="utf-8")
        )["ultima_hora_vista"]
    )
    assert segunda >= primera


def test_sin_directorio_de_estado_igual_funciona():
    assert reloj.resolver(estado_dir=None).momento is not None


def test_la_fecha_declarada_usa_el_huso_del_operador(tmp_path):
    """El caso que corrompió una firma real: el operador escribe 14:45 de su
    reloj, el contenedor corre en UTC, y sin el desfase del navegador la firma
    queda grabada cinco horas corrida."""
    marca = reloj.resolver(
        "manual", "2026-07-14 14:45:00", estado_dir=tmp_path, huso_minutos=-300
    )
    assert marca.momento.utcoffset() == timedelta(hours=-5)
    assert marca.momento.hour == 14
    assert marca.momento.astimezone(timezone.utc).hour == 19


def test_una_fecha_con_huso_explicito_manda_sobre_el_del_navegador(tmp_path):
    marca = reloj.resolver(
        "manual", "2026-07-14T14:45:00+02:00", estado_dir=tmp_path, huso_minutos=-300
    )
    assert marca.momento.utcoffset() == timedelta(hours=2)


def test_la_fecha_manual_admite_segundos(tmp_path):
    marca = reloj.resolver("manual", "2026-07-28 21:47:33", estado_dir=tmp_path)
    assert (marca.momento.hour, marca.momento.minute, marca.momento.second) == (
        21, 47, 33,
    )


def test_la_hora_del_equipo_se_muestra_en_la_zona_del_operador(tmp_path):
    """El contenedor corre en UTC. El instante siempre fue correcto, pero la
    firma quedaba escrita con '+00:00' y quien la leía veía una hora que no era
    la de su reloj."""
    marca = reloj.resolver(estado_dir=tmp_path, huso_minutos=-300)
    assert marca.momento.utcoffset() == timedelta(hours=-5)


def test_convertir_la_zona_no_cambia_el_instante(tmp_path):
    con_zona = reloj.resolver(estado_dir=tmp_path, huso_minutos=-300).momento
    sin_zona = reloj.resolver(estado_dir=tmp_path).momento
    assert abs((con_zona - sin_zona).total_seconds()) < 2
