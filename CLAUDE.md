# CLAUDE.md

Guía para Claude Code (claude.ai/code) al trabajar en este repositorio.

## De qué se trata

**firma-offline** firma y cifra documentos con un certificado `.p12`, **sin
ninguna llamada de red**. Nació porque FirmaEC —la herramienta oficial del
Ecuador— no puede firmar sin internet.

**El objetivo NO es reemplazar a FirmaEC**, y conviene tenerlo presente al
decidir cualquier cosa en este repositorio: es para que nadie pierda horas de
trabajo esperando a que se restablezca el servicio de hora, el de sellado o el
firmador. De ahí que todo el esfuerzo vaya en la dirección de **parecerse** al
firmador oficial —mismo recuadro, mismo QR, mismo subfiltro— y no en
diferenciarse. Si una decisión hace el resultado menos compatible con FirmaEC,
probablemente esté mal.

### Por qué FirmaEC no firma sin conexión (verificado, no supuesto)

Dentro de `firmador-jar-with-dependencies.jar` v4.2.0, el archivo
`config.rubrica.properties` trae:

```
fecha_hora_url = https://api.firmadigital.gob.ec/api/fecha-hora   ← el bloqueo
certificado_revocado_url = https://api.firmadigital.gob.ec/api/certificado/fechaRevocado
version_url = https://api.firmadigital.gob.ec/api/version
cfg = https://mirror.cedia.org.ec/firmaec/cfg.zip
```

La librería pide la hora a un servidor del gobierno y sin él lanza
`HoraServidorException`. **No es la TSA**: el sello de tiempo es otra cosa,
opcional (`PropertiesTsa`, default `https://freetsa.org/tsr`).

**Segunda limitación:** FirmaEC sólo firma con certificados de las CA que tiene
en su lista. Con cualquier otra, `CertEcUtils` devuelve `null` y
`BaseSigner.sign:145` revienta con `NullPointerException`.

## Comandos

```bash
source .venv/bin/activate
pip install -r requirements.txt

# Firmar
python main.py firmar documento.pdf --p12 cert.p12
python main.py firmar documento.pdf --p12 cert.p12 --fecha "2026-07-28 09:15:00"
python main.py firmar documento.pdf --p12 cert.p12 --pos 265,20,555,132 --pagina -1
python main.py firmar documento.pdf --p12 cert.p12 --qr-pos derecha --qr-tamano firmaec
python main.py firmar documento.pdf --p12 cert.p12 --tsa-interna
python main.py firmar documento.pdf --p12 cert.p12 --tsa --tsa-clave "..."
python main.py firmar-lote ./anexos --p12 cert.p12 -o ./firmados

# Otros archivos y cifrado
python main.py firmar-archivo planilla.xlsx --p12 cert.p12 [--separada]
python main.py extraer planilla.xlsx.p7m
python main.py exportar-certificado --p12 cert.p12 -o publico.cer --uso cifrado
python main.py cifrar informe.zip --para destinatario.cer
python main.py descifrar informe.zip.p7e --p12 cert.p12

# Sello de tiempo
python main.py tsa-configurar --url "..." --usuario "..." | --mostrar
python main.py tsa-interna-crear --nombre "Sello interno ACME" --organizacion "ACME S.A."
python main.py sellar --pendientes
python main.py pendientes

# Verificación y confianza
python main.py verificar documento_firmado.pdf
python main.py ver-certificado --p12 cert.p12
python main.py confianza-listar
python main.py confianza-actualizar --jar ruta/firmador-jar-with-dependencies.jar

# Web local
python main.py web        # 127.0.0.1:8091

pytest tests/ -q          # 115 tests, sin red
```

Casi todos aceptan `--json` para que otro programa los orqueste.

## Arquitectura

`main.py` — CLI argparse; los subcomandos se despachan por el dict `COMANDOS`.
Es el **único** lugar que llama a `sys.exit()`; la librería lanza excepciones
tipadas (mismo criterio que ushay-intelligence).

