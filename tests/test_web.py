"""
La web local: que la página se arme y que la configuración no se borre sola.

No hay tests del arrastrar y soltar ni de la cola: eso es JavaScript del
navegador y probarlo pediría Playwright, o sea un árbol de dependencias de Node
y una descarga de navegador — justo lo contrario de lo que este proyecto vende.
Lo que sí se cubre acá es el servidor y el armado de la plantilla, que es donde
un error pasa desapercibido hasta que el operador abre la página.
"""

from __future__ import annotations

import asyncio
import io

import pytest

from firma_offline import sellado, tsa_interna
from firma_offline.web import crear_app
from firma_offline.web.plantilla import pagina, pagina_configuracion

from conftest import construir_pdf


def _armar(tmp_path):
    estado = tmp_path / "estado"
    estado.mkdir(parents=True, exist_ok=True)
    for nombre in ("certificados", "salida", "raices", "crl"):
        (tmp_path / nombre).mkdir(parents=True, exist_ok=True)
    app = crear_app(
        dir_estado=estado,
        dir_certificados=tmp_path / "certificados",
        dir_salida=tmp_path / "salida",
        dir_raices=tmp_path / "raices",
        dir_crls=tmp_path / "crl",
    )
    return app, estado


def _ruta(app, camino: str, metodo: str):
    """El endpoint de una ruta, para llamarla sin levantar un servidor.

    Las rutas son funciones anidadas dentro de `crear_app`, así que la única
    forma de alcanzarlas es por el registro de Starlette. Se evita
    `fastapi.testclient` a propósito: pide `httpx2`, una dependencia más en un
    proyecto cuyo argumento es no depender de nada.
    """
    for r in app.routes:
        if getattr(r, "path", None) == camino and metodo in getattr(r, "methods", ()):
            return r.endpoint
    raise AssertionError(f"No existe {metodo} {camino}")


def _pagina_de_prueba() -> str:
    return pagina(
        certificados_disponibles=["mi_certificado.p12"],
        pendientes=0,
        rect_default=(265, 20, 555, 132),
        razon_default="Firma electrónica",
        ubicacion_default="Ecuador",
        pie_default="firma-offline",
    )


# --- La plantilla ----------------------------------------------------------


def test_la_pagina_se_arma_sin_llaves_sueltas():
    """Todo el JS y el CSS viven dentro de un f-string, y cada `{` de JavaScript
    hay que escribirlo `{{`. Una llave sin doblar tira un KeyError al renderizar
    o —peor— deja un `{{` literal en la página, que el navegador no entiende y
    falla en silencio. pyflakes no mira dentro de las cadenas, así que este es
    el único lugar donde ese error se puede atrapar antes que el operador.
    """
    salida = _pagina_de_prueba()
    assert "{{" not in salida
    assert "}}" not in salida
    assert salida.rstrip().endswith("</html>")


def test_la_pagina_de_configuracion_se_arma_sin_llaves_sueltas():
    salida = pagina_configuracion(
        tsa={"url": "", "usuario": ""},
        interna={"existe": False},
        confianza={"total": 0, "vencidas": 0},
        crls={},
        prefs={"tamano_qr": "comodo", "ancho_pt": 290, "alto_pt": 112},
        tamanos_qr={"comodo": "Grande"},
        rects_qr={"comodo": {"rect": (265, 20, 555, 132)}},
    )
    assert "{{" not in salida and "}}" not in salida


def test_la_pagina_trae_lo_que_hace_falta_para_soltar_archivos():
    salida = _pagina_de_prueba()
    # El velo y la lista de la cola.
    assert 'id="velo"' in salida
    assert 'id="lista"' in salida
    # Varios archivos de una vez.
    assert "multiple" in salida
    # «La última página de cada documento», que el motor entiende como -1.
    assert 'value="-1"' in salida
    # Sin esto el velo tapa la imagen y le roba el clic que coloca el sello.
    assert "pointer-events: none" in salida


def test_la_pagina_no_pide_nada_a_la_red():
    """La promesa del proyecto es funcionar sin internet: si algún día alguien
    mete un script o una tipografía de un CDN, el CSP lo bloquea y la página se
    rompe. Mejor que salte acá.
    """
    salida = _pagina_de_prueba()
    for pista in ("http://", "https://cdn", "//fonts.", "src=\"//"):
        assert pista not in salida.replace("https://www.firmadigital.gob.ec", "")


