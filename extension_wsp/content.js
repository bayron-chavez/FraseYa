/* FraseYa · Lector WhatsApp Web (solo lectura de contexto en memoria).
 * - Observa burbujas div.message-in (cliente) y div.message-out (agente) dentro de #main.
 * - Extrae texto plano con innerText (nunca HTML ni campos de escritura).
 * - Agrupa ráfagas cortas (debounce 800 ms) y evita duplicados.
 * - Envía solo a http://127.0.0.1:47821/mensaje y falla en silencio si FraseYa está cerrado.
 * - La extensión no guarda nada ni envía mensajes. FraseYa solo conserva las conversaciones si un
 *   administrador activó el registro de interacciones; en caso contrario las descarta.
 */
(() => {
  'use strict';

  const ENDPOINT = 'http://127.0.0.1:47821/mensaje';
  const ENDPOINT_REGISTRO = 'http://127.0.0.1:47821/registro';
  const MAX_CUERPO_REGISTRO = 6000;
  const MAX_LARGO_REGISTRO = 1800;
  const DEBOUNCE_MS = 800;
  const MAX_LARGO = 4000;
  const MAX_TURNOS_HISTORIAL = 6;
  const MAX_LARGO_TURNO_HISTORIAL = 800;
  const MAX_CLAVES_VISTAS = 300;

  const nodosVistos = new WeakSet();
  const clavesVistas = [];
  const conjuntoClaves = new Set();

  let panelActual = null;
  let observadorPanel = null;
  let temporizador = null;
  let colaMensajes = [];
  let ultimoMeta = { chat: '', remitente: '' };

  function limpiarTexto(valor) {
    if (typeof valor !== 'string') return '';
    return valor
      .split(/\r?\n/)
      .map((linea) => linea.trim())
      .filter(Boolean)
      .join('\n')
      .trim();
  }

  function registrarClave(clave) {
    if (!clave || conjuntoClaves.has(clave)) return false;
    conjuntoClaves.add(clave);
    clavesVistas.push(clave);
    if (clavesVistas.length > MAX_CLAVES_VISTAS) {
      const antigua = clavesVistas.shift();
      conjuntoClaves.delete(antigua);
    }
    return true;
  }

  function obtenerNombreChat() {
    const selectores = [
      '#main header [data-testid="conversation-info-header-chat-title"]',
      '#main header span[dir="auto"][title]',
      '#main header span[title]',
    ];
    for (const sel of selectores) {
      const el = document.querySelector(sel);
      if (el) {
        const txt = limpiarTexto(el.innerText || el.getAttribute('title') || '');
        if (txt) return txt.slice(0, 200);
      }
    }
    return '';
  }

  function extraerRemitente(nodoMensaje, chat) {
    const pre = nodoMensaje.querySelector('[data-pre-plain-text]');
    const attr = pre ? pre.getAttribute('data-pre-plain-text') || '' : '';
    const coincidencia = attr.match(/\]\s*([^:]+):\s*$/);
    if (coincidencia && coincidencia[1]) {
      return limpiarTexto(coincidencia[1]).slice(0, 200);
    }
    const autor = nodoMensaje.querySelector('[data-testid="author"], span[dir="auto"]._ahxt');
    if (autor && autor.innerText) {
      const txt = limpiarTexto(autor.innerText);
      if (txt) return txt.slice(0, 200);
    }
    return chat;
  }

  function extraerTextoPlano(nodoMensaje) {
    // Selectores estables para el cuerpo textual de la burbuja.
    const bloques = nodoMensaje.querySelectorAll(
      '[data-testid="msg-container"] span.selectable-text, .copyable-text span.selectable-text, span.selectable-text, [data-testid="selectable-text"]'
    );
    if (bloques.length > 0) {
      const partes = [];
      for (const bloque of bloques) {
        if (bloque.closest('[data-testid="quoted-message"]')) continue;
        const txt = limpiarTexto(bloque.innerText || '');
        if (txt && !partes.includes(txt)) {
          partes.push(txt);
        }
      }
      const unido = partes.join('\n').trim();
      if (unido) return unido.slice(0, MAX_LARGO);
    }

    for (const bloque of nodoMensaje.querySelectorAll(SELECTOR_TEXTO)) {
      const txt = limpiarTexto(bloque.innerText || '');
      if (txt && !/^\d{1,2}:\d{2}/.test(txt)) return txt.slice(0, MAX_LARGO);
    }

    const contenedor = nodoMensaje.querySelector('.copyable-text');
    if (contenedor && contenedor.innerText) {
      return limpiarTexto(contenedor.innerText).slice(0, MAX_LARGO);
    }
    return '';
  }

  // WhatsApp cambia su página a menudo: se reconoce una burbuja por su clase o, si ya no existe,
  // por el identificador del mensaje («true_…» es enviado, «false_…» es recibido).
  const SELECTOR_BURBUJA = 'div.message-in, div.message-out, [data-id^="true_"], [data-id^="false_"]';

  const SELECTOR_TEXTO = 'span.selectable-text, [data-testid="selectable-text"], span[dir="ltr"], span[dir="auto"]';

  function rolDeNodo(el) {
    if (!(el instanceof HTMLElement)) return null;
    if (el.dataset.fraseyaRol) return el.dataset.fraseyaRol;
    if (el.matches('div.message-out')) return 'agente';
    if (el.matches('div.message-in') && !el.closest('div.message-out')) return 'cliente';
    const id = el.getAttribute('data-id') || '';
    // Si dentro ya hay una burbuja con clase, se usa esa y no su contenedor.
    if (!/^(true|false)_/.test(id) || el.closest('div.message-in, div.message-out')
        || el.querySelector('div.message-in, div.message-out')) return null;
    return id.startsWith('true_') ? 'agente' : 'cliente';
  }

  // Burbujas del chat, en orden. Si WhatsApp no marca quién escribió, se decide por la posición:
  // lo recibido está a la izquierda y lo enviado a la derecha.
  function listarBurbujas(panel) {
    const marcadas = Array.from(panel.querySelectorAll(SELECTOR_BURBUJA)).filter((e) => rolDeNodo(e));
    if (marcadas.length) return marcadas;
    let candidatas = panel.querySelectorAll('[data-pre-plain-text]');
    if (!candidatas.length) candidatas = panel.querySelectorAll('[data-testid="msg-container"]');
    if (!candidatas.length) candidatas = panel.querySelectorAll('[role="row"]');
    const marco = panel.getBoundingClientRect();
    const centro = marco.left + marco.width / 2;
    const lista = [];
    for (const nodo of candidatas) {
      if (!nodo.dataset.fraseyaRol) {
        const texto = nodo.querySelector(SELECTOR_TEXTO);
        if (!texto) continue;
        const caja = texto.getBoundingClientRect();
        if (!caja.width) continue;
        nodo.dataset.fraseyaRol = caja.left + caja.width / 2 > centro ? 'agente' : 'cliente';
      }
      lista.push(nodo);
    }
    return lista;
  }

  function claveDeMensaje(nodoMensaje, chat, texto, rol) {
    const contenedorId = nodoMensaje.closest('[data-id]') || nodoMensaje.querySelector('[data-id]');
    const dataId = contenedorId ? contenedorId.getAttribute('data-id') : '';
    if (dataId) return `id:${dataId}`;
    const reloj = (nodoMensaje.innerText || '').match(/\d{1,2}:\d{2}(?!.*\d{1,2}:\d{2})/s);
    return `txt:${rol}:${chat.toLowerCase()}:${reloj ? reloj[0] : ''}:${texto.toLowerCase()}`;
  }

  function buscarMensajesEn(raiz) {
    const encontrados = [];
    if (!(raiz instanceof HTMLElement)) return encontrados;
    const rolRaiz = rolDeNodo(raiz);
    if (rolRaiz) {
      encontrados.push({ nodo: raiz, rol: rolRaiz });
      return encontrados;
    }
    const hijos = raiz.querySelectorAll(SELECTOR_BURBUJA);
    for (const hijo of hijos) {
      const rol = rolDeNodo(hijo);
      if (rol) {
        encontrados.push({ nodo: hijo, rol });
      }
    }
    return encontrados;
  }

  function registroDe(nodoMensaje, rol, texto) {
    const contenedorId = nodoMensaje.closest('[data-id]') || nodoMensaje.querySelector('[data-id]');
    const pre = nodoMensaje.querySelector('[data-pre-plain-text]');
    const hora = pre ? (pre.getAttribute('data-pre-plain-text') || '').match(/^\[([^\]]+)\]/) : null;
    const reloj = (nodoMensaje.innerText || '').match(/\d{1,2}:\d{2}(?!.*\d{1,2}:\d{2})/s);
    const id = contenedorId ? contenedorId.getAttribute('data-id') || '' : '';
    return {
      rol,
      texto: texto.slice(0, MAX_LARGO_REGISTRO),
      id: /^(true|false)_/.test(id) ? id : '',   // un contenedor de todo el chat no identifica un mensaje
      hora: hora ? hora[1] : (reloj ? reloj[0] : ''),
    };
  }

  // Si el cliente vuelve a escribir tras una pausa larga (o al día siguiente), la conversación anterior
  // ya terminó: se conserva solo lo posterior a esa pausa para no mezclarla con el mensaje nuevo.
  const PAUSA_NUEVA_CONVERSACION_MIN = 15;
  // Un saludo tras una pausa más corta también abre conversación nueva.
  const PAUSA_TRAS_SALUDO_MIN = 5;
  const SALUDO = /^\s*[¡!]*(h+o+l+[aá]+s*|buen[oa]s?|wen[oa]s?|ola+|hey|holi+)(?=[\s!.,¡?]|$)[^\n]{0,30}$/i;

  function parsearHora(hora) {
    const reloj = /(\d{1,2}):(\d{2})/.exec(hora || '');
    if (!reloj) return null;
    const dia = /(\d{1,4}[\/.-]\d{1,2}[\/.-]\d{1,4})/.exec(hora);
    return { minutos: Number(reloj[1]) * 60 + Number(reloj[2]), dia: dia ? dia[1] : '' };
  }

  // `items`: lista en orden con la propiedad `hora`. Devuelve la cola posterior a la última pausa larga.
  function recortarPorPausa(items) {
    let inicio = 0;
    for (let i = items.length - 1; i > 0; i -= 1) {
      const antes = parsearHora(items[i - 1].hora);
      const ahora = parsearHora(items[i].hora);
      if (!antes || !ahora) continue;
      const otroDia = antes.dia && ahora.dia && antes.dia !== ahora.dia;
      const diferencia = ahora.minutos - antes.minutos;
      const saludo = items[i].rol === 'cliente' && SALUDO.test(items[i].texto || '');
      const limite = saludo ? PAUSA_TRAS_SALUDO_MIN : PAUSA_NUEVA_CONVERSACION_MIN;
      if (otroDia || diferencia < 0 || diferencia > limite) {
        inicio = i;
        break;
      }
    }
    return items.slice(inicio);
  }

  function enviarRegistro(chat, mensajes) {
    if (!chat || mensajes.length === 0) return;
    const codificador = new TextEncoder();
    let lote = [];
    const despachar = () => {
      if (lote.length) enviarPayload({ chat, mensajes: lote }, ENDPOINT_REGISTRO);
      lote = [];
    };
    for (const mensaje of mensajes) {
      const tamano = codificador.encode(JSON.stringify({ chat, mensajes: lote.concat(mensaje) })).length;
      if (tamano > MAX_CUERPO_REGISTRO || lote.length >= 40) despachar();
      lote.push(mensaje);
    }
    despachar();
  }

  function enviarPayload(payload, destino = ENDPOINT) {
    try {
      fetch(destino, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }).catch(() => {
        // Silencio total si FraseYa no está abierto o el puente está pausado.
      });
    } catch (_err) {
      // Sin ruido en consola.
    }
  }

  function compactarTurnos(lista) {
    const turnos = [];
    for (const item of lista) {
      if (!item || !item.texto) continue;
      const rol = item.rol === 'agente' ? 'agente' : 'cliente';
      const txt = item.texto.slice(0, MAX_LARGO_TURNO_HISTORIAL).trim();
      if (!txt) continue;
      const ultimo = turnos[turnos.length - 1];
      if (ultimo && ultimo.rol === rol) {
        if (!ultimo.texto.includes(txt)) {
          ultimo.texto = `${ultimo.texto}\n${txt}`.slice(-MAX_LARGO_TURNO_HISTORIAL).trim();
        }
      } else {
        turnos.push({ rol, texto: txt });
      }
    }
    return turnos.slice(-MAX_TURNOS_HISTORIAL);
  }

  function enviarCola() {
    temporizador = null;
    if (colaMensajes.length === 0) return;

    const turnos = compactarTurnos(colaMensajes);
    const { chat, remitente } = ultimoMeta;
    colaMensajes = [];
    if (turnos.length === 0) return;

    const ultimo = turnos[turnos.length - 1];
    const texto = ultimo.texto.slice(-MAX_LARGO).trim();
    if (!texto) return;

    const payload = { texto, chat, remitente, rol: ultimo.rol };
    if (turnos.length > 1) {
      payload.turnos = turnos;
    }
    enviarPayload(payload);
  }

  function encolarMensaje(nodoMensaje, rol) {
    if (nodosVistos.has(nodoMensaje)) return;

    const texto = extraerTextoPlano(nodoMensaje);
    if (!texto) return;          // WhatsApp puede rellenar el texto después: se revisa otra vez
    nodosVistos.add(nodoMensaje);

    const chat = obtenerNombreChat();
    const clave = claveDeMensaje(nodoMensaje, chat, texto, rol);
    if (!registrarClave(clave)) return;

    const remitente = rol === 'cliente' ? extraerRemitente(nodoMensaje, chat) : chat;
    enviarRegistro(chat, [registroDe(nodoMensaje, rol, texto)]);
    const ultimo = colaMensajes[colaMensajes.length - 1];
    if (!ultimo || ultimo.rol !== rol || ultimo.texto !== texto) {
      colaMensajes.push({ rol, texto });
    }
    ultimoMeta = { chat, remitente };

    if (temporizador !== null) {
      clearTimeout(temporizador);
    }
    temporizador = setTimeout(enviarCola, DEBOUNCE_MS);
  }

  function marcarHistorialExistente(panel) {
    const burbujas = listarBurbujas(panel);
    if (burbujas.length === 0) return;

    const chat = obtenerNombreChat();
    const historialValido = [];
    const paraRegistro = [];
    let ultimoRemitenteCliente = chat;

    for (let i = 0; i < burbujas.length; i += 1) {
      const burbuja = burbujas[i];
      const rol = rolDeNodo(burbuja);
      if (!rol) continue;
      nodosVistos.add(burbuja);
      const txt = extraerTextoPlano(burbuja);
      if (!txt) continue;
      registrarClave(claveDeMensaje(burbuja, chat, txt, rol));
      const registro = registroDe(burbuja, rol, txt);
      historialValido.push({ rol, texto: txt, hora: registro.hora });
      paraRegistro.push(registro);
      if (rol === 'cliente') {
        ultimoRemitenteCliente = extraerRemitente(burbuja, chat);
      }
    }

    enviarRegistro(chat, paraRegistro.slice(-30));

    const recientes = compactarTurnos(recortarPorPausa(historialValido).slice(-MAX_TURNOS_HISTORIAL));
    if (recientes.length === 0) return;
    const tieneCliente = recientes.some((t) => t.rol === 'cliente');
    if (!tieneCliente) return;

    const ultimo = recientes[recientes.length - 1];
    enviarPayload({
      texto: ultimo.texto.slice(-MAX_LARGO),
      chat,
      remitente: ultimoRemitenteCliente,
      rol: ultimo.rol,
      turnos: recientes,
    });
  }

  function esRecienteAlFinal(panel, nodoMensaje) {
    // Evita disparar sugerencias al hacer scroll hacia arriba cargando historial antiguo.
    const burbujas = listarBurbujas(panel);
    if (burbujas.length === 0) return true;
    const ventanaReciente = Math.max(0, burbujas.length - 5);
    for (let i = ventanaReciente; i < burbujas.length; i += 1) {
      if (burbujas[i] === nodoMensaje) return true;
    }
    return false;
  }

  function conectarPanel(panel) {
    if (panel === panelActual) return;
    if (temporizador !== null) {
      clearTimeout(temporizador);
      temporizador = null;
    }
    colaMensajes = [];
    if (observadorPanel) {
      observadorPanel.disconnect();
      observadorPanel = null;
    }
    panelActual = panel;
    if (!panel) return;

    marcarHistorialExistente(panel);

    observadorPanel = new MutationObserver((mutaciones) => {
      for (const mutacion of mutaciones) {
        for (const nodo of mutacion.addedNodes) {
          const mensajes = buscarMensajesEn(nodo);
          for (const { nodo: mensaje, rol } of mensajes) {
            if (esRecienteAlFinal(panel, mensaje)) {
              encolarMensaje(mensaje, rol);
            } else {
              nodosVistos.add(mensaje);
            }
          }
        }
      }
    });

    observadorPanel.observe(panel, { childList: true, subtree: true });
  }

  // El panel lateral pide releer lo visible (botón «Generar ahora»). Devuelve cuántos mensajes leyó.
  window.__fraseyaReleer = () => {
    const panel = localizarPanelMensajes();
    if (!panel) return 0;
    const turnos = [];
    const registros = [];
    for (const burbuja of listarBurbujas(panel)) {
      const rol = rolDeNodo(burbuja);
      const texto = rol ? extraerTextoPlano(burbuja) : '';
      if (texto) {
        const registro = registroDe(burbuja, rol, texto);
        turnos.push({ rol, texto, hora: registro.hora });
        registros.push(registro);
      }
    }
    enviarRegistro(obtenerNombreChat(), registros.slice(-30));   // la app descarta los repetidos
    const recientes = compactarTurnos(recortarPorPausa(turnos).slice(-MAX_TURNOS_HISTORIAL));
    if (recientes.length) {
      const ultimo = recientes[recientes.length - 1];
      const chat = obtenerNombreChat();
      enviarPayload({ texto: ultimo.texto.slice(-MAX_LARGO), chat, remitente: chat, rol: ultimo.rol, turnos: recientes });
    }
    return turnos.length;
  };

  // Red de seguridad: cada 1,5 s mira el último mensaje visible y, si cambió, envía la conversación
  // igual que «Generar ahora». No depende de cómo WhatsApp agregue o identifique las burbujas.
  let ultimaFirma = '';

  function revisarUltimo() {
    if (document.hidden || !panelActual || !panelActual.isConnected) return;
    // Solo se examina desde el final hasta hallar una burbuja con texto (no todo el chat).
    const burbujas = listarBurbujas(panelActual);
    let ultima = null;
    for (let i = burbujas.length - 1; i >= 0; i -= 1) {
      if (extraerTextoPlano(burbujas[i])) { ultima = burbujas[i]; break; }
    }
    if (!ultima) return;
    // El texto completo de la burbuja incluye la hora: dos «Hola» distintos no se confunden.
    const firma = `${obtenerNombreChat()}|${rolDeNodo(ultima)}|${(ultima.innerText || '').trim()}`;
    if (firma === ultimaFirma) return;
    ultimaFirma = firma;
    window.__fraseyaReleer();
  }

  // Estructura de la página para poder corregir la lectura: solo cantidades y nombres técnicos,
  // nunca el texto de los mensajes, nombres ni números.
  window.__fraseyaDiagnostico = () => {
    const main = document.querySelector('#main');
    if (!main) return 'sin #main';
    const contar = (sel) => main.querySelectorAll(sel).length;
    const nombres = new Set();
    main.querySelectorAll('[data-testid]').forEach((e) => nombres.add(e.getAttribute('data-testid').replace(/\d+/g, 'N').slice(0, 40)));
    const fila = main.querySelector('[role="row"]');
    const forma = (e, nivel) => (!e || nivel > 6) ? '' : e.tagName.toLowerCase()
      + Array.from(e.attributes).map((a) => ` ${a.name}`).join('')
      + (e.children.length ? ` [${Array.from(e.children).slice(0, 3).map((h) => forma(h, nivel + 1)).join(', ')}]` : '');
    return JSON.stringify({
      entrante: contar('div.message-in'), saliente: contar('div.message-out'), dataId: contar('[data-id]'),
      prePlain: contar('[data-pre-plain-text]'), filas: contar('[role="row"]'), contenedor: contar('[data-testid="msg-container"]'),
      seleccionable: contar('span.selectable-text'), testids: Array.from(nombres).slice(0, 60), forma: forma(fila, 0).slice(0, 1500),
    });
  };

  // El panel lateral usa el mismo nombre de chat que se envía a la app.
  window.__fraseyaNombreChat = () => obtenerNombreChat();

  function localizarPanelMensajes() {
    const main = document.querySelector('#main');
    if (!main) return null;
    return main;
  }

  function iniciar() {
    const actualizarPanel = () => {
      const panel = localizarPanelMensajes();
      if (panel !== panelActual) {
        conectarPanel(panel);
      }
    };

    actualizarPanel();

    const raiz = document.body || document.documentElement;
    if (!raiz) return;
    setInterval(() => { actualizarPanel(); revisarUltimo(); }, 1500);
    // WhatsApp muta la página sin parar: se agrupan los avisos en un cuadro de animación.
    let pendiente = false;
    const observadorNavegacion = new MutationObserver(() => {
      if (pendiente) return;
      pendiente = true;
      requestAnimationFrame(() => { pendiente = false; actualizarPanel(); });
    });
    observadorNavegacion.observe(raiz, { childList: true, subtree: true });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar, { once: true });
  } else {
    iniciar();
  }
})();