`firma_offline/`
- `__init__.py` — excepciones: `FirmaError`, `CertificadoError`, `SelloError`,
  `RelojError`, `ConfianzaError`, `CifradoError`, `ArchivoError`.
- `certificados.py` — carga del `.p12`, datos del titular, detección de la CA.
- `reloj.py` — de dónde sale la fecha de la firma.
- `apariencia.py` — el recuadro visible y el QR compatibles con FirmaEC.
- `pdf_firma.py` — firma PAdES sobre pyHanko; múltiple y por lote.
- `sellado.py` — cola de sellado diferido + autoridad externa RFC-3161.
- `tsa_interna.py` — autoridad de sellado propia, para sellar sin red.
- `preferencias.py` — tamaño del sello (densidad + recuadro) para todas las firmas.
- `confianza.py` — almacén de raíces + CRL cacheadas.
- `verificacion.py` — validación offline de PDF y `.p7m`.
- `p7m.py` — CAdES sobre cualquier archivo.
- `cifrado.py` — CMS EnvelopedData para un destinatario.
- `web/` — FastAPI local, todo autocontenido (`plantilla.py` tiene las dos
  páginas: firmar y configuración).

Estado en disco, bajo `estado/` (o `FIRMA_ESTADO_DIR`):
`sellos_pendientes.json`, `reloj.json`, `tsa.json`, `preferencias.json`,
`tsa_interna/` y `web/` (los PDF subidos por la web).

## Cosas que no son obvias y conviene no romper

**El motor es pyHanko (MIT), no el JAR de FirmaEC (AGPL-3.0).** La AGPL tiene
cláusula de red: enlazar ese JAR desde la web obligaría a liberar todo bajo
AGPL. Extraer los certificados raíz del JAR sí se puede —son datos públicos—;
importar sus clases, no.

**La hora se resuelve en un solo lugar.** pyHanko lee el reloj una vez, en
`PdfSigningSession.system_time`, y de ahí salen TRES cosas: el atributo CMS
`signing_time`, la entrada `/M` del diccionario de firma y la fecha del recuadro
visible. Por eso `pdf_firma._firmador_con_fecha` interviene ahí y no en cada una.
Si alguien "arregla" sólo una, el documento muestra dos fechas distintas.

**El huso horario del operador no es el del servidor.** El contenedor corre en
UTC, y eso rompe DOS cosas distintas:

1. Una fecha declarada sin zona (`2026-07-14 14:45:00`) se grababa como UTC, o
   sea cinco horas corrida. Eso sí es un dato mal guardado.
2. Una fecha tomada del reloj quedaba escrita con `+00:00`. El instante es
   correcto, pero quien lee el documento ve una hora que no es la de su reloj y
   parece un error.

La web manda el desfase del navegador (`huso_minutos`) y `reloj.resolver` lo usa
para ambos casos: en modo manual fija la zona de la fecha escrita, y en modo
sistema convierte el instante a la zona del operador sin moverlo. Una fecha con
huso explícito sigue mandando sobre todo. Los dos casos pasaron de verdad.

**El `.p12` ecuatoriano trae DOS pares de llaves.** El Banco Central emite un
"Encryption Certificate" (`key_encipherment`) y un "Verification Certificate"
(`digital_signature`). `cryptography.load_pkcs12` devuelve **sólo el primero**,
que es el de cifrado: firmar con ese produce un documento que un validador
estricto rechaza. `certificados._llaves_privadas` saca las dos llaves del PKCS#12
(bolsas `pkcs8_shrouded_key_bag`, con `.untag().dump()`) y `_elegir` toma la que
corresponde al uso. FirmaEC hace lo mismo con `KeyStoreUtilities.getSigningAliases`.

**El QR tiene un formato exacto y cambió entre versiones de FirmaEC.** La 5.1.0
(la que usa el operador) escribe SEIS campos, no los cuatro del JAR 4.2.0:

