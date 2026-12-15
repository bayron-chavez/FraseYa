"""Ventana del buscador rápido, sin barra de Windows: favoritas en tarjetas (Ctrl+1 a 3), filtro por categoría y lista."""
from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea,
    QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from fraseya.aplicacion.buscador import buscar as buscar_frases
from .qt_frases import estrella
from .qt_moderacion import _texto

_TARJETAS = 3
_CHIP = ('QPushButton{background:#ffffff; color:#334155; border:1px solid #dfe4ee; border-radius:13px;'
         ' padding:3px 14px; font-size:11px; min-height:18px;}'
         'QPushButton:checked{background:#2875e8; color:#ffffff; border-color:#2875e8;}')


class _Fila(QStyledItemDelegate):
    """Título a la izquierda y abreviatura a la derecha; las favoritas llevan estrella."""
    def sizeHint(self, opcion, indice):
        return QSize(0, 44)

    def paint(self, p, opcion, indice):
        f = indice.data(Qt.UserRole)
        r = opcion.rect
        p.save()
        if opcion.state & QStyle.State_Selected:
            p.fillRect(r, QColor('#eef4ff'))
            p.fillRect(QRect(r.left(), r.top(), 3, r.height()), QColor('#2875e8'))
        p.fillRect(QRect(r.left(), r.bottom(), r.width(), 1), QColor('#eef1f6'))
        interior = r.adjusted(14, 0, -14, 0)
        fuente = QFont(opcion.font)
        fuente.setPixelSize(12)
        p.setFont(fuente)
        ancho = p.fontMetrics().horizontalAdvance(f['abreviatura'])
        p.setPen(QColor('#64748b'))
        p.drawText(interior, Qt.AlignRight | Qt.AlignVCenter, f['abreviatura'])
        fuente.setPixelSize(13)
        fuente.setBold(True)
        p.setFont(fuente)
        if f.get('favorita'):
            p.drawPixmap(QRect(interior.left(), interior.top() + (interior.height() - 16) // 2, 16, 16), estrella(16))
            interior.setLeft(interior.left() + 24)
        p.setPen(QColor('#0f172a'))
        titulo = p.fontMetrics().elidedText(f['titulo'], Qt.ElideRight, interior.width() - ancho - 16)
        p.drawText(interior, Qt.AlignLeft | Qt.AlignVCenter, titulo)
        p.restore()


class _Tarjeta(QFrame):
    def __init__(self, numero, frase, al_elegir):
        super().__init__()
        self.setObjectName('tarjeta_favorita')
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(frase['contenido'][:300])
        self.frase, self._al_elegir = frase, al_elegir
        col = QVBoxLayout(self)
        col.setContentsMargins(10, 9, 10, 9)
        col.setSpacing(3)
        atajo = _texto(f'Ctrl {numero}', 'background:#0f2260; color:#ffffff; border-radius:6px; padding:1px 7px;'
                                         ' font-size:10px; font-weight:800;')
        col.addWidget(atajo, 0, Qt.AlignLeft)
        for texto, css in ((frase['titulo'], 'font-size:12px; font-weight:700; color:#0f172a;'),
                           (frase['abreviatura'], 'font-size:11px; color:#64748b;')):
            etiqueta = _texto(texto, css)
            etiqueta.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            etiqueta.setWordWrap(True)
            col.addWidget(etiqueta)
        self.marcar(False)

    def marcar(self, activa):
        fondo, borde = ('#eef4ff', '#2875e8') if activa else ('#ffffff', '#e2e8f0')
        self.setStyleSheet(f'QFrame#tarjeta_favorita{{background:{fondo}; border:1px solid {borde}; border-radius:10px;}}')

    def mousePressEvent(self, evento):
        self._al_elegir(self.frase)


class DialogoBuscador(QDialog):
    """Tras exec(), `elegida` es la frase que se debe insertar, o None."""
    def __init__(self, catalogo, favoritas, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Buscar e insertar frase')
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)     # esquinas redondeadas
        self.resize(600, 460)
        self._agarre = None
        self.catalogo = catalogo
        orden = {f['abreviatura']: i for i, f in enumerate(favoritas)}
        self._favoritas = sorted((f for f in catalogo if f.get('favorita')),
                                 key=lambda f: orden.get(f['abreviatura'], len(orden)))
        self.elegida = None
        self.categoria = None
        self.tarjetas = []
        self._posicion = 0

        exterior = QVBoxLayout(self)
        exterior.setContentsMargins(0, 0, 0, 0)
        marco = QFrame()
        marco.setObjectName('marco_buscador')
        marco.setStyleSheet('QFrame#marco_buscador{background:#f6f7fb; border:1px solid #cbd5e1; border-radius:14px;}')
        exterior.addWidget(marco)
        capa = QVBoxLayout(marco)
        capa.setContentsMargins(12, 0, 12, 12)
        capa.setSpacing(8)

        # El propio buscador hace de cabecera: se arrastra desde la lupa o los márgenes.
        cabecera = QHBoxLayout()
        cabecera.setContentsMargins(4, 12, 0, 0)
        cabecera.setSpacing(8)
        lupa = _texto('🔍', 'font-size:16px;')
        lupa.setCursor(Qt.SizeAllCursor)
        cabecera.addWidget(lupa)
        self.campo = QLineEdit()
        self.campo.setPlaceholderText('Buscar frase…')
        self.campo.setStyleSheet('QLineEdit{background:transparent; border:0; font-size:16px; padding:6px 0;}')
        self.campo.installEventFilter(self)
        cabecera.addWidget(self.campo, 1)
        self.btn_cerrar = QPushButton('Esc')
        self.btn_cerrar.setToolTip('Cerrar')
        self.btn_cerrar.setAutoDefault(False)
        self.btn_cerrar.setFocusPolicy(Qt.NoFocus)
        self.btn_cerrar.setCursor(Qt.PointingHandCursor)
        self.btn_cerrar.setStyleSheet('QPushButton{background:#ffffff; color:#64748b; border:1px solid #dfe4ee;'
                                      ' border-radius:6px; padding:2px 8px; font-size:11px; min-height:18px;}')
        self.btn_cerrar.clicked.connect(self.reject)
        cabecera.addWidget(self.btn_cerrar)
        capa.addLayout(cabecera)
        linea = QFrame()
        linea.setFixedHeight(1)
        linea.setStyleSheet('background:#e2e8f0; border:0;')
        capa.addWidget(linea)

        fila_chips = QWidget()
        chips = QHBoxLayout(fila_chips)
        chips.setContentsMargins(0, 0, 0, 0)
        chips.setSpacing(6)
        for nombre in [None] + sorted({f.get('categoria') or 'General' for f in catalogo}):
            chip = QPushButton(nombre or 'Todas')
            chip.setCheckable(True)
            chip.setAutoExclusive(True)
            chip.setChecked(nombre is None)
            chip.setAutoDefault(False)          # Enter inserta la frase, no pulsa un filtro
            chip.setFocusPolicy(Qt.NoFocus)
            chip.setStyleSheet(_CHIP)
            chip.clicked.connect(lambda *_, c=nombre: self._filtrar_categoria(c))
            chips.addWidget(chip)
        chips.addStretch(1)
        desplazamiento = QScrollArea()
        desplazamiento.setWidgetResizable(True)
        desplazamiento.setFrameShape(QFrame.NoFrame)
        desplazamiento.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        desplazamiento.setFixedHeight(38)
        desplazamiento.setWidget(fila_chips)
        capa.addWidget(desplazamiento)

        self.zona_tarjetas = QWidget()
        self._capa_tarjetas = QHBoxLayout(self.zona_tarjetas)
        self._capa_tarjetas.setContentsMargins(0, 0, 0, 0)
        self._capa_tarjetas.setSpacing(8)
        capa.addWidget(self.zona_tarjetas)

        self.lista = QListWidget()
        self.lista.setItemDelegate(_Fila(self.lista))
        self.lista.setFocusPolicy(Qt.NoFocus)
        self.lista.itemClicked.connect(lambda item: self._elegir(item.data(Qt.UserRole)))
        capa.addWidget(self.lista, 1)

        for n in range(1, _TARJETAS + 1):
            atajo = QShortcut(QKeySequence(f'Ctrl+{n}'), self)
            atajo.activated.connect(lambda i=n - 1: self.elegir_tarjeta(i))
        self.campo.textChanged.connect(self.filtrar)
        self.campo.returnPressed.connect(self._aceptar)
        self.filtrar()

    def mousePressEvent(self, evento):
        if evento.button() == Qt.LeftButton and evento.position().y() < 60:
            self._agarre = evento.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(evento)

    def mouseMoveEvent(self, evento):
        if self._agarre is not None and evento.buttons() & Qt.LeftButton:
            self.move(evento.globalPosition().toPoint() - self._agarre)
        super().mouseMoveEvent(evento)

    def mouseReleaseEvent(self, evento):
        self._agarre = None
        super().mouseReleaseEvent(evento)

    def _filtrar_categoria(self, categoria):
        self.categoria = categoria
        self.filtrar()

    def filtrar(self, *_):
        consulta = self.campo.text().strip()
        frases = buscar_frases(self.catalogo, self.campo.text())
        if self.categoria is not None:
            frases = [f for f in frases if (f.get('categoria') or 'General') == self.categoria]
        # Las tarjetas solo aparecen sin búsqueda: al escribir manda la coincidencia.
        visibles = {f['abreviatura'] for f in frases}
        destacadas = [] if consulta else [f for f in self._favoritas if f['abreviatura'] in visibles][:_TARJETAS]
        while self._capa_tarjetas.count():
            anterior = self._capa_tarjetas.takeAt(0).widget()
            if anterior is not None:
                anterior.hide()
                anterior.deleteLater()
        self.tarjetas = [_Tarjeta(n, f, self._elegir) for n, f in enumerate(destacadas, 1)]
        for tarjeta in self.tarjetas:
            self._capa_tarjetas.addWidget(tarjeta, 1)
        for _ in range(_TARJETAS - len(self.tarjetas) if self.tarjetas else 0):
            self._capa_tarjetas.addStretch(1)
        self.zona_tarjetas.setVisible(bool(self.tarjetas))

        en_tarjeta = {f['abreviatura'] for f in destacadas}
        self.lista.clear()
        for f in frases:
            if f['abreviatura'] in en_tarjeta:
                continue
            prefijo = '[★] ' if f.get('favorita') else ''
            item = QListWidgetItem(f"{prefijo}{f['titulo']} · {f['abreviatura']} · {f.get('categoria') or 'General'}")
            item.setData(Qt.UserRole, f)
            item.setToolTip(f['contenido'][:300])
            self.lista.addItem(item)
        self._posicion = 0
        self._marcar()

    def _marcar(self):
        """La selección recorre primero las tarjetas y después la lista."""
        for i, tarjeta in enumerate(self.tarjetas):
            tarjeta.marcar(i == self._posicion)
        fila = self._posicion - len(self.tarjetas)
        if 0 <= fila < self.lista.count():
            self.lista.setCurrentRow(fila)
            self.lista.scrollToItem(self.lista.item(fila))
        else:
            self.lista.setCurrentRow(-1)
            self.lista.clearSelection()

    def eventFilter(self, objeto, evento):
        if objeto is self.campo and evento.type() == QEvent.KeyPress and evento.key() in (Qt.Key_Up, Qt.Key_Down):
            total = len(self.tarjetas) + self.lista.count()
            if total:
                paso = 1 if evento.key() == Qt.Key_Down else -1
                self._posicion = min(max(self._posicion + paso, 0), total - 1)
                self._marcar()
            return True
        return super().eventFilter(objeto, evento)

    def elegir_tarjeta(self, indice):
        if 0 <= indice < len(self.tarjetas):
            self._elegir(self.tarjetas[indice].frase)

    def _aceptar(self):
        if self._posicion < len(self.tarjetas):
            self.elegir_tarjeta(self._posicion)
        elif self.lista.currentItem():
            self._elegir(self.lista.currentItem().data(Qt.UserRole))

    def _elegir(self, frase):
        self.elegida = frase
        self.accept()