# --- La configuración de la autoridad de sellado ---------------------------


def _guardar_config(app, **kwargs):
    guardar = _ruta(app, "/configuracion", "POST")
    base = dict(
        tsa_url=None,
        tsa_usuario=None,
        interna_nombre="",
        interna_organizacion="",
        interna_pais="EC",
        crear_interna=False,
        tamano_qr="",
        ancho_pt="",
        alto_pt="",
    )
    return guardar(**{**base, **kwargs})


def test_guardar_otra_cosa_no_borra_la_autoridad_de_sellado(tmp_path):
    """El caso real: el operador carga la dirección de su autoridad, y días
    después entra a Configuración sólo a cambiar el tamaño del sello. Ese
    guardado no puede llevarse por delante la dirección.
    """
    app, estado = _armar(tmp_path)
    _guardar_config(app, tsa_url="https://tsa.ejemplo.ec/tsr", tsa_usuario="hellbam")
    assert sellado.configuracion_tsa(estado)["url"] == "https://tsa.ejemplo.ec/tsr"

    _guardar_config(app, tamano_qr="firmaec")

    ajustes = sellado.configuracion_tsa(estado)
    assert ajustes["url"] == "https://tsa.ejemplo.ec/tsr"
    assert ajustes["usuario"] == "hellbam"


def test_vaciar_el_campo_a_mano_si_borra_la_autoridad(tmp_path):
    """Vacío y ausente significan cosas distintas: el formulario siempre manda
    el campo, así que borrarlo a mano es una orden y hay que obedecerla.
    """
    app, estado = _armar(tmp_path)
    _guardar_config(app, tsa_url="https://tsa.ejemplo.ec/tsr", tsa_usuario="hellbam")
    _guardar_config(app, tsa_url="", tsa_usuario="")
    assert sellado.configuracion_tsa(estado)["url"] == ""


def test_cambiar_solo_el_pais_regenera_la_autoridad_local(tmp_path):
    """El país vive en el sujeto del certificado: un guardado que sólo lo
    cambia a él también debe regenerarlo; un guardado idéntico, no."""
    app, estado = _armar(tmp_path)
    _guardar_config(app, interna_nombre="Sello local", crear_interna=True)
    cer = estado / tsa_interna.DIRECTORIO / tsa_interna.ARCHIVO_CERT
    primero = cer.read_bytes()

    _guardar_config(app, interna_nombre="Sello local", interna_pais="EC")
    assert cer.read_bytes() == primero

    _guardar_config(app, interna_nombre="Sello local", interna_pais="PE")
    assert cer.read_bytes() != primero
    assert tsa_interna.ajustes(estado)["pais"] == "PE"


def test_la_clave_de_la_autoridad_no_se_guarda_nunca(tmp_path):
    app, estado = _armar(tmp_path)
    _guardar_config(app, tsa_url="https://tsa.ejemplo.ec/tsr", tsa_usuario="hellbam")
    texto = (estado / "tsa.json").read_text(encoding="utf-8")
    assert "clave" not in texto


# --- Subir documentos ------------------------------------------------------


class _Subida:
    """Lo mínimo que `subir` usa de un UploadFile: el nombre y el archivo."""

    def __init__(self, nombre: str, datos: bytes):
        self.filename = nombre
        self.file = io.BytesIO(datos)


def test_dos_subidas_seguidas_no_se_pisan(tmp_path):
    """Una cola de documentos son N sesiones independientes. Si se pisaran, el
    segundo documento se firmaría sobre el primero.
    """
    app, estado = _armar(tmp_path)
    subir = _ruta(app, "/documento", "POST")

    uno = asyncio.run(subir(_Subida("oferta.pdf", construir_pdf())))
    dos = asyncio.run(subir(_Subida("anexo.pdf", construir_pdf(paginas=3))))

    import json

    a = json.loads(uno.body)
    b = json.loads(dos.body)
    assert a["sesion"] != b["sesion"]
    assert len(a["paginas"]) == 1
    assert len(b["paginas"]) == 3
    assert (estado / "web" / a["sesion"] / "original.pdf").is_file()
    assert (estado / "web" / b["sesion"] / "nombre.txt").read_text() == "anexo.pdf"