```
FIRMADO POR: <CN>\n
RAZON: <razón>\n
LOCALIZACION: <ubicación>\n
FECHA: <ISO-8601 con huso -05:00 y fracción de segundo>\n
VALIDAR CON: https://www.firmadigital.gob.ec\n
Firmado digitalmente con <programa> <versión> <SO>
```

Codificado en **US-ASCII**, corrección de errores **nivel L** (pyHanko usa M por
defecto: para el mismo texto necesita 49x49 módulos en vez de 41x41 y queda más
difícil de escanear), y FirmaEC lo dibuja **sin zona de silencio**
(`MARGIN = 0`). Acá se conserva la que pide la norma y se agranda el QR para
igualar la densidad.

La última línea dice qué programa firmó **de verdad**. Copiar la de FirmaEC
sería afirmar que el archivo lo hizo FirmaEC; el formato se respeta, el
contenido dice la verdad.

**El recuadro visible también cambió entre versiones.** La 5.1.0 pone la leyenda
ARRIBA, dice "Validar únicamente en FirmaEC." con punto, y el nombre va debajo en
Courier negrita al doble de cuerpo. La 4.2.0 lo tenía al revés. Mirar el JAR no
alcanza: hay que mirar lo que produce la versión instalada. Como pyHanko sólo
admite una tipografía por caja de texto, `apariencia._clases_sello` arma dos
cajas y las apila.

**Los certificados del BCE declaran usos de llave raros.** Vi uno con sólo
`key_encipherment` y ninguno con `extendedKeyUsage`. La política por defecto de
pyHanko rechaza esas firmas —incluidas las que produce el propio FirmaEC—, así
que `verificacion._politica_uso_de_llave` desactiva esa comprobación (con
`extd_key_usage=None`, no con un conjunto vacío, que igual exigiría la extensión)
y el informe lo dice explícitamente.

**El sello interno necesita registrar un OID a mano.** pyHanko arma el token
pidiendo el tipo de contenido POR NOMBRE (`tst_info`), que registra
`asn1crypto.tsp` al importarse. Pero asn1crypto cachea la tabla inversa la
primera vez que la usa, así que si algo ya construyó un atributo CMS antes, el
nombre nuevo no aparece y el error es `invalid literal for int() with base 10:
'tst_info'`, que no dice nada. `tsa_interna._registrar_oid_sello` importa Y
reconstruye la caché.

**`aiohttp` es dependencia real, aunque no se importe en ningún módulo.**
pyHanko lo carga sólo al pedir el sello. Sin él, el sellado falla con
`ImportError` justo cuando hay internet y el operador está apurado.

**pyHanko escala el bloque ENTERO para que entre en el recuadro.** Es la clave
de toda la maquetación y costó tres intentos entenderla: los tamaños absolutos
que se le pidan al sello dan igual, porque el recuadro sólo fija la escala
final. Lo único que decide si el QR se ve grande o chico es su tamaño RELATIVO
al texto que tiene al lado (`apariencia.PROPORCION_QR_DEFECTO`, medido contra el
firmador oficial: QR de 36 pt junto a un texto de 57.6, o sea 0.63).

`escala_en_recuadro()` replica ese cálculo para poder informar el tamaño REAL
del QR en el documento y no el que se pidió — que es lo que necesita el aviso de
legibilidad para no mentir.

**El tamaño del QR lo decide el recuadro, no una densidad — y FirmaEC no tiene
un tamaño propio.** Se intentó primero con milímetros por módulo y quedó mal:
el QR de FirmaEC es chico porque su caja es chica y el código la llena. Después
se fijó "el tamaño de FirmaEC" en 110x36, que también era erróneo: ése era el
recuadro de UN documento. En el mismo PDF de referencia conviven una firma de
110x36 y otra de 290x112, ambas hechas con la 5.1.0. El tamaño lo elige quien
arrastra. Por eso lo que se guarda en `preferencias` es `ancho_pt`/`alto_pt` —
el tamaño del operador— y los modos de `TAMANOS_QR` son atajos que los rellenan. A tamaño FirmaEC el QR queda a 0.17 mm por módulo —ilegible, igual que el
original—, y `apariencia.evaluar_legibilidad_qr` lo advierte en los tres modos
en vez de entregarlo en silencio.

