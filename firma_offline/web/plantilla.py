"""
La página de la web local, en un solo archivo.

Está todo acá adentro —estilos y script incluidos— por el mismo motivo que el
resto del proyecto: no puede depender de que haya red para traer nada.
"""

from __future__ import annotations

import html


def pagina(
    certificados_disponibles: list[str],
    pendientes: int,
    rect_default: tuple[int, int, int, int],
    razon_default: str,
    ubicacion_default: str,
    pie_default: str,
    tsa_default: str = "",
    tsa_usuario_default: str = "",
    tsa_interna: dict | None = None,
) -> str:
    opciones = "".join(
        f'<option value="{html.escape(n)}">{html.escape(n)}</option>'
        for n in certificados_disponibles
    )
    if not opciones:
        opciones = '<option value="">(no hay .p12 en la carpeta certificados/)</option>'

    interna = tsa_interna or {}
    if interna.get("existe"):
        estado_interna = (
            f"Se identifica como «{html.escape(str(interna.get('titular') or interna.get('nombre','')))}». "
            f"El sello lleva la misma hora que la firma, así que el documento no "
            f"queda con dos fechas. Lo emite tu equipo: sirve para tu registro y "
            f"se ve en el validador, pero no le prueba la hora a un tercero."
        )
        marcado = ""
    else:
        estado_interna = (
            'No está creada. Puedes crearla en <a href="/configuracion">Configuración</a>.'
        )
        marcado = "disabled"
    bloque_interna = (
        '<label><input type="checkbox" id="selloint" style="width:auto" '
        f'{marcado}> Sellar con la autoridad interna (sin internet)</label>'
        f'<p class="nota">{estado_interna}</p>'
    )

    aviso_pendientes = (
        f'<div class="aviso" id="bloque-pendientes">'
        f'<strong id="cuenta-pendientes">{pendientes}</strong> documento(s) '
        f"firmados sin sello de tiempo. "
        f'<button type="button" id="sellar" class="chico">Sellar pendientes</button>'
        f'<div id="resultado-sello"></div></div>'
        if pendientes
        else '<div id="bloque-pendientes" class="oculto"></div>'
    )

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>firma-offline</title>
<style>
  /* Dos voces tipográficas, y la división significa algo: monoespaciada para lo
     que maneja la máquina —nombres de archivo, números de paso, medidas— y
     system-ui para las palabras dirigidas a una persona. No es un adorno: el
     sello que produce este programa va en Courier, así que la monoespaciada ya
     era la voz del producto en el papel. Y distinguir anexo_01_tecnico de
     anexo_01_teenico es comparar, no leer: en columna la diferencia salta. */
  :root {{
    color-scheme: light dark;
    --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;

    --tinta: #1a56db;
    --tinta-suave: rgba(26,86,219,.10);
    --accion-fondo: #1a56db;
    --accion-texto: #fff;
    --alerta: #b45309;
    --falla: #c62828;
    --hecho: #047857;
    --texto: #14171a;
    --tenue: #5b636e;
    --linea: #d6dae0;
    --hueco: #f5f6f8;
    --fondo: #fbfbfc;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --tinta: #85a9f7;
      --tinta-suave: rgba(133,169,247,.14);
      /* En oscuro el azul se aclara, así que el texto del botón se oscurece: al
         revés queda blanco sobre celeste y no se lee. */
      --accion-fondo: #85a9f7;
      --accion-texto: #0d1014;
      --alerta: #e0a35c;
      --falla: #f08a84;
      --hecho: #5cc7a0;
      --texto: #e7e9ec;
      --tenue: #99a2ae;
      --linea: #333940;
      --hueco: #181b1f;
      --fondo: #0d1014;
    }}
  }}
  /* La vista previa es SIEMPRE una hoja blanca —el PDF rasterizado no cambia
     con el tema del navegador—, así que lo que se dibuja encima no puede seguir
     al tema o en oscuro quedaría celeste claro sobre blanco. */
  :root {{ --sobre-papel: #1a56db; }}

  * {{ box-sizing: border-box; }}
  body {{ font-family: system-ui, sans-serif; margin: 0; padding: 1.5rem;
         max-width: 1180px; margin-inline: auto; line-height: 1.55;
         background: var(--fondo); color: var(--texto); }}

  .cabecera {{ display: flex; align-items: baseline; gap: 1rem;
               flex-wrap: wrap; margin-bottom: 1.25rem; }}
  h1 {{ font-size: 1.25rem; margin: 0; letter-spacing: -.01em; }}
  .sub {{ color: var(--tenue); margin: 0; font-size: .9rem; flex: 1 1 auto; }}
  .nav {{ color: var(--tinta); font-size: .9rem; font-weight: 600;
          text-decoration: none; border-bottom: 1px solid transparent; }}
  .nav:hover {{ border-bottom-color: currentColor; }}

  .fila {{ display: flex; gap: 1.75rem; flex-wrap: wrap; align-items: flex-start; }}
  .panel {{ flex: 1 1 330px; min-width: 300px; }}
  .lienzo {{ flex: 2 1 470px; min-width: 320px; position: sticky; top: 1.5rem; }}

  /* Los pasos van numerados porque de verdad son una secuencia: sin documento no
     hay dónde poner el sello, y sin certificado no hay firma. Lo que NO es
     secuencia —la posición del QR, el sello de tiempo, la fecha— se fue a
     «Ajustes del sello», sin número. */
  .paso {{ margin-bottom: 1.5rem; }}
  .paso-titulo {{ display: flex; align-items: baseline; gap: .5rem;
                  font-size: .78rem; font-weight: 700; text-transform: uppercase;
                  letter-spacing: .07em; margin: 0 0 .5rem; color: var(--texto); }}
  .paso-num {{ font-family: var(--mono); font-size: .78rem; color: var(--tinta);
               letter-spacing: 0; }}

  label {{ display: block; margin: .7rem 0 .2rem; font-weight: 600; font-size: .88rem; }}
  input, select, button {{ font: inherit; padding: .5rem .55rem; width: 100%;
         border: 1px solid var(--linea); border-radius: 5px;
         background: Canvas; color: inherit; }}
  input::placeholder {{ color: var(--tenue); opacity: .8; }}
  select {{ cursor: pointer; }}
  input:focus-visible, select:focus-visible, button:focus-visible,
  summary:focus-visible, .doc:focus-visible {{
    outline: 2px solid var(--tinta); outline-offset: 2px; }}
  button {{ background: var(--accion-fondo); color: var(--accion-texto);
            border: 0; cursor: pointer; font-weight: 600; padding: .75rem;
            margin-top: 1rem; }}
  button:disabled {{ background: var(--linea); color: var(--tenue);
                     cursor: not-allowed; }}
  button.chico {{ width: auto; padding: .35rem .7rem; font-size: .85rem;
                  margin-top: .5rem; }}

  /* Los ajustes que se tocan una vez al año no pueden pesar lo mismo que la
     clave del certificado, que se escribe en cada firma. */
  .ajustes {{ border: 1px solid var(--linea); border-radius: 6px;
              background: var(--hueco); margin-bottom: 1.25rem; }}
  .ajustes > summary {{ cursor: pointer; padding: .6rem .75rem; font-weight: 600;
                        font-size: .88rem; list-style-position: inside; }}
  .ajustes[open] > summary {{ border-bottom: 1px solid var(--linea); }}
  .ajustes .cuerpo {{ padding: .25rem .75rem .9rem; }}
  .ajustes label:first-child {{ margin-top: .4rem; }}

  /* El botón queda al alcance aunque los ajustes estén desplegados: firmar es lo
     que vas a hacer, no algo que haya que ir a buscar al fondo. */
  .accion {{ position: sticky; bottom: 0; padding-bottom: .25rem;
             background: linear-gradient(to top, var(--fondo) 78%, transparent); }}
  .accion button {{ margin-top: .25rem; }}

  .hoja {{ position: relative; display: inline-block; border: 1px solid var(--linea);
           border-radius: 3px; overflow: hidden; background: #fff;
           box-shadow: 0 1px 3px rgba(0,0,0,.10), 0 6px 20px rgba(0,0,0,.06);
           touch-action: none; user-select: none; }}
  .hoja img {{ display: block; max-width: 100%; }}
  /* Sin esto la columna derecha no existe hasta que subes algo: `.hoja` es
     inline-block y sin imagen colapsa a dos píxeles. La hoja en blanco dice
     dónde va a aparecer el documento, que es justo lo que hacía falta saber. */
  #sin-doc {{ display: flex; align-items: center; justify-content: center;
              text-align: center; aspect-ratio: 1 / 1.414; width: 100%;
              max-width: 470px; border: 2px dashed var(--linea);
              border-radius: 6px; color: var(--tenue); font-size: .9rem;
              padding: 2rem; }}
  #hoja {{ display: none; }}
  body.con-docs #hoja {{ display: inline-block; }}
  body.con-docs #sin-doc {{ display: none; }}

  #marco {{ position: absolute; border: 2px dashed var(--sobre-papel);
            background: rgba(26,86,219,.12); display: none; pointer-events: none;
            box-sizing: border-box; padding: 2px; gap: 3px; }}
  #marco.izquierda {{ display: flex; flex-direction: row; }}
  #marco.derecha {{ display: flex; flex-direction: row-reverse; }}
  #marco.arriba {{ display: flex; flex-direction: column; }}
  #marco.abajo {{ display: flex; flex-direction: column-reverse; }}
  #maqueta-qr {{ background: var(--sobre-papel); opacity: .75; flex: none;
                 border-radius: 2px; }}
  #maqueta-texto {{ flex: 1 1 auto; display: flex; flex-direction: column;
                    justify-content: center; gap: 2px; overflow: hidden; }}
  #maqueta-texto i {{ display: block; height: 2px; background: var(--sobre-papel);
                      opacity: .55; }}
  #maqueta-texto i.grande {{ height: 5px; opacity: .8; }}
  .nota {{ font-size: .84rem; color: var(--tenue); margin: .4rem 0 0; }}
  .aviso {{ border-left: 3px solid var(--alerta); padding: .5rem .75rem;
            margin: .5rem 0; background: var(--hueco); font-size: .9rem;
            border-radius: 0 4px 4px 0; }}
  .error {{ border-left-color: var(--falla); }}
  .ok {{ border-left-color: var(--hecho); }}
  code {{ font-size: .85em; font-family: var(--mono); }}
  .oculto {{ display: none; }}

  /* --- La cola de documentos --------------------------------------------- */
  /* Vacío, el recuadro es la invitación y ocupa lo que tiene que ocupar. Con
     documentos ya cargados se encoge a una línea: la cola pasa a ser lo
     importante y el «suelta aquí» sólo tiene que seguir estando a mano. */
  #zona {{ border: 2px dashed var(--linea); border-radius: 6px;
           padding: 1.6rem 1rem; text-align: center; color: var(--tenue);
           font-size: .9rem; transition: padding .12s ease; }}
  body.con-docs #zona {{ padding: .5rem .75rem; font-size: .82rem; }}
  #zona b {{ color: var(--texto); display: block; margin-bottom: .15rem; }}
  body.con-docs #zona b {{ display: inline; margin: 0; font-weight: 600; }}
  #elegir {{ background: none; border: 0; color: var(--tinta); font: inherit;
             text-decoration: underline; cursor: pointer; width: auto;
             padding: 0; margin: 0; font-weight: 600; }}

  #lista {{ margin: .6rem 0 0; display: flex; flex-direction: column; gap: 3px; }}
  .doc {{ display: flex; align-items: center; gap: .55rem; text-align: left;
          border: 1px solid var(--linea); border-left-width: 3px;
          border-radius: 0 5px 5px 0; padding: .4rem .5rem; cursor: pointer;
          background: Canvas; color: inherit; }}
  .doc:hover {{ border-color: var(--tinta); border-left-color: var(--tinta); }}
  .doc.activo {{ background: var(--tinta-suave); border-left-color: var(--tinta); }}
  .doc .num {{ font-family: var(--mono); font-size: .78rem; color: var(--tenue);
               flex: none; }}
  .doc .nombre {{ font-family: var(--mono); font-size: .82rem; flex: 1 1 auto;
                  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
                  min-width: 0; }}
  .doc .estado {{ font-size: .76rem; color: var(--tenue); flex: none; }}
  .doc .estado a {{ color: var(--hecho); font-weight: 600; }}
  .doc.firmando {{ border-left-color: var(--tinta); }}
  .doc.firmado {{ border-left-color: var(--hecho); }}
  .doc.fallo {{ border-left-color: var(--falla); }}
  .doc.fallo .estado {{ color: var(--falla); }}
  .doc button.quitar {{ width: auto; margin: 0; padding: 0 .2rem; border: 0;
                        background: none; color: var(--tenue); font-size: 1.05rem;
                        line-height: 1; cursor: pointer; flex: none; }}
  .doc button.quitar:hover {{ color: var(--falla); }}

  /* La hoja en miniatura con el sello donde va a caer de verdad. No es adorno:
     con veinte anexos, es lo único que delata al que quedó en otra posición
     sin tener que abrirlo uno por uno. */
  .mini {{ position: relative; width: 15px; height: 19px; flex: none;
           border: 1px solid var(--linea); border-radius: 1px; background: Canvas; }}
  .mini i {{ position: absolute; background: var(--tinta); opacity: .30;
             min-width: 2px; min-height: 2px; }}
  .doc.anclado .mini {{ border-color: var(--tinta); }}
  .doc.anclado .mini i {{ opacity: .95; }}

  /* --- El velo de arrastre ----------------------------------------------- */
  /* pointer-events: none es obligatorio, no cosmético: sin él el velo se queda
     encima de la imagen y le roba el pointerdown al arrastre que coloca el
     sello. Mismo cuidado que ya tiene #marco. */
  #velo {{ position: fixed; inset: 0; z-index: 10; pointer-events: none;
           display: flex; align-items: center; justify-content: center;
           background: var(--tinta-suave);
           opacity: 0; transition: opacity .12s ease; }}
  #velo.visible {{ opacity: 1; }}
  #velo div {{ border: 2px dashed var(--tinta); border-radius: 10px;
               padding: 1.4rem 2.5rem; font-weight: 600; color: var(--tinta);
               background: Canvas; box-shadow: 0 8px 30px rgba(0,0,0,.14); }}

  .doc.firmando {{ animation: latido 1.1s ease-in-out infinite; }}
  @keyframes latido {{ 50% {{ border-left-color: var(--linea); }} }}
  /* Después de la animación a propósito: con la misma especificidad gana la
     última regla, así que puesto antes esto no apagaría nada. */
  @media (prefers-reduced-motion: reduce) {{
    #velo {{ transition: none; }}
    .doc.firmando {{ animation: none; }}
  }}
