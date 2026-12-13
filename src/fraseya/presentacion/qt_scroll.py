"""Desplazamiento suave con la rueda del mouse, al estilo de los navegadores."""
import time

from PySide6.QtCore import QCoreApplication, QEasingCurve, QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QAbstractItemView


class DesplazamientoSuave(QObject):
    """Cada giro de rueda recorre ~100 px con una curva de frenado corta (como Chrome/Edge).

    Si llegan más giros mientras se mueve, el destino se acumula y el movimiento continúa desde
    la posición actual, sin saltos. El avance se calcula con el tiempo real transcurrido, no con
    el número de cuadros, así que no se entrecorta aunque el temporizador se retrase.
    """
    PIXELES_POR_PASO = 100         # lo que avanza un «clic» de rueda (120 unidades)
    BASE_MS = 120                  # duración mínima de un movimiento
    MS_POR_PIXEL = 0.35            # tiempo extra según la distancia
    MAXIMO_MS = 380
    INTERVALO_MS = 16              # se ajusta a la frecuencia real de la pantalla

    def __init__(self, vista):
        super().__init__(vista)
        if isinstance(vista, QAbstractItemView):
            vista.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._barra = vista.verticalScrollBar()
        self._barra.setSingleStep(24)
        self._curva = QEasingCurve(QEasingCurve.OutCubic)
        self._origen = self._destino = float(self._barra.value())
        self._inicio = 0.0
        self._duracion = 1.0
        self._reloj = QTimer(self)
        self._reloj.setTimerType(Qt.PreciseTimer)
        self._vista = vista
        self._reloj.setInterval(self._intervalo())
        self._reloj.timeout.connect(self._cuadro)
        vista.viewport().installEventFilter(self)

    def eventFilter(self, objeto, evento):
        if evento.type() != QEvent.Wheel or evento.modifiers() & Qt.ControlModifier:
            return False
        if evento.pixelDelta().y():          # touchpad: ya entrega movimiento fino
            self._reloj.stop()
            return False
        pasos = evento.angleDelta().y() / 120
        if not pasos:
            return False
        actual = float(self._barra.value()) if not self._reloj.isActive() else self._posicion()
        base = actual if not self._reloj.isActive() else self._destino
        self._destino = max(self._barra.minimum(),
                            min(self._barra.maximum(), base - pasos * self.PIXELES_POR_PASO))
        self._origen = actual
        self._inicio = time.perf_counter()
        distancia = abs(self._destino - self._origen)
        self._duracion = min(self.MAXIMO_MS, self.BASE_MS + distancia * self.MS_POR_PIXEL) / 1000
        if not self._reloj.isActive():
            self._reloj.start()
        return True

    def _intervalo(self):
        pantalla = QGuiApplication.primaryScreen()
        hz = pantalla.refreshRate() if pantalla is not None else 0
        return max(4, round(1000 / hz)) if hz >= 30 else self.INTERVALO_MS

    def _posicion(self):
        t = min(1.0, (time.perf_counter() - self._inicio) / self._duracion)
        return self._origen + (self._destino - self._origen) * self._curva.valueForProgress(t)

    def _cuadro(self):
        if time.perf_counter() - self._inicio >= self._duracion:
            self._barra.setValue(round(self._destino))
            self._pintar_ya()
            self._reloj.stop()
            return
        self._barra.setValue(round(self._posicion()))
        self._pintar_ya()

    def _pintar_ya(self):
        """Un cuadro pintado por cada paso del reloj: evita que se junten o se salten cuadros."""
        ventana = self._vista.window()
        if ventana is not None:
            QCoreApplication.sendPostedEvents(ventana, QEvent.UpdateRequest)
