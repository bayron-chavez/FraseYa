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
    :host { all: initial; --fondo: #f4f6fb; --tarjeta: #ffffff; --borde: #e2e8f0; --campo: #f8fafc; --campo-foco: #ffffff;
      --texto: #0f172a; --texto2: #475569; --suave: #64748b; --tenue: #94a3b8; --pregunta: #e8f0fe; --pregunta-t: #0a1f5c;
      --cab: #0a1f5c; --cab-t: #ffffff; --cab-x: #c7d5f5; --boton: #ffffff; --boton-h: #f1f5f9; --boton-t: #334155;
      --boton-b: #cbd5e1; --acento: #1d4fb0; --acento-fondo: #eef4ff; --acento-borde: #cfe0f7; --linea: #cbd5e1; --sombra: rgba(15,23,42,.08); }
    :host([data-tema="oscuro"]) { --fondo: #111b21; --tarjeta: #202c33; --borde: #2a3942; --campo: #182229; --campo-foco: #1d282f;
      --texto: #e9edef; --texto2: #aebac1; --suave: #8696a0; --tenue: #667781; --pregunta: #1f3a52; --pregunta-t: #cfe3ff;
      --cab: #202c33; --cab-t: #e9edef; --cab-x: #8696a0; --boton: #2a3942; --boton-h: #33444e; --boton-t: #e9edef;
      --boton-b: #3b4a54; --acento: #7fb2ff; --acento-fondo: #1b2a38; --acento-borde: #2d4560; --linea: #3b4a54; --sombra: rgba(0,0,0,.35); }
    .panel { position: fixed; top: 0; right: 0; bottom: 0; width: ${ANCHO}px; z-index: 2147483000; box-sizing: border-box;
      display: flex; flex-direction: column; background: var(--fondo); border-left: 1px solid var(--borde);
      font-family: Verdana, system-ui, sans-serif; color: var(--texto); transition: background-color .25s ease, color .25s ease; }
    .cab { display: flex; align-items: center; gap: 10px; padding: 8px 10px 8px 16px; background: var(--cab); color: var(--cab-t); }
    .titulo { flex: 1; font-size: 14px; font-weight: 700; }
    .cuerpo { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; padding: 12px 14px; }
    .pregunta { background: var(--pregunta); border-radius: 10px; padding: 8px 12px; font-size: 13px; font-weight: 700; color: var(--pregunta-t);
      white-space: pre-wrap; word-break: break-word; max-height: 72px; overflow-y: auto; flex: none; }
    .pregunta small { display: block; font-size: 10.5px; color: var(--suave); }
    .nota { font-size: 12.5px; color: var(--texto2); line-height: 1.5; background: var(--tarjeta); border: 1px dashed var(--linea); border-radius: 10px; padding: 14px; }
    .opcion { flex: none; background: var(--tarjeta); border: 1px solid var(--borde); border-top: 3px solid var(--c); border-radius: 12px; padding: 9px 12px 11px;
      box-shadow: 0 1px 3px var(--sombra); transition: transform .15s ease, box-shadow .15s ease, background-color .25s ease; }
    .opcion:hover { transform: translateY(-1px); box-shadow: 0 4px 12px var(--sombra); }
    .tono { display: flex; justify-content: space-between; font-size: 10.5px; font-weight: 800; color: var(--c); text-transform: uppercase; }
    .tono span:last-child { color: var(--tenue); font-weight: 400; text-transform: none; }
    textarea { width: 100%; box-sizing: border-box; margin: 7px 0; border: 1px solid var(--borde); border-radius: 8px; resize: none; outline: none;
      background: var(--campo); font: inherit; font-size: 12.5px; color: var(--texto); line-height: 1.45; padding: 8px 9px;
      transition: border-color .15s ease, background-color .15s ease; }
    textarea:focus { border-color: var(--c); background: var(--campo-foco); }
    .fuente { font-size: 10px; color: var(--suave); margin-bottom: 7px; }
    .fila { display: flex; gap: 7px; }
    button { font: 700 12.5px Verdana, system-ui, sans-serif; border-radius: 9px; padding: 7px 14px; cursor: pointer;
      background: var(--boton); color: var(--boton-t); border: 1px solid var(--boton-b);
      transition: background-color .15s ease, border-color .15s ease, transform .1s ease, opacity .15s ease, box-shadow .15s ease; }
    button:hover:not(:disabled) { background: var(--boton-h); }
    button:active:not(:disabled) { transform: scale(.97); }
    button:disabled { cursor: default; }
    button:focus-visible, textarea:focus-visible { outline: 2px solid #2875e8; outline-offset: 2px; }
    button.principal { flex: 1; background: var(--c); border-color: var(--c); color: #fff; }
    button.principal:hover:not(:disabled) { background: var(--c); filter: brightness(1.1); }
    button.principal.hecho { background: #0f9d77; border-color: #0f9d77; }
    button.cerrar { background: transparent; border: 0; color: var(--cab-x); font-size: 15px; padding: 4px 8px; }
    button.cerrar:hover:not(:disabled) { background: rgba(255,255,255,.12); color: var(--cab-t); }
    .abajo { display: flex; flex-direction: column; gap: 6px; padding: 8px 14px 12px; }
    .legal { font-size: 10.5px; color: var(--suave); }
    button.otras { position: relative; overflow: hidden; display: flex; align-items: center; justify-content: center; gap: 8px;
      color: var(--acento); background: var(--acento-fondo); border: 1px solid var(--acento-borde); padding: 10px; }
    button.otras:hover:not(:disabled) { background: var(--acento-fondo); border-color: var(--acento); box-shadow: 0 2px 10px var(--sombra); }
    button.otras svg { width: 16px; height: 16px; flex: none; transition: transform .45s cubic-bezier(.4,0,.2,1); }
    button.otras:hover:not(:disabled) svg { transform: rotate(180deg); }
    button.otras.ocupado { cursor: progress; }
    button.otras.ocupado svg { animation: gira .8s linear infinite; }
    button.otras.ocupado::after { content: ''; position: absolute; inset: 0; background: linear-gradient(100deg, transparent 20%, var(--acento-borde) 50%, transparent 80%);
      animation: brillo 1.3s ease-in-out infinite; opacity: .55; }
    button.otras span { position: relative; z-index: 1; }
    .panel.nuevo { animation: desliza .22s ease-out; }
    .entra .opcion, .entra .pregunta, .entra .nota { animation: aparece .24s ease-out backwards; }
    .entra .opcion:nth-child(3) { animation-delay: .06s; }
    .entra .opcion:nth-child(4) { animation-delay: .12s; }
    .pulso { animation: pulso 1.2s ease-in-out infinite; }
    @keyframes desliza { from { transform: translateX(24px); opacity: 0; } to { transform: none; opacity: 1; } }
    @keyframes aparece { from { transform: translateY(6px); opacity: 0; } to { transform: none; opacity: 1; } }
    @keyframes pulso { 50% { opacity: .45; } }
    @keyframes gira { to { transform: rotate(360deg); } }
    @keyframes brillo { from { transform: translateX(-100%); } to { transform: translateX(100%); } }
    @media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
    .burbuja { position: fixed; right: 14px; top: 70px; z-index: 2147483000; width: 40px; height: 40px; border-radius: 20px;
      background: var(--cab); color: var(--cab-t); border: 0; padding: 0; font-size: 12px; font-weight: 800; box-shadow: 0 2px 8px var(--sombra); }
    .burbuja:hover:not(:disabled) { background: var(--cab); transform: scale(1.08); }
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
    if (!app) return;
    app.style.transition = 'width .22s ease';
    app.style.width = ancho ? `calc(100% - ${ancho}px)` : '';
  }

  function quitar() {
    if (anfitrion) anfitrion.remove();
    anfitrion = null;
    raiz = null;
    version = -1;
    opciones = [];
    reservarEspacio(0);
  }

  // Tema: sigue el de WhatsApp Web (clase «dark» en la página); si no la hay, el del navegador/sistema.
  function temaOscuro() {
    const marcas = [document.documentElement, document.body].filter(Boolean);
    if (marcas.some((e) => e.classList.contains('dark'))) return true;
    if (marcas.some((e) => e.classList.contains('light'))) return false;
    return !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  }

  function aplicarTema() {
    if (!anfitrion) return;
    const valor = temaOscuro() ? 'oscuro' : 'claro';
    if (anfitrion.getAttribute('data-tema') !== valor) anfitrion.setAttribute('data-tema', valor);
  }

  let vigilaTema = false;
  function vigilarTema() {
    if (vigilaTema) return;
    vigilaTema = true;
    const observador = new MutationObserver(aplicarTema);
    [document.documentElement, document.body].filter(Boolean).forEach((e) => observador.observe(e, { attributes: true, attributeFilter: ['class'] }));
    if (window.matchMedia) window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', aplicarTema);
  }

  function icono() {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '2.2');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('aria-hidden', 'true');
    ['M21 12a9 9 0 0 1-15.5 6.2L3 16', 'M3 12a9 9 0 0 1 15.5-6.2L21 8', 'M21 3v5h-5', 'M3 21v-5h5'].forEach((d) => {
      const p = document.createElementNS(ns, 'path');
      p.setAttribute('d', d);
      svg.appendChild(p);
    });
    return svg;
  }

  function asegurar() {
    if (anfitrion && anfitrion.isConnected) { aplicarTema(); return; }
    anfitrion = document.createElement('div');
    anfitrion.id = 'fraseya-panel';
    aplicarTema();
    vigilarTema();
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

  function avisar(boton, mensaje, original) {
    boton.textContent = mensaje;
    boton.classList.add('hecho');
    clearTimeout(boton.fraseyaAviso);
    boton.fraseyaAviso = setTimeout(() => { boton.textContent = original; boton.classList.remove('hecho'); }, 1500);
  }

  function usar(texto, boton) {
    if (escribirEnChat(texto)) {
      avisar(boton, '✓ Escrita en el chat', 'Usar respuesta');
    } else {
      navigator.clipboard.writeText(texto).then(() => avisar(boton, 'Copiada: Ctrl+V', 'Usar respuesta'));
    }
  }

  let generando = false;

  function pedirOtras(boton) {
    if (generando) return;   // evita pedidos repetidos por doble clic
    generando = true;
    boton.disabled = true;
    boton.classList.add('ocupado');
    boton.querySelector('span').textContent = 'Generando…';
    setTimeout(() => { generando = false; }, 2500);
    const leidos = typeof window.__fraseyaReleer === 'function' ? window.__fraseyaReleer() : null;
    avisoLectura = leidos === 0 ? 'No pude leer los mensajes de este chat. Avise al administrador.' : '';
    if (leidos === 0) {
      generando = false;
      version = -1;
      consultarYa();
      return;
    }
    // Un momento para que los mensajes releídos lleguen antes que el pedido.
    setTimeout(() => {
      fetch(`${BASE}/accion`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ accion: 'generar', chat: nombreChat() }),
      }).then(() => consultarYa()).catch(() => { generando = false; });
    }, 300);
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

  // Nunca se nombra al contacto: el nombre del chat puede ser un apodo («Mamor», «Jefe»…).
  // Se quita {nombre} y se ordena la puntuación que queda: «Hola {nombre}, gracias» → «Hola, gracias».
  function sinNombre(texto) {
    return String(texto)
      .replace(/\s*\{nombre(?:_\d+)?\}/g, '')
      .replace(/\s+([,.!?;:])/g, '$1')
      .replace(/,\s*([.!?])/g, '$1')
      .replace(/([¡¿])\s+/g, '$1')
      .replace(/[ \t]{2,}/g, ' ')
      .trim();
  }

  function tarjeta(opcion, indice) {
    const caja = el('div', 'opcion');
    caja.style.setProperty('--c', COLORES[indice % COLORES.length]);
    const tono = el('div', 'tono');
    tono.append(el('span', '', opcion.tono), el('span', '', `✎ puede editar · Alt+${indice + 1}`));
    const original = sinNombre(opcion.texto);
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

  function pintar(estado, animar = true) {
    const primera = !anfitrion || !anfitrion.isConnected;
    asegurar();
    generando = false;
    raiz.textContent = '';
    opciones = [];
    raiz.appendChild(el('style', '', ESTILOS));
    if (plegado) {
      reservarEspacio(0);
      const burbuja = el('button', 'burbuja', 'FY');
      burbuja.title = 'Abrir el asistente de FraseYa';
      burbuja.addEventListener('click', () => { plegado = false; pintar(estado, false); });
      raiz.appendChild(burbuja);
      return;
    }
    reservarEspacio(ANCHO);
    const panel = el('div', 'panel');
    const cab = el('div', 'cab');
    const titulo = el('div', 'titulo', 'FraseYa');
    const cerrar = el('button', 'cerrar', '✕');
    cerrar.title = 'Ocultar el panel';
    cerrar.addEventListener('click', () => { plegado = true; pintar(estado, false); });
    cab.append(titulo, cerrar);
    if (primera) panel.classList.add('nuevo');
    const cuerpo = el('div', animar ? 'cuerpo entra' : 'cuerpo');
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
      cuerpo.appendChild(el('div', 'nota pulso', 'Preparando 3 respuestas…'));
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
    const otras = el('button', 'otras');
    const etiqueta = el('span', '', tarjetas.length ? 'Generar otras 3' : 'Generar ahora');
    otras.append(icono(), etiqueta);
    if (estado.estado === 'analizando' && mismoChat) {
      otras.classList.add('ocupado');
      otras.disabled = true;
      etiqueta.textContent = 'Generando…';
    }
    otras.addEventListener('click', () => pedirOtras(otras));
    abajo.append(otras, el('div', 'legal', 'Solo usa la información de su empresa. Usted revisa y envía.'));
    panel.appendChild(abajo);
    raiz.appendChild(panel);
    tarjetas.forEach((c) => alto(c.querySelector('textarea')));
  }

  // La app guarda solo el último resultado; el panel recuerda el de cada chat para mostrarlo al volver.
  const MAX_CHATS_RECORDADOS = 30;
  const VIGENCIA_RECUERDO_MS = 2 * 60 * 60 * 1000;
  const recuerdos = new Map();   // chat → { estado, hora }

  function recordar(estado) {
    if (estado.estado !== 'opciones' || !estado.chat) return;
    recuerdos.delete(estado.chat);
    recuerdos.set(estado.chat, { estado, hora: Date.now() });
    while (recuerdos.size > MAX_CHATS_RECORDADOS) recuerdos.delete(recuerdos.keys().next().value);
  }

  // Si el resultado de la app es de otro chat, se usa el recordado de este (si lo hay y es reciente).
  // Al cambiar de chat la app publica «listo» para el chat nuevo; eso no debe borrar lo recordado.
  // Un «listo» sin cambio de chat reciente significa que el agente ya respondió: se olvida.
  const VENTANA_CAMBIO_MS = 8000;
  let ultimoCambioChat = 0;

  function elegir(estado, chat) {
    const guardado = recuerdos.get(chat);
    const vigente = guardado && Date.now() - guardado.hora < VIGENCIA_RECUERDO_MS;
    if (estado.chat && estado.chat !== chat) return vigente ? guardado.estado : estado;
    if (estado.estado === 'opciones' || !vigente) return estado;
    if (estado.estado === 'listo') {
      if (Date.now() - ultimoCambioChat < VENTANA_CAMBIO_MS) return guardado.estado;
      recuerdos.delete(chat);
    }
    return estado;
  }

  // Consulta adaptativa: rápida con la pestaña a la vista, lenta si está oculta o FraseYa está cerrada.
  // Un fallo aislado no quita el panel (evita parpadeos); hacen falta varios seguidos.
  const CADA_OCULTA_MS = 5000;
  const CADA_SIN_APP_MS = 4000;
  const FALLOS_PARA_QUITAR = 3;
  let fallos = 0;
  let enCurso = false;
  let reloj = null;

  async function consultar() {
    if (enCurso) return;
    enCurso = true;
    clearTimeout(reloj);
    let siguiente = document.hidden ? CADA_OCULTA_MS : CADA_MS;
    try {
      const respuesta = await fetch(`${BASE}/panel`, { cache: 'no-store' });
      if (!respuesta.ok) throw new Error('sin acceso');
      const estado = await respuesta.json();
      fallos = 0;
      if (!estado || estado.estado === 'inactivo') {
        quitar();
        siguiente = CADA_SIN_APP_MS;
      } else {
        const chat = nombreChat();
        if (chat !== chatPintado) ultimoCambioChat = Date.now();
        recordar(estado);
        if (estado.version !== version || chat !== chatPintado || !anfitrion || !anfitrion.isConnected) {
          const cambioChat = chat !== chatPintado;
          version = estado.version;
          chatPintado = chat;
          // Al cambiar de chat no se vuelve a animar todo; solo con respuestas nuevas.
          const mostrado = elegir(estado, chat);
          pintar(mostrado, !cambioChat || mostrado.estado === 'opciones');
        }
      }
    } catch (_err) {
      fallos += 1;
      if (fallos >= FALLOS_PARA_QUITAR) quitar();   // FraseYa cerrada
      siguiente = fallos >= FALLOS_PARA_QUITAR ? CADA_SIN_APP_MS : CADA_MS;
    }
    enCurso = false;
    reloj = setTimeout(consultar, siguiente);
  }

  function consultarYa() {
    clearTimeout(reloj);
    reloj = setTimeout(consultar, 150);
  }

  document.addEventListener('visibilitychange', () => { if (!document.hidden) consultarYa(); });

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
