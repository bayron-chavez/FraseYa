"""«Mis frases»: Esc o un clic en una zona vacía quitan la selección."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_vista import VentanaQt


def ventana(repo):
    g = GestionFrases(repo)
    cat = g.categorias_propias()[0]['id']
    g.crear('Saludo', '!hola', 'Hola {nombre}', cat)
    g.crear('Despedida', '!chao', 'Hasta luego', cat)
    v = VentanaQt(g, demostracion=True)
    v.resize(1400, 800)
    v.show()
    QApplication.processEvents()
    v.lista.setCurrentRow(0)   # al abrir no hay nada seleccionado
    return v


def test_boton_nueva_frase_sin_signo_mas():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v = ventana(repo)
        textos = [b.text() for b in v.findChildren(type(v.guardar))]
        assert 'Nueva frase' in textos and not any(t.startswith('+') for t in textos)
        v.close()


def test_esc_deselecciona_y_vuelve_a_pedirse_con_clic():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v = ventana(repo)
        assert v.seleccion is not None
        QTest.keyClick(v, Qt.Key_Escape)
        assert v.seleccion is None and v.lista.currentItem() is None
        assert v.titulo.text() == ''
        # un clic en una fila vuelve a seleccionar
        fila = v.lista.visualItemRect(v.lista.item(1)).center()
        QTest.mouseClick(v.lista.viewport(), Qt.LeftButton, pos=fila)
        assert v.seleccion is not None
        v.close()


def test_clic_en_zona_vacia_deselecciona_pero_no_en_filas_ni_editor():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v = ventana(repo)
        fila = v.lista.visualItemRect(v.lista.item(0)).center()
        QTest.mouseClick(v.lista.viewport(), Qt.LeftButton, pos=fila)
        assert v.seleccion is not None
        QTest.mouseClick(v.titulo, Qt.LeftButton)            # editor: no descarta
        assert v.seleccion is not None
        QTest.mouseClick(v.encabezado, Qt.LeftButton)        # fondo de la página: deselecciona
        assert v.seleccion is None
        v.close()


def test_clic_en_espacio_vacio_de_la_lista_deselecciona():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v = ventana(repo)
        assert v.seleccion is not None
        QTest.mouseClick(v.lista.viewport(), Qt.LeftButton, pos=v.lista.viewport().rect().bottomLeft() - __import__('PySide6.QtCore', fromlist=['QPoint']).QPoint(-20, 20))
        assert v.seleccion is None
        v.close()


def test_esc_dentro_del_editor_solo_sale_del_campo():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v = ventana(repo)
        v.titulo.setFocus()
        QApplication.processEvents()
        v.titulo.setText('Texto sin guardar')
        QTest.keyClick(v.titulo, Qt.Key_Escape)
        assert v.seleccion is not None and v.titulo.text() == 'Texto sin guardar'
        QTest.keyClick(v, Qt.Key_Escape)
        assert v.seleccion is None
        v.close()


def test_estado_del_editor_para_propia_compartida_y_nueva():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v = ventana(repo)
        assert v.origen.tipo == 'propia' and v.origen.lectura.isHidden()
        v.nueva()
        assert v.origen.tipo == 'nueva' and v.origen.lectura.isHidden()
        v.origen.mostrar('compartida')
        assert v.origen.texto.text() == 'Compartida por el equipo'
        assert not v.origen.lectura.isHidden() and not v.origen.candado.isHidden()
        v.close()



def test_clic_fuera_deselecciona_tambien_dentro_de_la_ventana_unica():
    from PySide6.QtCore import QPoint
    from fraseya.presentacion.qt_anfitrion import VentanaUnica

    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        cat = g.categorias_propias()[0]['id']
        g.crear('Saludo', '!hola', 'Hola', cat)
        g.crear('Despedida', '!chao', 'Chao', cat)
        v = VentanaQt(g, demostracion=True)
        anfitrion = VentanaUnica()
        anfitrion.resize(1400, 800)
        anfitrion.mostrar(v)
        anfitrion.show()
        app.processEvents()
        assert v.seleccion is None                 # al abrir no hay nada seleccionado
        v.lista.setCurrentRow(0)
        assert v.window() is anfitrion and v.seleccion is not None
        punto = v.encabezado.mapTo(anfitrion, v.encabezado.rect().center())
        QTest.mouseClick(anfitrion.windowHandle(), Qt.LeftButton, Qt.NoModifier, punto)
        app.processEvents()
        assert v.seleccion is None
        anfitrion.close()


def test_pie_muestra_recuento_y_luego_mensajes():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v = ventana(repo)
        assert v.estado.text().startswith('2 frases  |  2 propias  |  0 compartidas')
        v.estado.setText('Ajustes guardados y aplicados.')
        assert v.estado.text() == 'Ajustes guardados y aplicados.'
        v.refrescar()
        assert v.estado.text().startswith('2 frases')
        v.close()