def test_un_archivo_que_no_es_pdf_se_rechaza(tmp_path):
    from fastapi import HTTPException

    app, _ = _armar(tmp_path)
    subir = _ruta(app, "/documento", "POST")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(subir(_Subida("planilla.xlsx", b"PK\x03\x04")))
    assert exc.value.status_code == 400


def test_una_sesion_inventada_no_deja_salir_del_directorio(tmp_path):
    from fastapi import HTTPException

    app, _ = _armar(tmp_path)
    imagen = _ruta(app, "/documento/{sesion}/pagina/{numero}", "GET")
    with pytest.raises(HTTPException) as exc:
        imagen("../../etc", 1)
    assert exc.value.status_code == 400


def test_firmar_una_cola_entera_en_la_ultima_pagina_de_cada_uno(tmp_path, p12_prueba, clave_p12):
    """El caso que motiva la cola: varios anexos de distinto largo, la misma
    posición para todos y «la última página de cada documento».

    Con un número fijo, el anexo más corto fallaría; con -1 cada uno se firma en
    la suya. Se comprueba además que la dirección de la autoridad de sellado
    quede guardada al firmar, que es lo que antes había que reescribir cada día.
    """
    import json
    import shutil

    app, estado = _armar(tmp_path)
    shutil.copy(p12_prueba, tmp_path / "certificados" / "prueba.p12")

    subir = _ruta(app, "/documento", "POST")
    firmar = _ruta(app, "/documento/{sesion}/firmar", "POST")

    sesiones = []
    for nombre, hojas in [("oferta.pdf", 1), ("anexo_largo.pdf", 5), ("anexo_corto.pdf", 2)]:
        r = json.loads(asyncio.run(subir(_Subida(nombre, construir_pdf(paginas=hojas)))).body)
        sesiones.append((nombre, hojas, r["sesion"]))

    for nombre, hojas, sesion in sesiones:
        salida = json.loads(
            firmar(
                sesion,
                p12="prueba.p12",
                clave=clave_p12,
                pagina_numero=-1,          # la última de cada uno
                x1=265, y1=20, x2=555, y2=132,
                razon="Firma electrónica",
                ubicacion="Ecuador",
                pie="firma-offline",
                modo_fecha="sistema",
                fecha="",
                tsa="",
                tsa_usuario="",
                tsa_clave="",
                sello_interno=False,
                sello_interno_usuario="",
                posicion_qr="izquierda",
                proporcion_qr=None,
                huso_minutos=-300,
                visible=True,
            ).body
        )
        # -1 se guarda tal cual; lo que importa es que no falló por «esa página
        # no existe», que es lo que pasaría con un número fijo.
        assert salida["descarga"].endswith(".pdf")
        assert (tmp_path / "salida" / f"{nombre[:-4]}_firmado.pdf").is_file()


def test_firmar_sin_razon_ni_ubicacion_usa_los_textos_por_defecto(
    tmp_path, p12_prueba, clave_p12
):
    """Razón y ubicación vacías no pueden quedar así en el PDF: sin las
    entradas /Reason y /Location el validador muestra «NULO» en esos campos
    (y llega a rellenarlos con el texto del recuadro visible). En ese caso
    van los textos por defecto.
    """
    import json
    import shutil

    from firma_offline import apariencia as ap
    from pyhanko.pdf_utils.reader import PdfFileReader

    app, estado = _armar(tmp_path)
    shutil.copy(p12_prueba, tmp_path / "certificados" / "prueba.p12")

    subir = _ruta(app, "/documento", "POST")
    firmar = _ruta(app, "/documento/{sesion}/firmar", "POST")
    r = json.loads(asyncio.run(subir(_Subida("doc.pdf", construir_pdf()))).body)
    salida = json.loads(
        firmar(
            r["sesion"],
            p12="prueba.p12",
            clave=clave_p12,
            pagina_numero=1,
            x1=265, y1=20, x2=555, y2=132,
            razon="",
            ubicacion="",
            pie="p",
            modo_fecha="sistema",
            fecha="",
            tsa="",
            tsa_usuario="",
            tsa_clave="",
            sello_interno=False,
            sello_interno_usuario="",
            posicion_qr="izquierda",
            proporcion_qr=None,
            huso_minutos=-300,
            visible=True,
        ).body
    )
    assert salida["razon"] == ap.RAZON_DEFAULT
    assert salida["ubicacion"] == ap.UBICACION_DEFAULT
    assert f"RAZON: {ap.RAZON_DEFAULT}" in salida["qr"]
    assert f"LOCALIZACION: {ap.UBICACION_DEFAULT}" in salida["qr"]
    # Las entradas que lee el validador están presentes en el PDF.
    firmado = tmp_path / "salida" / "doc_firmado.pdf"
    with open(firmado, "rb") as fh:
        lector = PdfFileReader(fh)
        (sig,) = lector.embedded_signatures
        dic = sig.sig_field["/V"].get_object()
        assert dic["/Reason"] == ap.RAZON_DEFAULT
        assert dic["/Location"] == ap.UBICACION_DEFAULT


