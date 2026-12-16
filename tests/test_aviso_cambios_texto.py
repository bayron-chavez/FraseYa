import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_vista import VentanaQt


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_el_aviso_cita_el_motivo_y_el_boton_dice_reenviar(app):
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.exigir_aprobacion = True
        ident = g.crear('Saludo', 'hola', 'Buenos días.', g.categorias_propias()[0]['id'])
        repo.establecer_moderacion(ident, 'cambios', 'Texto poco claro')
        v = VentanaQt(g, True)
        v.refrescar()
        v.mostrar_id(ident)
        texto = v.texto_moderacion.text()
        assert 'Texto poco claro' in texto and '«Texto poco claro».' in texto   # motivo entre comillas y con punto
        assert v.guardar.text() == 'Guardar y reenviar a revisión'
        v.guardar_frase()                      # guarda sin cambiar el texto
        assert repo.obtener_frase(ident)['estado_moderacion'] == 'pendiente'
        assert 'en revisión' in v.texto_moderacion.text()
        assert v.guardar.text() == 'Guardar cambios'
