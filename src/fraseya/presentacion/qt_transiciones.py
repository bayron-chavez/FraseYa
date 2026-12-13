"""Transiciones breves para que los cambios de pantalla no sean abruptos."""
from PySide6.QtCore import QEasingCurve, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget


def aparecer(widget: QWidget, ms: int = 170):
    """Funde el widget de transparente a opaco y retira el efecto al terminar (no cuesta nada después)."""
    if widget is None or widget.graphicsEffect() is not None:
        return None
    efecto = QGraphicsOpacityEffect(widget)
    efecto.setOpacity(0.0)
    widget.setGraphicsEffect(efecto)
    animacion = QPropertyAnimation(efecto, b'opacity', widget)
    animacion.setDuration(ms)
    animacion.setStartValue(0.0)
    animacion.setEndValue(1.0)
    animacion.setEasingCurve(QEasingCurve.OutCubic)
    animacion.finished.connect(lambda: widget.setGraphicsEffect(None))
    animacion.start()
    return animacion
