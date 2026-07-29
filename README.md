# firma-offline

Firma electrónica y cifrado de documentos con tu certificado `.p12`, **sin
depender de internet**.

FirmaEC no puede firmar sin conexión: antes de firmar le pide la hora a
`api.firmadigital.gob.ec` y si ese servidor no responde, se detiene. Este
programa hace el mismo trabajo —incluido el recuadro con el QR al que estás
acostumbrado— sin pedirle nada a nadie.

👉 **¿Sólo quieres usarlo?** Ve al [manual de usuario](MANUAL.md).

## Hecho en Linux, y funciona mejor ahí

Corre en Windows y en Mac con Docker Desktop, y los comandos son los mismos.
Pero conviene decirlo derecho: **en Linux funciona mejor**, y no es una frase de
compromiso. Son tres diferencias concretas y comprobables.

**El token USB.** Este programa firma con archivos `.p12`, y esa decisión se
tomó justamente porque un token PKI conectado por USB **no se puede pasar a un
contenedor en Docker Desktop** de Windows o Mac. En Linux sí: `--device` sobre
`/dev/bus/usb` más `pcscd` y el token queda disponible adentro. Si algún día
esto soporta tokens, va a ser una función que en los otros sistemas no existe.

**Los permisos de la llave.** La llave de la autoridad de sellado interna se
guarda con `chmod 600` — sólo su dueño la lee. En un montaje de Windows esos
permisos POSIX no se aplican: el archivo queda accesible a cualquier proceso del
usuario. La llave que firma tus documentos merece esa protección.

**Lo que está probado.** Los 102 tests corren en Linux, y en Linux se midieron
todas las comparaciones contra el firmador oficial. En Windows con Docker
Desktop **hay un reporte de que no se comportó igual** —todavía sin el detalle
de qué falló—, así que por ahora no prometemos que funcione. Preferimos decirlo
a que te enteres a mitad de camino.

Y hay una razón que no es técnica, y también la decimos: este proyecto existe
porque existe el software libre. pyHanko, Python, Docker, las herramientas con
las que se leyó el formato del PDF — todo eso es de alguien que lo regaló. Que
la firma electrónica de un país no dependa de que un servidor esté arriba es,
en el fondo, la misma idea. Si esto te sirve y todavía no usas Linux, es un buen
momento para probarlo.

## Para qué es, y para qué no

**Esto no busca reemplazar a FirmaEC.** FirmaEC es la herramienta oficial, es
la que valida el Estado y es la que hay que usar cuando funciona.

El problema que resuelve es otro: cuando el servicio se cae —el de la hora, el
de sellado de tiempo, o el firmador mismo— el trabajo se detiene. Y no se
detiene un rato: se detiene hasta que alguien más lo restablezca. Quien tiene
una oferta que subir antes de las 15:00, o una planilla que entregar hoy, no
puede hacer nada más que esperar. Ese tiempo muerto es el que sale caro, y no
depende de quien firma.

Este programa existe para esos casos: **seguir trabajando mientras el servicio
vuelve.** Firma con tu mismo certificado, produce el mismo PAdES estándar que
valida el sitio oficial, y deja el documento listo. Si además necesitas el sello
de tiempo acreditado, queda anotado en una cola y se le agrega después, sin
volver a firmar.

Es un aporte a la comunidad para esa situación puntual, no una alternativa
permanente ni una crítica al firmador oficial. De hecho todo el esfuerzo de este
proyecto fue en la dirección contraria: **parecerse lo más posible a FirmaEC**
—el mismo recuadro, el mismo QR, el mismo subfiltro de firma— para que un
documento firmado acá sea indistinguible en la práctica de uno firmado allá.

## Qué hace

- Firma PDF con el recuadro y el QR de FirmaEC (PAdES, `/adbe.pkcs7.detached`).
- Firma **cualquier** archivo (XLSX, ZIP, DWG…) en formato `.p7m` o `.p7s`.
- Cifra un archivo para un destinatario: sólo él lo abre, con su propio `.p12`.
- Verifica firmas sin internet, diciendo con qué información validó.
- Sella con **tu propia autoridad de tiempo**, sin red, o con la que
  contrataste; y si firmaste sin sello, se lo agrega después sin volver a firmar.
- Web local para colocar el sello con el ratón.

## Compartirlo

Se comparte el repositorio, **nunca la carpeta de trabajo**: `certificados/`
tiene el `.p12` del operador y `estado/` la llave del sello interno. El
`.gitignore` los excluye, junto con `entrada/`, `salida/` y `.venv/`.

Cada persona pone su propio certificado y crea su propia autoridad interna.

En **Windows** funciona igual con Docker Desktop; los comandos son los mismos.
Aceptar sólo `.p12` es lo que lo hace portable: un token USB no se puede pasar
al contenedor en Docker Desktop.

## Instalación

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

O con Docker, que no necesita nada más:

```bash
docker compose build
```

## Uso rápido

Pon tu certificado en `certificados/` y el documento en `entrada/`.

```bash
python main.py firmar entrada/oferta.pdf --p12 certificados/mi_certificado.p12
```

Te pregunta la clave sin mostrarla y deja `oferta_firmado.pdf`.

Con Docker:

```bash
docker compose run --rm firma firmar /entrada/oferta.pdf \
    --p12 /certificados/mi_certificado.p12 -o /salida/oferta_firmada.pdf
```

Y la web, que es la forma cómoda:

```bash
python main.py web                      # o: docker compose --profile web up -d
```

Abre `http://127.0.0.1:8091`. No pide nada a internet: ni fuentes, ni scripts,
ni imágenes.

## Comandos

