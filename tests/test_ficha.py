"""Ficha de frase compartida: variables, vista previa tipo chat y copiado."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_ficha import texto_en_html
from fraseya.presentacion.qt_vista import VentanaQt

TEXTO = '¡Hola, {nombre}! Soy {nombre_2}.'


def ventana(repo, contenido=TEXTO):
    g = GestionFrases(repo)
    cat = g.categorias_propias()[0]['id']
    g.crear('Propia', '!propia', 'Hola', cat)
    repo.reemplazar_compartidas(1, 'admin', '2026-10-05', [{'nombre': 'Saludos', 'color': '#2875e8', 'frases': [
        {'titulo': 'Bienvenida', 'abreviatura': '!hola', 'contenido': contenido}]}])
    v = VentanaQt(g, demostracion=True)
    v.resize(1400, 800)
    v.show()
    QApplication.processEvents()
    return v, g


def elegir(v, g, titulo):
    v.mostrar_id(next(f['id'] for f in g.listar() if f['titulo'] == titulo))


def test_compartida_muestra_ficha_y_propia_muestra_formulario():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, g = ventana(repo)
        assert v._pila_editor.currentIndex() == 0
        elegir(v, g, 'Bienvenida')
        assert v._pila_editor.currentWidget() is v._ficha
        assert list(v._ficha._campos) == ['nombre', 'nombre_2']
        elegir(v, g, 'Propia')
        assert v._pila_editor.currentIndex() == 1
        v.close()


def test_vista_previa_se_actualiza_y_resalta_pendientes():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, g = ventana(repo)
        elegir(v, g, 'Bienvenida')
        f = v._ficha
        assert '{nombre}' in f.mensaje.text() and '{nombre_2}' in f.mensaje.text()
        f._campos['nombre'].setText('Carolina')
        assert 'Carolina' in f.mensaje.text() and '{nombre}' not in f.mensaje.text()
        assert '{nombre_2}' in f.mensaje.text()
        v.close()


def test_copiar_exige_todas_las_variables_y_copia_el_texto_final():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, g = ventana(repo)
        elegir(v, g, 'Bienvenida')
        f = v._ficha
        QApplication.clipboard().setText('previo')
        f._campos['nombre'].setText('Carolina')
        f.copiar()
        assert f.aviso.isVisibleTo(f) and 'Nombre 2' in f.aviso.text()
        assert QApplication.clipboard().text() == 'previo'
        f._campos['nombre_2'].setText('Diego')
        f.copiar()
        assert QApplication.clipboard().text() == '¡Hola, Carolina! Soy Diego.'
        v.close()


def test_el_html_escapa_lo_que_escribe_la_persona():
    html = texto_en_html('Hola {nombre}', {'nombre': '<img src=x onerror=1>'})
    assert '<img' not in html and '&lt;img' in html
    assert texto_en_html('<b>{x}</b>', {}).startswith('&lt;b&gt;')


def test_sin_variables_no_pide_nada_y_copia_directo():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, g = ventana(repo, 'Gracias por escribirnos.')
        elegir(v, g, 'Bienvenida')
        f = v._ficha
        assert not f._campos and not f.seccion_variables.isVisibleTo(f)
        f.copiar()
        assert QApplication.clipboard().text() == 'Gracias por escribirnos.'
        v.close()


def test_duplicar_desde_la_ficha_crea_copia_propia_editable():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, g = ventana(repo)
        elegir(v, g, 'Bienvenida')
        v._ficha.btn_duplicar.click()
        assert v.seleccion['origen'] == 'propia' and v._pila_editor.currentIndex() == 1
        v.close()