</style>
</head>
<body>
<header class="cabecera">
  <h1>firma-offline</h1>
  <p class="sub">Firma electrónica sin depender de internet.</p>
  <a class="nav" href="/configuracion">Configuración</a>
</header>
{aviso_pendientes}

<div class="fila">
  <div class="panel">
    <section class="paso">
      <h2 class="paso-titulo"><span class="paso-num">01</span> Documentos</h2>
      <div id="zona">
        <b>Suelta tus PDF aquí</b>
        o <button type="button" id="elegir">elígelos</button>
      </div>
      <div id="lista"></div>
      <input type="file" id="archivo" accept="application/pdf" multiple class="oculto">
    </section>

    <div id="controles" class="oculto">
      <section class="paso">
        <h2 class="paso-titulo"><span class="paso-num">02</span> Dónde va el sello</h2>
        <select id="pagina" aria-label="Página"></select>
        <p class="nota"><strong>Haz clic</strong> en la hoja donde quieras el
        sello —sobre el nombre, al pie, donde sea— y se coloca con el tamaño
        normal. <strong>Arrastra</strong> si además quieres darle otro tamaño.</p>
      </section>

      <section class="paso">
        <h2 class="paso-titulo"><span class="paso-num">03</span> Firmar con</h2>
        <label for="p12">Certificado</label>
        <select id="p12">{opciones}</select>
        <label for="clave">Clave del certificado</label>
        <input type="password" id="clave" autocomplete="off">
        <p class="nota">La clave se usa y se descarta: no se guarda en disco, ni
        en la sesión, ni en el registro.</p>
      </section>

      <details class="ajustes">
        <summary>Ajustes del sello</summary>
        <div class="cuerpo">
          <label for="qrpos">Posición del QR en el recuadro</label>
          <select id="qrpos">
            <option value="izquierda">A la izquierda del texto (como FirmaEC)</option>
            <option value="derecha">A la derecha del texto</option>
            <option value="arriba">Arriba del texto</option>
            <option value="abajo">Abajo del texto</option>
          </select>

          <label>Sello de tiempo</label>
          {bloque_interna}
          <label for="tsa" style="margin-top:.6rem">O una autoridad externa (RFC-3161)</label>
          <input type="text" id="tsa" value="{html.escape(tsa_default)}"
                 placeholder="dirección de tu certificadora — vacío para firmar sin sello">
          <input type="text" id="tsauser" value="{html.escape(tsa_usuario_default)}"
                 placeholder="usuario de la autoridad (si lo pide)" autocomplete="off"
                 style="margin-top:.35rem">
          <input type="password" id="tsapass" placeholder="clave de la autoridad (no se guarda)"
                 autocomplete="off" style="margin-top:.35rem">
          <p class="nota">El sello es lo único que le prueba a un tercero
          <em>cuándo</em> firmaste, y para conseguirlo hace falta internet. Las
          autoridades acreditadas (Uanataca, Security Data, ANF) entregan la
          dirección, el usuario y la clave al contratar el paquete: no tienen una
          dirección pública. Si dejas el campo vacío, el documento queda en la
          cola y puedes sellarlo después sin volver a firmar.</p>

          <label for="modo">Fecha de la firma</label>
          <select id="modo">
            <option value="sistema">Reloj del equipo</option>
            <option value="manual">La declaro yo</option>
          </select>
          <div id="caja-fecha" class="oculto">
            <input type="text" id="fecha" inputmode="numeric"
                   placeholder="AAAA-MM-DD HH:MM:SS (24 horas)"
                   pattern="\\d{{4}}-\\d{{2}}-\\d{{2}}[ T]\\d{{2}}:\\d{{2}}(:\\d{{2}})?"
                   style="margin-top:.35rem">
            <button type="button" id="ahora" class="chico">Poner la hora actual</button>
            <p class="nota">Formato de 24 horas, con segundos. Queda registrada
            como fecha <strong>declarada por ti</strong>, no como sello de tiempo.</p>
          </div>

          <label for="razon">Razón</label>
          <input type="text" id="razon" value="{html.escape(razon_default)}">
          <label for="ubicacion">Localización</label>
          <input type="text" id="ubicacion" value="{html.escape(ubicacion_default)}">
          <label for="pie">Última línea del recuadro</label>
          <input type="text" id="pie" value="{html.escape(pie_default)}">
        </div>
      </details>

      <div class="accion">
        <button id="firmar">Firmar documento</button>
        <div id="resultado"></div>
      </div>
    </div>
  </div>

  <div class="lienzo">
    <div id="sin-doc">Acá se ve la hoja, para que elijas dónde va el sello.</div>
    <div class="hoja" id="hoja">
      <img id="vista" alt="">
      <div id="marco">
        <div id="maqueta-qr"></div>
        <div id="maqueta-texto"><i></i><i></i><i class="grande"></i><i class="grande"></i></div>
      </div>
    </div>
  </div>
