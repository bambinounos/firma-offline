"""Firma de PDF: que salga firmado sin red, y que el documento no diga dos
fechas distintas.
"""

from datetime import datetime, timezone

import pytest

from firma_offline import ArchivoError, FirmaError
from firma_offline import certificados, pdf_firma, reloj


@pytest.fixture
def firmante_y_datos(p12_prueba, clave_p12):
    return certificados.cargar(p12_prueba, clave_p12)


def _atributo_cms(ruta, nombre):
    from pyhanko.pdf_utils.reader import PdfFileReader

    with open(ruta, "rb") as fh:
        firma = PdfFileReader(fh).embedded_signatures[0]
        for attr in firma.signer_info["signed_attrs"]:
            if attr["type"].native == nombre:
                return attr["values"][0].native
    return None


def _dict_firma(ruta, clave):
    from pyhanko.pdf_utils.reader import PdfFileReader

    with open(ruta, "rb") as fh:
        return PdfFileReader(fh).embedded_signatures[0].sig_object.get(clave)


def test_firma_un_pdf_sin_tocar_la_red(tmp_path, pdf_prueba, firmante_y_datos):
    firmante, datos = firmante_y_datos
    salida = tmp_path / "firmado.pdf"
    resultado = pdf_firma.firmar(
        pdf_prueba, firmante, datos, reloj.resolver(estado_dir=tmp_path), salida=salida
    )
    assert salida.is_file()
    assert resultado["campo"] == "Firma1"
    assert b"ByteRange" in salida.read_bytes()


def test_usa_el_mismo_subfiltro_que_firmaec(tmp_path, pdf_prueba, firmante_y_datos):
    """FirmaEC llama a iText con CryptoStandard.CMS -> /adbe.pkcs7.detached."""
    firmante, datos = firmante_y_datos
    salida = tmp_path / "firmado.pdf"
    pdf_firma.firmar(pdf_prueba, firmante, datos,
                     reloj.resolver(estado_dir=tmp_path), salida=salida)
    assert str(_dict_firma(salida, "/SubFilter")) == "/adbe.pkcs7.detached"


def test_la_fecha_declarada_queda_en_los_atributos_firmados(
    tmp_path, pdf_prueba, firmante_y_datos
):
    firmante, datos = firmante_y_datos
    salida = tmp_path / "firmado.pdf"
    marca = reloj.resolver("manual", "2026-07-28T09:15:00-05:00", estado_dir=tmp_path)
    pdf_firma.firmar(pdf_prueba, firmante, datos, marca, salida=salida)

    esperado = datetime(2026, 7, 28, 14, 15, tzinfo=timezone.utc)
    assert _atributo_cms(salida, "signing_time") == esperado


def test_el_documento_no_muestra_dos_fechas_distintas(
    tmp_path, pdf_prueba, firmante_y_datos
):
    """El /M del diccionario y el signing_time del CMS tienen que coincidir.

    Es el error fácil de cometer: cambiar sólo el texto visible y dejar que la
    firma diga otra hora.
    """
    firmante, datos = firmante_y_datos
    salida = tmp_path / "firmado.pdf"
    marca = reloj.resolver("manual", "2026-07-28T09:15:00-05:00", estado_dir=tmp_path)
    resultado = pdf_firma.firmar(pdf_prueba, firmante, datos, marca, salida=salida)

    momento_cms = _atributo_cms(salida, "signing_time")
    assert str(_dict_firma(salida, "/M")).startswith("D:20260728091500")
    assert momento_cms == marca.momento.astimezone(timezone.utc)
    assert "2026-07-28T09:15:00-05:00" in resultado["qr"]


def test_varias_firmas_se_encadenan_sin_pisarse(
    tmp_path, pdf_prueba, firmante_y_datos
):
    from pyhanko.pdf_utils.reader import PdfFileReader

    firmante, datos = firmante_y_datos
    marca = reloj.resolver(estado_dir=tmp_path)
    primera = tmp_path / "f1.pdf"
    segunda = tmp_path / "f2.pdf"
    pdf_firma.firmar(pdf_prueba, firmante, datos, marca, salida=primera)
    resultado = pdf_firma.firmar(
        primera, firmante, datos, marca, salida=segunda, rect=(60, 20, 350, 132)
    )
    assert resultado["campo"] == "Firma2"
    assert resultado["firmas_previas"] == 1
    with open(segunda, "rb") as fh:
        assert len(PdfFileReader(fh).embedded_signatures) == 2


def test_firma_invisible_no_dibuja_recuadro(tmp_path, pdf_prueba, firmante_y_datos):
    firmante, datos = firmante_y_datos
    salida = tmp_path / "firmado.pdf"
    resultado = pdf_firma.firmar(
        pdf_prueba, firmante, datos, reloj.resolver(estado_dir=tmp_path),
        salida=salida, visible=False,
    )
    assert resultado["visible"] is False
    assert resultado["legibilidad_qr"] is None
    assert salida.is_file()


