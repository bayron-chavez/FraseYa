"""La lista central se desplaza de forma animada con la rueda."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QPoint, QPointF, Qt, QEvent
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QAbstractItemView

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_vista import VentanaQt


def rueda(widget, delta):
    pos = QPointF(10, 10)
    return QWheelEvent(pos, widget.mapToGlobal(pos), QPoint(0, 0), QPoint(0, delta),
                       Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)


def test_la_rueda_anima_el_desplazamiento_en_lugar_de_saltar():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        cat = g.categorias_propias()[0]['id']
        for i in range(40):
            g.crear(f'Frase {i}', f'!f{i}', f'Contenido {i}', cat)
        v = VentanaQt(g, demostracion=True)
        v.resize(1400, 700)
        v.show()
        QApplication.processEvents()
        assert v.lista.verticalScrollMode() == QAbstractItemView.ScrollPerPixel
        barra = v.lista.verticalScrollBar()
        assert barra.maximum() > 0 and barra.value() == 0
        QApplication.sendEvent(v.lista.viewport(), rueda(v.lista.viewport(), -120))
        assert barra.value() < 100                     # no saltó de golpe al destino
        QTest.qWait(900)
        assert barra.value() == 100                    # llegó al destino
        QApplication.sendEvent(v.lista.viewport(), rueda(v.lista.viewport(), 120))
        QTest.qWait(900)
        assert barra.value() == 0
        v.close()
