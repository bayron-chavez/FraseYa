"""Pantalla «Favoritas»: tres destacadas (Ctrl+1 a 3 en WhatsApp) y el resto debajo; se ordenan arrastrando."""
from PySide6.QtCore import QMimeData, QPoint, Qt, QTimer
from PySide6.QtGui import QDrag, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .qt_frases import icono_estrella
from .qt_moderacion import _texto
from .qt_paneles import QLabel, boton

_TARJETAS = 3
_TIPO = 'application/x-fraseya-favorita'
_LARGO_VISTA = 320


class _Movible(QFrame):
    """Tarjeta o fila de una favorita: se arrastra sobre otra para ocupar su lugar."""
    def __init__(self, posicion, frase, al_mover, al_abrir):
        super().__init__()
        self.posicion, self.frase = posicion, frase
        self._al_mover, self._al_abrir = al_mover, al_abrir
        self._inicio = None
        self.setAcceptDrops(True)
        self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, evento):
        if evento.button() == Qt.LeftButton:
            self._inicio = evento.position().toPoint()

    def mouseMoveEvent(self, evento):
        if self._inicio is None or not evento.buttons() & Qt.LeftButton:
            return
        if (evento.position().toPoint() - self._inicio).manhattanLength() < QApplication.startDragDistance():
            return
        datos = QMimeData()
        datos.setData(_TIPO, str(self.posicion).encode())
        arrastre = QDrag(self)
        arrastre.setMimeData(datos)
        arrastre.setPixmap(self.grab())
        arrastre.setHotSpot(QPoint(self._inicio))
        self._inicio = None
        arrastre.exec(Qt.MoveAction)

    def mouseDoubleClickEvent(self, _evento):
        self._al_abrir(self.frase)

    def dragEnterEvent(self, evento):
        if evento.mimeData().hasFormat(_TIPO):
            evento.acceptProposedAction()

    def dropEvent(self, evento):
        origen = int(bytes(evento.mimeData().data(_TIPO)))
        evento.acceptProposedAction()
        # Se repinta después: este widget desaparece al reordenar.
        QTimer.singleShot(0, lambda: self._al_mover(origen, self.posicion))


