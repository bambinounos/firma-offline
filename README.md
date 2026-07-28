# firma-offline

Firma electrónica y cifrado de documentos con tu certificado `.p12`, **sin
depender de internet**.

FirmaEC no puede firmar sin conexión: antes de firmar le pide la hora a
`api.firmadigital.gob.ec` y si ese servidor no responde, se detiene. Este
programa hace el mismo trabajo —incluido el recuadro con el QR al que estás
acostumbrado— sin pedirle nada a nadie.

## Qué hace

- Firma PDF con el recuadro y el QR de siempre (PAdES, `/adbe.pkcs7.detached`).
- Firma **cualquier** archivo (XLSX, ZIP, DWG…) en formato `.p7m` o `.p7s`.
- Cifra un archivo para un destinatario: sólo él lo abre, con su propio `.p12`.
- Verifica firmas sin internet, diciendo con qué información validó.
- Cuando vuelve la red, le agrega el **sello de tiempo** a lo que ya firmaste,
  sin volver a firmar ni pedirte la clave otra vez.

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

## Uso

Pon tu certificado en `certificados/` y el documento en `entrada/`.

```bash
python main.py firmar entrada/oferta.pdf --p12 certificados/mi_certificado.p12
```

Te pregunta la clave sin mostrarla en pantalla y deja el resultado como
`oferta_firmado.pdf`.

Con Docker:

```bash
docker compose run --rm firma firmar /entrada/oferta.pdf \
    --p12 /certificados/mi_certificado.p12 -o /salida/oferta_firmada.pdf
```

### Elegir dónde va la firma

```bash
python main.py web
```

Abre `http://127.0.0.1:8091`, sube el PDF, **arrastra el recuadro** sobre la
página donde quieres la firma, elige el certificado y listo. La web no pide
nada a internet: ni fuentes, ni scripts, ni imágenes.

Desde la línea de comandos es `--pos x1,y1,x2,y2` en puntos, con el origen
abajo a la izquierda, y `--pagina` (1 es la primera, -1 la última).

### La fecha de la firma

Tres formas, y el programa siempre dice cuál usó:

```bash
python main.py firmar doc.pdf --p12 cert.p12                              # reloj del equipo
python main.py firmar doc.pdf --p12 cert.p12 --fecha "2026-07-28T09:15:00-05:00"
python main.py firmar doc.pdf --p12 cert.p12 --tsa https://freetsa.org/tsr
```

La opción `--fecha` sirve cuando el reloj del equipo está mal (una máquina sin
batería de reloj, por ejemplo). Queda registrada como **fecha declarada por el
operador** y el programa avisa si difiere del reloj. Es honesto por diseño: un
reloj local no le prueba nada a un tercero.

### Sello de tiempo, después

Un sello de tiempo es lo único que demuestra ante otro **cuándo** firmaste, y
para conseguirlo hace falta internet. En vez de bloquearte, el programa firma
igual y anota el documento:

```bash
python main.py pendientes          # qué quedó esperando
python main.py sellar --pendientes # cuando tengas red
```

El sello se anexa al PDF sin tocar la firma anterior y sin pedirte la clave.

### Otros archivos y cifrado

```bash
python main.py firmar-archivo planilla.xlsx --p12 cert.p12   # → planilla.xlsx.p7m
python main.py exportar-certificado --p12 cert.p12 -o mi_publico.cer
python main.py cifrar informe.zip --para el_publico_de_el.cer
python main.py descifrar informe.zip.p7e --p12 cert.p12
```

Para que alguien te cifre algo tiene que tener tu certificado **público**: eso
es lo que genera `exportar-certificado`, y no contiene tu clave privada.

### Verificar

```bash
python main.py verificar documento_firmado.pdf
```

Te dice quién firmó, cuándo dice que firmó, si el documento cambió después, y
si la cadena de certificados es de una autoridad reconocida. Si no hay listas
de revocación guardadas, lo dice en vez de dar por bueno lo que no comprobó.

Para poblar el almacén de autoridades (una sola vez):

```bash
python main.py confianza-actualizar --jar /usr/share/firmaec/firmador-jar-with-dependencies.jar
python main.py confianza-listar
```

## Sobre el QR y la leyenda

El recuadro dice "Validar únicamente con FirmaEC", igual que el oficial. Es una
instrucción cierta: la firma es PAdES estándar hecha con tu certificado de una
CA acreditada, y el validador oficial la lee sin problema. Si prefieres otro
texto, `--pie "lo que quieras"`.

El archivo lo produce este programa, no FirmaEC. La firma es tuya en ambos
casos, porque en ambos casos la hace tu certificado.

## Advertencias

- **La clave del `.p12` es todo.** Quien la tenga puede firmar como tú. Este
  programa no la guarda en ningún lado, pero cuídala como cuidas la llave de tu
  casa.
- **Sin sello de tiempo, la fecha vale lo que valga tu reloj.** Por eso existe
  la cola de sellado.
- **Un archivo cifrado no se recupera** si se pierde el certificado del
  destinatario. No hay contraseña maestra.

## Licencia

El motor de firma es [pyHanko](https://github.com/MatthiasValvekens/pyHanko)
(MIT). Este proyecto **no enlaza** la librería de FirmaEC, que es AGPL-3.0.
