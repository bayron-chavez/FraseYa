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
  const ediciones = new Map();      // lo que el usuario corrigió, por respuesta original
  let avisoLectura = '';

  const ESTILOS = `
    :host { all: initial; }
    .panel { position: fixed; top: 0; right: 0; bottom: 0; width: ${ANCHO}px; z-index: 2147483000; box-sizing: border-box;
      display: flex; flex-direction: column; background: #f4f6fb;
      font-family: 'Segoe UI', system-ui, sans-serif; color: #0f172a; }
    .cab { display: flex; align-items: center; gap: 10px; padding: 8px 10px 8px 16px; background: #0a1f5c; color: #fff; }
    .titulo { flex: 1; font-size: 14px; font-weight: 700; }
    .cuerpo { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; padding: 12px 14px; }
    .pregunta { background: #e8f0fe; border-radius: 10px; padding: 8px 12px; font-size: 13px; font-weight: 700; color: #0a1f5c;
      white-space: pre-wrap; word-break: break-word; max-height: 72px; overflow-y: auto; flex: none; }
    .pregunta small { display: block; font-size: 10.5px; color: #64748b; }
    .nota { font-size: 12.5px; color: #475569; line-height: 1.5; background: #fff; border: 1px dashed #cbd5e1; border-radius: 10px; padding: 14px; }
    .opcion { flex: none; background: #fff; border: 1px solid #e2e8f0; border-top: 3px solid var(--c); border-radius: 12px; padding: 9px 12px 11px; }
    .tono { display: flex; justify-content: space-between; font-size: 10.5px; font-weight: 800; color: var(--c); text-transform: uppercase; }
    .tono span:last-child { color: #94a3b8; font-weight: 400; text-transform: none; }
    textarea { width: 100%; box-sizing: border-box; margin: 7px 0; border: 1px solid #e2e8f0; border-radius: 8px; resize: none; outline: none;
      background: #f8fafc; font: inherit; font-size: 12.5px; color: #1e293b; line-height: 1.45; padding: 8px 9px; }
    textarea:focus { border-color: var(--c); background: #fff; }
    .fuente { font-size: 10px; color: #64748b; margin-bottom: 7px; }
    .fila { display: flex; gap: 7px; }
    button { font: 700 12.5px 'Segoe UI', system-ui, sans-serif; border-radius: 9px; padding: 7px 14px; cursor: pointer;
      background: #fff; color: #334155; border: 1px solid #cbd5e1; }
    button.principal { flex: 1; background: var(--c); border-color: var(--c); color: #fff; }
    button.cerrar { background: transparent; border: 0; color: #c7d5f5; font-size: 15px; padding: 4px 8px; }
    button.otras { color: #1d4fb0; border-color: #cfe0f7; padding: 9px; }
    .abajo { display: flex; flex-direction: column; gap: 6px; padding: 8px 14px 12px; }
    .legal { font-size: 10.5px; color: #64748b; }
    .burbuja { position: fixed; right: 14px; top: 70px; z-index: 2147483000; width: 40px; height: 40px; border-radius: 20px;
      background: #0a1f5c; color: #fff; border: 0; padding: 0; font-size: 12px; font-weight: 800; }
  `;
  const COLORES = ['#2875e8', '#0f9d77', '#8b5cf6'];

  function el(etiqueta, clase, texto) {
    const e = document.createElement(etiqueta);
    if (clase) e.className = clase;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  function nombreChat() {
    if (typeof window.__fraseyaNombreChat === 'function') return window.__fraseyaNombreChat();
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
    // Al editar una respuesta, las teclas no deben pasar a WhatsApp (escribiría en su caja).
    ['keydown', 'keypress', 'keyup', 'paste', 'input'].forEach((tipo) => anfitrion.addEventListener(tipo, (e) => {
      if (!e.altKey) e.stopPropagation();
    }));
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
    const leidos = typeof window.__fraseyaReleer === 'function' ? window.__fraseyaReleer() : null;
    avisoLectura = leidos === 0 ? 'No pude leer los mensajes de este chat. Avise al administrador.' : '';
    version = -1;   // vuelve a pintar en la próxima consulta
    if (leidos === 0) return;
    // Un momento para que los mensajes releídos lleguen antes que el pedido.
    setTimeout(() => {
      fetch(`${BASE}/accion`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ accion: 'generar', chat: nombreChat() }),
      }).catch(() => {});
    }, 500);
  }

  function alto(area) {
    area.style.height = 'auto';
    area.style.height = `${Math.min(area.scrollHeight + 2, 220)}px`;
  }

  function copiar(texto, boton) {
    navigator.clipboard.writeText(texto).then(() => {
      boton.textContent = 'Copiada';
      setTimeout(() => { boton.textContent = 'Copiar'; }, 1500);
    });
  }

  function tarjeta(opcion, indice) {
    const caja = el('div', 'opcion');
    caja.style.setProperty('--c', COLORES[indice % COLORES.length]);
    const tono = el('div', 'tono');
    tono.append(el('span', '', opcion.tono), el('span', '', `✎ puede editar · Alt+${indice + 1}`));
    const nombre = nombreChat().match(/^\p{L}+/u);
    const original = String(opcion.texto).replace(/ ?\{nombre\}/g, nombre ? ` ${nombre[0]}` : '').trim();
    const area = el('textarea');
    area.value = ediciones.has(original) ? ediciones.get(original) : original;
    area.setAttribute('aria-label', `Respuesta ${indice + 1}`);
    area.addEventListener('input', () => { ediciones.set(original, area.value); alto(area); });
    const botonUsar = el('button', 'principal', 'Usar respuesta');
    botonUsar.addEventListener('click', () => usar(area.value, botonUsar));
    const botonCopiar = el('button', '', 'Copiar');
    botonCopiar.addEventListener('click', () => copiar(area.value, botonCopiar));
    const fila = el('div', 'fila');
    fila.append(botonUsar, botonCopiar);
    caja.append(tono, area, el('div', 'fuente', opcion.fuente || ''), fila);
    opciones.push(() => usar(area.value, botonUsar));
    return caja;
  }

  function pintar(estado) {
    asegurar();
    raiz.textContent = '';
    opciones = [];
    raiz.appendChild(el('style', '', ESTILOS));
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
    const titulo = el('div', 'titulo', 'FraseYa');
    const cerrar = el('button', 'cerrar', '✕');
    cerrar.title = 'Ocultar el panel';
    cerrar.addEventListener('click', () => { plegado = true; pintar(estado); });
    cab.append(titulo, cerrar);
    const cuerpo = el('div', 'cuerpo');
    panel.append(cab, cuerpo);

    const mismoChat = !estado.chat || estado.chat === nombreChat();
    if (avisoLectura) {
      cuerpo.appendChild(el('div', 'nota', avisoLectura));
      const diagnostico = el('button', '', 'Copiar diagnóstico');
      diagnostico.addEventListener('click', () => {
        const informe = typeof window.__fraseyaDiagnostico === 'function' ? window.__fraseyaDiagnostico() : 'sin lector';
        navigator.clipboard.writeText(informe).then(() => { diagnostico.textContent = 'Copiado: péguelo en el chat de ayuda'; });
      });
      cuerpo.appendChild(diagnostico);
    }
    const tarjetas = [];
    if (estado.estado === 'analizando' && mismoChat) {
      cuerpo.appendChild(el('div', 'nota', 'Preparando 3 respuestas…'));
    } else if (estado.estado === 'opciones' && mismoChat) {
      if (estado.pregunta || estado.tema) {
        const pregunta = el('div', 'pregunta');
        pregunta.append(el('small', '', 'El cliente preguntó'), document.createTextNode(estado.pregunta || estado.tema));
        cuerpo.appendChild(pregunta);
      }
      (estado.opciones || []).slice(0, 3).forEach((o, i) => tarjetas.push(cuerpo.appendChild(tarjeta(o, i))));
    } else if (estado.estado === 'error' && mismoChat) {
      cuerpo.appendChild(el('div', 'nota', estado.aviso || 'No se pudo preparar una respuesta.'));
    } else {
      cuerpo.appendChild(el('div', 'nota', 'Cuando el cliente escriba, aquí aparecerán 3 respuestas para elegir.'));
    }

    const abajo = el('div', 'abajo');
    const otras = el('button', 'otras', tarjetas.length ? '↻  Generar otras 3' : '↻  Generar ahora');
    otras.addEventListener('click', pedirOtras);
    abajo.append(otras, el('div', 'legal', 'Solo usa la información de su empresa. Usted revisa y envía.'));
    panel.appendChild(abajo);
    raiz.appendChild(panel);
    tarjetas.forEach((c) => alto(c.querySelector('textarea')));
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
