#!/usr/bin/env python3
"""
firma-offline — firmar y cifrar sin depender de internet.

Punto de entrada del CLI. Igual que en ushay-intelligence: la librería lanza
excepciones tipadas y sólo este archivo llama a sys.exit().

    python main.py firmar documento.pdf --p12 cert.p12
    python main.py firmar documento.pdf --p12 cert.p12 --fecha "2026-07-28T09:15:00-05:00"
    python main.py firmar-lote ./anexos --p12 cert.p12
    python main.py ver-certificado --p12 cert.p12
    python main.py exportar-certificado --p12 cert.p12 -o mi_certificado.cer
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from firma_offline import (
    ArchivoError,
    CertificadoError,
    CifradoError,
    ConfianzaError,
    FirmaError,
    RelojError,
    SelloError,
    __version__,
)

# Códigos de salida, para que un orquestador pueda distinguir qué pasó.
SALIDA_OK = 0
SALIDA_ERROR = 1
SALIDA_CERTIFICADO = 2
SALIDA_ARCHIVO = 3
SALIDA_FECHA = 4
SALIDA_SELLO = 5
SALIDA_CONFIANZA = 6

RAIZ = Path(__file__).resolve().parent
DIR_ESTADO = Path(os.environ.get("FIRMA_ESTADO_DIR", RAIZ / "estado"))
DIR_RAICES = Path(os.environ.get("FIRMA_RAICES_DIR", RAIZ / "recursos" / "ca_ecuador"))
DIR_CRL = Path(os.environ.get("FIRMA_CRL_DIR", RAIZ / "recursos" / "crl_cache"))
DIR_CERTIFICADOS = Path(os.environ.get("FIRMA_CERTIFICADOS_DIR", RAIZ / "certificados"))
DIR_SALIDA = Path(os.environ.get("FIRMA_SALIDA_DIR", RAIZ / "salida"))
VAR_CLAVE = "FIRMA_P12_CLAVE"


# --------------------------------------------------------------------------
# Utilidades compartidas
# --------------------------------------------------------------------------


def _obtener_clave(args) -> str:
    """Clave del .p12: bandera, variable de entorno o pregunta interactiva.

    Nunca se imprime ni se guarda. La variable de entorno existe para que un
    servicio pueda inyectarla sin que quede en el historial del shell.
    """
    if getattr(args, "clave", None):
        return args.clave
    desde_entorno = os.environ.get(VAR_CLAVE)
    if desde_entorno:
        return desde_entorno
    if sys.stdin.isatty():
        return getpass.getpass("Clave del certificado (no se muestra): ")
    raise CertificadoError(
        f"Falta la clave del certificado. Pásala con --clave, o exporta "
        f"{VAR_CLAVE}, o ejecuta el comando en una terminal interactiva."
    )


def _cargar_firmante(args):
    from firma_offline import certificados

    if not getattr(args, "p12", None):
        raise CertificadoError("Falta indicar el certificado con --p12 ruta/cert.p12")
    return certificados.cargar(args.p12, _obtener_clave(args))


def _resolver_marca(args):
    from firma_offline import reloj

    modo = reloj.MODO_SISTEMA
    if getattr(args, "fecha", None):
        modo = reloj.MODO_MANUAL
    elif getattr(args, "tsa", None):
        modo = reloj.MODO_TSA
    return reloj.resolver(
        modo=modo,
        fecha_manual=getattr(args, "fecha", None),
        estado_dir=DIR_ESTADO,
    )


def _ajustes_qr(args) -> dict:
    """Densidad y recuadro por defecto: la bandera manda sobre lo configurado."""
    from firma_offline import preferencias

    nombre = getattr(args, "qr_tamano", None) or preferencias.leer(DIR_ESTADO)[
        "tamano_qr"
    ]
    nombre = preferencias.ALIAS_TAMANOS.get(nombre, nombre)
    ajustes = preferencias.ajustes_qr(DIR_ESTADO)
    if getattr(args, "qr_tamano", None):
        # La bandera pisa lo configurado, incluidas las medidas del atajo.
        base = preferencias.TAMANOS_QR[nombre]
        ancho = base["rect"][2] - base["rect"][0]
        alto = base["rect"][3] - base["rect"][1]
        ajustes = {
            "mm_por_modulo": base["mm_por_modulo"],
            "rect": (555 - ancho, 20, 555, 20 + alto),
        }
    return ajustes


def _construir_timestamper(args):
    """Sellador RFC-3161 sólo si el operador lo pidió explícitamente.

    Con `--tsa` sin valor se usa la autoridad ya configurada, que es el caso
    normal: la dirección y el usuario se guardan una vez con `tsa-configurar`.
    """
    from firma_offline import sellado

    if getattr(args, "tsa_interna", False):
        from firma_offline import tsa_interna

        return tsa_interna.construir_sellador(DIR_ESTADO, _resolver_marca(args).momento)
    if getattr(args, "tsa", None) is None:
        return None
    ajustes = sellado.configuracion_tsa(DIR_ESTADO)
    url = (args.tsa or "").strip() or ajustes["url"]
    if not url:
        raise SelloError(
            "Pediste sello de tiempo pero no hay ninguna autoridad configurada. "
            "Corre `python main.py tsa-configurar --url ... --usuario ...`, o "
            "pasa la dirección con --tsa https://..."
        )
    usuario = getattr(args, "tsa_usuario", None) or ajustes["usuario"]
    clave = getattr(args, "tsa_clave", None) or ajustes["clave"]
    return sellado.construir_sellador(url, usuario, clave)


def _emitir(resultado, args, encabezado: str = "") -> None:
    """Imprime en JSON o en texto para humanos, según --json."""
    if getattr(args, "json", False):
        print(json.dumps(resultado, ensure_ascii=False, indent=2, default=str))
        return
    if encabezado:
        print(encabezado)
    _imprimir_humano(resultado)


def _imprimir_humano(resultado) -> None:
    if isinstance(resultado, list):
        for item in resultado:
            _imprimir_humano(item)
            print()
        return
    if not isinstance(resultado, dict):
        print(resultado)
        return

    if resultado.get("error"):
        print(f"  ✗ {resultado.get('entrada', '')}")
        print(f"    {resultado['error']}")
        return

    if resultado.get("salida"):
        print(f"  ✓ {resultado['salida']}")
    for clave, etiqueta in (
        ("firmante", "Firmante"),
        ("documento", "Documento"),
        ("autoridad", "Emitido por"),
        ("campo", "Campo de firma"),
    ):
        if resultado.get(clave):
            print(f"    {etiqueta}: {resultado[clave]}")

    fecha = resultado.get("fecha")
    if isinstance(fecha, dict):
        sello = "sí" if fecha.get("oponible") else "no"
        print(f"    Fecha: {fecha['momento']} ({fecha['descripcion']})")
        print(f"    Sello de tiempo oponible a terceros: {sello}")

    for aviso in resultado.get("avisos") or []:
        print(f"    ! {aviso}")


def _avisar_pendiente_de_sello(resultado, args) -> None:
    """Recordatorio honesto de que a esta firma le falta el sello."""
    if getattr(args, "json", False):
        return
    fecha = resultado.get("fecha") or {}
    if resultado.get("sellada_por_tsa") or fecha.get("oponible"):
        return
    print(
        "    → Queda en la cola de sellado. Cuando tengas internet, corre "
        "`python main.py sellar --pendientes` para agregarle el sello de tiempo."
    )


# --------------------------------------------------------------------------
# Comandos
# --------------------------------------------------------------------------


def cmd_firmar(args) -> int:
    from firma_offline import apariencia, pdf_firma, sellado

    firmante, datos = _cargar_firmante(args)
    marca = _resolver_marca(args)
    ajustes = _ajustes_qr(args)
    rect = apariencia.parsear_rect(args.pos) if args.pos else ajustes["rect"]

    resultado = pdf_firma.firmar(
        args.pdf,
        firmante,
        datos,
        marca,
        salida=args.salida,
        pagina=args.pagina,
        rect=rect,
        razon=args.razon,
        ubicacion=args.ubicacion,
        pie=args.pie,
        extra_qr=args.extra_qr or "",
        validar_con=(apariencia.URL_VALIDACION if args.validar_con is None
                     else args.validar_con),
        visible=not args.invisible,
        posicion_qr=args.qr_pos or apariencia.POSICION_QR_DEFAULT,
        mm_por_modulo=ajustes["mm_por_modulo"],
        timestamper=_construir_timestamper(args),
    )
    sellado.anotar_pendiente(DIR_ESTADO, resultado)
    _emitir(resultado, args, "Documento firmado:")
    _avisar_pendiente_de_sello(resultado, args)
    return SALIDA_OK


def cmd_firmar_lote(args) -> int:
    from firma_offline import apariencia, pdf_firma, sellado

    firmante, datos = _cargar_firmante(args)
    marca = _resolver_marca(args)
    ajustes = _ajustes_qr(args)
    rect = apariencia.parsear_rect(args.pos) if args.pos else ajustes["rect"]

    origen = Path(args.carpeta)
    pdfs = (
        pdf_firma.listar_pdfs(origen, recursivo=args.recursivo)
        if origen.is_dir()
        else [origen]
    )
    if not pdfs:
        print(f"No hay PDFs para firmar en {origen}")
        return SALIDA_ARCHIVO

    resultados = pdf_firma.firmar_lote(
        pdfs,
        firmante,
        datos,
        marca,
        directorio_salida=args.salida,
        pagina=args.pagina,
        rect=rect,
        razon=args.razon,
        ubicacion=args.ubicacion,
        pie=args.pie,
        extra_qr=args.extra_qr or "",
        validar_con=(apariencia.URL_VALIDACION if args.validar_con is None
                     else args.validar_con),
        visible=not args.invisible,
        posicion_qr=args.qr_pos or apariencia.POSICION_QR_DEFAULT,
        mm_por_modulo=ajustes["mm_por_modulo"],
        timestamper=_construir_timestamper(args),
    )
    for item in resultados:
        if not item.get("error"):
            sellado.anotar_pendiente(DIR_ESTADO, item)

    fallidos = [r for r in resultados if r.get("error")]
    if args.json:
        print(json.dumps(resultados, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"Firmados {len(resultados) - len(fallidos)} de {len(resultados)}:")
        _imprimir_humano(resultados)
    return SALIDA_ERROR if fallidos else SALIDA_OK


def cmd_ver_certificado(args) -> int:
    _, datos = _cargar_firmante(args)
    info = datos.a_dict()
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return SALIDA_OK
    print("Certificado:")
    print(f"  Titular:     {info['titular']}")
    print(f"  Documento:   {info['documento'] or '(no consta)'}")
    print(f"  Organización:{' ' + info['organizacion'] if info['organizacion'] else ' (no consta)'}")
    print(f"  Emitido por: {info['autoridad']}  [{info['emisor']}]")
    print(f"  Serie:       {info['serie']}")
    print(f"  Vigencia:    {info['desde'][:10]} → {info['hasta'][:10]} "
          f"({info['dias_restantes']} días restantes)")
    for aviso in info["avisos"]:
        print(f"  ! {aviso}")
    return SALIDA_OK


def cmd_exportar_certificado(args) -> int:
    from firma_offline import certificados, cifrado

    if getattr(args, "de_pdf", None):
        destino = cifrado.certificado_de_pdf_firmado(args.de_pdf, args.salida)
    else:
        destino = certificados.exportar_publico(
            args.p12, _obtener_clave(args), args.salida
        )
    resultado = {
        "salida": str(destino),
        "nota": "Este archivo es público: pásalo a quien deba cifrarte algo. "
                "No contiene la clave privada.",
    }
    _emitir(resultado, args, "Certificado público exportado:")
    if not args.json:
        print(f"    {resultado['nota']}")
    return SALIDA_OK


# --- sellado de tiempo y verificación -----------------------------------


def cmd_sellar(args) -> int:
    from firma_offline import sellado

    if args.pendientes:
        resultados = sellado.sellar_pendientes(
            DIR_ESTADO,
            url_tsa=args.tsa or "",
            limite=args.limite,
            usuario=args.tsa_usuario or "",
            clave=args.tsa_clave or "",
        )
        if not resultados:
            print("No hay documentos esperando sello.")
            return SALIDA_OK
        fallidos = [r for r in resultados if r.get("error")]
        if args.json:
            print(json.dumps(resultados, ensure_ascii=False, indent=2, default=str))
        else:
            print(f"Sellados {len(resultados) - len(fallidos)} de {len(resultados)}:")
            for item in resultados:
                if item.get("error"):
                    print(f"  ✗ {item['archivo']}\n    {item['error']}")
                else:
                    print(f"  ✓ {item['archivo']}  (TSA {item['tsa']})")
        return SALIDA_SELLO if fallidos else SALIDA_OK

    if not args.pdf:
        print("Indica un PDF a sellar, o usa --pendientes.", file=sys.stderr)
        return SALIDA_ARCHIVO
    ajustes = sellado.configuracion_tsa(DIR_ESTADO)
    resultado = sellado.sellar(
        args.pdf,
        url_tsa=args.tsa or ajustes["url"],
        salida=args.salida,
        usuario=args.tsa_usuario or ajustes["usuario"],
        clave=args.tsa_clave or ajustes["clave"],
    )
    sellado.quitar_de_cola(DIR_ESTADO, resultado["archivo"])
    _emitir(resultado, args, "Sello de tiempo agregado:")
    return SALIDA_OK


def cmd_pendientes(args) -> int:
    from firma_offline import sellado

    cola = sellado.leer_cola(DIR_ESTADO)
    if args.json:
        print(json.dumps(cola, ensure_ascii=False, indent=2, default=str))
        return SALIDA_OK
    if not cola:
        print("No hay documentos esperando sello de tiempo.")
        return SALIDA_OK
    print(f"{len(cola)} documento(s) firmados sin sello de tiempo:")
    for item in cola:
        print(f"  · {item['archivo']}")
        print(f"    firmado el {item.get('firmado_el', '?')} "
              f"({item.get('modo_fecha', '?')})")
    print("\nCon internet: python main.py sellar --pendientes")
    return SALIDA_OK


def cmd_verificar(args) -> int:
    from firma_offline import verificacion

    ruta = Path(args.archivo)
    if ruta.suffix.lower() == ".pdf":
        informe = verificacion.verificar_pdf(
            ruta, dir_raices=DIR_RAICES, dir_crls=DIR_CRL
        )
    else:
        informe = verificacion.verificar_p7m(
            ruta, ruta_original=args.original, dir_raices=DIR_RAICES
        )

    if args.json:
        print(json.dumps(informe, ensure_ascii=False, indent=2, default=str))
    else:
        _imprimir_verificacion(informe)

    firmas = informe.get("firmas")
    if firmas is not None:
        if not firmas:
            return SALIDA_ERROR
        if any(f.get("integridad") is False for f in firmas):
            return SALIDA_ERROR
    elif informe.get("integridad") is False:
        return SALIDA_ERROR
    return SALIDA_OK


def _imprimir_verificacion(informe: dict) -> None:
    print(f"Archivo: {informe['archivo']}")
    firmas = informe.get("firmas")
    if firmas is None:
        firmas = [informe]
    for firma in firmas:
        print()
        if firma.get("campo"):
            print(f"  Firma «{firma['campo']}»")
        print(f"    Firmante:  {firma.get('firmante', '?')}")
        if firma.get("documento"):
            print(f"    Documento: {firma['documento']}")
        if firma.get("autoridad"):
            print(f"    Emitido por: {firma['autoridad']}")
        if firma.get("fecha_declarada"):
            print(f"    Fecha declarada: {firma['fecha_declarada']}")
        print(f"    Integridad: {'intacta' if firma.get('integridad') else 'ROTA'}")
        print(f"    Cadena de confianza: "
              f"{'verificada' if firma.get('cadena_confiable') else 'no verificada'}")
        if firma.get("error"):
            print(f"    ! {firma['error']}")
    confianza = informe.get("confianza")
    if confianza:
        print(f"\n  Validado con {confianza['autoridades_cargadas']} certificado(s) "
              f"de autoridad.")
    for aviso in informe.get("advertencias") or []:
        print(f"  ! {aviso}")


def cmd_confianza_listar(args) -> int:
    from firma_offline import confianza

    estado = confianza.estado(DIR_RAICES)
    estado["crls"] = confianza.antiguedad_crls(DIR_CRL)
    if args.json:
        print(json.dumps(estado, ensure_ascii=False, indent=2, default=str))
        return SALIDA_OK
    print(f"Almacén de confianza: {estado['directorio']}")
    print(f"  {estado['total']} certificado(s) de autoridad, "
          f"{estado['vencidas']} vencido(s)")
    for cert in sorted(estado["certificados"], key=lambda c: c["titular"]):
        marca = "VENCIDO " if cert["vencida"] else "vigente "
        print(f"    [{marca}] hasta {cert['hasta'][:10]}  {cert['titular']}")
    crls = estado["crls"]
    if crls["total"]:
        print(f"\n  {crls['total']} lista(s) de revocación; la más reciente es del "
              f"{str(crls['mas_reciente'])[:10]}")
    else:
        print("\n  Sin listas de revocación guardadas: sin internet no se puede "
              "comprobar si un certificado fue revocado.")
    return SALIDA_OK


def cmd_confianza_actualizar(args) -> int:
    from firma_offline import confianza

    escritos = confianza.extraer_raices_de_jar(args.jar, DIR_RAICES)
    resultado = {"importados": len(escritos), "directorio": str(DIR_RAICES)}
    _emitir(resultado, args, "Certificados de autoridad importados:")
    if not args.json:
        print(f"    {len(escritos)} certificado(s) en {DIR_RAICES}")
    return SALIDA_OK


# --- archivos que no son PDF ---------------------------------------------


def cmd_firmar_archivo(args) -> int:
    from firma_offline import p7m

    firmante, datos = _cargar_firmante(args)
    marca = _resolver_marca(args)
    resultado = p7m.firmar_archivo(
        args.archivo,
        firmante,
        datos,
        marca,
        salida=args.salida,
        separada=args.separada,
        timestamper=_construir_timestamper(args),
    )
    _emitir(resultado, args, "Archivo firmado:")
    return SALIDA_OK


def cmd_extraer(args) -> int:
    from firma_offline import p7m

    destino = p7m.extraer_contenido(args.archivo, args.salida)
    resultado = {
        "salida": str(destino),
        "nota": "Extraer no es verificar: para comprobar la firma usa "
                "`python main.py verificar`.",
    }
    _emitir(resultado, args, "Contenido extraído:")
    if not args.json:
        print(f"    {resultado['nota']}")
    return SALIDA_OK


# --- cifrado --------------------------------------------------------------


def cmd_cifrar(args) -> int:
    from firma_offline import certificados, cifrado

    destinatarios = [certificados.cargar_publico(r) for r in args.para]
    resultado = cifrado.cifrar(args.archivo, destinatarios, salida=args.salida)
    _emitir(resultado, args, "Archivo cifrado:")
    if not args.json:
        print(f"    Para: {', '.join(resultado['destinatarios'])}")
    return SALIDA_OK


def cmd_descifrar(args) -> int:
    from firma_offline import cifrado

    resultado = cifrado.descifrar(
        args.archivo, args.p12, _obtener_clave(args), salida=args.salida
    )
    _emitir(resultado, args, "Archivo descifrado:")
    return SALIDA_OK


def cmd_tsa_configurar(args) -> int:
    from firma_offline import sellado

    if args.mostrar:
        ajustes = sellado.configuracion_tsa(DIR_ESTADO)
        resultado = {
            "url": ajustes["url"] or "(sin configurar)",
            "usuario": ajustes["usuario"] or "(sin usuario)",
            "clave_en_entorno": bool(ajustes["clave"]),
        }
        _emitir(resultado, args, "Autoridad de sellado:")
        if not args.json:
            print(f"    URL:     {resultado['url']}")
            print(f"    Usuario: {resultado['usuario']}")
            print(f"    Clave:   "
                  f"{'tomada de FIRMA_TSA_CLAVE' if resultado['clave_en_entorno'] else 'se pide al usar'}")
        return SALIDA_OK

    if not args.url:
        print("Indica --url, o usa --mostrar para ver lo configurado.",
              file=sys.stderr)
        return SALIDA_SELLO
    datos = sellado.configurar_tsa(DIR_ESTADO, args.url, args.usuario or "")
    datos["nota"] = ("La clave no se guarda: pásala con --tsa-clave o exporta "
                     "FIRMA_TSA_CLAVE.")
    _emitir(datos, args, "Autoridad de sellado configurada:")
    if not args.json:
        print(f"    {datos['nota']}")
    return SALIDA_OK


def cmd_tsa_interna_crear(args) -> int:
    from firma_offline import tsa_interna

    datos = tsa_interna.crear(
        DIR_ESTADO,
        nombre=args.nombre or tsa_interna.NOMBRE_DEFECTO,
        organizacion=args.organizacion or "",
        pais=args.pais or "EC",
        rehacer=args.rehacer,
    )
    _emitir(datos, args, "Autoridad de sellado interna:")
    if not args.json:
        if not datos["creada_ahora"]:
            print("    Ya existía; usa --rehacer para generarla de nuevo.")
        print(f"    Se identifica como: {datos['nombre']}")
        print("    ! Es tu propio equipo dando fe de su reloj: sirve para tu "
              "registro,\n      pero no le prueba la hora a un tercero.")
    return SALIDA_OK


def cmd_web(args) -> int:
    import uvicorn

    from firma_offline.web import crear_app

    for carpeta in (DIR_ESTADO, DIR_SALIDA, DIR_CERTIFICADOS, DIR_CRL):
        carpeta.mkdir(parents=True, exist_ok=True)

    app = crear_app(
        dir_estado=DIR_ESTADO,
        dir_certificados=DIR_CERTIFICADOS,
        dir_salida=DIR_SALIDA,
        dir_raices=DIR_RAICES,
        dir_crls=DIR_CRL,
    )
    print(f"firma-offline en http://{args.host}:{args.puerto}")
    print(f"  certificados: {DIR_CERTIFICADOS}")
    print(f"  salida:       {DIR_SALIDA}")
    if args.host not in ("127.0.0.1", "localhost"):
        # Dentro de un contenedor hay que escuchar en 0.0.0.0 para que el
        # reenvío de puertos funcione, y ahí quien decide la exposición real es
        # el mapeo (docker-compose usa 127.0.0.1:8091). Se distingue el caso
        # para no dar una alarma que no corresponde.
        if Path("/.dockerenv").exists():
            print(
                "  Dentro de un contenedor: la exposición real la define el "
                "mapeo de puertos. El compose de este repo la deja sólo en "
                "127.0.0.1."
            )
        else:
            print(
                "  ! Estás escuchando fuera de la máquina local. Esta web recibe "
                "claves de certificados: no la dejes accesible en una red."
            )
    uvicorn.run(app, host=args.host, port=args.puerto, log_level="warning")
    return SALIDA_OK


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------


def _agregar_opciones_certificado(p: argparse.ArgumentParser) -> None:
    p.add_argument("--p12", required=True, help="Ruta al certificado .p12")
    p.add_argument(
        "--clave",
        help=f"Clave del .p12. Si no la pasas, se lee de {VAR_CLAVE} o se pregunta.",
    )


def _agregar_opciones_firma(p: argparse.ArgumentParser) -> None:
    p.add_argument("--pagina", type=int, default=1,
                   help="Página donde va el recuadro (1 es la primera, -1 la última)")
    p.add_argument("--pos", default=None,
                   help="Recuadro 'x1,y1,x2,y2' en puntos PDF, origen abajo-izquierda "
                        "(default 280,35,410,90 como FirmaEC)")
    p.add_argument("--razon", default=None, help="Razón de la firma")
    p.add_argument("--ubicacion", default=None, help="Localización de la firma")
    p.add_argument("--pie", default=None, help="Última línea del recuadro visible")
    p.add_argument("--extra-qr", dest="extra_qr", default="",
                   help="Última línea del QR (por defecto, qué programa firmó)")
    p.add_argument("--validar-con", dest="validar_con", default=None,
                   help="Dirección del validador que se incluye en el QR "
                        "(vacío para no incluir ninguna)")
    p.add_argument("--qr-tamano", dest="qr_tamano", default=None,
                   choices=["comodo", "firmaec", "caja", "estandar"],
                   help="Tamaño del sello: comodo (grande), firmaec (igual al "
                        "firmador oficial, 110x36 pt) o caja (que llene el "
                        "recuadro). Por defecto, lo configurado.")
    p.add_argument("--qr-pos", dest="qr_pos", default=None,
                   choices=["izquierda", "derecha", "arriba", "abajo"],
                   help="Dónde va el QR respecto del texto (default izquierda, "
                        "como FirmaEC)")
    p.add_argument("--invisible", action="store_true",
                   help="Firma sin recuadro visible")
    p.add_argument("--fecha", default=None,
                   help="Fecha declarada por el operador (ISO-8601). Se escribe en "
                        "los atributos firmados y queda marcada como declarada.")
    p.add_argument("--tsa", nargs="?", const="", default=None,
                   help="Sellar con la autoridad RFC-3161. Sin valor usa la "
                        "configurada con `tsa-configurar`.")
    p.add_argument("--tsa-usuario", dest="tsa_usuario", default=None,
                   help="Usuario de la autoridad de sellado, si lo pide")
    p.add_argument("--tsa-clave", dest="tsa_clave", default=None,
                   help="Clave de la autoridad de sellado, si la pide")
    p.add_argument("--tsa-interna", dest="tsa_interna", action="store_true",
                   help="Sellar con la autoridad interna, sin internet. El sello "
                        "lleva la hora de la firma y lo emite tu propio equipo.")
    p.add_argument("--json", action="store_true", help="Salida en JSON")


def construir_parser() -> argparse.ArgumentParser:
    from firma_offline import apariencia

    parser = argparse.ArgumentParser(
        prog="firma-offline",
        description="Firma electrónica y cifrado que funcionan sin internet.",
    )
    parser.add_argument("--version", action="version", version=f"firma-offline {__version__}")
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("firmar", help="Firmar un PDF")
    p.add_argument("pdf", help="PDF a firmar")
    p.add_argument("-o", "--salida", default=None, help="PDF de salida")
    _agregar_opciones_certificado(p)
    _agregar_opciones_firma(p)

    p = sub.add_parser("firmar-lote", help="Firmar todos los PDF de una carpeta")
    p.add_argument("carpeta", help="Carpeta con los PDF (o un PDF suelto)")
    p.add_argument("-o", "--salida", default=None, help="Carpeta de salida")
    p.add_argument("--recursivo", action="store_true", help="Incluir subcarpetas")
    _agregar_opciones_certificado(p)
    _agregar_opciones_firma(p)

    p = sub.add_parser("ver-certificado", help="Mostrar los datos de un .p12")
    _agregar_opciones_certificado(p)
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("exportar-certificado",
                       help="Sacar el certificado público (.cer) de un .p12")
    p.add_argument("--p12", help="Ruta al certificado .p12")
    p.add_argument("--clave", help=f"Clave del .p12 (o {VAR_CLAVE})")
    p.add_argument("--de-pdf", dest="de_pdf", default=None,
                   help="En vez de un .p12, sacar el certificado del que firmó este PDF")
    p.add_argument("-o", "--salida", required=True, help="Archivo .cer de salida")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    # --- sellado de tiempo y verificación ---
    p = sub.add_parser("sellar",
                       help="Agregar el sello de tiempo a documentos ya firmados")
    p.add_argument("pdf", nargs="?", default=None, help="PDF a sellar")
    p.add_argument("--pendientes", action="store_true",
                   help="Sellar todo lo que quedó en la cola")
    p.add_argument("--limite", type=int, default=None,
                   help="Cuántos documentos de la cola procesar")
    p.add_argument("--tsa", default=None, help="URL de la autoridad de sellado")
    p.add_argument("--tsa-usuario", dest="tsa_usuario", default=None,
                   help="Usuario de la autoridad, si lo pide")
    p.add_argument("--tsa-clave", dest="tsa_clave", default=None,
                   help="Clave de la autoridad, si la pide")
    p.add_argument("-o", "--salida", default=None,
                   help="PDF de salida (por defecto, se anexa al mismo)")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("pendientes",
                       help="Ver los documentos que esperan sello de tiempo")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("verificar", help="Comprobar las firmas de un archivo")
    p.add_argument("archivo", help="PDF, .p7m o .p7s a verificar")
    p.add_argument("--original", default=None,
                   help="Archivo original, si la firma es separada (.p7s)")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("confianza-listar",
                       help="Ver las autoridades y las listas de revocación guardadas")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("confianza-actualizar",
                       help="Importar los certificados raíz desde el JAR de FirmaEC")
    p.add_argument("--jar", required=True,
                   help="Ruta a firmador-jar-with-dependencies.jar")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    # --- archivos que no son PDF ---
    p = sub.add_parser("firmar-archivo",
                       help="Firmar cualquier archivo (.p7m / .p7s)")
    p.add_argument("archivo", help="Archivo a firmar")
    p.add_argument("-o", "--salida", default=None, help="Archivo de salida")
    p.add_argument("--separada", action="store_true",
                   help="Firma separada (.p7s): el original queda intacto al lado")
    _agregar_opciones_certificado(p)
    p.add_argument("--fecha", default=None,
                   help="Fecha declarada por el operador (ISO-8601)")
    p.add_argument("--tsa", nargs="?", const="", default=None,
                   help="URL de la autoridad de sellado (requiere internet)")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("extraer", help="Sacar el archivo original de un .p7m")
    p.add_argument("archivo", help="Archivo .p7m")
    p.add_argument("-o", "--salida", default=None, help="Archivo de salida")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    # --- cifrado ---
    p = sub.add_parser("cifrar", help="Cifrar un archivo para un destinatario")
    p.add_argument("archivo", help="Archivo a cifrar")
    p.add_argument("--para", action="append", required=True,
                   help="Certificado público (.cer) del destinatario; repetible")
    p.add_argument("-o", "--salida", default=None, help="Archivo de salida")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("descifrar", help="Abrir un archivo cifrado para ti")
    p.add_argument("archivo", help="Archivo cifrado (.p7e)")
    _agregar_opciones_certificado(p)
    p.add_argument("-o", "--salida", default=None, help="Archivo de salida")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("tsa-configurar",
                       help="Guardar la autoridad de sellado de tiempo")
    p.add_argument("--url", default=None, help="Dirección del servicio RFC-3161")
    p.add_argument("--usuario", default=None, help="Usuario, si la autoridad lo pide")
    p.add_argument("--mostrar", action="store_true", help="Ver lo configurado")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("tsa-interna-crear",
                       help="Crear la autoridad de sellado interna (sella sin internet)")
    p.add_argument("--nombre", default=None,
                   help="Cómo se identifica en el sello (texto configurable)")
    p.add_argument("--organizacion", default=None, help="Organización")
    p.add_argument("--pais", default="EC", help="País (dos letras)")
    p.add_argument("--rehacer", action="store_true",
                   help="Generar de nuevo el certificado si ya existe")
    p.add_argument("--json", action="store_true", help="Salida en JSON")

    p = sub.add_parser("web", help="Levantar la web local para firmar")
    p.add_argument("--host", default="127.0.0.1",
                   help="Interfaz donde escuchar (por defecto sólo la máquina local)")
    p.add_argument("--puerto", type=int, default=8091, help="Puerto (por defecto 8091)")

    # Defaults de apariencia, centralizados para no repetirlos en cada parser.
    parser.set_defaults(
        razon=apariencia.RAZON_DEFAULT,
        ubicacion=apariencia.UBICACION_DEFAULT,
        pie=apariencia.PIE_DEFAULT,
    )
    return parser


COMANDOS = {
    "firmar": cmd_firmar,
    "firmar-lote": cmd_firmar_lote,
    "ver-certificado": cmd_ver_certificado,
    "exportar-certificado": cmd_exportar_certificado,
    "sellar": cmd_sellar,
    "pendientes": cmd_pendientes,
    "verificar": cmd_verificar,
    "confianza-listar": cmd_confianza_listar,
    "confianza-actualizar": cmd_confianza_actualizar,
    "firmar-archivo": cmd_firmar_archivo,
    "extraer": cmd_extraer,
    "cifrar": cmd_cifrar,
    "descifrar": cmd_descifrar,
    "tsa-configurar": cmd_tsa_configurar,
    "tsa-interna-crear": cmd_tsa_interna_crear,
    "web": cmd_web,
}


def main(argv=None) -> int:
    from firma_offline import apariencia

    parser = construir_parser()
    args = parser.parse_args(argv)

    # argparse pisa los defaults globales con None cuando la bandera no vino.
    for attr, defecto in (
        ("razon", apariencia.RAZON_DEFAULT),
        ("ubicacion", apariencia.UBICACION_DEFAULT),
        ("pie", apariencia.PIE_DEFAULT),
    ):
        if getattr(args, attr, None) is None:
            setattr(args, attr, defecto)

    funcion = COMANDOS.get(args.comando)
    if funcion is None:  # pragma: no cover - argparse ya lo impide
        parser.error(f"Comando desconocido: {args.comando}")

    try:
        return funcion(args)
    except CertificadoError as exc:
        print(f"ERROR de certificado: {exc}", file=sys.stderr)
        return SALIDA_CERTIFICADO
    except ArchivoError as exc:
        print(f"ERROR de archivo: {exc}", file=sys.stderr)
        return SALIDA_ARCHIVO
    except RelojError as exc:
        print(f"ERROR de fecha: {exc}", file=sys.stderr)
        return SALIDA_FECHA
    except SelloError as exc:
        print(f"ERROR de sellado: {exc}", file=sys.stderr)
        return SALIDA_SELLO
    except ConfianzaError as exc:
        print(f"ERROR de confianza: {exc}", file=sys.stderr)
        return SALIDA_CONFIANZA
    except (CifradoError, FirmaError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return SALIDA_ERROR
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return SALIDA_ERROR
    except KeyboardInterrupt:
        print("\nCancelado por el usuario.", file=sys.stderr)
        return SALIDA_ERROR


if __name__ == "__main__":
    sys.exit(main())
