# AGENTS.md

Reglas cortas para cualquier agente que trabaje en este repositorio. El detalle
técnico está en `CLAUDE.md`.

## Lo que no se hace

1. **Nunca commitear material criptográfico.** `*.p12`, `*.pfx`, `*.key`,
   `*.pem`, la carpeta `certificados/`, ni claves escritas en el código o en
   los tests. Los tests generan sus propios certificados al vuelo.
2. **Nunca imprimir ni registrar la clave de un certificado.** Ni en pantalla,
   ni en un log, ni en un mensaje de error.
3. **Nunca agregar una llamada de red al camino de firma.** Es la razón de ser
   del proyecto. Si algo necesita internet (sello de tiempo, CRL), va aparte y
   se puede posponer.
4. **Nunca traer un recurso de un CDN** en la web. Fuentes, estilos y scripts
   van embebidos. La cabecera `Content-Security-Policy` lo bloquea, así que un
   descuido falla enseguida.

## Cómo se escribe

- **Español latino neutro**, con tuteo (tú/tienes/puedes). Nada de voseo
  rioplatense: ni "vos/tenés/querés/podés", ni "dale/che/dejame/decime". Vale
  para el código, los comentarios, la salida del programa y los mensajes de
  commit.
- Los mensajes de error dicen **qué pasó y qué hacer**, no el nombre de la
  excepción. "La clave es incorrecta o el archivo está dañado" sirve; un
  `ValueError` pelado, no.
- La librería lanza excepciones tipadas; sólo `main.py` llama a `sys.exit()`.
- Los comentarios explican **por qué**, sobre todo cuando el código parece raro
  por una razón medida (ver las notas sobre el QR y sobre las dos llaves del
  `.p12` en `CLAUDE.md`).

## Honestidad del resultado

Este programa produce documentos con valor legal. La regla es no afirmar más de
lo que se comprobó:

- Si la fecha la puso el operador, el informe dice que la puso el operador.
- Si no hay listas de revocación, el informe dice que no se pudo comprobar.
- Si el QR queda demasiado chico para escanearse, se avisa antes de entregarlo.
- Si un certificado no declara los usos de llave que corresponden, se dice.

Ninguna de esas advertencias se quita para que la salida quede más limpia.

## Antes de cada commit

```bash
pytest tests/ -q
python -m pyflakes firma_offline/ main.py tests/
git status --short          # que no se cuele ningún .p12
```

Rama primero desde `main`, después merge `--no-ff`.