</div>

<div id="velo"><div>Suelta los PDF aquí</div></div>

<script>
const RECT_DEFAULT = {list(rect_default)};
const escala = 1.5;

// Cada documento carga su propio estado. `anclado` es lo que separa al que
// corregiste a mano del que sólo hereda la posición común: al mover el
// recuadro, los heredados se mueven todos juntos y el anclado se queda donde
// lo dejaste. Es el caso real de firmar veinte anexos con el sello en el mismo
// sitio salvo uno.
let cola = [];   // {{sesion, nombre, paginas, rect, anclado, estado, descarga, error}}
let activo = -1;
let rectComun = null;

// Tamaño del último recuadro que dibujó el operador, en puntos PDF. Un clic
// posterior lo reutiliza: si alguien se tomó el trabajo de elegir un tamaño,
// no tiene sentido volver a proponerle el de fábrica en el siguiente clic.
let ultimoTamano = null;

const $ = (id) => document.getElementById(id);
const doc = () => (activo >= 0 ? cola[activo] : null);

$("elegir").addEventListener("click", () => $("archivo").click());
$("archivo").addEventListener("change", async (ev) => {{
  await agregarVarios([...ev.target.files]);
  // Se limpia para que volver a elegir el mismo archivo dispare el evento.
  ev.target.value = "";
}});