| Comando | Para qué |
|---|---|
| `firmar` | Firmar un PDF |
| `firmar-lote` | Firmar todos los PDF de una carpeta |
| `firmar-archivo` | Firmar cualquier archivo (`.p7m` / `.p7s`) |
| `extraer` | Sacar el original de un `.p7m` |
| `cifrar` / `descifrar` | Cifrado para un destinatario |
| `exportar-certificado` | Sacar tu certificado público (`.cer`) |
| `sellar` / `pendientes` | Sello de tiempo, ahora o después |
| `tsa-configurar` | Guardar la autoridad de sellado contratada |
| `tsa-interna-crear` | Crear la autoridad de sellado propia |
| `verificar` | Comprobar las firmas de un archivo |
| `ver-certificado` | Ver los datos de un `.p12` |
| `confianza-listar` / `confianza-actualizar` | Almacén de autoridades |
| `web` | Levantar la web local |

Casi todos aceptan `--json`. `python main.py <comando> --help` da el detalle.

## Sobre la fecha y el sello de tiempo

Tres formas de fechar una firma, y el programa siempre dice cuál usó:

```bash
python main.py firmar doc.pdf --p12 cert.p12                        # reloj del equipo
python main.py firmar doc.pdf --p12 cert.p12 --fecha "2026-07-28 09:15:00"
python main.py firmar doc.pdf --p12 cert.p12 --tsa                  # autoridad contratada
python main.py firmar doc.pdf --p12 cert.p12 --tsa-interna          # autoridad propia
```

`--fecha` sirve cuando el reloj del equipo está mal. Queda registrada como
**declarada por el operador** y el programa avisa si difiere del reloj: un reloj
local no le prueba nada a un tercero.

Un **sello de tiempo** sí fija cuándo existió el documento. Hay dos caminos:

- **Autoridad contratada** (Uanataca, Security Data, ANF). Es la que vale ante
  terceros. No tienen dirección pública: te entregan la URL, el usuario y la
  clave al comprar el paquete de sellos. Se configura una vez con
  `tsa-configurar`. Requiere internet.
- **Autoridad interna** (`tsa-interna-crear`). Sella sin red, con la misma hora
  de la firma, y el sello se ve en el validador oficial. Pero lo emite tu propio
  equipo: sirve para tu registro, **no le prueba la hora a un tercero**.

Si firmas sin sello, el documento queda en una cola:

```bash
python main.py pendientes           # qué está esperando
python main.py sellar --pendientes  # cuando tengas red
```

El sello se anexa sin tocar la firma anterior y sin pedirte la clave. No agrega
una segunda fecha visible: es una marca invisible dentro de la firma.

## Otros archivos y cifrado

```bash
python main.py firmar-archivo planilla.xlsx --p12 cert.p12   # → planilla.xlsx.p7m
python main.py exportar-certificado --p12 cert.p12 -o mi_publico.cer
python main.py cifrar informe.zip --para el_publico_de_el.cer
python main.py descifrar informe.zip.p7e --p12 cert.p12
```

Para que alguien te cifre algo necesita tu certificado **público**: eso genera
`exportar-certificado`, y no contiene tu clave privada.

## Verificar

```bash
python main.py verificar documento_firmado.pdf
```

Dice quién firmó, cuándo dice que firmó, si el documento cambió después y si la
cadena de certificados es de una autoridad reconocida. Si no hay listas de
revocación guardadas, lo dice en vez de dar por bueno lo que no comprobó.

Para poblar el almacén de autoridades (una sola vez):

```bash
python main.py confianza-actualizar --jar /usr/share/firmaec/firmador-jar-with-dependencies.jar
python main.py confianza-listar
```

## Sobre el QR y la leyenda

El recuadro replica el de FirmaEC 5.1.0: leyenda arriba, "Firmado
electrónicamente por:", y el nombre en negrita. El QR lleva los mismos seis
campos, incluido el enlace al validador oficial.

La última línea del QR dice qué programa firmó: `firma-offline`, no FirmaEC.
La firma es tuya en ambos casos —la hace tu certificado—, pero el archivo lo
produjo este programa y el QR no va a decir lo contrario. Con `--extra-qr`
pones otra cosa; con `--pie`, otra leyenda.

El tamaño se define en **Configuración**, en puntos (ancho x alto), con tres
atajos: `comodo` (290x112), `firmaec` (110x36) y `caja` (180x70). En el CLI es
`--qr-tamano`.

FirmaEC no tiene un tamaño propio: el operador arrastra el recuadro y el sello
lo llena. En un mismo PDF pueden convivir una firma de 110x36 y otra de 290x112.
El QR se ve chico cuando el recuadro es chico — a 110x36 queda decorativo, y el
programa lo advierte.

## Advertencias

- **La clave del `.p12` es todo.** Quien la tenga puede firmar como tú. Este
  programa no la guarda en ningún lado.
- **Sin sello de una autoridad contratada, la fecha vale lo que valga tu
  reloj.** El sello interno se ve, pero lo emite tu equipo.
- **Un archivo cifrado no se recupera** si se pierde el certificado del
  destinatario. No hay contraseña maestra.

## Licencia

**MIT** — ver [LICENSE](LICENSE). Puedes usarlo, modificarlo y redistribuirlo,
incluso comercialmente, conservando el aviso de copyright.

Se eligió MIT para no imponer obligaciones a quien lo use, y porque es la misma
del motor: [pyHanko](https://github.com/MatthiasValvekens/pyHanko). Este
proyecto **no enlaza** la librería de FirmaEC, que es AGPL-3.0 y cuya cláusula
de red alcanzaría a cualquier servicio web que la usara.
