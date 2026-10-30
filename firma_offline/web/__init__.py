"""
Web local para elegir dónde va la firma.

Escucha sólo en 127.0.0.1. Maneja claves privadas, así que no tiene sentido
exponerla en una red.

Dos decisiones que vienen del requisito de funcionar sin internet:

* Las páginas del PDF se rasterizan en el servidor con PyMuPDF y se mandan como
  imagen. La alternativa habitual —pdf.js en el navegador— obligaría a empotrar
  varios megabytes de JavaScript o, peor, a traerlos de un CDN.
* No hay una sola petición a un servidor externo: ni fuentes, ni hojas de
  estilo, ni scripts. Todo lo que la página necesita viaja en la respuesta.

La clave del `.p12` llega por el formulario, se usa y se descarta. No se guarda
en disco, ni en la sesión, ni en el registro.
"""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

# Estos van al nivel del módulo a propósito: con `from __future__ import
# annotations` las anotaciones quedan como texto, y si UploadFile se importara
# dentro de la función pydantic no podría resolver el nombre al registrar la
# ruta. El síntoma es un error de "type not fully defined" recién al subir un
# archivo, no al arrancar.
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

TITULO = "firma-offline"


def crear_app(
    dir_estado: Path,
    dir_certificados: Path,
    dir_salida: Path,
    dir_raices: Path,
    dir_crls: Path,
):
    from .. import (
        ArchivoError, FirmaError, SelloError, certificados, pdf_firma,
        preferencias, reloj, sellado, tsa_interna, verificacion,
    )
    from .. import apariencia as ap
    from .plantilla import pagina

    trabajo = Path(dir_estado) / "web"
    trabajo.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title=TITULO, docs_url=None, redoc_url=None)

    def _ruta_trabajo(sesion: str) -> Path:
        # El identificador viene del cliente: se valida para que no pueda
        # apuntar fuera del directorio de trabajo.
        try:
            uuid.UUID(sesion)
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="Identificador inválido")
        destino = trabajo / sesion
        if not destino.is_dir():
            raise HTTPException(status_code=404, detail="Documento no encontrado")
        return destino

    def _certificados_disponibles() -> list[str]:
        carpeta = Path(dir_certificados)
        if not carpeta.is_dir():
            return []
        return sorted(
            p.name for p in carpeta.iterdir() if p.suffix.lower() in (".p12", ".pfx")
        )

    def _dir_tsa_usuario(usuario_id: str) -> Path:
        """El directorio de la autoridad interna de un usuario del servicio.

        La web local tiene UNA autoridad por instalación; cuando el motor sirve
        a varios usuarios (el sitio hospedado), cada uno necesita la suya: el
        texto de identificación responde por quien lo eligió. El identificador
        viene de la aplicación que hace de puerta, no del navegador, y aun así
        se sanea para que no pueda apuntar fuera del estado.
        """
        limpio = "".join(
            c for c in (usuario_id or "") if c.isalnum() or c in "-_"
        )[:64]
        if not limpio:
            raise HTTPException(
                status_code=400, detail="Identificador de usuario inválido"
            )
        return Path(dir_estado) / "usuarios" / limpio

    @app.get("/", response_class=HTMLResponse)
    def inicio():
        return pagina(
            certificados_disponibles=_certificados_disponibles(),
            pendientes=len(sellado.leer_cola(dir_estado)),
            # El recuadro que propone el clic depende del tamaño elegido: con
            # "firmaec" tiene que salir del tamaño del firmador oficial, no del
            # grande con un QR más denso adentro.
            rect_default=preferencias.ajustes_qr(dir_estado)["rect"],
            razon_default=ap.RAZON_DEFAULT,
            ubicacion_default=ap.UBICACION_DEFAULT,
            pie_default=ap.PIE_DEFAULT,
            tsa_default=sellado.configuracion_tsa(dir_estado)["url"],
            tsa_usuario_default=sellado.configuracion_tsa(dir_estado)["usuario"],
            tsa_interna=tsa_interna.informacion(dir_estado),
        )

    @app.post("/documento")
    async def subir(archivo: UploadFile = File(...)):
        if not (archivo.filename or "").lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Solo se aceptan archivos PDF")
        sesion = str(uuid.uuid4())
        carpeta = trabajo / sesion
        carpeta.mkdir(parents=True)
        destino = carpeta / "original.pdf"
        with open(destino, "wb") as fh:
            shutil.copyfileobj(archivo.file, fh)

        import fitz

        try:
            with fitz.open(destino) as doc:
                paginas = [
                    {"ancho": p.rect.width, "alto": p.rect.height} for p in doc
                ]
        except Exception:
            shutil.rmtree(carpeta, ignore_errors=True)
            raise HTTPException(status_code=400, detail="El archivo no es un PDF válido")

        (carpeta / "nombre.txt").write_text(archivo.filename or "documento.pdf")
        return JSONResponse(
            {"sesion": sesion, "nombre": archivo.filename, "paginas": paginas}
        )

    @app.get("/documento/{sesion}/pagina/{numero}")
    def imagen(sesion: str, numero: int, escala: float = 1.5):
        import fitz

        carpeta = _ruta_trabajo(sesion)
        escala = max(0.5, min(3.0, escala))
        with fitz.open(carpeta / "original.pdf") as doc:
            if not 1 <= numero <= doc.page_count:
                raise HTTPException(status_code=404, detail="Esa página no existe")
            pix = doc[numero - 1].get_pixmap(matrix=fitz.Matrix(escala, escala))
            return Response(content=pix.tobytes("png"), media_type="image/png")

    @app.post("/documento/{sesion}/firmar")
    def firmar(
        sesion: str,
        p12: str = Form(""),
        p12_archivo: UploadFile = File(None),
        clave: str = Form(...),
        pagina_numero: int = Form(1),
        x1: float = Form(...),
        y1: float = Form(...),
        x2: float = Form(...),
        y2: float = Form(...),
        # Vacíos por defecto: el que decide es el operador, y el endpoint
        # completa los textos por defecto al firmar (ver la llamada a firmar).
        razon: str = Form(""),
        ubicacion: str = Form(""),
        pie: str = Form(ap.PIE_DEFAULT),
        modo_fecha: str = Form("sistema"),
        fecha: str = Form(""),
        tsa: str = Form(""),
        tsa_usuario: str = Form(""),
        tsa_clave: str = Form(""),
        sello_interno: bool = Form(False),
        sello_interno_usuario: str = Form(""),
        posicion_qr: str = Form(ap.POSICION_QR_DEFAULT),
        # Densidad del QR. Ausente = la de la configuración local; el servicio
        # hospedado la manda por usuario, porque allá la configuración global
        # sería de quien firmó último.
        proporcion_qr: float = Form(None),
        huso_minutos: int = Form(None),
        visible: bool = Form(True),
    ):
        carpeta = _ruta_trabajo(sesion)
        p12_temporal = None
        # Duck typing en vez de isinstance: con FastAPI reciente la clase
        # inyectada puede no ser la misma que el UploadFile importado (ambas
        # se llaman igual) y el isinstance rechazaba en silencio el archivo.
        if p12_archivo is not None and getattr(p12_archivo, "filename", None):
            p12_temporal = carpeta / "subido.p12"
            with open(p12_temporal, "wb") as fh:
                shutil.copyfileobj(p12_archivo.file, fh)
            ruta_p12 = p12_temporal
        else:
            ruta_p12 = Path(dir_certificados) / Path(p12).name
            if not ruta_p12.is_file():
                raise HTTPException(status_code=400, detail=f"No encuentro {p12}")

        sellador = None
        if sello_interno:
            # El sello interno lleva la MISMA hora que la firma, así que el
            # documento no queda con dos fechas distintas.
            pass  # se construye abajo, cuando ya se resolvió la marca
        elif sello_interno_usuario.strip():
            # Ídem, pero con la autoridad PROPIA de un usuario del servicio
            # hospedado: se construye abajo con la marca ya resuelta.
            pass
        elif tsa.strip():
            try:
                tsa_limpia = sellado.validar_url_tsa(tsa)
            except SelloError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            ajustes = sellado.configuracion_tsa(dir_estado)
            # Se recuerda la dirección ANTES de intentar, igual que «Sellar
            # pendientes»: es una preferencia, no un resultado. Sin red el
            # sellado falla, y es justo ahí donde el mensaje invita a firmar sin
            # sello y agregarlo después — con la dirección ya guardada, ese
            # después no obliga a volver a escribirla. La clave nunca se guarda.
            # Si la URL cambió respecto a la guardada y no se mandó usuario, no
            # se arrastra el usuario anterior (evita mezclar cuentas en servidor).
            usuario_efectivo = tsa_usuario or (
                ajustes["usuario"] if tsa_limpia == ajustes["url"] else ""
            )
            sellado.configurar_tsa(
                dir_estado, tsa_limpia, usuario_efectivo
            )
            sellador = sellado.construir_sellador(
                tsa_limpia,
                usuario_efectivo,
                tsa_clave or ajustes["clave"],
            )
            # Con sello de la autoridad, la hora la pone ella: el modo manual
            # dejaría de tener sentido y sería confuso mostrarlos juntos.
            modo_fecha = "tsa"

        try:
            firmante, datos = certificados.cargar(ruta_p12, clave)
            marca = reloj.resolver(
                modo=modo_fecha,
                fecha_manual=fecha or None,
                estado_dir=dir_estado,
                # El contenedor casi siempre corre en UTC. Sin el desfase del
                # navegador, una fecha declarada se grabaría corrida cinco
                # horas, y una tomada del reloj quedaría escrita en UTC: el
                # instante correcto, pero mostrado en una zona que no es la del
                # operador.
                huso_minutos=huso_minutos,
            )
            if sello_interno:
                sellador = tsa_interna.construir_sellador(dir_estado, marca.momento)
            elif sello_interno_usuario.strip():
                base = _dir_tsa_usuario(sello_interno_usuario.strip())
                if not tsa_interna.existe(base):
                    raise HTTPException(
                        status_code=400,
                        detail="Este usuario todavía no tiene autoridad de "
                               "sellado interna: créala antes de firmar.",
                    )
                sellador = tsa_interna.construir_sellador(base, marca.momento)
            nombre = (carpeta / "nombre.txt").read_text().strip() or "documento.pdf"
            salida = Path(dir_salida) / f"{Path(nombre).stem}_firmado.pdf"
            contador = 1
            while salida.exists():
                contador += 1
                salida = Path(dir_salida) / f"{Path(nombre).stem}_firmado_{contador}.pdf"

            resultado = pdf_firma.firmar(
                carpeta / "original.pdf",
                firmante,
                datos,
                marca,
                salida=salida,
                pagina=pagina_numero,
                rect=(int(x1), int(y1), int(x2), int(y2)),
                # Vacíos van los textos por defecto: sin las entradas /Reason y
                # /Location el validador muestra «NULO» en esos campos (y llega
                # a rellenarlos con el texto del recuadro visible).
                razon=razon or ap.RAZON_DEFAULT,
                ubicacion=ubicacion or ap.UBICACION_DEFAULT,
                pie=pie,
                posicion_qr=posicion_qr,
                proporcion_qr=(
                    proporcion_qr
                    if proporcion_qr is not None
                    else preferencias.ajustes_qr(dir_estado)["proporcion"]
                ),
                visible=visible,
                timestamper=sellador,
            )
        except FirmaError as exc:
            raise HTTPException(
                status_code=400, detail=_mensaje_de_error(exc, bool(sellador))
            ) from exc
        except (SelloError, ArchivoError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            clave = ""  # no queda en el marco de la función más de lo necesario
            if p12_temporal and p12_temporal.is_file():
                try:
                    p12_temporal.unlink(missing_ok=True)
                except OSError:
                    pass

        sellado.anotar_pendiente(dir_estado, resultado)
        resultado["descarga"] = f"/descargar/{Path(resultado['salida']).name}"
        return JSONResponse(resultado)

    @app.get("/descargar/{nombre}")
    def descargar(nombre: str):
        destino = Path(dir_salida) / Path(nombre).name
        if not destino.is_file():
            raise HTTPException(status_code=404, detail="No encuentro ese archivo")
        return FileResponse(destino, media_type="application/pdf", filename=destino.name)

    def _mensaje_de_error(exc: Exception, con_tsa: bool) -> str:
        """Si falló por la autoridad de sellado, decirlo con la salida a mano."""
        texto = str(exc)
        pistas = ("connection", "timed out", "resolve", "unreachable", "tsa",
                  "timestamp", "temporary failure", "name or service")
        if con_tsa and any(p in texto.lower() for p in pistas):
            return (
                f"No pude contactar la autoridad de sellado. {texto} — Puedes "
                f"firmar ahora sin sello (deja el campo vacío) y agregárselo "
                f"después con «Sellar pendientes»."
            )
        return texto

    @app.post("/sellar")
    def sellar_pendientes(
        tsa: str = Form(""),
        tsa_usuario: str = Form(""),
        tsa_clave: str = Form(""),
    ):
        ajustes = sellado.configuracion_tsa(dir_estado)
        url = tsa.strip() or ajustes["url"]
        if not url:
            raise HTTPException(
                status_code=400,
                detail="No hay autoridad de sellado configurada. Escribe su "
                       "dirección en el campo de sello de tiempo.",
            )
        # Se recuerda la dirección y el usuario para no reescribirlos; la clave
        # no se guarda nunca.
        sellado.configurar_tsa(dir_estado, url, tsa_usuario or ajustes["usuario"])
        resultados = sellado.sellar_pendientes(
            dir_estado,
            url_tsa=url,
            usuario=tsa_usuario or ajustes["usuario"],
            clave=tsa_clave or ajustes["clave"],
        )
        return JSONResponse(
            {
                "tsa": url,
                "resultados": resultados,
                "sellados": len([r for r in resultados if not r.get("error")]),
                "fallidos": len([r for r in resultados if r.get("error")]),
            }
        )

    # --- Autoridad de sellado interna por usuario (servicio hospedado) -----
    # La web local crea la suya desde /configuracion; estos endpoints son la
    # misma operación para el sitio hospedado, donde cada usuario registrado
    # tiene su propia autoridad (su llave y su certificado, bajo su texto de
    # identificación). Los llama la aplicación que hace de puerta, no el
    # navegador directamente.

    @app.post("/tsa-interna/crear")
    def crear_tsa_usuario(
        usuario_id: str = Form(...),
        nombre: str = Form(tsa_interna.NOMBRE_DEFECTO),
        organizacion: str = Form(""),
        pais: str = Form("EC"),
        rehacer: bool = Form(False),
    ):
        base = _dir_tsa_usuario(usuario_id)
        # Cambiar el texto exige regenerar el certificado: el sujeto (CN, O, C)
        # vive adentro y es lo que ve quien valida el sello (misma regla que la
        # configuración local).
        if tsa_interna.existe(base) and not rehacer:
            actuales = tsa_interna.ajustes(base)
            if (
                actuales["nombre"] != (nombre or tsa_interna.NOMBRE_DEFECTO)
                or actuales["organizacion"] != (organizacion or "")
                or actuales["pais"] != (pais or "EC")
            ):
                rehacer = True
        datos = tsa_interna.crear(
            base,
            nombre=nombre or tsa_interna.NOMBRE_DEFECTO,
            organizacion=organizacion,
            pais=pais or "EC",
            rehacer=rehacer,
        )
        return JSONResponse(datos)

    @app.get("/tsa-interna/info")
    def info_tsa_usuario(usuario_id: str):
        return JSONResponse(tsa_interna.informacion(_dir_tsa_usuario(usuario_id)))

    # --- Validación de certificados subidos (servicio hospedado) -----------
    # El servicio guarda un .p12 por usuario y antes quiere comprobar que el
    # archivo abre con esa clave y saber de quién es. La clave viaja sólo para
    # esta comprobación y el archivo se borra al terminar: acá no queda nada.

    @app.post("/certificado/validar")
    def validar_certificado(
        p12_archivo: UploadFile = File(...),
        clave: str = Form(...),
    ):
        if not (p12_archivo.filename or "").lower().endswith((".p12", ".pfx")):
            raise HTTPException(
                status_code=400, detail="Solo se aceptan archivos .p12 o .pfx"
            )
        carpeta = trabajo / str(uuid.uuid4())
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / "subido.p12"
        try:
            with open(ruta, "wb") as fh:
                shutil.copyfileobj(p12_archivo.file, fh)
            try:
                _, datos = certificados.cargar(ruta, clave)
            except FirmaError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return JSONResponse(
                {
                    "titular": datos.titular,
                    "autoridad": datos.autoridad,
                    "hasta": datos.hasta.isoformat() if datos.hasta else "",
                }
            )
        finally:
            clave = ""  # no queda en el marco de la función más de lo necesario
            try:
                ruta.unlink(missing_ok=True)
                carpeta.rmdir()
            except OSError:
                pass

    @app.get("/configuracion", response_class=HTMLResponse)
    def configuracion():
        from .plantilla import pagina_configuracion
        from .. import confianza

        return pagina_configuracion(
            tsa=sellado.configuracion_tsa(dir_estado),
            interna=tsa_interna.informacion(dir_estado),
            confianza=confianza.estado(dir_raices),
            crls=confianza.antiguedad_crls(dir_crls),
            prefs=preferencias.leer(dir_estado),
            tamanos_qr=preferencias.DESCRIPCIONES_QR,
            rects_qr=preferencias.TAMANOS_QR,
        )

    @app.post("/configuracion")
    def guardar_configuracion(
        # `None` y cadena vacía significan cosas distintas acá: vacío es «bórrala»
        # —el formulario siempre manda el campo, así que borrarlo a mano es una
        # orden— y ausente es «no vengo a tocar eso». Con el default en "" un
        # guardado que sólo cambiaba el tamaño del sello borraba en silencio la
        # dirección de la autoridad de sellado.
        tsa_url: str = Form(None),
        tsa_usuario: str = Form(None),
        interna_nombre: str = Form(""),
        interna_organizacion: str = Form(""),
        interna_pais: str = Form("EC"),
        crear_interna: bool = Form(False),
        tamano_qr: str = Form(""),
        ancho_pt: str = Form(""),
        alto_pt: str = Form(""),
    ):
        if tsa_url is not None:
            sellado.configurar_tsa(dir_estado, tsa_url, tsa_usuario or "")
        preferencias.guardar(
            dir_estado,
            tamano_qr=tamano_qr or None,
            ancho_pt=ancho_pt or None,
            alto_pt=alto_pt or None,
        )
        if crear_interna or tsa_interna.existe(dir_estado):
            # Cambiar el texto exige regenerar el certificado: el sujeto
            # (CN, O, C) vive adentro y es lo que ve quien valide el sello.
            hay = tsa_interna.existe(dir_estado)
            actuales = tsa_interna.ajustes(dir_estado)
            distinto = (
                actuales["nombre"] != (interna_nombre or tsa_interna.NOMBRE_DEFECTO)
                or actuales["organizacion"] != (interna_organizacion or "")
                or actuales["pais"] != (interna_pais or "EC")
            )
            tsa_interna.crear(
                dir_estado,
                nombre=interna_nombre or tsa_interna.NOMBRE_DEFECTO,
                organizacion=interna_organizacion,
                pais=interna_pais or "EC",
                rehacer=(hay and distinto) or not hay,
            )
        return JSONResponse(
            {
                "tsa": sellado.configuracion_tsa(dir_estado),
                "interna": tsa_interna.informacion(dir_estado),
                "preferencias": preferencias.leer(dir_estado),
            }
        )

    @app.get("/estado")
    def estado_general():
        from .. import confianza

        return {
            "pendientes_de_sello": sellado.leer_cola(dir_estado),
            "confianza": confianza.estado(dir_raices),
            "crls": confianza.antiguedad_crls(dir_crls),
        }

    @app.post("/verificar/{sesion}")
    def verificar(sesion: str):
        carpeta = _ruta_trabajo(sesion)
        return JSONResponse(
            verificacion.verificar_pdf(
                carpeta / "original.pdf", dir_raices=dir_raices, dir_crls=dir_crls
            )
        )

    @app.middleware("http")
    async def sin_recursos_externos(request: Request, call_next):
        """Prohíbe al navegador pedir cualquier cosa fuera de esta página.

        Es la contraparte de la promesa de funcionar sin internet: si algún día
        alguien agrega un script de un CDN, el navegador lo bloquea y el error
        aparece enseguida, en vez de descubrirse el día que no haya red.
        """
        respuesta = await call_next(request)
        respuesta.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'"
        )
        return respuesta

    return app
