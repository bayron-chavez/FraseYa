"""Tarjeta que aparece al hacer clic en el icono de FraseYa junto al reloj."""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor, QGuiApplication, QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout

from .identidad import recurso
from .qt_paneles import QLabel, boton

_VERDE, _GRIS, _AMBAR, _ROJO = '#16a34a', '#94a3b8', '#f59e0b', '#dc2626'


def _texto(valor, css):
    e = QLabel(valor)
    e.setStyleSheet('background:transparent; border:0;' + css)
    return e


def lineas(estado):
    """[(color, título, detalle)] a partir del estado actual de la app."""
    titulo, detalle = estado.get('sincronizacion', ('Sin comprobar', ''))
    color = _VERDE if titulo == 'Al día' else _ROJO if titulo.startswith('No se pudo') else _AMBAR
    filas = [(color, 'Frases al día' if titulo == 'Al día' else titulo, detalle)]
    activo = estado.get('asistente')
    if activo is not None:
        filas.append((_VERDE, 'Asistente activado', 'WhatsApp Web conectado' if estado.get('conectado') else 'Abra WhatsApp Web')
                     if activo else (_GRIS, 'Asistente apagado', 'Actívelo en Asistente IA'))
    if estado.get('registro'):
        # El punto rojo avisa, como el de una grabación, de que se están guardando las conversaciones.
        filas.append((_ROJO, 'Registro de conversaciones', 'Siempre activo'))
    return filas


class TarjetaBandeja(QFrame):
    def __init__(self, obtener_estado, abrir, sincronizar, salir):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self._obtener_estado = obtener_estado
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(300)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        fondo = QFrame()
        fondo.setObjectName('tarjeta_bandeja')
        fondo.setStyleSheet('QFrame#tarjeta_bandeja{background:#ffffff; border:1px solid #cbd5e1; border-radius:14px;}')
        raiz.addWidget(fondo)
        v = QVBoxLayout(fondo)
        v.setContentsMargins(1, 1, 1, 12)
        v.setSpacing(0)

        cabecera = QFrame()
        cabecera.setObjectName('cabecera_bandeja')
        cabecera.setStyleSheet('QFrame#cabecera_bandeja{background:#0a1f5c; border-top-left-radius:13px; border-top-right-radius:13px;}')
        h = QHBoxLayout(cabecera)
        h.setContentsMargins(14, 12, 14, 12)
        icono = _texto('', '')
        icono.setPixmap(QIcon(str(recurso('fraseya.ico'))).pixmap(32, 32))
        h.addWidget(icono)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(_texto('FraseYa', 'font-size:15px; font-weight:800; color:#ffffff;'))
        col.addWidget(_texto('Activa en segundo plano', 'font-size:11.5px; color:#c7d5f5;'))
        h.addLayout(col, 1)
        v.addWidget(cabecera)

        self._filas = QVBoxLayout()
        self._filas.setContentsMargins(14, 12, 14, 12)
        self._filas.setSpacing(9)
        v.addLayout(self._filas)

        botones = QHBoxLayout()
        botones.setContentsMargins(14, 0, 14, 0)
        self.btn_abrir = boton('Abrir FraseYa', lambda: (self.hide(), abrir()), True)
        self.btn_sincronizar = boton('Sincronizar', lambda: (sincronizar(), self.actualizar()))
        botones.addWidget(self.btn_abrir, 1)
        botones.addWidget(self.btn_sincronizar)
        v.addLayout(botones)
        self.btn_salir = boton('Salir de FraseYa', lambda: (self.hide(), salir()), estilo='ghost')
        self.btn_salir.setStyleSheet('QPushButton{background:transparent; border:0; color:#64748b; font-size:12px; padding:8px;}'
                                     'QPushButton:hover{color:#b91c1c;}')
        v.addWidget(self.btn_salir, 0, Qt.AlignCenter)

    def actualizar(self):
        while self._filas.count():
            item = self._filas.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for color, titulo, detalle in lineas(self._obtener_estado()):
            fila = QFrame()
            fila.setStyleSheet('background:transparent;')
            h = QHBoxLayout(fila)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(10)
            punto = _texto('', '')
            punto.setFixedSize(8, 8)
            punto.setStyleSheet(f'background:{color}; border-radius:4px;')
            h.addWidget(punto, 0, Qt.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(_texto(titulo, 'font-size:13px; font-weight:700; color:#0f172a;'))
            col.addWidget(_texto(detalle, 'font-size:11.5px; color:#64748b;'))
            h.addLayout(col, 1)
            self._filas.addWidget(fila)

    def mostrar_junto_al_reloj(self):
        self.actualizar()
        self.adjustSize()
        cursor = QCursor.pos()
        pantalla = (QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()).availableGeometry()
        x = min(max(cursor.x() - self.width() // 2, pantalla.left() + 8), pantalla.right() - self.width() - 8)
        y = pantalla.bottom() - self.height() - 8 if cursor.y() > pantalla.center().y() else pantalla.top() + 8
        self.move(QPoint(x, y))
        self.show()
        self.activateWindow()