async function agregarVarios(archivos) {{
  const pdfs = archivos.filter((a) => a.name.toLowerCase().endsWith(".pdf"));
  const fuera = archivos.length - pdfs.length;
  // De a uno y en orden: el servidor rasteriza cada PDF al recibirlo, y veinte
  // peticiones a la vez sólo se pelean por la CPU. Además así la cola queda en
  // el mismo orden en que los soltaste.
  for (const a of pdfs) await agregar(a);
  if (fuera) mostrar(`${{fuera}} archivo(s) no son PDF y quedaron fuera.`, "error");
}}

async function agregar(archivo) {{
  const cuerpo = new FormData();
  cuerpo.append("archivo", archivo);
  let datos;
  try {{
    const r = await fetch("/documento", {{ method: "POST", body: cuerpo }});
    datos = await r.json();
    if (!r.ok) {{ mostrar(`${{archivo.name}}: ${{datos.detail}}`, "error"); return; }}
  }} catch (e) {{
    mostrar(`${{archivo.name}}: ${{e}}`, "error");
    return;
  }}
  cola.push({{
    sesion: datos.sesion,
    nombre: datos.nombre || archivo.name,
    paginas: datos.paginas,
    // Los que llegan después heredan la posición que ya se marcó, así no hay
    // que volver a dibujarla por cada tanda que sueltes.
    rect: rectComun,
    anclado: false,
    estado: "en_cola",
    descarga: null,
    error: null,
  }});
  sincronizarVista();
  if (activo < 0) seleccionar(cola.length - 1);
  else {{ poblarPaginas(); pintarCola(); }}
}}

// Una sola bandera en el <body> decide todo lo que cambia entre «no hay nada» y
// «hay documentos»: la hoja en blanco del lienzo, el tamaño del recuadro de
// arrastre y los controles. Repartirlo en tres toggles distintos es como se
// desincroniza.
function sincronizarVista() {{
  document.body.classList.toggle("con-docs", cola.length > 0);
  $("controles").classList.toggle("oculto", cola.length === 0);
}}

function seleccionar(indice) {{
  if (indice < 0 || indice >= cola.length) return;
  activo = indice;
  poblarPaginas();
  pintarCola();
  cargarPagina();
}}

function quitar(indice) {{
  cola.splice(indice, 1);
  sincronizarVista();
  if (!cola.length) {{
    activo = -1;
    pintarCola();
    return;
  }}
  seleccionar(Math.min(indice, cola.length - 1));
}}

$("pagina").addEventListener("change", cargarPagina);
$("modo").addEventListener("change", () => {{
  $("caja-fecha").classList.toggle("oculto", $("modo").value !== "manual");
}});

// La fecha se escribe a mano en 24 horas con segundos. Se evita
// <input type="datetime-local"> a propósito: muestra 12 o 24 horas según el
// idioma del navegador y omite los segundos salvo que se le pidan, así que el
// operador no sabría qué está escribiendo.
function dosDigitos(n) {{ return String(n).padStart(2, "0"); }}
$("ahora").addEventListener("click", () => {{
  const d = new Date();
  $("fecha").value = `${{d.getFullYear()}}-${{dosDigitos(d.getMonth() + 1)}}-` +
    `${{dosDigitos(d.getDate())}} ${{dosDigitos(d.getHours())}}:` +
    `${{dosDigitos(d.getMinutes())}}:${{dosDigitos(d.getSeconds())}}`;
}});

$("sellar")?.addEventListener("click", sellarPendientes);

async function sellarPendientes() {{
  const boton = $("sellar");
  boton.disabled = true; boton.textContent = "Sellando…";
  const cuerpo = new FormData();
  cuerpo.append("tsa", $("tsa").value);
  cuerpo.append("tsa_usuario", $("tsauser").value);
  cuerpo.append("tsa_clave", $("tsapass").value);
  try {{
    const r = await fetch("/sellar", {{ method: "POST", body: cuerpo }});
    const d = await r.json();
    let texto = `<div class="aviso ${{d.fallidos ? "" : "ok"}}">` +
      `Sellados ${{d.sellados}}, sin sellar ${{d.fallidos}}.</div>`;
    for (const item of d.resultados || []) {{
      if (item.error) texto += `<div class="aviso error">${{item.error}}</div>`;
    }}
    $("resultado-sello").innerHTML = texto;
    $("cuenta-pendientes").textContent = d.fallidos;
    if (!d.fallidos) $("bloque-pendientes").classList.add("oculto");
  }} finally {{
    boton.disabled = false; boton.textContent = "Sellar pendientes";
  }}
}}

// La página elegida vale para toda la cola, pero «-1» —la última— cae en un
// número distinto en cada documento. Acá se resuelve contra el que se está
// mirando; al firmar se manda -1 tal cual y lo resuelve el motor.
function paginaDe(d) {{
  const n = parseInt($("pagina").value || "1", 10);
  if (n === -1) return d.paginas.length;
  return Math.min(Math.max(n, 1), d.paginas.length);
}}

