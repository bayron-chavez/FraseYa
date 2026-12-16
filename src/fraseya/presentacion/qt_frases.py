"""Piezas de «Mis frases»: columna de categorías y filas de la lista."""
from PySide6.QtCore import Qt, QByteArray, QEvent, QObject, QPointF, QRect, QRectF, QSize
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractScrollArea, QApplication, QComboBox, QLineEdit,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QScrollArea, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget

from fraseya.dominio.reglas import COLOR_DEFECTO
from .qt_paneles import EtiquetaSegura as QLabel

ALTO_FILA = 88

_ICONOS = {
    'estrella': '<path d="M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2 7.5 14 3 9.6l6.2-.9z"/>',
    'duplicar': '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a1 1 0 0 1 1-1h10"/>',
    'borrar': '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    'candado': '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
}


def _pixmap(nombre, color, relleno):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{relleno}" stroke="{color}" '
           f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{_ICONOS[nombre]}</svg>')
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    pintor = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode('ascii'))).render(pintor)
    pintor.end()
    return pixmap


def estrella(tam=16, llena=True):
    """Estrella dorada con volumen (degradado y borde ámbar) o solo contorno gris si no es favorita."""
    from math import cos, pi, sin
    escala = 3                                    # se dibuja grande y se reduce: bordes suaves
    lado = tam * escala
    imagen = QPixmap(lado, lado)
    imagen.fill(Qt.transparent)
    pintor = QPainter(imagen)
    pintor.setRenderHint(QPainter.Antialiasing)
    centro, exterior = lado / 2, lado * 0.46
    interior = exterior * 0.48
    puntos = [QPointF(centro + (exterior if i % 2 == 0 else interior) * cos(-pi / 2 + i * pi / 5),
                      centro * 1.04 + (exterior if i % 2 == 0 else interior) * sin(-pi / 2 + i * pi / 5)) for i in range(10)]
    trazo = QPen(QColor('#d97706' if llena else '#94a3b8'), lado * (0.07 if llena else 0.08), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if llena:
        degradado = QLinearGradient(0, lado * 0.1, 0, lado * 0.95)
        degradado.setColorAt(0, QColor('#fde047'))
        degradado.setColorAt(1, QColor('#f59e0b'))
        pintor.setBrush(QBrush(degradado))
    else:
        pintor.setBrush(Qt.NoBrush)
    pintor.setPen(trazo)
    pintor.drawPolygon(QPolygonF(puntos))
    pintor.end()
    return imagen.scaled(tam * 2, tam * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def icono_estrella(llena=True, tam=16):
    icono = QIcon()
    icono.addPixmap(estrella(tam, llena), QIcon.Normal)
    icono.addPixmap(estrella(tam, False), QIcon.Disabled)
    return icono


def poner_icono(boton, nombre, color='#0a1f5c', relleno='none'):
    icono = QIcon()
    icono.addPixmap(_pixmap(nombre, color, relleno), QIcon.Normal)
    icono.addPixmap(_pixmap(nombre, '#a8b3c4', 'none'), QIcon.Disabled)
    boton.setIcon(icono)
    boton.setIconSize(QSize(17, 17))


def marcar_favorita(boton, es_favorita):
    boton.setText(' Favorita')
    boton.setToolTip('Quitar de favoritas' if es_favorita else 'Marcar como favorita')
    boton.setIcon(icono_estrella(es_favorita))
    boton.setIconSize(QSize(17, 17))


def barra_acciones(botones):
    """Une los botones en una sola barra con separadores."""
    barra = QFrame()
    barra.setObjectName('barra_acciones')
    fila = QHBoxLayout(barra)
    fila.setContentsMargins(1, 1, 1, 1)
    fila.setSpacing(0)
    for posicion, boton in enumerate(botones):
        boton.setObjectName('segmento_peligro' if posicion == len(botones) - 1 else 'segmento')
        boton.setMinimumHeight(34)
        fila.addWidget(boton)
    return barra


class PieEstado(QWidget):
    """Pie de la ventana: recuento con separadores finos o un mensaje breve."""

    def __init__(self):
        super().__init__()
        self._fila = QHBoxLayout(self)
        self._fila.setContentsMargins(0, 0, 0, 0)
        self._fila.setSpacing(12)
        self._texto = ''

    def _vaciar(self):
        while self._fila.count():
            item = self._fila.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()

    @staticmethod
    def _etiqueta(texto):
        e = QLabel(texto)
        e.setObjectName('pie_texto')
        return e

    def setText(self, texto):
        """Muestra un mensaje; el siguiente recuento lo reemplaza."""
        self.mostrar([texto])

    def text(self):
        return self._texto

    def mostrar_recuento(self, total, en_revision=0, extra=None):
        partes = [f'{total} {"frase" if total == 1 else "frases"}']
        if en_revision:
            partes.append(f'{en_revision} en revisión')
        self.mostrar(partes + ([extra] if extra else []))

    def mostrar(self, partes):
        self._vaciar()
        self._texto = '  |  '.join(partes)
        for posicion, parte in enumerate(partes):
            if posicion:
                separador = QFrame()
                separador.setObjectName('pie_separador')
                separador.setFixedSize(1, 14)
                self._fila.addWidget(separador)
            self._fila.addWidget(self._etiqueta(parte))
        self._fila.addStretch()


class EstadoEditor(QWidget):
    """Línea de estado bajo el título: punto de color, origen y, si aplica, solo lectura."""
    _TIPOS = {
        'propia': ('#10b981', 'Frase del equipo'),
        'compartida': ('#2875e8', 'Frase del equipo'),
        'nueva': ('#f59e0b', 'Sin guardar'),
        'pendiente': ('#f59e0b', 'En revisión · no disponible'),
        'rechazada': ('#ef4444', 'Rechazada'),
        'cambios': ('#f59e0b', 'Cambios solicitados'),
    }

    def __init__(self):
        super().__init__()
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(8)
        self.punto = QLabel('●')
        self.punto.setObjectName('estado_punto')
        self.texto = QLabel('')
        self.texto.setObjectName('estado_texto')
        self.separador = QLabel('·')
        self.separador.setObjectName('estado_lectura')
        self.candado = QLabel()
        self.candado.setPixmap(_pixmap('candado', '#475569', 'none').scaled(
            14, 14, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.lectura = QLabel('Solo lectura')
        self.lectura.setObjectName('estado_lectura')
        for widget in (self.punto, self.texto, self.separador, self.candado, self.lectura):
            fila.addWidget(widget)
        fila.addStretch()
        self.tipo = ''
        self.mostrar('propia')

    def mostrar(self, tipo):
        color, texto = self._TIPOS[tipo]
        self.tipo = tipo
        self.punto.setStyleSheet('color:%s;' % color)
        self.texto.setText(texto)
        solo_lectura = tipo == 'compartida'
        for widget in (self.separador, self.candado, self.lectura):
            widget.setVisible(solo_lectura)


class DelegadoFrase(QStyledItemDelegate):
    """Título, abreviatura, extracto y categoría de cada frase."""

    def sizeHint(self, option, index):
        return QSize(200, ALTO_FILA)

    def paint(self, pintor, option, index):
        f = index.data(Qt.UserRole)
        if not f:
            return super().paint(pintor, option, index)
        pintor.save()
        pintor.setRenderHint(QPainter.Antialiasing)
        r = option.rect
        elegida = bool(option.state & QStyle.State_Selected)
        encima = bool(option.state & QStyle.State_MouseOver)
        pintor.fillRect(r, QColor('#eef4ff' if elegida else '#f8fafc' if encima else '#ffffff'))
        if elegida:
            pintor.fillRect(QRect(r.left(), r.top(), 3, r.height()), QColor('#2875e8'))
        pintor.fillRect(QRect(r.left(), r.bottom(), r.width(), 1), QColor('#eef1f6'))
        x, ancho = r.left() + 16, r.width() - 30

        mono = QFont('Verdana')
        mono.setPixelSize(12)
        abreviatura = QFontMetrics(mono).elidedText(f['abreviatura'], Qt.ElideRight, ancho // 2)
        ancho_abr = QFontMetrics(mono).horizontalAdvance(abreviatura) + 16
        caja = QRectF(x + ancho - ancho_abr, r.top() + 12, ancho_abr, 22)
        pintor.setPen(Qt.NoPen)
        pintor.setBrush(QColor('#eef2f7'))
        pintor.drawRoundedRect(caja, 6, 6)
        pintor.setFont(mono)
        pintor.setPen(QColor('#334155'))
        pintor.drawText(caja, Qt.AlignCenter, abreviatura)

        def linea(texto, y, alto, tam, peso, color, sangria=0, disponible=ancho):
            fuente = QFont('Verdana')
            fuente.setPixelSize(tam)
            fuente.setWeight(peso)
            pintor.setFont(fuente)
            pintor.setPen(QColor(color))
            recortado = QFontMetrics(fuente).elidedText(texto, Qt.ElideRight, disponible - sangria)
            pintor.drawText(QRect(x + sangria, r.top() + y, disponible - sangria, alto),
                            Qt.AlignLeft | Qt.AlignVCenter, recortado)

        sangria_titulo = 0
        if f.get('favorita'):
            pintor.drawPixmap(QRect(x, r.top() + 15, 16, 16), estrella(16))
            sangria_titulo = 22
        linea(f['titulo'], 12, 22, 13, QFont.Bold, '#0f172a', sangria=sangria_titulo, disponible=ancho - ancho_abr - 8)
        linea(f['contenido'].replace('\n', ' '), 37, 20, 12, QFont.Normal, '#475569')
        pintor.setPen(Qt.NoPen)
        pintor.setBrush(QColor(f.get('color') or COLOR_DEFECTO))
        pintor.drawEllipse(QRectF(x, r.top() + 65, 8, 8))
        estado = f.get('estado_moderacion', 'aprobada')
        detalle = f"{f.get('categoria', 'General')}  ·  {f['origen'].capitalize()}"
        if estado != 'aprobada':
            detalle += '  ·  ' + {'pendiente': 'En revisión', 'rechazada': 'Rechazada',
                                   'cambios': 'Cambios solicitados'}.get(estado, estado)
        linea(detalle, 59, 20, 12, QFont.Normal, '#475569' if estado == 'aprobada' else
              '#b91c1c' if estado == 'rechazada' else '#b45309', sangria=14)
        pintor.restore()


# Filtros ocultos que aparecen solos: nombre del filtro -> estado de moderación de la frase propia.
ESTADOS_ATENCION = {'En revisión': 'pendiente', 'Cambios solicitados': 'cambios', 'Rechazadas': 'rechazada'}


class ColumnaFiltros(QFrame):
    """Categorías con su cantidad y origen; controla los filtros de la lista."""

    def __init__(self, al_categoria, al_origen):
        super().__init__()
        self.setObjectName('panel')
        self.setFixedWidth(190)
        self._al_categoria, self._al_origen = al_categoria, al_origen
        exterior = QVBoxLayout(self)
        exterior.setContentsMargins(8, 12, 8, 12)
        zona = QScrollArea()
        zona.setWidgetResizable(True)
        zona.setFrameShape(QFrame.NoFrame)
        zona.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        cuerpo = QWidget()
        cuerpo.setObjectName('scroll_content')
        self._layout = QVBoxLayout(cuerpo)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)
        self._layout.addWidget(self._grupo('CATEGORÍAS'))
        self._categorias = QVBoxLayout()
        self._categorias.setSpacing(2)
        self._layout.addLayout(self._categorias)
        self._layout.addSpacing(14)
        # Todas las frases son del equipo; solo se separan las propias que siguen en el proceso de revisión.
        # Este grupo aparece únicamente cuando hay alguna.
        self._titulo_envios = self._grupo('MIS ENVÍOS')
        self._titulo_envios.hide()
        self._layout.addWidget(self._titulo_envios)
        self.origenes = {}
        for nombre in ESTADOS_ATENCION:
            self.origenes[nombre] = self._boton(nombre, lambda n=nombre: self._al_origen(n))
            self.origenes[nombre].hide()
            self._layout.addWidget(self.origenes[nombre])
        self._layout.addStretch()
        zona.setWidget(cuerpo)
        exterior.addWidget(zona)
        self.categorias = {}

    @staticmethod
    def _grupo(texto):
        etiqueta = QLabel(texto)
        etiqueta.setObjectName('filtro_grupo')
        return etiqueta

    @staticmethod
    def _boton(texto, accion):
        b = QPushButton(texto)
        b.setObjectName('filtro')
        b.setCheckable(True)
        b.clicked.connect(lambda _=False: accion())
        return b

    def actualizar(self, cantidades, total, elegida, origen, atencion=None):
        """cantidades: {categoría: número}. elegida es None cuando se ven todas.
        atencion: {'Cambios solicitados': n, 'Rechazadas': n}; cada una se muestra solo si n > 0."""
        while self._categorias.count():
            anterior = self._categorias.takeAt(0).widget()
            anterior.hide()
            anterior.deleteLater()
        self.categorias = {}
        for nombre, numero in [(None, total), *sorted(cantidades.items())]:
            texto = f'{nombre or "Todas"}   ({numero})'
            # «&» marcaría un atajo de teclado dentro del botón.
            b = self._boton(texto.replace('&', '&&'), lambda n=nombre: self._al_categoria(n))
            b.setToolTip(nombre or 'Todas las categorías')
            b.setChecked(nombre == elegida)
            self._categorias.addWidget(b)
            self.categorias[nombre] = b
        for nombre, b in self.origenes.items():
            b.setChecked(nombre == origen)
        for nombre in ESTADOS_ATENCION:
            numero = (atencion or {}).get(nombre, 0)
            b = self.origenes[nombre]
            b.setText(f'{nombre}   ({numero})')
            b.setVisible(numero > 0)
        self._titulo_envios.setVisible(any((atencion or {}).get(n, 0) > 0 for n in ESTADOS_ATENCION))


class DeseleccionarAlHacerClic(QObject):
    """Un clic en una zona vacía de la ventana quita la selección de la lista.

    No actúa sobre botones, campos, filas de la lista ni sobre el editor, para no
    descartar lo que la persona está escribiendo.
    """

    def __init__(self, ventana, lista, zona_editor, accion):
        super().__init__(ventana)
        self._ventana, self._lista, self._zona_editor, self._accion = ventana, lista, zona_editor, accion

    def eventFilter(self, objeto, evento):
        if evento.type() != QEvent.MouseButtonPress or not isinstance(objeto, QWidget):
            return False
        destino = QApplication.widgetAt(evento.globalPosition().toPoint())
        # La ventana puede ir dentro de la ventana única: se compara por parentesco, no por window().
        if destino is not objeto or not (destino is self._ventana or self._ventana.isAncestorOf(destino)):
            return False  # solo el primer receptor del clic
        if self._debe_deseleccionar(destino, evento.position().toPoint()):
            self._accion()
        return False

    def _debe_deseleccionar(self, destino, posicion):
        if self._zona_editor.isAncestorOf(destino) or destino is self._zona_editor:
            return False
        if destino is self._lista.viewport():
            return self._lista.itemAt(posicion) is None
        if self._lista.isAncestorOf(destino):
            return False  # barra de desplazamiento
        return not isinstance(destino, (QAbstractButton, QLineEdit, QComboBox, QAbstractItemView, QAbstractScrollArea))
