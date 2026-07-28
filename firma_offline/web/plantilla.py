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
) -> str:
    opciones = "".join(
        f'<option value="{html.escape(n)}">{html.escape(n)}</option>'
        for n in certificados_disponibles
    )
    if not opciones:
        opciones = '<option value="">(no hay .p12 en la carpeta certificados/)</option>'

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
  :root {{ color-scheme: light dark; }}
  body {{ font-family: system-ui, sans-serif; margin: 0; padding: 1.5rem;
         max-width: 1100px; margin-inline: auto; line-height: 1.5; }}
  h1 {{ font-size: 1.4rem; margin: 0 0 .25rem; }}
  .sub {{ color: #666; margin: 0 0 1.5rem; }}
  .fila {{ display: flex; gap: 2rem; flex-wrap: wrap; align-items: flex-start; }}
  .panel {{ flex: 1 1 320px; min-width: 300px; }}
  .lienzo {{ flex: 2 1 480px; min-width: 320px; }}
  label {{ display: block; margin: .75rem 0 .2rem; font-weight: 600; font-size: .9rem; }}
  input, select, button {{ font: inherit; padding: .45rem .5rem; width: 100%;
         box-sizing: border-box; border: 1px solid #999; border-radius: 4px;
         background: transparent; color: inherit; }}
  button {{ background: #1a56db; color: #fff; border: 0; cursor: pointer;
            font-weight: 600; padding: .7rem; margin-top: 1rem; }}
  button:disabled {{ background: #999; cursor: not-allowed; }}
  button.chico {{ width: auto; padding: .35rem .7rem; font-size: .85rem;
                  margin-top: .5rem; }}
  .hoja {{ position: relative; display: inline-block; border: 1px solid #bbb;
           touch-action: none; user-select: none; }}
  .hoja img {{ display: block; max-width: 100%; }}
  #marco {{ position: absolute; border: 2px dashed #1a56db;
            background: rgba(26,86,219,.12); display: none; pointer-events: none;
            box-sizing: border-box; padding: 2px; gap: 3px; }}
  #marco.izquierda {{ display: flex; flex-direction: row; }}
  #marco.derecha {{ display: flex; flex-direction: row-reverse; }}
  #marco.arriba {{ display: flex; flex-direction: column; }}
  #marco.abajo {{ display: flex; flex-direction: column-reverse; }}
  #maqueta-qr {{ background: #1a56db; opacity: .75; flex: none;
                 border-radius: 2px; }}
  #maqueta-texto {{ flex: 1 1 auto; display: flex; flex-direction: column;
                    justify-content: center; gap: 2px; overflow: hidden; }}
  #maqueta-texto i {{ display: block; height: 2px; background: #1a56db;
                      opacity: .55; }}
  #maqueta-texto i.grande {{ height: 5px; opacity: .8; }}
  .nota {{ font-size: .85rem; color: #666; }}
  .aviso {{ border-left: 3px solid #d97706; padding: .5rem .75rem; margin: .5rem 0;
            background: rgba(217,119,6,.08); font-size: .9rem; }}
  .error {{ border-left-color: #dc2626; background: rgba(220,38,38,.08); }}
  .ok {{ border-left-color: #059669; background: rgba(5,150,105,.08); }}
  code {{ font-size: .85em; }}
  .oculto {{ display: none; }}
</style>
</head>
<body>
<h1>firma-offline</h1>
<p class="sub">Firma electrónica sin depender de internet.</p>
{aviso_pendientes}

<div class="fila">
  <div class="panel">
    <label for="archivo">1. Documento PDF</label>
    <input type="file" id="archivo" accept="application/pdf">

    <div id="controles" class="oculto">
      <label for="pagina">2. Página</label>
      <select id="pagina"></select>
      <p class="nota">Arrastra sobre la hoja para marcar dónde va la firma.
      Si no marcas nada se usa la posición de siempre.</p>

      <label for="p12">3. Certificado</label>
      <select id="p12">{opciones}</select>

      <label for="clave">Clave del certificado</label>
      <input type="password" id="clave" autocomplete="off"
             placeholder="no se guarda en ningún lado">

      <label for="qrpos">4. Posición del QR en el recuadro</label>
      <select id="qrpos">
        <option value="izquierda">A la izquierda del texto (como FirmaEC)</option>
        <option value="derecha">A la derecha del texto</option>
        <option value="arriba">Arriba del texto</option>
        <option value="abajo">Abajo del texto</option>
      </select>

      <label for="tsa">5. Sello de tiempo (autoridad RFC-3161)</label>
      <input type="text" id="tsa" value="{html.escape(tsa_default)}"
             placeholder="dirección que te dio tu certificadora — vacío para firmar sin sello">
      <input type="text" id="tsauser" value="{html.escape(tsa_usuario_default)}"
             placeholder="usuario de la autoridad (si lo pide)" autocomplete="off">
      <input type="password" id="tsapass" placeholder="clave de la autoridad (no se guarda)"
             autocomplete="off">
      <p class="nota">El sello es lo único que le prueba a un tercero
      <em>cuándo</em> firmaste, y para conseguirlo hace falta internet. Las
      autoridades acreditadas (Uanataca, Security Data, ANF) entregan la
      dirección, el usuario y la clave al contratar el paquete de sellos: no
      tienen una dirección pública. Si dejas el campo vacío, el documento queda
      en la cola y puedes sellarlo después sin volver a firmar.</p>

      <label for="modo">6. Fecha de la firma</label>
      <select id="modo">
        <option value="sistema">Reloj del equipo</option>
        <option value="manual">La declaro yo</option>
      </select>
      <div id="caja-fecha" class="oculto">
        <input type="text" id="fecha" inputmode="numeric"
               placeholder="AAAA-MM-DD HH:MM:SS (24 horas)"
               pattern="\\d{{4}}-\\d{{2}}-\\d{{2}}[ T]\\d{{2}}:\\d{{2}}(:\\d{{2}})?">
        <button type="button" id="ahora" class="chico">Poner la hora actual</button>
        <p class="nota">Formato de 24 horas, con segundos. Queda registrada como
        fecha <strong>declarada por ti</strong>, no como sello de tiempo.</p>
      </div>

      <details>
        <summary style="margin-top:1rem;cursor:pointer">Más opciones</summary>
        <label for="razon">Razón</label>
        <input type="text" id="razon" value="{html.escape(razon_default)}">
        <label for="ubicacion">Localización</label>
        <input type="text" id="ubicacion" value="{html.escape(ubicacion_default)}">
        <label for="pie">Última línea del recuadro</label>
        <input type="text" id="pie" value="{html.escape(pie_default)}">
      </details>

      <button id="firmar">Firmar documento</button>
      <div id="resultado"></div>
    </div>
  </div>

  <div class="lienzo">
    <div class="hoja" id="hoja">
      <img id="vista" alt="">
      <div id="marco">
        <div id="maqueta-qr"></div>
        <div id="maqueta-texto"><i></i><i></i><i class="grande"></i><i class="grande"></i></div>
      </div>
    </div>
  </div>
</div>

<script>
const RECT_DEFAULT = {list(rect_default)};
let sesion = null, paginas = [], escala = 1.5, sel = null;

const $ = (id) => document.getElementById(id);

$("archivo").addEventListener("change", async (ev) => {{
  const archivo = ev.target.files[0];
  if (!archivo) return;
  const cuerpo = new FormData();
  cuerpo.append("archivo", archivo);
  const r = await fetch("/documento", {{ method: "POST", body: cuerpo }});
  if (!r.ok) {{ mostrar((await r.json()).detail, "error"); return; }}
  const datos = await r.json();
  sesion = datos.sesion; paginas = datos.paginas;
  $("pagina").innerHTML = paginas
    .map((_, i) => `<option value="${{i + 1}}">Página ${{i + 1}} de ${{paginas.length}}</option>`)
    .join("");
  $("controles").classList.remove("oculto");
  cargarPagina();
}});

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

function cargarPagina() {{
  sel = null; $("marco").style.display = "none"; $("marco").className = "";
  const n = parseInt($("pagina").value || "1", 10);
  $("vista").src = `/documento/${{sesion}}/pagina/${{n}}?escala=${{escala}}`;
}}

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
  dibujar(inicio, fin);
  guardarSeleccion(inicio, fin, caja);
  inicio = null;
}});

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
  const n = parseInt($("pagina").value || "1", 10);
  const pag = paginas[n - 1];
  // La imagen se muestra escalada por CSS: se pasa a proporción de la página
  // y de ahí a puntos, con el eje Y invertido.
  const px = (v) => (v / caja.width) * pag.ancho;
  const py = (v) => pag.alto - (v / caja.height) * pag.alto;
  const x1 = Math.min(px(a.x), px(b.x)), x2 = Math.max(px(a.x), px(b.x));
  const y1 = Math.min(py(a.y), py(b.y)), y2 = Math.max(py(a.y), py(b.y));
  sel = (x2 - x1) < 20 || (y2 - y1) < 20 ? null : [x1, y1, x2, y2];
  if (!sel) {{ $("marco").style.display = "none"; $("marco").className = ""; }}
}}

$("firmar").addEventListener("click", async () => {{
  if (!sesion) return;
  const boton = $("firmar");
  boton.disabled = true; boton.textContent = "Firmando…";
  const r = RECT_DEFAULT, s = sel || r;
  const cuerpo = new FormData();
  cuerpo.append("p12", $("p12").value);
  cuerpo.append("clave", $("clave").value);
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
  cuerpo.append("posicion_qr", $("qrpos").value);
  // Desfase de TU reloj, no el del servidor: el contenedor corre en UTC y sin
  // esto la hora declarada se grabaría corrida.
  cuerpo.append("huso_minutos", -new Date().getTimezoneOffset());

  try {{
    const resp = await fetch(`/documento/${{sesion}}/firmar`, {{ method: "POST", body: cuerpo }});
    const datos = await resp.json();
    if (!resp.ok) {{ mostrar(datos.detail || "No se pudo firmar", "error"); return; }}
    let texto = `<div class="aviso ok"><strong>Firmado.</strong><br>` +
      `${{datos.firmante}} · ${{datos.fecha.descripcion}}<br>` +
      `<a href="${{datos.descarga}}">Descargar el PDF firmado</a></div>`;
    for (const a of datos.avisos || []) texto += `<div class="aviso">${{a}}</div>`;
    if (!datos.sellada_por_tsa) texto +=
      `<p class="nota">Quedó en la cola de sellado: cuando tengas internet, ` +
      `<code>python main.py sellar --pendientes</code>.</p>`;
    $("resultado").innerHTML = texto;
    $("clave").value = "";
  }} finally {{
    boton.disabled = false; boton.textContent = "Firmar documento";
  }}
}});

function mostrar(mensaje, clase) {{
  $("resultado").innerHTML = `<div class="aviso ${{clase || ""}}">${{mensaje}}</div>`;
}}
</script>
</body>
</html>
"""
