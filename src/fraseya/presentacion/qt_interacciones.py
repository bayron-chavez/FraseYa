"""Pantalla «Interacciones» (solo administradores): conversaciones recientes y su chat completo."""
from datetime import datetime, timedelta, timezone

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel as _EtiquetaQt, QLineEdit, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from .qt_moderacion import _fecha, _texto, hace
from .qt_paneles import QLabel, boton

_PERIODOS = (('Hoy', 0), ('Últimos 7 días', 7), ('Todo', None))
_FICHA = (('usuario', 'Atendido por'), ('horario', 'Horario'), ('mensajes', 'Mensajes'), ('frases', 'Frases usadas'))


def _desde(dias):
    if dias is None:
        return None
    inicio = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    return (inicio - timedelta(days=dias)).astimezone(timezone.utc).isoformat()


def _hora(valor):
    f = _fecha(valor)
    return f.astimezone().strftime('%H:%M') if f else ''


def _dia(valor):
    f = _fecha(valor)
    if f is None:
        return ''
    dia = f.astimezone().date()
    hoy = datetime.now().astimezone().date()
    return 'Hoy' if dia == hoy else 'Ayer' if dia == hoy - timedelta(days=1) else dia.strftime('%d/%m/%Y')


class FilaConversacion(QFrame):
    def __init__(self, c, seleccionada, al_elegir):
        super().__init__()
        self.setObjectName('fila_conversacion')
        self.setCursor(Qt.PointingHandCursor)
        self._c, self._al_elegir = c, al_elegir
        fondo, borde = ('#eef4ff', '#2875e8') if seleccionada else ('#ffffff', 'transparent')
        self.setStyleSheet(f'QFrame#fila_conversacion{{background:{fondo}; border-bottom:1px solid #eef1f6; border-left:3px solid {borde};}}')
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 10, 14, 10)
        col.setSpacing(2)
        col.addWidget(self._linea(c.cliente, 'font-size:12px; font-weight:700; color:#0f172a;'))
        col.addWidget(self._linea(f'{c.autor_correo.split("@")[0]} · {hace(c.fin)}', 'font-size:11px; color:#64748b;'))

    @staticmethod
    def _linea(texto, css):
        e = _texto(texto, css)
        e.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        return e

    def mousePressEvent(self, evento):
        self._al_elegir(self._c)
        super().mousePressEvent(evento)


def _burbuja(m):
    usuario = m['rol'] == 'agente'
    fila = QHBoxLayout()
    b = QFrame()
    b.setObjectName('burbuja_chat')
    b.setStyleSheet('QFrame#burbuja_chat{background:%s; border:1px solid %s; border-radius:12px;}'
                    % (('#d9fdd3', '#c5ebbe') if usuario else ('#ffffff', '#e2e8f0')))
    capa = QVBoxLayout(b)
    capa.setContentsMargins(12, 8, 12, 6)
    capa.setSpacing(3)
    capa.addWidget(_texto('Usuario' if usuario else 'Cliente',
                          f'font-size:11px; font-weight:800; color:{"#15803d" if usuario else "#1d4ed8"};'))
    texto = _texto(m['texto'], 'font-size:12px; color:#1e293b;')
    texto.setWordWrap(True)
    texto.setTextInteractionFlags(Qt.TextSelectableByMouse)
    capa.addWidget(texto)
    pie = QHBoxLayout()
    if m.get('frase'):
        pie.addWidget(_texto('Frase ' + m['frase'], 'font-size:10px; font-weight:700; color:#1d4fb0; background:#e8f0fe; border-radius:7px; padding:1px 7px;'))
    pie.addStretch()
    pie.addWidget(_texto(_hora(m.get('enviado', '')), 'font-size:10px; color:#64748b;'))
    capa.addLayout(pie)
    b.setMaximumWidth(460)
    if usuario:
        fila.addStretch(1)
        fila.addWidget(b, 4)
    else:
        fila.addWidget(b, 4)
        fila.addStretch(1)
    return fila


