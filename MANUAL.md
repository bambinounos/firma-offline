# Manual de usuario

Cómo firmar un documento con **firma-offline**, sin internet.

> **No reemplaza a FirmaEC.** El firmador oficial es el que hay que usar cuando
> funciona. Esto es para cuando el servicio se cae —la hora, el sellado de
> tiempo o el firmador— y no puedes quedarte esperando a que lo restablezcan
> con una oferta por subir. Firma con tu mismo certificado y produce el mismo
> PAdES que valida el sitio oficial.

---

## Antes de empezar (una sola vez)

**1. Pon tu certificado donde el programa lo vea.**
Copia tu archivo `.p12` a la carpeta `certificados/`.

**2. Levanta el programa.**

```bash
cd firma-offline
docker compose --profile web up -d
```

**3. Abre `http://127.0.0.1:8091` en el navegador.**

Sólo funciona desde esta computadora, a propósito: el programa maneja la clave
de tu certificado y no debe quedar accesible en la red.

Para apagarlo: `docker compose --profile web down`.

---

## Compartirlo con alguien más

**Nunca copies la carpeta entera.** Adentro está tu `certificados/` con tu
`.p12`, y `estado/` con la llave de tu sello interno. Compartir eso es entregar
tu firma.

Lo que se comparte es el repositorio:

```bash
git clone <la dirección del repositorio> firma-offline
cd firma-offline
docker compose build
```

Cada persona pone **su propio** certificado en `certificados/` y crea **su
propia** autoridad interna desde Configuración. Nada de eso viaja en el
repositorio: el `.gitignore` excluye `certificados/`, `estado/`, `entrada/`,
`salida/` y cualquier `.p12`.

Si no puedes usar git, comprime la carpeta **excluyendo** esas rutas y también
`.venv/` (son 400 MB de librerías que se reinstalan solas):

```bash
tar czf firma-offline.tgz --exclude=.venv --exclude=.git \
    --exclude=certificados --exclude=estado \
    --exclude=entrada --exclude=salida firma-offline/
```

### En Windows

Funciona, con Docker Desktop. Los comandos son los mismos; la única diferencia
es abrirlos desde PowerShell en vez de una terminal Linux.

Dicho eso, **en Linux funciona mejor** y conviene saber por qué:

- Un **token USB** no se puede pasar al contenedor en Docker Desktop. En Linux
  sí. Por eso este programa firma con archivos `.p12`.
- Los **permisos de la llave** del sello interno (`chmod 600`, sólo su dueño la
  lee) no se aplican en un montaje de Windows.
- Todo lo que se probó y se midió acá se hizo **en Linux**. Windows debería
  andar igual, pero no está verificado en una máquina Windows.

---

## Firmar un documento

1. **Suelta el PDF en la ventana.** En cualquier parte: la página entera es zona
   de arrastre. También puedes usar el enlace *elígelos* si prefieres el
   selector de siempre.
2. **Elige la página**, si tiene más de una.
3. **Haz clic donde quieras el sello.** Sobre el nombre, al pie, donde
   corresponda. Aparece un recuadro con la forma que va a tener: el cuadrado es
   el QR y las rayas el texto.
   *Si además quieres darle otro tamaño, arrastra en lugar de hacer clic.*
4. **Elige tu certificado y escribe la clave.** La clave no se guarda en ningún
   lado: se usa y se descarta.
5. **Firmar documento.**

El PDF firmado queda en la carpeta `salida/` y aparece un enlace para
descargarlo.

### Varios documentos a la vez

Puedes soltar **varios PDF de golpe** y quedan en una cola. Entonces:

* **Marcas dónde va el sello una sola vez** y vale para todos. Si uno necesita
  otra posición, haz clic en él en la lista y corrígelo: sólo ese cambia, y su
  miniatura pasa a verse rellena para que lo distingas de un vistazo.
* En *Página* puedes elegir **«La última página de cada documento»**. Es lo que
  necesitas cuando los anexos tienen distinto largo: con un número fijo, el más
  corto falla.
* **La clave se escribe una sola vez** para toda la cola.
* Si uno falla, los demás siguen. Al final cada renglón dice cómo le fue y trae
  su propio enlace de descarga.

La cola vive en el navegador: si recargas la página, se vacía (los PDF que ya
firmaste siguen en `salida/`).

### Si el documento necesita varias firmas

Firma el resultado otra vez. Cada firma se agrega sin borrar las anteriores, y
puedes ponerlas en lugares distintos.

---

## La fecha de la firma

Por defecto usa el reloj de la computadora. Si está mal, elige **La declaro yo**
y escribe la fecha en formato de 24 horas con segundos:

```
2026-07-28 14:45:00
```

El botón *Poner la hora actual* la llena por ti.

Esa fecha queda registrada como **declarada por ti**, no como una hora
certificada. Si difiere mucho del reloj, el programa te avisa. Es a propósito:
tu reloj no le prueba la hora a nadie más.

---

## El sello de tiempo

Un sello de tiempo es lo que fija **cuándo** existió el documento. Tienes tres
opciones, y no son equivalentes.

### Sin sello

Firmas y listo. El documento queda anotado en una cola y puedes sellarlo después
sin volver a firmar ni escribir la clave otra vez. Cuando tengas internet,
aparece el botón **Sellar pendientes**.

### Con tu autoridad interna — no necesita internet

