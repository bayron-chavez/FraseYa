"""Pestaña con ícono, nombre y cantidad. Sus colores salen de la hoja de estilos central."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel as _EtiquetaQt

from . import qt_lateral
from .qt_temas import paleta


class Pestana(QFrame):
    """Sección con ícono, nombre y cantidad. Los colores salen de la hoja de estilos de la aplicación."""

    def __init__(self, clave, nombre, icono, al_elegir):
        super().__init__()
        self.setObjectName('pestana')
        self.setCursor(Qt.PointingHandCursor)
        self._clave, self._nombre, self._icono, self._al_elegir = clave, nombre, icono, al_elegir
        self._cantidad = 0
        capa = QHBoxLayout(self)
        capa.setContentsMargins(14, 8, 14, 8)
        capa.setSpacing(8)
        self._ico = _EtiquetaQt(textFormat=Qt.PlainText)
        self._ico.setObjectName('pestana_icono')
        self._ico.setStyleSheet('background:transparent; border:0;')
        capa.addWidget(self._ico)
        self._etiqueta = _EtiquetaQt(textFormat=Qt.PlainText)
        self._etiqueta.setObjectName('pestana_nombre')
        self._etiqueta.setTextFormat(Qt.PlainText)
        self._etiqueta.setText(nombre)
        capa.addWidget(self._etiqueta)
        self._cuenta = _EtiquetaQt(textFormat=Qt.PlainText)
        self._cuenta.setObjectName('pestana_cuenta')
        self._cuenta.setTextFormat(Qt.PlainText)
        self._cuenta.setMinimumWidth(24)
        self._cuenta.setMinimumHeight(20)
        self._cuenta.setAlignment(Qt.AlignCenter)
        capa.addWidget(self._cuenta)
        self._activa = False
        self.setChecked(False)
        self.establecer(0)

    def establecer(self, cantidad):
        self._cantidad = cantidad
        self._cuenta.setText(str(cantidad))
        self._cuenta.setVisible(cantidad > 0)

    def text(self):
        return f'{self._nombre}  {self._cantidad}' if self._cantidad else self._nombre

    def isChecked(self):
        return self._activa

    def setChecked(self, activa):
        self._activa = bool(activa)
        self.setProperty('activa', 'true' if activa else 'false')
        colores = paleta()
        from .qt_temas import _DETALLES
        color = _DETALLES['claro']['toggle_checked_texto'] if activa else colores['texto_tenue']
        self._ico.setPixmap(qt_lateral._pixmap(self._icono, color).scaled(18, 18, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.style().unpolish(self)
        self.style().polish(self)
        for hijo in (self._etiqueta, self._cuenta):
            hijo.style().unpolish(hijo)
            hijo.style().polish(hijo)

    def mousePressEvent(self, evento):
        self._al_elegir(self._clave)
        super().mousePressEvent(evento)