class PanelInteracciones(QWidget):
    def __init__(self, consulta, *, trabajos, parent=None):
        super().__init__(parent)
        self.consulta = consulta
        self.trabajos = trabajos
        self._conversaciones = []
        self._mensajes = []
        self._actual = None
        self._ocupado = False
        self._silencioso = False
        self._activo = False
        self._dias = 90

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(12)
        cab = QHBoxLayout()
        titulos = QVBoxLayout()
        titulos.setSpacing(3)
        t = QLabel('Interacciones')
        t.setObjectName('heading')
        titulos.addWidget(t)
        self.estado_registro = QLabel('')
        self.estado_registro.setObjectName('muted')
        titulos.addWidget(self.estado_registro)
        cab.addLayout(titulos, 1)
        raiz.addLayout(cab)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(14)
        izq = QFrame()
        izq.setObjectName('panel')
        izq.setFixedWidth(290)
        il = QVBoxLayout(izq)
        il.setContentsMargins(0, 12, 0, 8)
        il.setSpacing(8)
        filtros = QVBoxLayout()
        filtros.setContentsMargins(14, 0, 14, 0)
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText('Buscar por usuario, cliente o texto…')
        self.busqueda.textChanged.connect(self._pintar_lista)
        filtros.addWidget(self.busqueda)
        combos = QVBoxLayout()
        self.filtro_usuario = QComboBox()
        self.filtro_usuario.addItem('Todos los usuarios', '')
        self.filtro_usuario.currentIndexChanged.connect(self._pintar_lista)
        self.periodo = QComboBox()
        for texto, dias in _PERIODOS:
            self.periodo.addItem(texto, dias)
        self.periodo.currentIndexChanged.connect(self.recargar)
        combos.addWidget(self.filtro_usuario)
        combos.addWidget(self.periodo)
        filtros.addLayout(combos)
        il.addLayout(filtros)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        il.addWidget(self._scroll, 1)
        cuerpo.addWidget(izq)

        der = QFrame()
        der.setObjectName('panel')
        dl = QVBoxLayout(der)
        dl.setContentsMargins(18, 14, 18, 14)
        dl.setSpacing(10)
        self.titulo_chat = _texto('', 'font-size:17px; font-weight:800; color:#0f172a;')
        self.titulo_chat.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        dl.addWidget(self.titulo_chat)
        self._chat = QScrollArea()
        self._chat.setObjectName('chat_interaccion')
        self._chat.setWidgetResizable(True)
        self._chat.setStyleSheet('QScrollArea#chat_interaccion{background:#eef2ec; border:1px solid #dbe4d8; border-radius:12px;}')
        self._chat.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        dl.addWidget(self._chat, 1)
        cuerpo.addWidget(der, 1)

        ficha = QFrame()
        ficha.setObjectName('panel')
        ficha.setFixedWidth(230)
        fl = QVBoxLayout(ficha)
        fl.setContentsMargins(16, 14, 16, 14)
        fl.setSpacing(3)
        fl.addWidget(_texto('Ficha', 'font-size:15px; font-weight:800; color:#0f172a;'))
        self.ficha = {}
        for clave, rotulo in _FICHA:
            fl.addSpacing(10)
            fl.addWidget(_texto(rotulo, 'font-size:11px; color:#64748b;'))
            valor = _texto('', 'font-size:12px; color:#0f172a;')
            valor.setWordWrap(True)
            fl.addWidget(valor)
            self.ficha[clave] = valor
        fl.addSpacing(14)
        self.btn_copiar = boton('Copiar chat', self._copiar, estilo='ghost')
        fl.addWidget(self.btn_copiar)
        fl.addStretch(1)
        cuerpo.addWidget(ficha)
        raiz.addLayout(cuerpo, 1)

        self._aviso = QLabel('')
        self._aviso.setObjectName('muted')
        self._aviso.setWordWrap(True)
        raiz.addWidget(self._aviso)
        self._pintar_lista()
        self._pintar_chat()

    # ── carga ────────────────────────────────────────────────
    def recargar(self, *_, silencioso=False):
        """Con `silencioso` (recarga automática) no muestra «Cargando…» ni repinta si nada cambió."""
        if self._ocupado:
            return
        self._ocupado = True
        self._silencioso = silencioso
        if not silencioso:
            self._aviso.setText('Cargando…')
        desde = _desde(self.periodo.currentData())

        def operacion():
            return self.consulta.estado(), self.consulta.conversaciones(desde)

        self.trabajos.ejecutar(operacion, self._cargadas)

    def _cargadas(self, resultado, error):
        self._ocupado = False
        silencioso, self._silencioso = self._silencioso, False
        if error is not None:
            if not silencioso:
                self._aviso.setText(str(error))
            return
        (activo, dias), conversaciones = resultado
        if silencioso and (activo, dias) == (self._activo, self._dias) and conversaciones == self._conversaciones:
            return
        (self._activo, self._dias), self._conversaciones = (activo, dias), conversaciones
        self._aviso.setText('')
        self._pintar_estado()
        usuario = self.filtro_usuario.currentData()
        self.filtro_usuario.blockSignals(True)
        self.filtro_usuario.clear()
        self.filtro_usuario.addItem('Todos los usuarios', '')
        for autor, correo in sorted({(c.autor, c.autor_correo) for c in self._conversaciones}, key=lambda x: x[1]):
            self.filtro_usuario.addItem(correo.split('@')[0], autor)
        self.filtro_usuario.setCurrentIndex(max(self.filtro_usuario.findData(usuario), 0))
        self.filtro_usuario.blockSignals(False)
        clave = (self._actual.autor, self._actual.chat_clave) if self._actual else None
        visibles = self._visibles()
        elegida = next((c for c in visibles if (c.autor, c.chat_clave) == clave), visibles[0] if visibles else None)
        self._elegir(elegida)

    def _pintar_estado(self):
        self.estado_registro.setText(f'● Registro siempre activo · los mensajes se borran a los {self._dias} días' if self._activo
                                     else 'Falta aplicar la migración 011 para que el registro quede activo')

    # ── lista y chat ─────────────────────────────────────────
    def _visibles(self):
        texto = self.busqueda.text().strip().casefold()
        usuario = self.filtro_usuario.currentData()
        return [c for c in self._conversaciones
                if (not usuario or c.autor == usuario)
                and (not texto or texto in f'{c.autor_correo} {c.cliente} {c.ultimo}'.casefold())]

    def _pintar_lista(self, *_):
        cuerpo = QWidget()
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        visibles = self._visibles()
        for c in visibles:
            sel = self._actual is not None and (c.autor, c.chat_clave) == (self._actual.autor, self._actual.chat_clave)
            capa.addWidget(FilaConversacion(c, sel, self._elegir))
        if not visibles:
            vacio = _texto('Todavía no hay conversaciones.' if not self._conversaciones else 'Ninguna coincide con la búsqueda.',
                           'color:#64748b; padding:24px;')
            vacio.setWordWrap(True)
            capa.addWidget(vacio)
        capa.addStretch(1)
        self._scroll.setWidget(cuerpo)

    def _elegir(self, c):
        self._actual = c
        self._mensajes = []
        self._pintar_lista()
        self._pintar_chat()
        if c is None:
            return

        def cargados(mensajes, error):
            if self._actual is not c:
                return
            if error is not None:
                self._aviso.setText(str(error))
                return
            self._mensajes = mensajes or []
            self._pintar_chat()

        self.trabajos.ejecutar(lambda: self.consulta.mensajes(c.autor, c.chat_clave), cargados)

    def _pintar_chat(self):
        c = self._actual
        self.btn_copiar.setEnabled(bool(self._mensajes))
        self.titulo_chat.setText(c.cliente if c else 'Ninguna conversación seleccionada')
        self._pintar_ficha()
        cuerpo = QWidget()
        cuerpo.setObjectName('cuerpo_chat')
        cuerpo.setStyleSheet('QWidget#cuerpo_chat{background:#eef2ec;}')
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(16, 12, 16, 12)
        capa.setSpacing(8)
        dia = None
        for m in self._mensajes:
            if _dia(m.get('enviado', '')) != dia:
                dia = _dia(m.get('enviado', ''))
                capa.addWidget(_texto(dia, 'font-size:11px; font-weight:700; color:#475569; background:#ffffff; border-radius:9px; padding:2px 12px;'), 0, Qt.AlignCenter)
            capa.addLayout(_burbuja(m))
        capa.addStretch(1)
        self._chat.setWidget(cuerpo)

    def _pintar_ficha(self):
        c = self._actual
        datos = dict.fromkeys((clave for clave, _ in _FICHA), '—')
        if c is not None:
            datos['usuario'] = c.autor_correo.split('@')[0]
            datos['horario'] = f'{_dia(c.inicio)} · {_hora(c.inicio)} a {_hora(c.fin)}'
            if self._mensajes:
                usuario = sum(m['rol'] == 'agente' for m in self._mensajes)
                datos['mensajes'] = f'{len(self._mensajes) - usuario} del cliente · {usuario} del usuario'
            else:
                datos['mensajes'] = str(c.mensajes)
            nombres = dict.fromkeys(m['frase'] for m in self._mensajes if m.get('frase'))
            datos['frases'] = ', '.join(nombres) or (str(c.frases) if c.frases else 'Ninguna')
        for clave, valor in datos.items():
            self.ficha[clave].setText(valor)

    def _copiar(self):
        lineas = [f'[{_dia(m.get("enviado", ""))} {_hora(m.get("enviado", ""))}] '
                  f'{"Usuario" if m["rol"] == "agente" else "Cliente"}: {m["texto"]}' for m in self._mensajes]
        QApplication.clipboard().setText('\n'.join(lineas))
        self._aviso.setText('Conversación copiada al portapapeles.')