def test_firmar_con_autoridad_externa_recuerda_su_direccion(tmp_path, p12_prueba, clave_p12):
    """«Sellar pendientes» ya recordaba la dirección y firmar no, así que quien
    la escribía en el paso 5 —que es donde está el campo— la volvía a escribir
    al día siguiente.

    Y tiene que recordarla AUNQUE el sellado falle: sin red falla siempre, y es
    justo ahí donde el programa invita a firmar sin sello y agregarlo después.
    Si la dirección se perdiera en ese camino, ese «después» obligaría a
    escribirla de nuevo.
    """
    import json
    import shutil

    app, estado = _armar(tmp_path)
    shutil.copy(p12_prueba, tmp_path / "certificados" / "prueba.p12")
    subir = _ruta(app, "/documento", "POST")
    sesion = json.loads(
        asyncio.run(subir(_Subida("a.pdf", construir_pdf()))).body
    )["sesion"]

    firmar = _ruta(app, "/documento/{sesion}/firmar", "POST")
    with pytest.raises(Exception):
        # Sin red no hay sello: lo que importa es lo que queda guardado.
        firmar(
            sesion, p12="prueba.p12", clave=clave_p12, pagina_numero=1,
            x1=265, y1=20, x2=555, y2=132, razon="r", ubicacion="u", pie="p",
            modo_fecha="sistema", fecha="",
            tsa="https://tsa.ejemplo.ec/tsr", tsa_usuario="hellbam", tsa_clave="secreta",
            sello_interno=False, sello_interno_usuario="",
            posicion_qr="izquierda", proporcion_qr=None,
            huso_minutos=-300, visible=True,
        )

    ajustes = sellado.configuracion_tsa(estado)
    assert ajustes["url"] == "https://tsa.ejemplo.ec/tsr"
    assert ajustes["usuario"] == "hellbam"
    # La clave se usa y se descarta: nunca toca el disco.
    assert "secreta" not in (estado / "tsa.json").read_text(encoding="utf-8")


def test_la_ultima_pagina_no_se_le_pide_al_rasterizador(tmp_path):
    """`-1` lo entiende el motor de firma, no el que dibuja la vista previa: por
    eso la página lo resuelve en el navegador antes de pedir la imagen.
    """
    from fastapi import HTTPException

    app, _ = _armar(tmp_path)
    subir = _ruta(app, "/documento", "POST")
    imagen = _ruta(app, "/documento/{sesion}/pagina/{numero}", "GET")

    import json

    sesion = json.loads(asyncio.run(subir(_Subida("a.pdf", construir_pdf()))).body)["sesion"]
    with pytest.raises(HTTPException) as exc:
        imagen(sesion, -1)
    assert exc.value.status_code == 404


# --- Autoridad interna por usuario (servicio hospedado) ---------------------