**La dirección de la autoridad de sellado se guarda al recibirla, no al
terminar.** Es una preferencia, no un resultado. Sin red el sellado falla —que
es el caso normal acá— y es justo ahí donde el programa invita a firmar sin
sello y agregarlo después; si la dirección se perdiera en ese camino, ese
"después" obligaría a escribirla de nuevo. Además, en `guardar_configuracion` el
campo **ausente y el campo vacío significan cosas distintas**: vacío es
"bórrala" (el formulario siempre manda el campo, así que borrarlo a mano es una
orden), ausente es "no vengo a tocar eso". Con el default en `""` un guardado
que sólo cambiaba el tamaño del sello borraba la dirección en silencio. Los dos
casos pasaron de verdad.

**En la cola de la web, uno marca y todos heredan.** Es la semántica de
`pdf_firma.firmar_lote` —"la misma posición y los mismos datos"— y su política
de errores también: un documento que falla no detiene a los demás. Dibujar el
recuadro estando activo un documento lo **ancla**; mientras nadie haya anclado
otro, ese recuadro manda para toda la cola. La miniatura de cada renglón dibuja
la hoja con el sello en su posición real, y no es adorno: el modo de fallar de
este flujo es corregir un documento, olvidarse, y despachar veinte con uno
descolocado. La miniatura lo delata sin abrirlo.

**El velo del arrastre lleva `pointer-events: none`, igual que `#marco`.** Si
recibiera el puntero taparía `#vista` y no se podría colocar el sello. Y el
`preventDefault` va en `dragover` **y** en `drop`: sin el primero no llega el
`drop`, y sin el segundo el navegador abre el PDF soltado. Como la cola vive
sólo en memoria, esa navegación no pierde un archivo: pierde todo el trabajo.
El contador de profundidad existe porque `dragenter`/`dragleave` disparan por
cada hijo del DOM; sin él el velo parpadea al cruzar el formulario.

**`-1` es "la última página" para el motor, pero no para el rasterizador.**
`pdf_firma.firmar` lo entiende; `GET /documento/{sesion}/pagina/-1` da 404. Por
eso la vista previa lo resuelve en el navegador contra el documento activo, y al
firmar se manda `-1` crudo. Es lo que hace que una cola de anexos de distinto
largo no falle en el más corto.

**La página entera vive dentro de un f-string.** Cada `{` y `}` de JavaScript y
de CSS va doblado. Una llave sin doblar no la atrapa pyflakes —el JS es una
cadena— ni ningún test de la librería: revienta al renderizar, en la cara del
operador. `tests/test_web.py` tiene la comprobación tonta que lo cubre
(`assert "{{" not in salida`), y es el test más valioso de ese archivo.

**En la web, un arrastre nunca se pierde.** Había un mínimo de 20 pt que
descartaba el recuadro en silencio: el operador arrastraba, soltaba y el marco
desaparecía. Ahora, por debajo del mínimo se trata como un clic y se coloca el
último tamaño usado (`ultimoTamano`), que además es lo que hace útil el modo
"caja": se dibuja una vez y los clics siguientes repiten esa medida.

## Estado y quién lo usa

**Quién depende de esto:** `ushay-intelligence` lo instala (`pip install -e
../firma-offline`) y lo usa como motor de firma de las ofertas del SERCOP desde
su v1.109. Un cambio que rompa `certificados.cargar()`, `reloj.resolver()` o
`pdf_firma.firmar()` rompe ese proyecto. Ver ahí `ushay_tool/firma.py` y
`docs/bitacora-2026-07-28.md`.

**Pendientes, en orden de importancia:**

1. **Nadie ha comprobado todavía que el portal del SERCOP (MFC) acepte un
   `.ushay` firmado con este motor.** Requiere subir una oferta real. Hasta que
   se haga, el harness tiene `--firma-motor firmaec` como vuelta atrás.
