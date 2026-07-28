# CLAUDE.md

Guía para Claude Code (claude.ai/code) al trabajar en este repositorio.

## De qué se trata

**firma-offline** firma y cifra documentos con un certificado `.p12`, **sin
ninguna llamada de red**. Nació porque FirmaEC —la herramienta oficial del
Ecuador— no puede firmar sin internet.

### La causa exacta (verificada, no supuesta)

Dentro de `firmador-jar-with-dependencies.jar` v4.2.0, el archivo
`config.rubrica.properties` trae:

```
fecha_hora_url = https://api.firmadigital.gob.ec/api/fecha-hora   ← el bloqueo
certificado_revocado_url = https://api.firmadigital.gob.ec/api/certificado/fechaRevocado
version_url = https://api.firmadigital.gob.ec/api/version
cfg = https://mirror.cedia.org.ec/firmaec/cfg.zip
```

La librería le pide la hora a un servidor del gobierno y sin respuesta lanza
`HoraServidorException`. **No es la TSA**: el sello de tiempo es otra cosa,
opcional (`PropertiesTsa`, default `https://freetsa.org/tsr`).

Hay una **segunda limitación**: FirmaEC sólo firma con certificados de las CA
que tiene en su lista. Con cualquier otra, `CertEcUtils` devuelve `null` y
`BaseSigner.sign:145` revienta con `NullPointerException`.

## Comandos

```bash
source .venv/bin/activate
pip install -r requirements.txt

python main.py firmar documento.pdf --p12 cert.p12                 # PAdES + QR
python main.py firmar documento.pdf --p12 cert.p12 --fecha "2026-07-28T09:15:00-05:00"
python main.py firmar documento.pdf --p12 cert.p12 --pos 265,20,555,132 --pagina -1
python main.py firmar-lote ./anexos --p12 cert.p12 -o ./firmados
python main.py firmar-archivo planilla.xlsx --p12 cert.p12          # .p7m adjunta
python main.py firmar-archivo planilla.xlsx --p12 cert.p12 --separada  # .p7s
python main.py sellar --pendientes                                  # sello diferido
python main.py pendientes                                           # cola de sellado
python main.py verificar documento_firmado.pdf
python main.py ver-certificado --p12 cert.p12
python main.py exportar-certificado --p12 cert.p12 -o publico.cer --uso cifrado
python main.py cifrar informe.zip --para destinatario.cer
python main.py descifrar informe.zip.p7e --p12 cert.p12
python main.py confianza-listar
python main.py confianza-actualizar --jar ruta/firmador-jar-with-dependencies.jar
python main.py web                                                  # 127.0.0.1:8091

pytest tests/ -q          # 72 tests, sin red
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
- `sellado.py` — cola de sellado diferido + sello RFC-3161.
- `confianza.py` — almacén de raíces + CRL cacheadas.
- `verificacion.py` — validación offline de PDF y `.p7m`.
- `p7m.py` — CAdES sobre cualquier archivo.
- `cifrado.py` — CMS EnvelopedData para un destinatario.
- `web/` — FastAPI local, todo autocontenido.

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

**El `.p12` ecuatoriano trae DOS pares de llaves.** El Banco Central emite un
"Encryption Certificate" (`key_encipherment`) y un "Verification Certificate"
(`digital_signature`). `cryptography.load_pkcs12` devuelve **sólo el primero**,
que es el de cifrado: firmar con ese produce un documento que un validador
estricto rechaza. `certificados._llaves_privadas` saca las dos llaves del PKCS#12
y `_elegir` toma la que corresponde al uso. FirmaEC hace lo mismo con
`KeyStoreUtilities.getSigningAliases`.

**El QR tiene un formato exacto**, leído del bytecode de `QrAppereance`:

```
FIRMADO POR: <CN>\n
RAZON: <razón>\n
LOCALIZACION: <ubicación>\n
FECHA: <ISO-8601 con huso -05:00>\n
<texto extra>
```

Codificado en **US-ASCII** y con corrección de errores **nivel L** (FirmaEC pasa
`ErrorCorrectionLevel.L` a zxing; pyHanko usa M por defecto, que para el mismo
texto necesita 49x49 módulos en vez de 41x41 y queda más difícil de escanear).
FirmaEC además lo dibuja **sin zona de silencio** (`MARGIN = 0`); acá se conserva
la que pide la norma y se agranda el QR para igualar la densidad: 0.75 mm por
módulo. Medido, ambos se decodifican desde 100 dpi.

**Los certificados del BCE declaran usos de llave raros.** Vi uno con sólo
`key_encipherment` y ninguno con `extendedKeyUsage`. La política por defecto de
pyHanko rechaza esas firmas —incluidas las que produce el propio FirmaEC—, así
que `verificacion._politica_uso_de_llave` desactiva esa comprobación y el
informe lo dice explícitamente. No es laxitud: es informar en vez de fingir.

**El recuadro por defecto es grande a propósito** (265,20 → 555,132). Un
recuadro chico produce un QR que nadie puede escanear;
`apariencia.evaluar_legibilidad_qr` avisa cuando eso pasa, en vez de entregarlo
en silencio.

## Reglas del repositorio

- **Idioma español latino neutro** (tuteo: tú/tienes/puedes). Nunca voseo
  rioplatense: ni "vos/tenés/querés/podés", ni "dale/che/dejame/decime".
  Aplica al código, los comentarios, la salida del CLI y los commits.
- **NUNCA commitear** material criptográfico: `*.p12`, `*.pfx`, `*.key`,
  `*.pem`, la carpeta `certificados/`, ni claves en el código o en los tests.
  Los tests generan sus propios certificados al vuelo.
- Antes de cada commit: `pytest tests/ -q` y `python -m pyflakes firma_offline/
  main.py tests/`.
- Rama primero desde `main`, después merge `--no-ff`.
- La web escucha en `127.0.0.1`. Maneja claves privadas: no exponerla en red.
- **No mentir sobre lo que se verificó.** Si no hay CRL, el informe dice que no
  se pudo comprobar la revocación. Si la fecha la declaró el operador, el
  informe dice que la declaró el operador.

## Verificación

La prueba que define el proyecto:

```bash
docker compose build
docker compose run --rm --network none firma firmar /entrada/documento.pdf \
    --p12 /certificados/mi_certificado.p12 -o /salida/firmado.pdf
```

Debe firmar. FirmaEC en esas condiciones falla.

Para comparar contra el oficial (necesita el JAR y un certificado de CA
acreditada): firmar el mismo PDF con los dos, decodificar ambos QR y verificar
que los campos coinciden. Los dos deben abrir en Adobe/Okular y validar en
`python main.py verificar`.
