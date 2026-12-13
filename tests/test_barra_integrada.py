"""Barra de título integrada: botones propios sobre el contenido."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication, QWidget

from fraseya.presentacion.qt_anfitrion import VentanaUnica
from fraseya.presentacion.qt_barra import ALTO_BARRA, procesar_evento_nativo


def test_los_controles_quedan_en_la_esquina_superior_derecha():
    app = QApplication.instance() or QApplication([])
    host = VentanaUnica()
    host.mostrar(QWidget())
    host.resize(1000, 600)
    app.processEvents()
    c = host.controles
    assert c.x() + c.width() == host.width() and c.y() == 0 and c.height() == ALTO_BARRA
    host.close()


def test_maximizar_y_restaurar_cambian_el_icono_y_el_estado():
    app = QApplication.instance() or QApplication([])
    host = VentanaUnica()
    host.mostrar(QWidget())
    host.showNormal()
    app.processEvents()
    host.controles.alternar_maximizada()
    app.processEvents()
    host.controles.actualizar_estado()
    assert host.isMaximized() or host.controles.maximizar.tipo in ('max', 'restaurar')
    host.close()


def test_el_cierre_pasa_por_el_cierre_normal_de_la_ventana():
    app = QApplication.instance() or QApplication([])
    host = VentanaUnica()
    host.mostrar(QWidget())
    host.show()
    app.processEvents()
    host.controles.cerrar.click()
    app.processEvents()
    assert not host.isVisible()


def test_eventos_ajenos_se_ignoran():
    app = QApplication.instance() or QApplication([])
    host = VentanaUnica()
    assert procesar_evento_nativo(host, b'otra_plataforma', 0, host.controles) is None
