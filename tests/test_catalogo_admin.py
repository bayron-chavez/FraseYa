"""Administración del catálogo compartido: lectura, calidad, editar, mover, retirar y restaurar."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from fraseya.aplicacion.catalogo_admin import FilaCatalogo, ServicioCatalogoAdmin, calidad
from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.publicacion import ResultadoPublicacion
from fraseya.aplicacion.sesion import Sesion
from fraseya.infraestructura import RepositorioSQLite


class PublicacionFalsa:
    """Registra lo que se publicaría; no usa la red."""

    def __init__(self, historial, version=13):
        self.historial, self.version = historial, version

    def preparar(self, categorias, eliminar=(), operaciones_categorias=()):
        self.historial.append(('preparar', categorias, eliminar))
        return SimpleNamespace(cantidad_frases=5, version=self.version)

    def publicar(self, vista, confirmar_vacio=False):
        self.historial.append(('publicar', vista.version))
        return ResultadoPublicacion(vista.version, 'hoy', vista.cantidad_frases)


def servicio(repo, historial, cliente=None):
    auth = Mock()
    auth.cliente = cliente or Mock()
    sesion = Sesion('admin@example.test', 'administrador', 'tok')
    return ServicioCatalogoAdmin(repo, auth, sesion, crear_publicacion=lambda: PublicacionFalsa(historial))


def repo_con_catalogo(repo):
    g = GestionFrases(repo)
    g.autor_actual = 'admin@example.test'
    catalogo = repo.crear_catalogo('Central', 'compartida', version=12)
    general = repo.crear_categoria(catalogo, 'General', '#64748B')
    ventas = repo.crear_categoria(catalogo, 'Ventas', '#10b981')
    repo.crear_frase(general, 'Bienvenida', '!bienvenida', 'Hola, bienvenido.', 'compartida')
    repo.crear_frase(ventas, 'Descuento', '!verano', 'Descuento de verano.', 'compartida')
    g.crear('Garantía', '!garantia', 'Un año de garantía.', g.categorias_propias()[0]['id'])
    return g


class LecturaTests(unittest.TestCase):
    def test_instantanea_une_publicadas_y_nuevas_con_su_estado(self):
        with RepositorioSQLite(':memory:') as repo:
            repo_con_catalogo(repo)
            filas, categorias, version = servicio(repo, []).instantanea()
            estados = {f.abreviatura: f.estado for f in filas}
            self.assertEqual(estados, {'!bienvenida': 'publicada', '!verano': 'publicada', '!garantia': 'nueva'})
            self.assertEqual(version, 12)
            self.assertEqual({c['nombre']: c['frases'] for c in categorias}['General'], 1)
            nueva = next(f for f in filas if f.abreviatura == '!garantia')
            self.assertEqual(nueva.autor, 'admin@example.test')

    def test_lo_no_aprobado_no_aparece_como_nueva(self):
        with RepositorioSQLite(':memory:') as repo:
            g = repo_con_catalogo(repo)
            ident = g.crear('Pendiente', '!pend', 'Texto', g.categorias_propias()[0]['id'])
            repo.establecer_moderacion(ident, 'pendiente')
            filas, _c, _v = servicio(repo, []).instantanea()
            self.assertNotIn('!pend', [f.abreviatura for f in filas])

    def test_combinar_pone_autor_y_fechas_de_las_publicadas(self):
        with RepositorioSQLite(':memory:') as repo:
            repo_con_catalogo(repo)
            s = servicio(repo, [])
            filas, _c, _v = s.instantanea()
            meta = {'!bienvenida': {'autor': 'ana@example.test', 'creada': '2026-09-03T10:00:00+00:00', 'editada': None}}
            s.combinar(filas, meta)
            bienvenida = next(f for f in filas if f.abreviatura == '!bienvenida')
            self.assertEqual((bienvenida.autor, bienvenida.creada), ('ana@example.test', '2026-09-03T10:00:00+00:00'))
            self.assertEqual(next(f for f in filas if f.abreviatura == '!verano').autor, '')


class CalidadTests(unittest.TestCase):
    def fila(self, ab, texto, titulo='T'):
        return FilaCatalogo(titulo, ab, texto, 'General', '#000000', 'publicada')

    def test_detecta_frases_casi_iguales(self):
        alertas = calidad([self.fila('!hola', 'Hola, gracias por escribirnos.'), self.fila('!bienvenida', 'Hola, gracias por escribirnos!'),
                           self.fila('!otra', 'Atendemos de lunes a viernes de 9 a 18 horas.')])
        self.assertTrue(any(a.tipo == 'parecidas' and set(a.abreviaturas) == {'!hola', '!bienvenida'} for a in alertas))

    def test_detecta_frases_identicas_y_riesgo(self):
        alertas = calidad([self.fila('!a', 'Entre a bit.ly/oferta'), self.fila('!b', 'Entre a bit.ly/oferta')])
        self.assertTrue(any(a.titulo == 'Frases idénticas' for a in alertas))
        self.assertTrue(any(a.tipo == 'riesgo' and a.nivel == 'Alto' for a in alertas))

    def test_un_catalogo_limpio_no_da_alertas(self):
        self.assertEqual(calidad([self.fila('!a', 'Hola {nombre}, gracias.'), self.fila('!b', 'Atendemos de 9 a 18 horas.')]), [])


class OperacionesTests(unittest.TestCase):
    def test_editar_publica_la_frase_en_su_categoria_y_registra_la_edicion(self):
        with RepositorioSQLite(':memory:') as repo:
            historial, cliente = [], Mock()
            s = servicio(repo, historial, cliente)
            resultado = s.editar('!bienvenida', 'Bienvenida nueva', 'Texto nuevo', 'General', '#64748B')
            aporte = historial[0][1]
            self.assertEqual(aporte[0]['nombre'], 'General')
            self.assertEqual(aporte[0]['frases'][0], {'titulo': 'Bienvenida nueva', 'abreviatura': '!bienvenida', 'contenido': 'Texto nuevo'})
            self.assertEqual(resultado.version, 13)
            ruta = cliente.solicitar.call_args[0][1]
            self.assertTrue(ruta.endswith('fraseya_meta_registrar'))

    def test_editar_exige_titulo_texto_y_categoria(self):
        with RepositorioSQLite(':memory:') as repo:
            s = servicio(repo, [])
            for args in (('!a', '  ', 'x', 'General'), ('!a', 't', '', 'General'), ('!a', 't', 'x', ' ')):
                with self.assertRaises(ValueError):
                    s.editar(*args, '#000000')

    def test_mover_publica_todas_en_la_categoria_destino(self):
        with RepositorioSQLite(':memory:') as repo:
            historial = []
            s = servicio(repo, historial)
            s.mover([{'titulo': 'A', 'abreviatura': '!a', 'contenido': 'a'}, {'titulo': 'B', 'abreviatura': '!b', 'contenido': 'b'}],
                    'Ventas', '#10b981')
            frases = historial[0][1][0]['frases']
            self.assertEqual([f['abreviatura'] for f in frases], ['!a', '!b'])
            with self.assertRaises(ValueError):
                s.mover([], 'Ventas', '#10b981')

    def test_retirar_publica_sin_la_frase_y_deja_constancia(self):
        with RepositorioSQLite(':memory:') as repo:
            historial, cliente = [], Mock()
            s = servicio(repo, historial, cliente)
            s.retirar({'titulo': 'Descuento', 'abreviatura': '!verano', 'contenido': 'Descuento de verano.',
                       'categoria': 'Ventas', 'autor': 'ana@example.test'}, 'Campaña terminada')
            self.assertEqual(historial[0][2], ('!verano',))
            datos = cliente.solicitar.call_args[0][2]
            self.assertEqual((datos['p_abreviatura'], datos['p_motivo']), ('!verano', 'Campaña terminada'))

    def test_si_falla_el_registro_avisa_pero_no_deshace_la_publicacion(self):
        with RepositorioSQLite(':memory:') as repo:
            cliente = Mock()
            cliente.solicitar.side_effect = ValueError('sin red')
            resultado = servicio(repo, [], cliente).retirar({'titulo': 'D', 'abreviatura': '!d', 'contenido': 'x', 'categoria': 'Ventas'})
            self.assertEqual(resultado.version, 13)
            self.assertEqual(len(resultado.avisos), 1)

    def test_restaurar_vuelve_a_publicar_y_borra_el_registro(self):
        with RepositorioSQLite(':memory:') as repo:
            historial, cliente = [], Mock()
            s = servicio(repo, historial, cliente)
            s.restaurar({'id': 'abc', 'titulo': 'Descuento', 'abreviatura': '!verano', 'contenido': 'Descuento.',
                         'categoria': 'Ventas', 'autor': 'ana@example.test', 'creada': None})
            self.assertEqual(historial[0][1][0]['frases'][0]['abreviatura'], '!verano')
            rutas = [c[0][1].rsplit('/', 1)[-1] for c in cliente.solicitar.call_args_list]
            self.assertIn('fraseya_retirada_eliminar', rutas)


if __name__ == '__main__':
    unittest.main()


class PublicarUnaFrase(unittest.TestCase):
    def test_publica_solo_esa_frase_y_registra_autor_sin_fecha_de_edicion(self):
        with RepositorioSQLite(':memory:') as repo:
            historial, cliente = [], Mock()
            resultado = servicio(repo, historial, cliente).publicar_frase({
                'titulo': 'Garantía', 'abreviatura': '!garantia', 'contenido': 'Un año.', 'categoria': 'Postventa',
                'color': '#2875e8', 'autor': 'admin@example.test', 'creada': '2026-10-12 10:00:00'})
            self.assertEqual(historial[0][1][0]['nombre'], 'Postventa')
            self.assertEqual([f['abreviatura'] for f in historial[0][1][0]['frases']], ['!garantia'])
            datos = cliente.solicitar.call_args[0][2]['p_frases'][0]
            self.assertEqual(datos['autor'], 'admin@example.test')
            self.assertNotIn('editada', datos)
            self.assertEqual(resultado.version, 13)

    def test_exige_titulo_contenido_y_categoria(self):
        with RepositorioSQLite(':memory:') as repo:
            with self.assertRaises(ValueError):
                servicio(repo, []).publicar_frase({'titulo': 'T', 'abreviatura': '!a', 'contenido': ' ', 'categoria': 'General'})


class SincronizacionConPropiaPublicada(unittest.TestCase):
    def test_la_copia_propia_identica_pasa_a_ser_compartida_en_vez_de_dar_conflicto(self):
        from fraseya.aplicacion.servicio_sincronizacion import ServicioSincronizacion
        from fraseya.aplicacion.formato_catalogo import serializar, leer_version
        with RepositorioSQLite(':memory:') as repo:
            g = GestionFrases(repo)
            g.crear('Garantía', '!garantia', 'Un año.', g.categorias_propias()[0]['id'])
            g.crear('Otra', '!otra', 'Texto distinto.', g.categorias_propias()[0]['id'])
            categorias = [{'nombre': 'General', 'color': '#64748B', 'frases': [
                {'titulo': 'Garantía', 'abreviatura': '!garantia', 'contenido': 'Un año.'}]}]
            datos, meta = serializar(categorias, 1, 'admin', '2026-10-12T10:00:00+00:00')
            version = leer_version(meta)
            lector = Mock()
            lector.identificador = 'x'
            lector.leer_version.return_value = version
            lector.leer.return_value = (version, categorias)
            resultado = ServicioSincronizacion(repo, lambda: lector).sincronizar()
            self.assertEqual(resultado.estado, 'actualizada')
            self.assertEqual([f['abreviatura'] for f in repo.listar_frases('compartida')], ['!garantia'])
            self.assertEqual([f['abreviatura'] for f in repo.listar_frases('propia')], ['!otra'])

    def test_si_el_texto_difiere_sigue_siendo_conflicto(self):
        from fraseya.aplicacion.servicio_sincronizacion import ServicioSincronizacion
        from fraseya.aplicacion.formato_catalogo import serializar, leer_version
        with RepositorioSQLite(':memory:') as repo:
            g = GestionFrases(repo)
            g.crear('Garantía', '!garantia', 'Dos años.', g.categorias_propias()[0]['id'])
            categorias = [{'nombre': 'General', 'color': '#64748B', 'frases': [
                {'titulo': 'Garantía', 'abreviatura': '!garantia', 'contenido': 'Un año.'}]}]
            datos, meta = serializar(categorias, 1, 'admin', '2026-10-12T10:00:00+00:00')
            version = leer_version(meta)
            lector = Mock()
            lector.identificador = 'x'
            lector.leer_version.return_value = version
            lector.leer.return_value = (version, categorias)
            resultado = ServicioSincronizacion(repo, lambda: lector).sincronizar()
            self.assertEqual(resultado.estado, 'error')
            self.assertEqual(len(repo.listar_frases('propia')), 1)
