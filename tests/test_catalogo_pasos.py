"""Catálogo compartido: detalle de cambios, comparación y asistente de tres pasos."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import unittest
from unittest.mock import Mock

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.publicacion import ServicioPublicacion
from fraseya.aplicacion.sesion import Sesion
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_catalogo import diferencia
from fraseya.presentacion.qt_vista import VentanaQt


class LectorFalso:
    identificador = 'falso'

    def __init__(self, categorias, version=12):
        from fraseya.aplicacion.formato_catalogo import serializar, leer_version
        datos, meta = serializar(categorias, version, 'admin', '2026-10-10T00:00:00+00:00')
        self._version = leer_version(meta)
        self._categorias = categorias

    def leer_version(self):
        return self._version

    def leer(self):
        import copy
        return self._version, copy.deepcopy(self._categorias)


class ServicioDePrueba(ServicioPublicacion):
    def __init__(self, repo, lector):
        super().__init__(repo, 'falso', 'admin@example.test', autorizar_eliminacion=lambda: None)
        self._lector_falso = lector

    def _lector(self):
        return self._lector_falso


def catalogo_publicado():
    return [{'nombre': 'General', 'color': '#64748B', 'frases': [
        {'titulo': 'Horario', 'abreviatura': '!horario', 'contenido': 'Atendemos de 9 a 18 horas.'},
        {'titulo': 'Verano', 'abreviatura': '!verano', 'contenido': 'Descuento de verano.'}]}]


class CambiosTests(unittest.TestCase):
    def preparar(self, repo, **kw):
        g = GestionFrases(repo)
        cat = g.categorias_propias()[0]['id']
        g.crear('Horario', '!horario', 'Atendemos de 8 a 19 horas.', cat)   # modificada
        g.crear('Garantía', '!garantia', 'Un año de garantía.', cat)        # nueva
        servicio = ServicioDePrueba(repo, LectorFalso(catalogo_publicado()))
        return servicio.preparar(**kw)

    def test_detalle_de_nuevas_y_modificadas(self):
        with RepositorioSQLite(':memory:') as repo:
            vista = self.preparar(repo)
            tipos = {c.abreviatura: c for c in vista.cambios}
            self.assertEqual(tipos['!garantia'].tipo, 'nueva')
            self.assertIsNone(tipos['!garantia'].antes)
            self.assertEqual(tipos['!horario'].tipo, 'modificada')
            self.assertEqual(tipos['!horario'].antes['contenido'], 'Atendemos de 9 a 18 horas.')
            self.assertEqual(tipos['!horario'].despues['contenido'], 'Atendemos de 8 a 19 horas.')
            self.assertEqual((vista.nuevas, vista.modificadas, vista.eliminadas), (1, 1, 0))

    def test_el_retiro_se_lista_como_retirada(self):
        with RepositorioSQLite(':memory:') as repo:
            servicio = ServicioDePrueba(repo, LectorFalso(catalogo_publicado()))
            vista = servicio.preparar([], eliminar=('!verano',))
            self.assertEqual([(c.tipo, c.abreviatura) for c in vista.cambios], [('retirada', '!verano')])
            self.assertIsNone(vista.cambios[0].despues)

    def test_sin_cambios_no_hay_detalle(self):
        with RepositorioSQLite(':memory:') as repo:
            servicio = ServicioDePrueba(repo, LectorFalso(catalogo_publicado()))
            self.assertEqual(servicio.preparar([]).cambios, ())


class DiferenciaTests(unittest.TestCase):
    def test_marca_lo_borrado_y_lo_agregado(self):
        antes, despues = diferencia('Atendemos de 9 a 18 horas.', 'Atendemos de 8 a 19 horas.')
        self.assertIn('line-through', antes)
        self.assertIn('font-weight:700', despues)
        self.assertIn('Atendemos', antes)
        self.assertIn('Atendemos', despues)

    def test_escapa_el_contenido(self):
        antes, despues = diferencia('hola', '<img src=x onerror=1>')
        self.assertNotIn('<img', despues)
        self.assertIn('&lt;img', despues)

    def test_textos_iguales_no_llevan_marcas(self):
        antes, despues = diferencia('igual', 'igual')
        self.assertEqual((antes, despues), ('igual', 'igual'))


def esperar(condicion, ms=3000):
    for _ in range(ms // 50):
        QApplication.processEvents()
        if condicion():
            return True
        QTest.qWait(50)
    return False


class AsistenteTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])

    def ventana(self, repo):
        g = GestionFrases(repo)
        cat = g.categorias_propias()[0]['id']
        g.crear('Horario', '!horario', 'Atendemos de 8 a 19 horas.', cat)
        g.crear('Garantía', '!garantia', 'Un año de garantía.', cat)
        auth = Mock()
        auth.cliente.perfil.return_value = {'rol': 'administrador'}
        v = VentanaQt(g, demostracion=False, autenticacion=auth, sesion=Sesion('admin@example.test', 'administrador', 'tok'))
        v.resize(1500, 900)
        v.show()
        QApplication.processEvents()
        return v

    def abrir_con_lector_falso(self, v):
        from fraseya.aplicacion import publicacion_supabase

        class Falso(ServicioDePrueba):
            def __init__(self, repo, auth, sesion):
                super().__init__(repo, LectorFalso(catalogo_publicado()))

            def publicar(self, vista, confirmar_vacio=False):
                from fraseya.aplicacion.publicacion import ResultadoPublicacion
                return ResultadoPublicacion(vista.version, 'hoy', vista.cantidad_frases)

        self.original = publicacion_supabase.PublicacionSupabase
        publicacion_supabase.PublicacionSupabase = Falso
        self.addCleanup(setattr, publicacion_supabase, 'PublicacionSupabase', self.original)
        v.publicar(False)
        return v.panel_catalogo

    def test_revisar_confirmar_y_publicado(self):
        with RepositorioSQLite(':memory:') as repo:
            v = self.ventana(repo)
            p = self.abrir_con_lector_falso(v)
            self.assertTrue(esperar(lambda: p._vista_previa is not None))
            self.assertIn('Versión 13', p.resumen_version.text())
            self.assertEqual(len(p._cambios()), 2)
            self.assertEqual(p._paginas.currentIndex(), 0)
            self.assertTrue(p.btn_continuar.isEnabled())
            # el primer cambio queda elegido y muestra su detalle
            self.assertTrue(p._detalle.isVisibleTo(p) and p._titulo_cambio.text())
            self.assertIn(p._tipo_cambio.text(), ('Nueva', 'Modificada'))
            p.btn_continuar.click()
            self.assertEqual(p._paginas.currentIndex(), 1)
            self.assertIn('versión 13', p.texto_confirmacion.text())
            p.btn_confirmar.click()
            self.assertTrue(esperar(lambda: p._paginas.currentIndex() == 2))
            self.assertIn('Publicado correctamente', p.titulo_publicado.text())
            v.close()

    def test_los_filtros_reducen_la_lista_y_el_detalle_compara(self):
        with RepositorioSQLite(':memory:') as repo:
            v = self.ventana(repo)
            p = self.abrir_con_lector_falso(v)
            self.assertTrue(esperar(lambda: p._vista_previa is not None))
            p._botones_filtro['modificada'].click()
            self.assertEqual(p._filtro, 'modificada')
            modificada = next(c for c in p._cambios() if c.tipo == 'modificada')
            p._elegir(modificada)
            self.assertIn('line-through', p._col_antes[3].text())
            self.assertIn('Atendemos', p._col_despues[3].text())
            v.close()

    def test_sin_cambios_no_deja_continuar(self):
        with RepositorioSQLite(':memory:') as repo:
            g = GestionFrases(repo)
            g.categorias_propias()
            auth = Mock()
            v = VentanaQt(g, demostracion=False, autenticacion=auth, sesion=Sesion('admin@example.test', 'administrador', 'tok'))
            v.show()
            p = self.abrir_con_lector_falso(v)
            self.assertTrue(esperar(lambda: p._vista_previa is not None))
            self.assertEqual(p._cambios(), [])
            self.assertFalse(p.btn_continuar.isEnabled())
            v.close()


if __name__ == '__main__':
    unittest.main()