function cargarPagina() {{
  const d = doc();
  if (!d) return;
  $("marco").style.display = "none"; $("marco").className = "";
  const ruta = `/documento/${{d.sesion}}/pagina/${{paginaDe(d)}}?escala=${{escala}}`;
  // Si el src no cambia el navegador no dispara `load`, y el recuadro no se
  // repintaría nunca. Pasa al volver al documento que ya estabas mirando.
  if ($("vista").src.endsWith(ruta)) pintarRect();
  else $("vista").src = ruta;
}}

// El recuadro guardado está en puntos PDF; para mostrarlo hay que traerlo de
// vuelta a píxeles de la imagen, con el eje Y al revés. Es la inversa exacta de
// guardarSeleccion, y hace falta porque ahora un recuadro puede haberse
// dibujado sobre OTRO documento, quizá de otro tamaño de hoja.
function pintarRect() {{
  const d = doc();
  const caja = $("vista").getBoundingClientRect();
  if (!d || !d.rect || !caja.width) return;
  const pag = d.paginas[paginaDe(d) - 1];
  if (!pag) return;
  const [x1, y1, x2, y2] = d.rect;
  dibujar(
    {{ x: (x1 / pag.ancho) * caja.width, y: (1 - y2 / pag.alto) * caja.height }},
    {{ x: (x2 / pag.ancho) * caja.width, y: (1 - y1 / pag.alto) * caja.height }},
  );
}}
$("vista").addEventListener("load", pintarRect);

// Selección del recuadro. Se trabaja en píxeles de la imagen y al final se
// convierte a puntos PDF, que tienen el origen abajo a la izquierda.
const hoja = $("hoja");
let inicio = null;
hoja.addEventListener("pointerdown", (e) => {{
  if (e.target.id !== "vista") return;
  const caja = $("vista").getBoundingClientRect();
  inicio = {{ x: e.clientX - caja.left, y: e.clientY - caja.top }};
  hoja.setPointerCapture(e.pointerId);
}});
hoja.addEventListener("pointermove", (e) => {{
  if (!inicio) return;
  const caja = $("vista").getBoundingClientRect();
  dibujar(inicio, {{ x: e.clientX - caja.left, y: e.clientY - caja.top }});
}});
hoja.addEventListener("pointerup", (e) => {{
  if (!inicio) return;
  const caja = $("vista").getBoundingClientRect();
  const fin = {{ x: e.clientX - caja.left, y: e.clientY - caja.top }};
  const recorrido = Math.hypot(fin.x - inicio.x, fin.y - inicio.y);
  // Un clic es un arrastre de cero: se distingue por el recorrido y se coloca
  // el sello del tamaño normal centrado ahí, que es como se usa el firmador
  // oficial. Arrastrar sigue sirviendo para elegir el tamaño.
  let par = recorrido < UMBRAL_CLIC ? esquinasDesdeClic(fin, caja) : [inicio, fin];
  dibujar(par[0], par[1]);
  if (!guardarSeleccion(par[0], par[1], caja)) {{
    // El arrastre quedó demasiado chico: se trata como clic en ese punto.
    par = esquinasDesdeClic(fin, caja);
    dibujar(par[0], par[1]);
    guardarSeleccion(par[0], par[1], caja);
  }}
  inicio = null;
}});

//: Lado mínimo del recuadro, en puntos PDF. Por debajo no entra ni el texto.
const MINIMO_PT = 24;

//: Pixeles de recorrido por debajo de los cuales se considera un clic.
const UMBRAL_CLIC = 6;

function esquinasDesdeClic(punto, caja) {{
  const d = doc();
  const pag = d.paginas[paginaDe(d) - 1];
  // Los tamaños están en puntos PDF; hay que pasarlos a la escala en que se
  // está mostrando la página.
  const factor = caja.width / pag.ancho;
  const medida = ultimoTamano || {{
    ancho: RECT_DEFAULT[2] - RECT_DEFAULT[0],
    alto: RECT_DEFAULT[3] - RECT_DEFAULT[1],
  }};
  const ancho = medida.ancho * factor;
  const alto = medida.alto * factor;
  // Centrado en el clic, pero sin salirse de la hoja.
  let x = Math.min(Math.max(punto.x - ancho / 2, 0), caja.width - ancho);
  let y = Math.min(Math.max(punto.y - alto / 2, 0), caja.height - alto);
  return [{{ x: x, y: y }}, {{ x: x + ancho, y: y + alto }}];
}}

function dibujar(a, b) {{
  const m = $("marco");
  const ancho = Math.abs(b.x - a.x), alto = Math.abs(b.y - a.y);
  m.style.left = Math.min(a.x, b.x) + "px";
  m.style.top = Math.min(a.y, b.y) + "px";
  m.style.width = ancho + "px";
  m.style.height = alto + "px";
  maquetar(ancho, alto);
}}

// Maqueta del sello dentro del marco: el cuadrado es el QR y las rayas el
// texto. Sirve para ver dónde cae el QR ANTES de firmar, que es lo que no se
// podía saber eligiendo la posición en una lista a ciegas.
function maquetar(ancho, alto) {{
  const m = $("marco"), qr = $("maqueta-qr");
  const pos = $("qrpos").value;
  m.className = pos;
  m.style.display = "flex";
  // El QR es cuadrado y ocupa el lado corto disponible, igual que al firmar.
  const lado = (pos === "arriba" || pos === "abajo")
    ? Math.max(6, Math.min(ancho - 6, alto * 0.55))
    : Math.max(6, alto - 6);
  qr.style.width = lado + "px";
  qr.style.height = lado + "px";
}}

$("qrpos").addEventListener("change", () => {{
  const m = $("marco");
  if (m.style.display === "none" || !m.style.width) return;
  maquetar(parseFloat(m.style.width), parseFloat(m.style.height));
}});

