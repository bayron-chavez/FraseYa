"""Barra de título integrada: sin franja de Windows, con los botones de ventana sobre el contenido.

En Windows se conserva el marco nativo de la ventana (sombra, bordes redondeados, ajuste a media
pantalla con Win+flechas, arrastre desde arriba y doble clic para maximizar). Solo se le quita el
área no cliente, de modo que la aplicación se dibuja hasta el borde superior.
"""
import sys

from PySide6.QtCore import QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QWidget

ALTO_BARRA = 32
ANCHO_BOTON = 46

_WM_NCCALCSIZE = 0x0083
_WM_NCHITTEST = 0x0084
_HTCLIENT, _HTCAPTION = 1, 2
_HTLEFT, _HTRIGHT, _HTTOP, _HTTOPLEFT, _HTTOPRIGHT = 10, 11, 12, 13, 14
_HTBOTTOM, _HTBOTTOMLEFT, _HTBOTTOMRIGHT = 15, 16, 17
_SM_CXFRAME, _SM_CYFRAME, _SM_CXPADDEDBORDER = 32, 33, 92


class BotonVentana(QAbstractButton):
    """Minimizar, maximizar/restaurar o cerrar, dibujado a mano para que se vea nítido."""

    def __init__(self, tipo, parent=None):
        super().__init__(parent)
        self.tipo = tipo
        self.setFixedSize(ANCHO_BOTON, ALTO_BARRA)
        self.setCursor(Qt.ArrowCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.setToolTip({'min': 'Minimizar', 'max': 'Maximizar', 'restaurar': 'Restaurar', 'cerrar': 'Cerrar'}[tipo])

    def sizeHint(self):
        return QSize(ANCHO_BOTON, ALTO_BARRA)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cerrar = self.tipo == 'cerrar'
        if self.underMouse() or self.isDown():
            if cerrar:
                p.fillRect(self.rect(), QColor('#c42b1c' if self.isDown() else '#e81123'))
            else:
                p.fillRect(self.rect(), QColor('#cbd5e1' if self.isDown() else '#e2e8f0'))
        color = QColor('white') if cerrar and (self.underMouse() or self.isDown()) else QColor('#334155')
        lapiz = QPen(color)
        lapiz.setWidthF(1.0)
        p.setPen(lapiz)
        cx, cy = self.width() / 2, self.height() / 2
        if self.tipo == 'min':
            p.drawLine(QPointF(cx - 5, cy + 0.5), QPointF(cx + 5, cy + 0.5))
        elif self.tipo == 'max':
            p.drawRect(QRect(int(cx - 5), int(cy - 5), 10, 10))
        elif self.tipo == 'restaurar':
            p.drawRect(QRect(int(cx - 5), int(cy - 3), 8, 8))
            p.drawLine(QPointF(cx - 3, cy - 5), QPointF(cx + 5, cy - 5))
            p.drawLine(QPointF(cx + 5, cy - 5), QPointF(cx + 5, cy + 3))
        else:
            p.drawLine(QPointF(cx - 5, cy - 5), QPointF(cx + 5, cy + 5))
            p.drawLine(QPointF(cx - 5, cy + 5), QPointF(cx + 5, cy - 5))


class ControlesVentana(QWidget):
    """Los tres botones, pegados a la esquina superior derecha de la ventana."""

    def __init__(self, ventana):
        super().__init__(ventana)
        self._ventana = ventana
        self.setObjectName('controles_ventana')
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(0)
        self.minimizar = BotonVentana('min')
        self.maximizar = BotonVentana('max')
        self.cerrar = BotonVentana('cerrar')
        for b in (self.minimizar, self.maximizar, self.cerrar):
            fila.addWidget(b)
        self.minimizar.clicked.connect(ventana.showMinimized)
        self.maximizar.clicked.connect(self.alternar_maximizada)
        self.cerrar.clicked.connect(ventana.close)
        self.setFixedSize(ANCHO_BOTON * 3, ALTO_BARRA)

    def alternar_maximizada(self):
        if self._ventana.isMaximized():
            self._ventana.showNormal()
        else:
            self._ventana.showMaximized()

    def actualizar_estado(self):
        self.maximizar.tipo = 'restaurar' if self._ventana.isMaximized() else 'max'
        self.maximizar.setToolTip('Restaurar' if self._ventana.isMaximized() else 'Maximizar')
        self.maximizar.update()

    def colocar(self):
        self.move(self._ventana.width() - self.width(), 0)
        self.raise_()


def _marco_nativo():
    import ctypes
    u = ctypes.windll.user32
    return (u.GetSystemMetrics(_SM_CXFRAME) + u.GetSystemMetrics(_SM_CXPADDEDBORDER),
            u.GetSystemMetrics(_SM_CYFRAME) + u.GetSystemMetrics(_SM_CXPADDEDBORDER))


def procesar_evento_nativo(ventana, tipo, mensaje, controles):
    """Quita el área no cliente y reparte arrastre y bordes. Devuelve (atendido, resultado) o None."""
    if sys.platform != 'win32' or bytes(tipo) != b'windows_generic_MSG':
        return None
    import ctypes
    from ctypes import wintypes

    msg = wintypes.MSG.from_address(int(mensaje))
    if msg.message == _WM_NCCALCSIZE and msg.wParam:
        if ventana.isMaximized():
            class _Parametros(ctypes.Structure):
                _fields_ = [('rgrc', wintypes.RECT * 3), ('lppos', ctypes.c_void_p)]
            parametros = _Parametros.from_address(msg.lParam)
            fx, fy = _marco_nativo()
            r = parametros.rgrc[0]
            r.left += fx
            r.top += fy
            r.right -= fx
            r.bottom -= fy
        return True, 0
    if msg.message == _WM_NCHITTEST:
        x = ctypes.c_short(msg.lParam & 0xFFFF).value
        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(int(msg.hWnd), ctypes.byref(rect))
        if not ventana.isMaximized() and not ventana.isFullScreen():
            fx, fy = _marco_nativo()
            izq, der = x - rect.left < fx, rect.right - x <= fx
            arr, aba = y - rect.top < fy, rect.bottom - y <= fy
            if arr and izq:
                return True, _HTTOPLEFT
            if arr and der:
                return True, _HTTOPRIGHT
            if aba and izq:
                return True, _HTBOTTOMLEFT
            if aba and der:
                return True, _HTBOTTOMRIGHT
            if izq:
                return True, _HTLEFT
            if der:
                return True, _HTRIGHT
            if arr:
                return True, _HTTOP
            if aba:
                return True, _HTBOTTOM
        escala = ventana.devicePixelRatioF() or 1.0
        local = ventana.mapFromGlobal(QPoint(int(x / escala), int(y / escala)))
        if 0 <= local.y() < ALTO_BARRA and not controles.geometry().contains(local):
            return True, _HTCAPTION
        return True, _HTCLIENT
    return None