Marca **Sellar con la autoridad interna**. El sello lleva la misma hora que la
firma, así que el documento no queda con dos fechas, y se ve en el validador
oficial.

Lo emite tu propia computadora. Sirve para tu registro y para que el documento
se vea completo, pero **no le prueba la hora a alguien que no confíe en ti**.

Para crearla: entra a **Configuración**, escribe cómo quieres que se identifique
—ese texto es lo que verá quien revise el sello— y marca *Crear o regenerar*.

### Con una autoridad contratada — la que vale ante terceros

Es la de tu certificadora (Uanataca, Security Data, ANF). Necesita internet.

No tienen una dirección pública: al comprar el paquete de sellos te entregan la
**dirección**, el **usuario** y la **clave**. Cárgalos en **Configuración** y
escribe la clave al momento de firmar; no se guarda.

---

## Configuración

Enlace *Configuración*, arriba a la derecha. Lo que se ajusta ahí vale para
todas las firmas.

**Tamaño del sello** — ancho y alto en puntos. Es el que propone el clic en la
pantalla de firmar; arrastrando siempre puedes usar otro.

FirmaEC no tiene un tamaño propio: el operador arrastra el recuadro y el sello
lo llena. En un mismo PDF pueden convivir una firma de 110×36 pt y otra de
290×112. Por eso acá defines **el tuyo**. Como referencia, una hoja A4 mide
595×842 pt.

Hay tres atajos que rellenan las medidas:

| Atajo | Recuadro | Cómo queda |
|---|---|---|
| **cómodo** | 290×112 pt | El QR se escanea de lejos y en pantalla. |
| **firmaec** | 110×36 pt | Igual al del PDF de referencia. A ese tamaño el QR queda decorativo: ni el de FirmaEC se escanea sin ampliarlo mucho. |
| **caja** | 180×70 pt | Intermedio. El QR llena lo que dibujes y los clics siguientes reutilizan esa medida. |

**Autoridad de sellado externa** — la contratada.

**Autoridad de sellado interna** — el texto que la identifica y el botón para
crearla.

Abajo se ve cuántos certificados de autoridad hay cargados y qué tan viejas son
las listas de revocación.

---

## Verificar un documento firmado

```bash
docker compose run --rm firma verificar /entrada/documento_firmado.pdf
```

Te dice:

- **Quién firmó** y con qué certificado.
- **Integridad**: si el documento cambió después de firmarse.
- **Cadena de confianza**: si el certificado lo emitió una autoridad reconocida.
- **Qué no pudo comprobar.** Si no hay listas de revocación guardadas lo dice,
  en vez de dar por bueno algo que no verificó.

---

## Otros archivos

**Firmar algo que no es PDF** (XLSX, ZIP, DWG, lo que sea):

```bash
docker compose run --rm firma firmar-archivo /entrada/planilla.xlsx \
    --p12 /certificados/mi_certificado.p12
```

Queda `planilla.xlsx.p7m`, que lleva el archivo adentro. Con `--separada` genera
un `.p7s` aparte y el original se sigue abriendo con cualquier programa — pero
hay que entregar los dos.

**Cifrar un archivo para alguien**, de modo que sólo esa persona lo abra:

```bash
# 1. Esa persona te manda su certificado público (.cer)
# 2. Ciframos para ella
docker compose run --rm firma cifrar /entrada/informe.zip --para /entrada/el_publico.cer
```

Para que te cifren a ti, mándales tu certificado público:

```bash
docker compose run --rm firma exportar-certificado \
    --p12 /certificados/mi_certificado.p12 -o /salida/mi_publico.cer
```

Ese archivo **no** contiene tu clave privada; se puede mandar tranquilo.

---

## Firmar muchos documentos de una vez

Pon los PDF en `entrada/` y:

```bash
docker compose run --rm firma firmar-lote /entrada \
    --p12 /certificados/mi_certificado.p12 -o /salida
```

Firma todos con la misma posición. Si uno falla, sigue con los demás y al final
te dice cuál falló y por qué.

---

## Problemas frecuentes

**«La clave es incorrecta o el archivo está dañado»**
Revisa la clave; distingue mayúsculas. Si estás seguro de la clave, prueba abrir
el `.p12` con otro programa para descartar que esté dañado.

**«El QR queda a 0.34 mm por módulo…»**
El recuadro que dibujaste es demasiado chico y el código no se podría escanear.
Dibuja uno más grande, o cambia el tamaño del QR en Configuración.

**«No pude contactar la autoridad de sellado»**
No hay internet o la dirección está mal. El documento **ya quedó firmado**: usa
*Sellar pendientes* más tarde.

**«El certificado vence en N días»**
Aviso, no error. La firma sale igual, pero conviene renovarlo.

**«No reconozco la autoridad emisora»**
El certificado no viene de una de las autoridades cargadas. Puede ser una nueva:
actualiza el almacén con `confianza-actualizar`. Si es de pruebas, no lo uses en
un trámite real.

---

## Cosas que conviene tener claras

- **La clave de tu `.p12` es tu firma.** Quien la tenga puede firmar como tú.
- **Un archivo cifrado no se recupera** si se pierde el certificado del
  destinatario. No hay contraseña maestra.
- **El sello interno no es un sello acreditado.** Se ve como sello y sirve para
  tu registro, pero para oponerlo a un tercero hace falta la autoridad
  contratada.
- **Firmar no valida el contenido.** El programa certifica que el documento no
  cambió desde que lo firmaste, no que lo que dice sea correcto.