class PanelFavoritas(QWidget):
    def __init__(self, gestion, *, al_copiar, al_quitar, al_abrir, al_ir_a_frases, al_ordenar, parent=None):
        super().__init__(parent)
        self.gestion = gestion
        self._al_copiar, self._al_quitar, self._al_abrir = al_copiar, al_quitar, al_abrir
        self._al_ordenar = al_ordenar
        self.frases = []
        self.setFocusPolicy(Qt.StrongFocus)

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(12)
        titulo = QLabel('Favoritas')
        titulo.setObjectName('heading')
        raiz.addWidget(titulo)
        ayuda = QLabel('Las tres primeras son Ctrl+1, 2 y 3 en WhatsApp. Arrastra para cambiarlas.')
        ayuda.setObjectName('muted')
        raiz.addWidget(ayuda)

        self.contenedor = QScrollArea()
        self.contenedor.setWidgetResizable(True)
        self.contenedor.setFrameShape(QFrame.NoFrame)
        self.contenedor.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        raiz.addWidget(self.contenedor, 1)

        self.vacio = QFrame()
        self.vacio.setObjectName('panel')
        v = QVBoxLayout(self.vacio)
        v.addStretch(1)
        v.addWidget(_texto('Todavía no tienes favoritas', 'font-size:18px; font-weight:800; color:#0f172a;'), 0, Qt.AlignCenter)
        v.addWidget(_texto('En «Mis frases», abre una frase y pulsa «Favorita».', 'font-size:12px; color:#64748b;'), 0, Qt.AlignCenter)
        v.addSpacing(10)
        v.addWidget(boton('Ir a Mis frases', al_ir_a_frases, True), 0, Qt.AlignCenter)
        v.addStretch(1)
        raiz.addWidget(self.vacio, 1)

        for n in range(1, 10):
            atajo = QShortcut(QKeySequence(str(n)), self)
            atajo.setContext(Qt.WidgetWithChildrenShortcut)
            atajo.activated.connect(lambda i=n - 1: self.copiar_posicion(i))

    def pintar(self):
        self.frases = self.gestion.listar_favoritas()
        self.contenedor.setVisible(bool(self.frases))
        self.vacio.setVisible(not self.frases)
        cuerpo = QWidget()
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(12)

        tarjetas = QHBoxLayout()
        tarjetas.setSpacing(12)
        for posicion, f in enumerate(self.frases[:_TARJETAS]):
            tarjetas.addWidget(self._tarjeta(posicion, f), 1)
        for _ in range(_TARJETAS - len(self.frases[:_TARJETAS])):
            tarjetas.addStretch(1)
        capa.addLayout(tarjetas)

        if len(self.frases) > _TARJETAS:
            resto = QFrame()
            resto.setObjectName('panel')
            filas = QVBoxLayout(resto)
            filas.setContentsMargins(1, 12, 1, 8)
            filas.setSpacing(0)
            filas.addWidget(_texto('Otras favoritas', 'font-size:13px; font-weight:700; color:#0f172a; padding:0 14px 6px 14px;'))
            for posicion, f in enumerate(self.frases[_TARJETAS:], _TARJETAS):
                filas.addWidget(self._fila(posicion, f))
            capa.addWidget(resto)
        capa.addStretch(1)
        self.contenedor.setWidget(cuerpo)

    def copiar_posicion(self, posicion):
        if 0 <= posicion < len(self.frases):
            self._al_copiar(self.frases[posicion])

    def mover(self, origen, destino):
        """Lleva la favorita de la posición `origen` a `destino` y guarda el orden."""
        if origen == destino or not (0 <= origen < len(self.frases) and 0 <= destino < len(self.frases)):
            return
        orden = list(self.frases)
        orden.insert(destino, orden.pop(origen))
        self.gestion.ordenar_favoritas(orden)
        self._al_ordenar()
        self.pintar()

    def _quitar(self, f):
        boton_quitar = boton('', lambda *_: self._al_quitar(f), estilo='ghost')
        boton_quitar.setIcon(icono_estrella(True, 16))
        boton_quitar.setToolTip('Quitar de favoritas')
        return boton_quitar

    def _copiar(self, f, principal):
        b = boton('Copiar', lambda *_: self._al_copiar(f), principal, None if principal else 'ghost')
        b.setEnabled(f.get('estado_moderacion', 'aprobada') == 'aprobada')
        return b

    def _tarjeta(self, posicion, f):
        tarjeta = _Movible(posicion, f, self.mover, self._al_abrir)
        tarjeta.setObjectName('tarjeta_destacada')
        tarjeta.setStyleSheet('QFrame#tarjeta_destacada{background:#ffffff; border:1px solid #e2e8f0; border-radius:14px;}')
        col = QVBoxLayout(tarjeta)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(8)
        arriba = QHBoxLayout()
        arriba.addWidget(_texto(f'Ctrl {posicion + 1}', 'background:#0f2260; color:#ffffff; border-radius:7px;'
                                                        ' padding:3px 9px; font-size:11px; font-weight:700;'))
        arriba.addStretch()
        arriba.addWidget(self._quitar(f))
        col.addLayout(arriba)
        nombre = _texto(f['titulo'], 'font-size:13px; font-weight:700; color:#0f172a;')
        nombre.setWordWrap(True)
        nombre.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col.addWidget(nombre)
        texto = f['contenido']
        vista = _texto(texto if len(texto) <= _LARGO_VISTA else texto[:_LARGO_VISTA].rstrip() + '…',
                       'background:#d9fdd3; border-radius:10px; padding:10px; font-size:12px; color:#1e293b;')
        vista.setWordWrap(True)
        vista.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        vista.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        vista.setMinimumHeight(170)
        vista.setToolTip(texto[:1000])
        col.addWidget(vista, 1)
        col.addWidget(_texto(f['abreviatura'], 'font-size:11px; color:#64748b;'))
        col.addWidget(self._copiar(f, True))
        return tarjeta

    def _fila(self, posicion, f):
        fila = _Movible(posicion, f, self.mover, self._al_abrir)
        fila.setObjectName('fila_favorita')
        fila.setStyleSheet('QFrame#fila_favorita{background:transparent; border:0; border-top:1px solid #eef1f6;}')
        h = QHBoxLayout(fila)
        h.setContentsMargins(14, 9, 14, 9)
        h.setSpacing(12)
        h.addWidget(_texto('⠿', 'font-size:18px; color:#94a3b8;'))
        nombre = _texto(f['titulo'], 'font-size:12px; font-weight:700; color:#0f172a;')
        nombre.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h.addWidget(nombre, 1)
        h.addWidget(_texto(f['abreviatura'], 'font-size:11px; color:#64748b;'))
        h.addWidget(self._copiar(f, False))
        h.addWidget(self._quitar(f))
        return fila
