"""Los fundidos no dejan efectos pegados ni rompen el cambio de pantalla."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fraseya.presentacion.qt_transiciones import aparecer


def test_aparecer_funde_y_retira_el_efecto():
    app = QApplication.instance() or QApplication([])
    w = QWidget()
    w.show()
    aparecer(w, 60)
    assert w.graphicsEffect() is not None
    QTest.qWait(250)
    assert w.graphicsEffect() is None


def test_aparecer_no_apila_efectos():
    app = QApplication.instance() or QApplication([])
    w = QWidget()
    w.show()
    assert aparecer(w, 200) is not None
    assert aparecer(w, 200) is None