function guardarSeleccion(a, b, caja) {{
  const d = doc();
  const pag = d.paginas[paginaDe(d) - 1];
  // La imagen se muestra escalada por CSS: se pasa a proporción de la página
  // y de ahí a puntos, con el eje Y invertido.
  const px = (v) => (v / caja.width) * pag.ancho;
  const py = (v) => pag.alto - (v / caja.height) * pag.alto;
  const x1 = Math.min(px(a.x), px(b.x)), x2 = Math.max(px(a.x), px(b.x));
  const y1 = Math.min(py(a.y), py(b.y)), y2 = Math.max(py(a.y), py(b.y));
  // Un recuadro de unos pocos puntos no da ni para el texto, así que por
  // debajo de ese mínimo se toma como un clic y se coloca el último tamaño
  // usado. Antes se descartaba en silencio y el recuadro desaparecía al
  // soltar, que es exactamente lo que no hay que hacer.
  if ((x2 - x1) < MINIMO_PT || (y2 - y1) < MINIMO_PT) return false;
  ultimoTamano = {{ ancho: x2 - x1, alto: y2 - y1 }};
  aplicarRect(activo, [x1, y1, x2, y2]);
  return true;
}}

// Marcar el recuadro ancla ESE documento a esa posición. Mientras nadie haya
// corregido ninguno en particular, el primero que se dibuja manda para toda la
// cola: es el caso normal —veinte anexos con el sello en el mismo sitio— y
// ahorra repetirlo documento por documento. En cuanto hay dos posiciones
// distintas, cada anclado se queda con la suya.
function aplicarRect(indice, rect) {{
  const solo = !cola.some((d, i) => i !== indice && d.anclado);
  cola[indice].rect = rect;
  cola[indice].anclado = true;
  if (solo) {{
    rectComun = rect;
    for (const d of cola) if (!d.anclado) d.rect = rect;
  }}
  pintarCola();
}}

$("firmar").addEventListener("click", async () => {{
  const pendientes = cola.filter((d) => d.estado !== "firmado");
  if (!pendientes.length) return;
  const boton = $("firmar");
  boton.disabled = true;
  $("resultado").innerHTML = "";

  // Secuencial a propósito: cada firma abre el .p12 y lanzarlas todas juntas no
  // acelera nada. La clave se lee UNA vez, al empezar, y se limpia recién al
  // terminar la cola entera.
  const clave = $("clave").value;
  let hechos = 0, fallidos = 0, ultimo = null;

  for (const d of pendientes) {{
    d.estado = "firmando"; d.error = null;
    pintarCola();
    boton.textContent = `Firmando ${{hechos + fallidos + 1}} de ${{pendientes.length}}…`;
    try {{
      const datos = await firmarUno(d, clave);
      d.estado = "firmado";
      d.descarga = datos.descarga;
      ultimo = datos;
      hechos++;
    }} catch (e) {{
      // Un documento que falla no detiene a los demás, igual que firmar_lote en
      // la terminal: enterarte al final de cuál falló es más útil que quedarte
      // a mitad de camino con la mitad sin firmar.
      d.estado = "fallo";
      d.error = String(e.message || e);
      fallidos++;
    }}
    pintarCola();
  }}

  let texto = `<div class="aviso ${{fallidos ? "" : "ok"}}">` +
    `<strong>Firmados ${{hechos}}</strong>` +
    (fallidos ? `, con error ${{fallidos}}.` : ".") + `</div>`;
  if (ultimo) {{
    for (const a of ultimo.avisos || []) texto += `<div class="aviso">${{a}}</div>`;
    if (!ultimo.sellada_por_tsa) texto +=
      `<p class="nota">Quedaron en la cola de sellado: cuando tengas internet, ` +
      `<code>python main.py sellar --pendientes</code>.</p>`;
  }}
  $("resultado").innerHTML = texto;
  $("clave").value = "";
  boton.disabled = false;
  actualizarBoton();
}});

async function firmarUno(d, clave) {{
  const s = d.rect || RECT_DEFAULT;
  const cuerpo = new FormData();
  cuerpo.append("p12", $("p12").value);
  cuerpo.append("clave", clave);
  // -1 viaja tal cual: el motor lo entiende como «la última» y así cada anexo
  // se firma en la suya, aunque tengan distinto número de páginas.
  cuerpo.append("pagina_numero", $("pagina").value);
  cuerpo.append("x1", Math.round(s[0])); cuerpo.append("y1", Math.round(s[1]));
  cuerpo.append("x2", Math.round(s[2])); cuerpo.append("y2", Math.round(s[3]));
  cuerpo.append("razon", $("razon").value);
  cuerpo.append("ubicacion", $("ubicacion").value);
  cuerpo.append("pie", $("pie").value);
  cuerpo.append("modo_fecha", $("modo").value);
  cuerpo.append("fecha", $("fecha").value || "");
  cuerpo.append("tsa", $("tsa").value);
  cuerpo.append("tsa_usuario", $("tsauser").value);
  cuerpo.append("tsa_clave", $("tsapass").value);
  cuerpo.append("sello_interno", $("selloint").checked ? "true" : "false");
  cuerpo.append("posicion_qr", $("qrpos").value);
  // Desfase de TU reloj, no el del servidor: el contenedor corre en UTC y sin
  // esto la hora declarada se grabaría corrida.
  cuerpo.append("huso_minutos", -new Date().getTimezoneOffset());

  const resp = await fetch(`/documento/${{d.sesion}}/firmar`, {{ method: "POST", body: cuerpo }});
  const datos = await resp.json();
  if (!resp.ok) throw new Error(datos.detail || "No se pudo firmar");
  return datos;
}}

// El nombre lo eligió quien creó el archivo y termina dentro de innerHTML.
// Escaparlo cuesta tres líneas y evita que un PDF llamado con etiquetas dentro
// se ejecute en la página que maneja la clave.
function escapar(t) {{
  const d = document.createElement("div");
  d.textContent = t;
  return d.innerHTML;
}}

function poblarPaginas() {{
  const antes = $("pagina").value;
  const maximo = cola.reduce((m, d) => Math.max(m, d.paginas.length), 1);
  let html = `<option value="-1">La última página de cada documento</option>`;
  for (let i = 1; i <= maximo; i++) html += `<option value="${{i}}">Página ${{i}}</option>`;
  $("pagina").innerHTML = html;
  // Se conserva lo que ya estaba elegido: agregar documentos no debería mover
  // una decisión que el operador ya tomó.
  $("pagina").value = antes && [...$("pagina").options].some((o) => o.value === antes)
    ? antes : "1";
}}

function actualizarBoton() {{
  const faltan = cola.filter((d) => d.estado !== "firmado").length;
  $("firmar").textContent =
    faltan > 1 ? `Firmar los ${{faltan}}` : "Firmar documento";
  $("firmar").disabled = faltan === 0;
}}

