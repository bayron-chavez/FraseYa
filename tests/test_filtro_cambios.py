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


def _titulos(v):
    return [v.lista.item(i).data(0x0100)['titulo'] for i in range(v.lista.count())]


def test_el_filtro_cambios_solicitados_aparece_solo_cuando_hay_y_filtra(app):
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        cat = g.categorias_propias()[0]['id']
        a = g.crear('Normal', 'normal', 'Texto', cat)
        b = g.crear('Con cambios', 'conc', 'Texto', cat)
        v = VentanaQt(g, True)
        v.refrescar()
        assert v.columna_filtros.origenes['Cambios solicitados'].isHidden()
        assert v.columna_filtros.origenes['Rechazadas'].isHidden()
        assert v.columna_filtros._titulo_envios.isHidden()      # sin nada en el proceso, el grupo no aparece
        assert set(v.columna_filtros.origenes) == {'En revisión', 'Cambios solicitados', 'Rechazadas'}   # ya no hay Propias/Compartidas

        repo.establecer_moderacion(b, 'cambios', 'Falta el saludo')
        v.refrescar()
        boton = v.columna_filtros.origenes['Cambios solicitados']
        assert not boton.isHidden() and '(1)' in boton.text()
        assert v.columna_filtros.origenes['Rechazadas'].isHidden()

        v._filtrar_origen('Cambios solicitados')
        assert _titulos(v) == ['Con cambios']

        # La persona la corrige y vuelve a revisión: el filtro desaparece y se ve todo otra vez.
        repo.establecer_moderacion(b, 'pendiente', '')
        v.refrescar()
        assert v.columna_filtros.origenes['Cambios solicitados'].isHidden()
        assert v.filtro.currentText() == 'Todas'
        assert sorted(_titulos(v)) == ['Con cambios', 'Normal']
        assert a


def test_rechazadas_tiene_su_propio_filtro(app):
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        cat = g.categorias_propias()[0]['id']
        ident = g.crear('Mala', 'mala', 'Texto', cat)
        repo.establecer_moderacion(ident, 'rechazada', 'No cumple')
        v = VentanaQt(g, True)
        v.refrescar()
        assert not v.columna_filtros.origenes['Rechazadas'].isHidden()
        v._filtrar_origen('Rechazadas')
        assert _titulos(v) == ['Mala']
