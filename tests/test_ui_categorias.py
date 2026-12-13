"""Panel «Gestionar categorías»: avatar, chip y paleta siguen en vivo el nombre y el color."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from unittest.mock import Mock

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.sesion import Sesion
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_vista import VentanaQt


def ventana(repo):
    auth = Mock()
    auth.cliente.solicitar.return_value = {}
    return VentanaQt(GestionFrases(repo), demostracion=False, autenticacion=auth,
                     sesion=Sesion('admin@example.test', 'administrador', 'token'))


def test_el_editor_refleja_nombre_y_color_y_filtra_la_lista():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v = ventana(repo)
        panel = v.panel_categorias
        panel.nueva()
        panel.nombre.setText('Cobranza')
        panel.color.setText('#EF4444')
        assert panel.avatar.text() == 'C' and panel.chip.text() == 'Cobranza'
        assert panel.chip.textFormat() == Qt.PlainText and 'border:3px solid #0f172a' in panel._botones_color['#EF4444'].styleSheet()
        panel.guardar()
        assert panel.lista.count() == 2                       # General + Cobranza
        panel.busqueda.setText('cobr')
        assert panel.lista.count() == 1
        assert panel.lista.currentItem().data(Qt.UserRole)['nombre'] == 'Cobranza'
        panel.nombre.setText('Otra')
        panel._descartar()
        assert panel.nombre.text() == 'Cobranza'
        v.close()