const ETIQUETAS = {{
  en_cola: "", firmando: "Firmando…", firmado: "", fallo: "no se pudo",
}};

function pintarCola() {{
  $("lista").innerHTML = cola.map((d, i) => {{
    const clases = ["doc", d.estado === "en_cola" ? "" : d.estado,
                    d.anclado ? "anclado" : "", i === activo ? "activo" : ""];
    let estado = ETIQUETAS[d.estado] || "";
    if (d.estado === "firmado" && d.descarga) {{
      estado = `<a href="${{d.descarga}}">Descargar</a>`;
    }}
    return `<div class="${{clases.filter(Boolean).join(" ")}}" data-i="${{i}}" ` +
      `title="${{escapar(d.error || d.nombre)}}">` +
      `<span class="num">${{String(i + 1).padStart(2, "0")}}</span>` +
      `<span class="nombre">${{escapar(d.nombre)}}</span>` +
      `<span class="estado">${{estado}}</span>` +
      miniatura(d) +
      `<button type="button" class="quitar" data-quitar="${{i}}" ` +
      `title="Quitar de la cola">&times;</button></div>`;
  }}).join("");
  actualizarBoton();
}}

// La hoja en miniatura con el sello donde va a caer. Con veinte anexos es lo
// único que delata al que quedó en otra posición sin abrirlo uno por uno.
function miniatura(d) {{
  if (!d.rect) return `<span class="mini"></span>`;
  const pag = d.paginas[paginaDe(d) - 1];
  const [x1, y1, x2, y2] = d.rect;
  const pc = (v) => Math.max(0, Math.min(100, v * 100));
  const izq = pc(x1 / pag.ancho);
  const arr = pc(1 - y2 / pag.alto);
  const an = pc((x2 - x1) / pag.ancho);
  const al = pc((y2 - y1) / pag.alto);
  return `<span class="mini"><i style="left:${{izq}}%;top:${{arr}}%;` +
    `width:${{an}}%;height:${{al}}%"></i></span>`;
}}

$("lista").addEventListener("click", (e) => {{
  const quitarlo = e.target.closest("[data-quitar]");
  if (quitarlo) {{ quitar(parseInt(quitarlo.dataset.quitar, 10)); return; }}
  const fila = e.target.closest(".doc");
  if (fila) seleccionar(parseInt(fila.dataset.i, 10));
}});

$("pagina").addEventListener("change", pintarCola);

// --- Arrastrar y soltar ----------------------------------------------------
// preventDefault en dragover Y en drop, sin excepción: sin él el navegador abre
// el PDF soltado y se lleva por delante la página. La cola vive sólo en memoria
// —qué documentos hay, dónde va el sello de cada uno, cuáles ya se firmaron—
// así que esa navegación no pierde un archivo: pierde todo el trabajo.
let profundidad = 0;   // dragenter/dragleave saltan también por cada hijo

function traeArchivos(e) {{
  return [...(e.dataTransfer?.types || [])].includes("Files");
}}

window.addEventListener("dragenter", (e) => {{
  if (!traeArchivos(e)) return;
  e.preventDefault();
  profundidad++;
  $("velo").classList.add("visible");
}});
window.addEventListener("dragover", (e) => {{
  if (!traeArchivos(e)) return;
  e.preventDefault();
}});
window.addEventListener("dragleave", (e) => {{
  if (!traeArchivos(e)) return;
  // Sin el contador, el velo parpadea: dragleave se dispara al pasar por
  // encima de cada elemento de la página, no sólo al salir de la ventana.
  if (--profundidad <= 0) {{ profundidad = 0; $("velo").classList.remove("visible"); }}
}});
window.addEventListener("drop", async (e) => {{
  if (!traeArchivos(e)) return;
  e.preventDefault();
  profundidad = 0;
  $("velo").classList.remove("visible");
  await agregarVarios([...e.dataTransfer.files]);
}});

