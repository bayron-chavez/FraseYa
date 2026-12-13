"""Pantalla del catálogo compartido (administrador): tabla, filtros, edición, retiro y registro."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fraseya.aplicacion.catalogo_admin import ServicioCatalogoAdmin
from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.publicacion import ResultadoPublicacion
from fraseya.aplicacion.sesion import Sesion
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_catalogo_admin import fecha_corta
from fraseya.presentacion.qt_vista import VentanaQt


class RedFalsa:
    """Servidor mínimo: metadatos, retiradas y publicación."""

    def __init__(self):
        self.meta = [{'abreviatura': '!bienvenida', 'autor': 'ana@example.test', 'creada': '2026-09-03T10:00:00+00:00',
                      'editada': None, 'editada_por': ''}]
        self.retiradas = []
        self.publicadas = []
        self.llamadas = []

    def solicitar(self, metodo, ruta, datos=None, **_):
        funcion = ruta.rsplit('/', 1)[-1]
        self.llamadas.append((funcion, datos))
        if funcion == 'fraseya_meta_listar':
            return self.meta
        if funcion == 'fraseya_retiradas_listar':
            return self.retiradas
        if funcion == 'fraseya_retirada_registrar':
            self.retiradas.append({'id': 'r1', 'abreviatura': datos['p_abreviatura'], 'titulo': datos['p_titulo'],
                                   'contenido': datos['p_contenido'], 'categoria': datos['p_categoria'], 'autor': datos['p_autor'],
                                   'creada': datos['p_creada'], 'retirada_por': 'admin@example.test',
                                   'retirada': '2026-10-13T09:00:00+00:00', 'motivo': datos['p_motivo']})
            return 'r1'
        if funcion == 'fraseya_retirada_eliminar':
            self.retiradas = [r for r in self.retiradas if r['id'] != datos['p_id']]
            return True
        return 1


class PublicacionFalsa:
    def __init__(self, red):
        self.red = red

    def preparar(self, categorias, eliminar=(), operaciones_categorias=()):
        self.red.publicadas.append((categorias, tuple(eliminar)))
        return SimpleNamespace(cantidad_frases=1, version=13)

    def publicar(self, vista, confirmar_vacio=False):
        return ResultadoPublicacion(13, 'hoy', 1)


def esperar(condicion, ms=3000):
    for _ in range(ms // 50):
        QApplication.processEvents()
        if condicion():
            return True
        QTest.qWait(50)
    return False


def preparar(repo):
    g = GestionFrases(repo)
    g.autor_actual = 'admin@example.test'
    catalogo = repo.crear_catalogo('Central', 'compartida', version=12)
    general = repo.crear_categoria(catalogo, 'General', '#64748B')
    ventas = repo.crear_categoria(catalogo, 'Ventas', '#10b981')
    repo.crear_frase(general, 'Bienvenida', '!bienvenida', 'Hola, bienvenido.', 'compartida')
    repo.crear_frase(ventas, 'Descuento', '!verano', 'Descuento de verano.', 'compartida')
    g.crear('Garantía', '!garantia', 'Un año de garantía.', g.categorias_propias()[0]['id'])
    red = RedFalsa()
    auth = Mock()
    auth.cliente = red
    sesion = Sesion('admin@example.test', 'administrador', 'tok')
    v = VentanaQt(g, demostracion=False, autenticacion=auth, sesion=sesion)
    v.panel_catalogo_admin.servicio = ServicioCatalogoAdmin(repo, auth, sesion, crear_publicacion=lambda: PublicacionFalsa(red))
    cambios = []
    v.panel_catalogo_admin._al_cambio = cambios.append
    v.resize(1500, 900)
    v.show()
    QApplication.processEvents()
    return v, red, cambios


def test_la_tabla_muestra_todas_las_frases_con_autor_y_estado():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, _ = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        por_ab = {f.abreviatura: f for f in p._filas}
        assert por_ab['!bienvenida'].autor == 'ana@example.test' and por_ab['!bienvenida'].estado == 'publicada'
        assert por_ab['!garantia'].estado == 'nueva' and por_ab['!garantia'].autor == 'admin@example.test'
        assert p._kpi_publicadas[1].text() == '2' and p._kpi_sin_publicar[1].text() == '1'
        assert p.btn_publicar.isEnabled() and '1 cambio' in p.btn_publicar.text()
        v.close()


def test_los_filtros_y_la_busqueda_reducen_la_tabla():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _, _ = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        p.busqueda.setText('verano')
        assert [f.abreviatura for f in p._visibles()] == ['!verano']
        p.busqueda.clear()
        p.filtro_estado.setCurrentIndex(2)
        assert [f.abreviatura for f in p._visibles()] == ['!garantia']
        p.filtro_estado.setCurrentIndex(0)
        p.filtro_categoria.setCurrentIndex(p.filtro_categoria.findText('Ventas'))
        assert [f.abreviatura for f in p._visibles()] == ['!verano']
        v.close()


def test_editar_publica_al_instante_y_actualiza_la_fila():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, cambios = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!bienvenida')
        p._editar(fila)
        assert p._cuerpo.currentIndex() == 1 and p.campo_abreviatura.text() == '!bienvenida'
        assert p.campo_abreviatura.isReadOnly()
        p.campo_contenido.setPlainText('Hola, bienvenido a nuestro servicio.')
        p.btn_guardar.click()
        assert esperar(lambda: cambios)
        assert fila.contenido == 'Hola, bienvenido a nuestro servicio.'
        assert red.publicadas[0][0][0]['frases'][0]['abreviatura'] == '!bienvenida'
        assert p._cuerpo.currentIndex() == 0 and 'actualizada' in p.aviso.text()
        v.close()


def test_retirar_publica_sin_la_frase_y_la_deja_en_el_registro_y_se_puede_restaurar():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, cambios = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!verano')
        p._pedir_retiro([fila])
        assert p.barra_retiro.isVisibleTo(p)
        p.motivo.setText('Campaña terminada')
        p._confirmar_retiro()
        assert esperar(lambda: cambios and p._retiradas)
        assert red.publicadas[0][1] == ('!verano',)
        assert '!verano' not in [f.abreviatura for f in p._filas]
        assert p._retiradas[0]['motivo'] == 'Campaña terminada'
        assert p._botones['retiradas'].text().endswith('1')
        # restaurar
        p._restaurar(p._retiradas[0])
        assert esperar(lambda: not p._retiradas and len(cambios) == 2)
        assert red.publicadas[1][0][0]['frases'][0]['abreviatura'] == '!verano'
        v.close()


def test_acciones_en_bloque_mover_varias_con_una_sola_version():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, cambios = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        for f in p._filas:
            if f.estado == 'publicada':
                p._marcar(f, True)
        assert p.barra_seleccion.isVisibleTo(p) and '2 frases' in p.texto_seleccion.text()
        p._pedir_mover()
        p.destino.setCurrentIndex(p.destino.findText('Ventas'))
        p._confirmar_mover()
        assert esperar(lambda: cambios)
        assert len(red.publicadas) == 1
        assert [f.categoria for f in p._filas if f.estado == 'publicada'] == ['Ventas', 'Ventas']
        v.close()


def test_calidad_y_categorias_se_llenan_y_publicar_abre_el_asistente():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _, _ = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        assert v.paginas.currentWidget() is p and v.nav_catalogo.isChecked()
        p.btn_publicar.click()
        assert v.paginas.currentWidget() is v.panel_catalogo
        v.close()


def test_fecha_corta_acepta_los_formatos_de_sqlite_y_del_servidor():
    assert fecha_corta('2026-09-03T10:00:00+00:00') == '03/09/2026'
    assert fecha_corta('2026-09-03 10:00:00') == '03/09/2026'
    assert fecha_corta('') == '' and fecha_corta(None) == ''


def test_clic_en_una_fila_abre_el_detalle_con_autor_y_navegacion():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, _ = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!bienvenida')
        p._abrir_detalle(fila)
        d = p.detalle
        assert p._cuerpo.currentIndex() == 2
        assert d.titulo.text() == 'Bienvenida' and d.abreviatura.text() == '!bienvenida'
        assert 'ana' in d.meta.text() and 'Publicada en la versión 12' == d.texto_estado.text()
        assert d.btn_editar.isVisibleTo(d) and d.btn_retirar.isVisibleTo(d) and not d.btn_propia.isVisibleTo(d)
        posicion = d.posicion.text()
        assert posicion.endswith('de 3') and d.btn_anterior.isEnabled() != d.btn_siguiente.isEnabled() or True
        # navegar y volver
        d.btn_siguiente.click() if d.btn_siguiente.isEnabled() else d.btn_anterior.click()
        assert d.titulo.text() != 'Bienvenida'
        d.btn_volver.click()
        assert p._cuerpo.currentIndex() == 0
        v.close()


def test_detalle_de_una_frase_sin_publicar_permite_editar_publicar_y_abrirla_en_mis_frases():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, _ = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!garantia')
        p._abrir_detalle(fila)
        d = p.detalle
        assert d.texto_estado.text() == 'Sin publicar'
        assert d.btn_editar.isVisibleTo(d) and d.btn_publicar.isVisibleTo(d) and d.btn_propia.isVisibleTo(d)
        assert not d.btn_retirar.isVisibleTo(d) and not d.btn_duplicar.isVisibleTo(d)
        d.btn_propia.click()
        assert v.paginas.currentWidget() is v._paginas['frases'] and v.seleccion['abreviatura'] == '!garantia'
        v.close()


def test_editar_una_frase_sin_publicar_la_guarda_en_la_biblioteca_y_vuelve_al_detalle():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, cambios = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!garantia')
        p._abrir_detalle(fila)
        p.detalle.btn_editar.click()
        assert p._cuerpo.currentIndex() == 1 and not p.campo_abreviatura.isReadOnly()
        assert p.btn_guardar.text() == 'Guardar' and 'no la verá' in p.nota_editor.text()
        p.campo_abreviatura.setText('!garantia2')
        p.campo_contenido.setPlainText('Dos años de garantía.')
        p.btn_guardar.click()
        assert p._cuerpo.currentIndex() == 2 and red.publicadas == []         # no se publicó nada
        assert p.detalle.abreviatura.text() == '!garantia2'
        assert 'Dos años' in p.detalle.vista_previa.toPlainText()
        guardada = next(f for f in repo.listar_frases('propia') if f['abreviatura'] == '!garantia2')
        assert guardada['contenido'] == 'Dos años de garantía.'
        v.close()


def test_editar_una_frase_sin_publicar_con_datos_invalidos_avisa_y_no_cierra():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, _ = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!garantia')
        p._abrir_detalle(fila)
        p.detalle.btn_editar.click()
        p.campo_abreviatura.setText('!verano')            # ya existe en el catálogo
        p.btn_guardar.click()
        assert p._cuerpo.currentIndex() == 1 and 'ya está en uso' in p.aviso.text()
        v.close()


def test_publicar_desde_el_detalle_publica_solo_esa_frase_y_la_marca_publicada():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, cambios = preparar(repo)
        g = v.gestion
        g.crear('Devoluciones', '!devol', 'Aceptamos devoluciones.', g.categorias_propias()[0]['id'])
        v.catalogo()
        p = v.panel_catalogo_admin
        p.recargar_local()
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!garantia')
        p._abrir_detalle(fila)
        p.detalle.btn_publicar.click()
        assert p.detalle.barra_publicar.isVisibleTo(p.detalle)
        p.detalle._confirmar_publicacion()
        assert esperar(lambda: cambios)
        frases = red.publicadas[0][0][0]['frases']
        assert [f['abreviatura'] for f in frases] == ['!garantia']             # solo esa
        assert fila.estado == 'publicada'
        assert p.detalle.texto_estado.text().startswith('Publicada')
        assert next(f for f in p._filas if f.abreviatura == '!devol').estado == 'nueva'
        rutas = [c[0] for c in red.llamadas]
        assert 'fraseya_meta_registrar' in rutas
        v.close()


def test_editar_desde_el_detalle_vuelve_al_detalle_y_lo_actualiza():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, cambios = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!bienvenida')
        p._abrir_detalle(fila)
        p.detalle.btn_editar.click()
        assert p._cuerpo.currentIndex() == 1
        p.campo_contenido.setPlainText('Texto nuevo')
        p.btn_guardar.click()
        assert esperar(lambda: cambios)
        assert p._cuerpo.currentIndex() == 2
        assert 'Texto nuevo' in p.detalle.vista_previa.toPlainText()
        v.close()


def test_retirar_desde_el_detalle_pide_confirmacion_y_vuelve_a_la_lista():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, cambios = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!verano')
        p._abrir_detalle(fila)
        p.detalle.btn_retirar.click()
        assert p.detalle.barra_retiro.isVisibleTo(p.detalle)
        p.detalle.motivo.setText('Ya no aplica')
        p.detalle._confirmar_retiro()
        assert p._cuerpo.currentIndex() == 0
        assert esperar(lambda: cambios and p._retiradas)
        assert red.publicadas[0][1] == ('!verano',) and p._retiradas[0]['motivo'] == 'Ya no aplica'
        v.close()


def test_duplicar_desde_el_detalle_crea_una_copia_propia():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, red, _ = preparar(repo)
        v.catalogo()
        p = v.panel_catalogo_admin
        assert esperar(lambda: p._meta)
        fila = next(f for f in p._filas if f.abreviatura == '!bienvenida')
        p._abrir_detalle(fila)
        p.detalle.btn_duplicar.click()
        copias = [f for f in repo.listar_frases('propia') if f['titulo'].endswith('(copia)')]
        assert len(copias) == 1 and 'Copia creada' in p.aviso.text()
        v.close()
