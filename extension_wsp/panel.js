/* FraseYa · Panel lateral del asistente dentro de WhatsApp Web.
 * - Pregunta a la app local (127.0.0.1) qué mostrar; si FraseYa está cerrada o el asistente
 *   apagado, el panel no aparece.
 * - «Usar» escribe el texto en la caja del chat. NUNCA pulsa enviar.
 * - Todo texto se pinta con textContent (nunca HTML) dentro de un Shadow DOM aislado.
 */
(() => {
  'use strict';

  const BASE = 'http://127.0.0.1:47821';
  const ANCHO = 340;
  const CADA_MS = 1500;

  let anfitrion = null;
  let raiz = null;
  let version = -1;
  let chatPintado = '';
  let plegado = false;
  let opciones = [];

  const ESTILOS = `
    :host { all: initial; }
    .panel { position: fixed; top: 0; right: 0; bottom: 0; width: ${ANCHO}px; z-index: 2147483000; box-sizing: border-box;
      display: flex; flex-direction: column; gap: 10px; padding: 12px 14px; overflow-y: auto;
      background: #f8fafc; border-left: 1px solid #dbe4ee; font-family: 'Segoe UI', system-ui, sans-serif; color: #0f172a; }
    .cab { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 800; }
    .logo { width: 24px; height: 24px; border-radius: 12px; background: #0a1f5c; color: #fff; display: flex; align-items: center;
      justify-content: center; font-size: 9px; }
    .activo { color: #15803d; font-size: 11px; font-weight: 700; flex: 1; }
    .tema { background: #e8f0fe; border-radius: 9px; padding: 8px 10px; font-size: 13px; font-weight: 700; color: #1d4fb0; }
    .tema small { display: block; font-weight: 400; font-size: 10px; color: #64748b; }
    .nota { font-size: 12px; color: #475569; line-height: 1.45; }
    .opcion { background: #fff; border: 1px solid #e2e8f0; border-radius: 11px; padding: 10px 12px; }
    .opcion:first-of-type { border: 2px solid #2875e8; }
    .tono { display: flex; justify-content: space-between; font-size: 11px; font-weight: 800; color: #2875e8; }
    .tono span:last-child { color: #94a3b8; font-weight: 400; }
    textarea { width: 100%; box-sizing: border-box; margin: 6px 0; border: 1px solid transparent; border-radius: 7px; resize: none;
      background: transparent; font: inherit; font-size: 12.5px; color: #1e293b; line-height: 1.4; padding: 2px; }
    textarea:not([readonly]) { border-color: #2875e8; background: #fff; }
    .fuente { font-size: 10px; color: #64748b; margin-bottom: 8px; }
    button { font: 600 12px 'Segoe UI', system-ui, sans-serif; border-radius: 7px; padding: 5px 14px; cursor: pointer;
      background: #fff; color: #334155; border: 1px solid #cbd5e1; }
    button.principal { background: #2875e8; border-color: #2875e8; color: #fff; font-weight: 700; margin-right: 6px; }
    .abajo { margin-top: auto; display: flex; flex-direction: column; gap: 6px; }
    .legal { font-size: 10px; color: #64748b; }
    .burbuja { position: fixed; right: 14px; top: 70px; z-index: 2147483000; width: 40px; height: 40px; border-radius: 20px;
      background: #0a1f5c; color: #fff; border: 0; padding: 0; font-size: 12px; font-weight: 800; }
  `;

  function el(etiqueta, clase, texto) {
    const e = document.createElement(etiqueta);
    if (clase) e.className = clase;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  function nombreChat() {
    const t = document.querySelector('#main header [data-testid="conversation-info-header-chat-title"], #main header span[dir="auto"][title], #main header span[title]');
    return t ? (t.innerText || t.getAttribute('title') || '').trim().slice(0, 200) : '';
  }

  function reservarEspacio(ancho) {
    const app = document.querySelector('#app');
    if (app) app.style.width = ancho ? `calc(100% - ${ancho}px)` : '';
  }

  function quitar() {
    if (anfitrion) anfitrion.remove();
    anfitrion = null;
    raiz = null;
    version = -1;
    opciones = [];
    reservarEspacio(0);
  }

  function asegurar() {
    if (anfitrion && anfitrion.isConnected) return;
    anfitrion = document.createElement('div');
    anfitrion.id = 'fraseya-panel';
    raiz = anfitrion.attachShadow({ mode: 'closed' });
    document.body.appendChild(anfitrion);
  }

  function escribirEnChat(texto) {
    const caja = document.querySelector('#main footer [contenteditable="true"]');
    if (!caja) return false;
    caja.focus();
    return document.execCommand('insertText', false, texto);
  }

  function usar(texto, boton) {
    if (!escribirEnChat(texto)) {
      navigator.clipboard.writeText(texto).then(() => { boton.textContent = 'Copiada: Ctrl+V'; });
    }
  }

  function pedirOtras() {
    fetch(`${BASE}/accion`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ accion: 'generar', chat: nombreChat() }),
    }).catch(() => {});
  }

  function tarjeta(opcion, indice) {
    const caja = el('div', 'opcion');
    const tono = el('div', 'tono');
    tono.append(el('span', '', `${indice + 1} · ${opcion.tono}`), el('span', '', `Alt+${indice + 1}`));
    const nombre = nombreChat().match(/^\p{L}+/u);
    const area = el('textarea');
    area.readOnly = true;
    area.value = String(opcion.texto).replace(/ ?\{nombre\}/g, nombre ? ` ${nombre[0]}` : '').trim();
    area.rows = Math.min(8, Math.max(2, Math.ceil(area.value.length / 42)));
    const botonUsar = el('button', 'principal', 'Usar');
    botonUsar.addEventListener('click', () => usar(area.value, botonUsar));
    const editar = el('button', '', 'Editar');
    editar.addEventListener('click', () => { area.readOnly = false; area.focus(); });
    caja.append(tono, area, el('div', 'fuente', opcion.fuente || ''), botonUsar, editar);
    opciones.push(() => usar(area.value, botonUsar));
    return caja;
  }

  function pintar(estado) {
    asegurar();
    raiz.textContent = '';
    opciones = [];
    const estilos = el('style', '', ESTILOS);
    raiz.appendChild(estilos);
    if (plegado) {
      reservarEspacio(0);
      const burbuja = el('button', 'burbuja', 'FY');
      burbuja.title = 'Abrir el asistente de FraseYa';
      burbuja.addEventListener('click', () => { plegado = false; pintar(estado); });
      raiz.appendChild(burbuja);
      return;
    }
    reservarEspacio(ANCHO);
    const panel = el('div', 'panel');
    const cab = el('div', 'cab');
    const cerrar = el('button', '', '✕');
    cerrar.title = 'Ocultar el panel';
    cerrar.addEventListener('click', () => { plegado = true; pintar(estado); });
    cab.append(el('div', 'logo', 'FY'), el('span', '', 'FraseYa'), el('span', 'activo', '● activo'), cerrar);
    panel.appendChild(cab);

    const mismoChat = !estado.chat || estado.chat === nombreChat();
    if (estado.estado === 'analizando' && mismoChat) {
      panel.appendChild(el('div', 'nota', 'Preparando respuestas…'));
    } else if (estado.estado === 'opciones' && mismoChat) {
      const tema = el('div', 'tema');
      tema.append(el('small', '', 'El cliente pregunta por'), document.createTextNode(estado.tema || ''));
      panel.appendChild(tema);
      (estado.opciones || []).slice(0, 3).forEach((o, i) => panel.appendChild(tarjeta(o, i)));
    } else if (estado.estado === 'error' && mismoChat) {
      panel.appendChild(el('div', 'nota', estado.aviso || 'No se pudo preparar una respuesta.'));
    } else {
      panel.appendChild(el('div', 'nota', 'Esperando un mensaje del cliente en este chat…'));
    }

    const abajo = el('div', 'abajo');
    const otras = el('button', '', opciones.length ? 'Generar otras 3' : 'Generar ahora');
    otras.addEventListener('click', pedirOtras);
    abajo.append(otras, el('div', 'legal', 'Solo responde con la información de su empresa. Usted revisa y envía.'));
    panel.appendChild(abajo);
    raiz.appendChild(panel);
  }

  async function consultar() {
    try {
      const respuesta = await fetch(`${BASE}/panel`, { cache: 'no-store' });
      if (!respuesta.ok) throw new Error('sin acceso');
      const estado = await respuesta.json();
      if (!estado || estado.estado === 'inactivo') {
        quitar();
      } else {
        const chat = nombreChat();
        if (estado.version !== version || chat !== chatPintado || !anfitrion || !anfitrion.isConnected) {
          version = estado.version;
          chatPintado = chat;
          pintar(estado);
        }
      }
    } catch (_err) {
      quitar();   // FraseYa cerrada
    }
    setTimeout(consultar, CADA_MS);
  }

  document.addEventListener('keydown', (evento) => {
    if (!evento.altKey || !['1', '2', '3'].includes(evento.key)) return;
    const accion = opciones[Number(evento.key) - 1];
    if (accion) {
      evento.preventDefault();
      accion();
    }
  }, true);

  consultar();
})();