function mostrar(mensaje, clase) {{
  $("resultado").innerHTML = `<div class="aviso ${{clase || ""}}">${{mensaje}}</div>`;
}}
</script>
</body>
</html>
"""


def pagina_configuracion(
    tsa: dict,
    interna: dict,
    confianza: dict,
    crls: dict,
    prefs: dict | None = None,
    tamanos_qr: dict | None = None,
    rects_qr: dict | None = None,
) -> str:
    """Página de ajustes globales.

    Lo que se configura acá vale para todas las firmas; lo del formulario de
    firma es lo que cambia documento a documento.
    """
    estado_interna = (
        f"Creada, vigente hasta {str(interna.get('vigente_hasta',''))[:10]}."
        if interna.get("existe")
        else "Todavía no existe."
    )
    aviso_crl = (
        f"{crls['total']} lista(s), la más reciente del {str(crls['mas_reciente'])[:10]}"
        if crls.get("total")
        else "Sin listas guardadas: sin internet no se puede comprobar revocación."
    )
    prefs = prefs or {}
    elegido = prefs.get("tamano_qr", "comodo")
    prefs_ancho = prefs.get("ancho_pt", 290)
    prefs_alto = prefs.get("alto_pt", 112)
    opciones_qr = "".join(
        f'<label style="font-weight:400"><input type="radio" name="tamano_qr" '
        f'value="{html.escape(clave)}" style="width:auto" '
        f'{"checked" if clave == elegido else ""}> '
        f'<strong>{html.escape(clave)}</strong> — {html.escape(texto)}</label>'
        for clave, texto in (tamanos_qr or {}).items()
    )
    # Elegir un atajo rellena las medidas, para que se vea qué implica antes de
    # guardar.
    medidas_atajo = {
        clave: [datos["rect"][2] - datos["rect"][0], datos["rect"][3] - datos["rect"][1]]
        for clave, datos in (rects_qr or {}).items()
    }

    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>firma-offline · configuración</title>
<style>
  /* Los mismos tokens que la página de firmar: una sola identidad, y un modo
     oscuro que de verdad funciona en las dos. */
  :root {{
    color-scheme: light dark;
    --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --tinta: #1a56db; --accion-fondo: #1a56db; --accion-texto: #fff;
    --alerta: #b45309; --falla: #c62828; --hecho: #047857;
    --texto: #14171a; --tenue: #5b636e; --linea: #d6dae0;
    --hueco: #f5f6f8; --fondo: #fbfbfc;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --tinta: #85a9f7; --accion-fondo: #85a9f7; --accion-texto: #0d1014;
      --alerta: #e0a35c; --falla: #f08a84; --hecho: #5cc7a0;
      --texto: #e7e9ec; --tenue: #99a2ae; --linea: #333940;
      --hueco: #181b1f; --fondo: #0d1014;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: system-ui, sans-serif; margin: 0; padding: 1.5rem;
         max-width: 720px; margin-inline: auto; line-height: 1.55;
         background: var(--fondo); color: var(--texto); }}
  h1 {{ font-size: 1.25rem; margin: 0 0 .25rem; letter-spacing: -.01em; }}
  h2 {{ font-size: .78rem; font-weight: 700; text-transform: uppercase;
        letter-spacing: .07em; margin: 2rem 0 .4rem; }}
  label {{ display: block; margin: .7rem 0 .2rem; font-weight: 600; font-size: .88rem; }}
  input {{ font: inherit; padding: .5rem .55rem; width: 100%;
           border: 1px solid var(--linea); border-radius: 5px; background: Canvas;
           color: inherit; }}
  input:focus-visible, button:focus-visible {{ outline: 2px solid var(--tinta);
                                               outline-offset: 2px; }}
  button {{ font: inherit; background: var(--accion-fondo); color: var(--accion-texto);
            border: 0; cursor: pointer; font-weight: 600; padding: .75rem 1.4rem;
            border-radius: 5px; margin-top: 1.4rem; }}
  .nota {{ font-size: .84rem; color: var(--tenue); }}
  .aviso {{ border-left: 3px solid var(--alerta); padding: .5rem .75rem;
            margin: .6rem 0; background: var(--hueco); font-size: .9rem;
            border-radius: 0 4px 4px 0; }}
  .ok {{ border-left-color: var(--hecho); }}
  a {{ color: var(--tinta); }}
  .sub {{ color: var(--tenue); margin: 0 0 1.5rem; font-size: .9rem; }}
  code {{ font-family: var(--mono); font-size: .85em; }}
</style></head><body>
<h1>Configuración</h1>
<p class="sub"><a href="/">← Volver a firmar</a></p>

<form id="cfg">
  <h2>Tamaño del sello</h2>
  <p class="nota">FirmaEC no tiene un tamaño propio: el operador arrastra el
  recuadro y el sello lo llena. En el mismo PDF pueden convivir una firma de
  110x36 pt y otra de 290x112. Así que acá defines <strong>el tuyo</strong>, y
  es el que propone el clic en la pantalla de firmar. Arrastrando siempre puedes
  usar otro.</p>
  <div style="display:flex;gap:1rem">
    <div style="flex:1">
      <label for="ancho_pt">Ancho (pt)</label>
      <input type="number" id="ancho_pt" name="ancho_pt" min="60" max="560"
             value="{prefs_ancho}">
    </div>
    <div style="flex:1">
      <label for="alto_pt">Alto (pt)</label>
      <input type="number" id="alto_pt" name="alto_pt" min="24" max="300"
             value="{prefs_alto}">
    </div>
  </div>
  <p class="nota">Como referencia: una hoja A4 mide 595x842 pt.</p>
  <label style="margin-top:1rem">Atajos</label>
  {opciones_qr}

  <h2>Autoridad de sellado externa</h2>
  <p class="nota">La que contrataste (Uanataca, Security Data, ANF…). Te entregan
  la dirección, el usuario y la clave al comprar el paquete de sellos; no tienen
  una dirección pública. La clave no se guarda: se escribe al momento de sellar.</p>
  <label for="tsa_url">Dirección del servicio</label>
  <input type="text" id="tsa_url" name="tsa_url" value="{html.escape(tsa.get('url',''))}"
         placeholder="https://…">
  <label for="tsa_usuario">Usuario</label>
  <input type="text" id="tsa_usuario" name="tsa_usuario"
         value="{html.escape(tsa.get('usuario',''))}" autocomplete="off">

  <h2>Autoridad de sellado interna</h2>
  <p class="nota">Sella sin internet, con la misma hora de la firma, así que el
  documento no queda con dos fechas. El texto de abajo es lo que verá quien
  inspeccione el sello — incluso en el validador oficial.</p>
  <div class="aviso">Este sello lo emite tu propio equipo. Se ve como sello y es
  útil para tu registro interno, pero <strong>no está acreditado</strong>: no le
  prueba la hora a alguien que no confíe en ti. Para eso hace falta la autoridad
  externa.</div>
  <p class="nota">Estado: {estado_interna}</p>
  <label for="interna_nombre">Texto que identifica al sello</label>
  <input type="text" id="interna_nombre" name="interna_nombre"
         value="{html.escape(str(interna.get('nombre','')))}"
         placeholder="Sello de tiempo interno">
  <label for="interna_organizacion">Organización</label>
  <input type="text" id="interna_organizacion" name="interna_organizacion"
         value="{html.escape(str(interna.get('organizacion','')))}">
  <label for="interna_pais">País</label>
  <input type="text" id="interna_pais" name="interna_pais" maxlength="2"
         value="{html.escape(str(interna.get('pais','EC')))}">
  <label><input type="checkbox" id="crear_interna" name="crear_interna"
         style="width:auto"> Crear o regenerar el certificado del sello interno</label>
  <p class="nota">Cambiar el texto obliga a regenerar el certificado, porque el
  nombre vive dentro de él. Los documentos ya firmados no se tocan.</p>

  <h2>Autoridades de confianza</h2>
  <p class="nota">{confianza.get('total',0)} certificado(s) cargados,
  {confianza.get('vencidas',0)} vencido(s). Revocación: {aviso_crl}</p>

  <button type="submit">Guardar</button>
  <div id="resultado"></div>
</form>

<script>
const MEDIDAS = {medidas_atajo};
document.querySelectorAll('input[name="tamano_qr"]').forEach((r) => {{
  r.addEventListener("change", () => {{
    const m = MEDIDAS[r.value];
    if (!m) return;
    document.getElementById("ancho_pt").value = m[0];
    document.getElementById("alto_pt").value = m[1];
  }});
}});
document.getElementById("cfg").addEventListener("submit", async (ev) => {{
  ev.preventDefault();
  const datos = new FormData(ev.target);
  datos.set("crear_interna", document.getElementById("crear_interna").checked ? "true" : "false");
  const r = await fetch("/configuracion", {{ method: "POST", body: datos }});
  const d = await r.json();
  document.getElementById("resultado").innerHTML = r.ok
    ? '<div class="aviso ok">Guardado.</div>'
    : `<div class="aviso">${{d.detail || "No se pudo guardar"}}</div>`;
}});
</script>
</body></html>
"""