def test_puede_firmar_en_la_ultima_pagina(tmp_path, pdf_tres_paginas, firmante_y_datos):
    firmante, datos = firmante_y_datos
    salida = tmp_path / "firmado.pdf"
    resultado = pdf_firma.firmar(
        pdf_tres_paginas, firmante, datos, reloj.resolver(estado_dir=tmp_path),
        salida=salida, pagina=-1,
    )
    assert resultado["pagina"] == -1
    assert salida.is_file()


def test_una_pagina_inexistente_lo_dice_claro(
    tmp_path, pdf_prueba, firmante_y_datos
):
    firmante, datos = firmante_y_datos
    with pytest.raises(FirmaError, match="página"):
        pdf_firma.firmar(
            pdf_prueba, firmante, datos, reloj.resolver(estado_dir=tmp_path),
            salida=tmp_path / "x.pdf", pagina=99,
        )


def test_no_deja_pisar_el_original(tmp_path, pdf_prueba, firmante_y_datos):
    firmante, datos = firmante_y_datos
    with pytest.raises(ArchivoError, match="original"):
        pdf_firma.firmar(
            pdf_prueba, firmante, datos, reloj.resolver(estado_dir=tmp_path),
            salida=pdf_prueba,
        )


def test_un_pdf_inexistente_lo_dice_claro(tmp_path, firmante_y_datos):
    firmante, datos = firmante_y_datos
    with pytest.raises(ArchivoError, match="No encuentro"):
        pdf_firma.firmar(
            tmp_path / "fantasma.pdf", firmante, datos,
            reloj.resolver(estado_dir=tmp_path),
        )


def test_el_recuadro_chico_avisa_pero_igual_firma(
    tmp_path, pdf_prueba, firmante_y_datos
):
    firmante, datos = firmante_y_datos
    salida = tmp_path / "firmado.pdf"
    resultado = pdf_firma.firmar(
        pdf_prueba, firmante, datos, reloj.resolver(estado_dir=tmp_path),
        salida=salida, rect=(280, 35, 410, 90),
    )
    assert salida.is_file()
    assert resultado["legibilidad_qr"]["legible"] is False
    assert any("mm por módulo" in a for a in resultado["avisos"])


# --- lote ---------------------------------------------------------------


def test_el_lote_firma_todo_y_no_se_detiene_en_el_que_falla(
    tmp_path, firmante_y_datos
):
    from conftest import construir_pdf

    firmante, datos = firmante_y_datos
    carpeta = tmp_path / "docs"
    carpeta.mkdir()
    for nombre in ("a.pdf", "b.pdf"):
        (carpeta / nombre).write_bytes(construir_pdf())
    (carpeta / "roto.pdf").write_bytes(b"esto no es un PDF")

    resultados = pdf_firma.firmar_lote(
        pdf_firma.listar_pdfs(carpeta), firmante, datos,
        reloj.resolver(estado_dir=tmp_path),
        directorio_salida=tmp_path / "salida",
    )
    firmados = [r for r in resultados if not r.get("error")]
    fallidos = [r for r in resultados if r.get("error")]
    assert len(firmados) == 2
    assert len(fallidos) == 1
    assert "roto.pdf" in fallidos[0]["entrada"]


def test_listar_pdfs_saltea_los_ya_firmados(tmp_path):
    from conftest import construir_pdf

    carpeta = tmp_path / "docs"
    carpeta.mkdir()
    (carpeta / "a.pdf").write_bytes(construir_pdf())
    (carpeta / "a_firmado.pdf").write_bytes(construir_pdf())
    assert [p.name for p in pdf_firma.listar_pdfs(carpeta)] == ["a.pdf"]


def test_firma_pdf_con_secciones_xref_hibridas(tmp_path, firmante_y_datos):
    """Los PDF generados por Excel o modificados por iText suelen tener secciones
    xref híbridas (/XRefStm). Deben firmarse sin fallar por strict=True."""
    from pathlib import Path

    firmante, datos = firmante_y_datos
    planillla = Path("/home/hellbamsa/Downloads/PLANILLLA.pdf")
    if not planillla.is_file():
        pytest.skip("PLANILLLA.pdf no disponible en este entorno")
    salida = tmp_path / "planillla_firmada.pdf"
    resultado = pdf_firma.firmar(
        planillla, firmante, datos, reloj.resolver(estado_dir=tmp_path), salida=salida
    )
    assert salida.is_file()
    assert resultado["campo"] == "Firma1"
    assert resultado["firmas_previas"] == 2