2. **Windows con Docker Desktop: hay un reporte de que NO funcionó igual.**
   Un conocido del operador lo probó y no se comportó como en Linux; falta el
   detalle de qué falló exactamente. Hasta saberlo, no afirmar que Windows
   funciona. El `.gitattributes` ya cubre los finales de línea del Dockerfile,
   así que el problema es otro — sospechas por orden: permisos en los montajes
   (`chmod` no se aplica), el volumen con nombre del estado, o la construcción
   de la imagen. Pedir el mensaje de error antes de tocar nada.
3. Cuando el operador contrate sellos de tiempo, cargar la dirección, usuario y
   clave de la autoridad en Configuración y probar un sello acreditado de
   verdad. Las acreditadas no publican endpoint: lo entregan al contratar.
4. **`estado/web/` no se limpia nunca y ahora crece más rápido.** Cada PDF que
   se sube por la web deja `estado/web/<uuid>/original.pdf` para siempre; nada
   lo borra. Antes se acumulaba de a un documento por vez, pero desde que se
   pueden soltar varios de golpe se llena de a tandas (en el volumen del
   operador ya había 16 carpetas sólo de pruebas). No es urgente —son unos
   pocos MB— pero con uso diario crece sin techo.
   La solución razonable son unas quince líneas: barrer **al crear la app** las
   carpetas de más de doce horas. Al arrancar y no en cada subida, para que
   nunca compita con una sesión viva; doce horas porque es más de una jornada y
   así no toca algo en uso. Tolerante a fallos, como `sellado.anotar_pendiente`:
   que no se pueda borrar una carpeta no puede impedir que la web arranque.
   Ojo: `_ruta_trabajo` devuelve 404 si la carpeta no está, así que si el
   barrido alcanza a una sesión abierta el operador ve "Documento no
   encontrado". Conviene reescribir ese mensaje a algo como "ese documento ya no
   está en el servidor; vuelve a soltarlo".
   Borrar al firmar **no** alcanza: la cola vive sólo en el navegador, así que
   una recarga a mitad de tanda deja las carpetas huérfanas y sin dueño.
5. El bloque de texto tiene algo más de aire entre las líneas chicas y el
   nombre que el del firmador oficial. Es el apilado de dos cajas de texto
   (pyHanko admite una sola tipografía por caja).

## Reglas del repositorio

- **Idioma español latino neutro** (tuteo: tú/tienes/puedes). Nunca voseo
  rioplatense: ni "vos/tenés/querés/podés", ni "dale/che/dejame/decime".
  Aplica al código, los comentarios, la salida del CLI y los commits.
- **NUNCA commitear** material criptográfico: `*.p12`, `*.pfx`, `*.key`,
  `*.pem`, la carpeta `certificados/`, `estado/`, ni claves en el código o en
  los tests. Los tests generan sus propios certificados al vuelo.
- Antes de cada commit: `pytest tests/ -q` y `python -m pyflakes firma_offline/
  main.py tests/`.
- Rama primero desde `main`, después merge `--no-ff`.
- La web escucha en `127.0.0.1`. Maneja claves privadas: no exponerla en red.
- **No mentir sobre lo que se verificó.** Si no hay CRL, el informe dice que no
  se pudo comprobar la revocación. Si la fecha la declaró el operador, el
  informe dice que la declaró el operador. Si el sello lo puso la autoridad
  interna, `oponible` sigue siendo `false`.

## Verificación

La prueba que define el proyecto:

```bash
docker compose build
docker compose run --rm --network none firma firmar /entrada/documento.pdf \
    --p12 /certificados/mi_certificado.p12 -o /salida/firmado.pdf
```

Debe firmar. FirmaEC en esas condiciones falla.

Para comparar contra el oficial (necesita el JAR y un certificado de CA
acreditada): firmar el mismo PDF con los dos, decodificar ambos QR —hay que
rasterizar a 600 dpi, el recuadro de FirmaEC es diminuto— y verificar que los
campos coinciden. Los dos deben abrir en Adobe/Okular y validar en
`python main.py verificar`.