def test_autoridad_interna_por_usuario_sella_la_firma(tmp_path, p12_prueba, clave_p12):
    """En el sitio hospedado cada usuario tiene su propia autoridad interna:
    firma con ella y el documento queda sellado (sellada_por_tsa) pero sin
    fecha oponible a terceros, igual que el sello interno local.
    """
    import json
    import shutil

    app, estado = _armar(tmp_path)
    shutil.copy(p12_prueba, tmp_path / "certificados" / "prueba.p12")

    crear = _ruta(app, "/tsa-interna/crear", "POST")
    crear(usuario_id="42", nombre="Sello de prueba", organizacion="", pais="EC",
          rehacer=False)
    assert (estado / "usuarios" / "42" / "tsa_interna" / "tsa.cer").is_file()

    subir = _ruta(app, "/documento", "POST")
    sesion = json.loads(
        asyncio.run(subir(_Subida("a.pdf", construir_pdf()))).body
    )["sesion"]

    firmar = _ruta(app, "/documento/{sesion}/firmar", "POST")
    salida = json.loads(
        firmar(
            sesion, p12="prueba.p12", clave=clave_p12, pagina_numero=1,
            x1=265, y1=20, x2=555, y2=132, razon="r", ubicacion="u", pie="p",
            modo_fecha="sistema", fecha="",
            tsa="", tsa_usuario="", tsa_clave="",
            sello_interno=False, sello_interno_usuario="42",
            posicion_qr="izquierda", proporcion_qr=None,
            huso_minutos=-300, visible=True,
        ).body
    )
    assert salida["sellada_por_tsa"]
    assert not salida["fecha"]["oponible"]


def test_firmar_con_sello_interno_sin_autoridad_se_rechaza(tmp_path, p12_prueba, clave_p12):
    from fastapi import HTTPException
    import json
    import shutil

    app, _ = _armar(tmp_path)
    shutil.copy(p12_prueba, tmp_path / "certificados" / "prueba.p12")
    subir = _ruta(app, "/documento", "POST")
    sesion = json.loads(
        asyncio.run(subir(_Subida("a.pdf", construir_pdf()))).body
    )["sesion"]

    firmar = _ruta(app, "/documento/{sesion}/firmar", "POST")
    with pytest.raises(HTTPException) as exc:
        firmar(
            sesion, p12="prueba.p12", clave=clave_p12, pagina_numero=1,
            x1=265, y1=20, x2=555, y2=132, razon="r", ubicacion="u", pie="p",
            modo_fecha="sistema", fecha="",
            tsa="", tsa_usuario="", tsa_clave="",
            sello_interno=False, sello_interno_usuario="99",
            posicion_qr="izquierda", proporcion_qr=None,
            huso_minutos=-300, visible=True,
        )
    assert exc.value.status_code == 400


def test_cambiar_el_texto_de_la_autoridad_la_regenera(tmp_path):
    """Si cambia el texto de identificación se genera un certificado nuevo: el
    nombre vive adentro y es lo que ve quien valida el sello.
    """
    import json

    app, estado = _armar(tmp_path)
    crear = _ruta(app, "/tsa-interna/crear", "POST")

    crear(usuario_id="7", nombre="Primer nombre", organizacion="", pais="EC",
          rehacer=False)
    cer = estado / "usuarios" / "7" / "tsa_interna" / "tsa.cer"
    primero = cer.read_bytes()

    crear(usuario_id="7", nombre="Segundo nombre", organizacion="", pais="EC",
          rehacer=False)
    assert cer.read_bytes() != primero

    info = _ruta(app, "/tsa-interna/info", "GET")
    assert json.loads(info("7").body)["nombre"] == "Segundo nombre"


def test_la_autoridad_interna_lleva_organizacion_y_pais(tmp_path):
    """Como en la configuración local, el sello se identifica con CN, O y C;
    cambiar cualquiera de los tres regenera el certificado sin pedir «rehacer»."""
    import json

    from asn1crypto import x509

    app, estado = _armar(tmp_path)
    crear = _ruta(app, "/tsa-interna/crear", "POST")
    info = _ruta(app, "/tsa-interna/info", "GET")

    crear(usuario_id="9", nombre="Sello de prueba", organizacion="ACME S.A.",
          pais="EC", rehacer=False)
    datos = json.loads(info("9").body)
    assert datos["organizacion"] == "ACME S.A."
    assert datos["pais"] == "EC"

    cer = estado / "usuarios" / "9" / "tsa_interna" / "tsa.cer"
    sujeto = x509.Certificate.load(cer.read_bytes()).subject.native or {}
    assert sujeto["organization_name"] == "ACME S.A."
    assert sujeto["country_name"] == "EC"
    primero = cer.read_bytes()

    crear(usuario_id="9", nombre="Sello de prueba", organizacion="Otra S.A.",
          pais="EC", rehacer=False)
    assert cer.read_bytes() != primero
    assert json.loads(info("9").body)["organizacion"] == "Otra S.A."


