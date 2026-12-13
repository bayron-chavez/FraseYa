"""Botón «Nueva frase»: borrador, cancelar y guardado."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication, QPushButton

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
    return v, g


def boton_nueva(v):
    return [b for b in v.findChildren(QPushButton) if b.text() == 'Nueva frase'][0]


def escribir(v, titulo, abrev, contenido='texto'):
    v.titulo.setText(titulo)
    v.abreviatura.setText(abrev)
    v.contenido.setPlainText(contenido)


def test_clic_abre_editor_vacio_con_foco_y_cancelar_visible():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _ = ventana(repo)
        boton_nueva(v).click()
        assert v.seleccion is None and v.titulo.text() == ''
        assert v.titulo_editor.text() == 'Nueva frase'
        assert v.cancelar.isVisibleTo(v) and v.guardar.text() == 'Guardar frase'
        assert v.titulo.hasFocus()
        assert not v.eliminar.isEnabled() and not v.btn_duplicar.isEnabled() and not v.favorita.isEnabled()
        v.close()


def test_cancelar_descarta_borrador_y_vuelve_a_la_frase_previa():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, g = ventana(repo)
        v.lista.setCurrentRow(1)
        previa = v.seleccion['id']
        boton_nueva(v).click()
        escribir(v, 'Borrador', '!b')
        v.cancelar.click()
        assert v.seleccion is not None and v.seleccion['id'] == previa
        assert v.titulo.text() != 'Borrador'
        assert not v.cancelar.isVisibleTo(v) and v.guardar.text() == 'Guardar cambios'
        assert len(g.listar()) == 2          # no se guardó nada
        v.close()


def test_cancelar_con_lista_vacia_deja_editor_nuevo_limpio():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        v = VentanaQt(g, demostracion=True)
        v.show()
        QApplication.processEvents()
        boton_nueva(v).click()
        escribir(v, 'Borrador', '!b')
        v.cancelar.click()
        assert v.seleccion is None and v.titulo.text() == ''
        assert v._pila_editor.currentIndex() == 0 and not v.cancelar.isVisibleTo(v)
        v.close()


def test_al_abrir_no_hay_nada_seleccionado_y_panel_derecho_vacio():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _ = ventana(repo)
        assert v.lista.count() == 2 and v.lista.currentItem() is None and v.seleccion is None
        assert v._pila_editor.currentIndex() == 0
        v.lista.setCurrentRow(0)
        assert v._pila_editor.currentIndex() == 1
        v.deseleccionar()
        assert v._pila_editor.currentIndex() == 0 and v.lista.currentItem() is None
        v.close()


def test_eliminar_deja_panel_vacio_sin_seleccionar_otra():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, g = ventana(repo)
        v.lista.setCurrentRow(0)
        v.eliminar_frase()
        v._confirmar_eliminar_frase()
        assert len(g.listar()) == 1 and v.seleccion is None and v.lista.currentItem() is None
        assert v._pila_editor.currentIndex() == 0
        v.close()


def test_refrescar_y_buscar_no_pisan_el_borrador():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _ = ventana(repo)
        boton_nueva(v).click()
        escribir(v, 'Borrador', '!b', 'contenido largo')
        v.refrescar()
        v.busqueda.setText('zzz')
        v.busqueda.setText('')
        assert v.titulo.text() == 'Borrador' and v.contenido.toPlainText() == 'contenido largo'
        assert v.seleccion is None
        v.close()


def test_guardar_crea_la_frase_y_la_deja_seleccionada():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, g = ventana(repo)
        boton_nueva(v).click()
        escribir(v, 'Pedido', '!pedido', 'Su pedido fue confirmado')
        v.guardar.click()
        assert len(g.listar()) == 3
        assert v.seleccion is not None and v.seleccion['titulo'] == 'Pedido'
        assert v.titulo_editor.text() == 'Editar frase' and not v.cancelar.isVisibleTo(v)
        v.close()


def test_guardar_con_datos_invalidos_conserva_borrador_y_modo_nueva():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, g = ventana(repo)
        boton_nueva(v).click()
        escribir(v, '', '', 'solo contenido')
        v.guardar.click()
        assert len(g.listar()) == 2
        assert v.contenido.toPlainText() == 'solo contenido' and v.seleccion is None
        assert v.cancelar.isVisibleTo(v)
        v.close()


def test_frase_creada_con_busqueda_activa_queda_visible():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _ = ventana(repo)
        v.busqueda.setText('Saludo')
        boton_nueva(v).click()
        escribir(v, 'Pedido', '!pedido')
        v.guardar.click()
        assert v.busqueda.text() == ''
        assert v.seleccion['titulo'] == 'Pedido' and v.lista.currentItem() is not None
        v.close()


def test_frase_creada_desde_favoritas_pasa_a_mis_frases():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _ = ventana(repo)
        v.cambiar_vista(True)
        boton_nueva(v).click()
        escribir(v, 'Pedido', '!pedido')
        v.guardar.click()
        assert not v.favoritas and v.encabezado.text() == 'Mis frases'
        assert v.seleccion['titulo'] == 'Pedido' and v.lista.currentItem() is not None
        v.close()


def test_nueva_desde_otra_pagina_vuelve_a_mis_frases():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _ = ventana(repo)
        v.mostrar_pagina('categorias') if 'categorias' in v._paginas else None
        boton_nueva(v).click()
        assert v._pagina_actual == 'frases' and v.seleccion is None
        v.close()


def test_esc_en_nueva_frase_no_rompe_y_clic_en_fila_sale_del_modo():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _ = ventana(repo)
        boton_nueva(v).click()
        v.deseleccionar()                     # sin selección: no hace nada
        assert v._modo_nueva
        v.lista.setCurrentRow(0)
        assert not v._modo_nueva and not v.cancelar.isVisibleTo(v)
        v.close()