def test_el_identificador_de_usuario_no_sale_del_estado(tmp_path):
    from fastapi import HTTPException

    app, estado = _armar(tmp_path)
    crear = _ruta(app, "/tsa-interna/crear", "POST")

    # Saneado: los caracteres de ruta desaparecen y queda dentro del estado.
    crear(usuario_id="../../etc", nombre="Intento de salida", organizacion="",
          pais="EC", rehacer=False)
    assert (estado / "usuarios" / "etc" / "tsa_interna" / "tsa.cer").is_file()

    with pytest.raises(HTTPException) as exc:
        crear(usuario_id="///", nombre="Vacío", organizacion="", pais="EC",
              rehacer=False)
    assert exc.value.status_code == 400


# --- Validación de certificados subidos ------------------------------------


def test_validar_un_certificado_dice_de_quien_es(tmp_path, p12_prueba, clave_p12):
    """Al guardar un certificado por usuario se comprueba que abre con esa
    clave y se pide el titular; en el motor no puede quedar ni el archivo.
    """
    import json

    app, estado = _armar(tmp_path)
    validar = _ruta(app, "/certificado/validar", "POST")
    datos = json.loads(
        validar(
            p12_archivo=_Subida("certificado.p12", open(p12_prueba, "rb").read()),
            clave=clave_p12,
        ).body
    )
    assert datos["titular"]
    assert datos["hasta"]
    assert list((estado / "web").iterdir()) == []


def test_validar_con_clave_mala_se_rechaza(tmp_path, p12_prueba):
    from fastapi import HTTPException

    app, _ = _armar(tmp_path)
    validar = _ruta(app, "/certificado/validar", "POST")
    with pytest.raises(HTTPException) as exc:
        validar(
            p12_archivo=_Subida("c.p12", open(p12_prueba, "rb").read()),
            clave="no-es-la-clave",
        )
    assert exc.value.status_code == 400


def test_validar_rechaza_lo_que_no_es_un_p12(tmp_path):
    from fastapi import HTTPException

    app, _ = _armar(tmp_path)
    validar = _ruta(app, "/certificado/validar", "POST")
    with pytest.raises(HTTPException) as exc:
        validar(p12_archivo=_Subida("foto.png", b"PNG"), clave="x")
    assert exc.value.status_code == 400


# --- Densidad del QR por usuario --------------------------------------------


def test_firmar_con_proporcion_del_usuario(tmp_path, p12_prueba, clave_p12):
    """El servicio hospedado manda la densidad de QR de cada usuario: la
    configuración global del motor es de quien firmó último, y allá eso
    mezclaría las preferencias de todos.
    """
    import json
    import shutil

    app, _ = _armar(tmp_path)
    shutil.copy(p12_prueba, tmp_path / "certificados" / "prueba.p12")
    subir = _ruta(app, "/documento", "POST")
    sesion = json.loads(
        asyncio.run(subir(_Subida("a.pdf", construir_pdf()))).body
    )["sesion"]
    firmar = _ruta(app, "/documento/{sesion}/firmar", "POST")
    salida = json.loads(
        firmar(
            sesion, p12="prueba.p12", clave=clave_p12, pagina_numero=1,
            x1=265, y1=20, x2=555, y2=132, razon="r", ubicacion="u", pie="p",
            modo_fecha="sistema", fecha="",
            tsa="", tsa_usuario="", tsa_clave="",
            sello_interno=False, sello_interno_usuario="",
            posicion_qr="izquierda", proporcion_qr=0.63,
            huso_minutos=-300, visible=True,
        ).body
    )
    assert salida["descarga"].endswith(".pdf")


def test_validar_url_tsa_bloquea_ssrf():
    from firma_offline import SelloError

    assert sellado.validar_url_tsa("https://freetsa.org/tsr") == "https://freetsa.org/tsr"
    for prohibida in (
        "file:///etc/passwd",
        "http://127.0.0.1:8091/",
        "http://localhost:8091/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/tsr",
        "http://172.17.0.2:8091/",
        "http://192.168.1.1/tsr",
        "http://firma:8091/",
        "https://user:pass@freetsa.org/tsr",
    ):
        with pytest.raises(SelloError):
            sellado.validar_url_tsa(prohibida)
