"""Moderación: una frase nueva queda bloqueada hasta que un administrador la apruebe."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.moderacion import BandejaModeracion, ServicioModeracion, analizar
from fraseya.infraestructura import RepositorioSQLite


class ClienteFalso:
    """Imita las funciones de Supabase que usa la moderación."""

    def __init__(self):
        self.propuestas = {}          # clave -> dict
        self.llamadas = []

    def solicitar(self, metodo, ruta, datos=None, **_):
        funcion = ruta.rsplit('/', 1)[-1]
        self.llamadas.append((funcion, datos))
        if funcion == 'fraseya_proponer':
            self.propuestas[datos['p_clave']] = {
                'id': 'id-' + datos['p_clave'], 'clave': datos['p_clave'], 'estado': 'pendiente', 'motivo': '',
                'autor_correo': 'ana@example.test', 'titulo': datos['p_titulo'], 'abreviatura': datos['p_abreviatura'],
                'contenido': datos['p_contenido'], 'categoria': datos['p_categoria'], 'creada': '2026-10-12'}
            return {'clave': datos['p_clave'], 'estado': 'pendiente'}
        if funcion == 'fraseya_mis_propuestas':
            return [{'clave': p['clave'], 'estado': p['estado'], 'motivo': p['motivo']}
                    for p in self.propuestas.values()]
        if funcion == 'fraseya_propuestas_listar':
            return [p for p in self.propuestas.values() if p['estado'] == datos['p_estado']]
        if funcion == 'fraseya_propuesta_resolver':
            for p in self.propuestas.values():
                if p['id'] == datos['p_id']:
                    p['estado'], p['motivo'] = datos['p_estado'], datos['p_motivo']
            return {'id': datos['p_id'], 'estado': datos['p_estado']}
        raise AssertionError(funcion)


def gestion(repo, moderada=True):
    g = GestionFrases(repo)
    g.exigir_aprobacion = moderada
    return g


class BloqueoTests(unittest.TestCase):
    def test_frase_nueva_de_usuario_queda_pendiente_y_no_es_utilizable(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            cat = g.categorias_propias()[0]['id']
            ident = g.crear('Saludo', '!hola', 'Hola {nombre}', cat)
            self.assertEqual(repo.obtener_frase(ident)['estado_moderacion'], 'pendiente')
            self.assertEqual(len(g.listar()), 1)            # se ve en la biblioteca…
            self.assertEqual(g.utilizables(), [])           # …pero no se puede usar

    def test_el_administrador_esta_exento(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo, moderada=False)
            cat = g.categorias_propias()[0]['id']
            g.crear('Saludo', '!hola', 'Hola', cat)
            self.assertEqual(len(g.utilizables()), 1)

    def test_editar_el_texto_vuelve_a_pendiente_pero_cambiar_categoria_no(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            cat = g.categorias_propias()[0]['id']
            ident = g.crear('Saludo', '!hola', 'Hola', cat)
            repo.establecer_moderacion(ident, 'aprobada', enviada=True, clave='k')
            g.editar(ident, 'Saludo', '!hola', 'Hola', cat)         # sin cambios
            self.assertEqual(repo.obtener_frase(ident)['estado_moderacion'], 'aprobada')
            g.editar(ident, 'Saludo', '!hola', 'Hola, ahora con enlace', cat)
            frase = repo.obtener_frase(ident)
            self.assertEqual((frase['estado_moderacion'], frase['moderacion_enviada']), ('pendiente', 0))

    def test_rechazada_y_con_cambios_tampoco_se_usan(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            cat = g.categorias_propias()[0]['id']
            a = g.crear('A', '!a', 'a', cat)
            b = g.crear('B', '!b', 'b', cat)
            repo.establecer_moderacion(a, 'rechazada', 'No permitido')
            repo.establecer_moderacion(b, 'cambios', 'Quite el enlace')
            self.assertEqual(g.utilizables(), [])

    def test_duplicar_una_aprobada_o_compartida_conserva_la_aprobacion(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            catalogo = repo.crear_catalogo('Central', 'compartida')
            categoria = repo.crear_categoria(catalogo, 'General')
            compartida = repo.crear_frase(categoria, 'Oficial', '!oficial', 'Texto oficial', 'compartida')
            copia = g.duplicar(compartida)
            self.assertEqual(repo.obtener_frase(copia)['estado_moderacion'], 'aprobada')
            propia = g.crear('Mía', '!mia', 'Mi texto', g.categorias_propias()[0]['id'])
            copia2 = g.duplicar(propia)                       # la original está pendiente
            self.assertEqual(repo.obtener_frase(copia2)['estado_moderacion'], 'pendiente')

    def test_deshacer_eliminacion_recupera_lo_aprobado(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            ident = g.crear('A', '!a', 'a', g.categorias_propias()[0]['id'])
            repo.establecer_moderacion(ident, 'aprobada')
            g.eliminar(ident)
            nueva = g.deshacer_eliminacion()
            self.assertEqual(repo.obtener_frase(nueva)['estado_moderacion'], 'aprobada')

    def test_lo_no_aprobado_no_se_publica_al_catalogo(self):
        from fraseya.aplicacion.publicacion import ServicioPublicacion
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo, moderada=False)
            cat = g.categorias_propias()[0]['id']
            g.crear('Buena', '!buena', 'Texto bueno', cat)
            malo = g.crear('Mala', '!mala', 'Texto malo', cat)
            repo.establecer_moderacion(malo, 'pendiente')
            grupos = ServicioPublicacion(repo, 'supabase', 'admin').recoger_categorias()
            abreviaturas = {f['abreviatura'] for g_ in grupos for f in g_['frases']}
            self.assertIn('!buena', abreviaturas)
            self.assertNotIn('!mala', abreviaturas)


class MigracionTests(unittest.TestCase):
    def test_base_de_la_version_1_gana_las_columnas_y_conserva_las_frases_aprobadas(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'vieja.db'
            with RepositorioSQLite(str(ruta)) as repo:
                g = GestionFrases(repo)
                g.crear('Antigua', '!vieja', 'Texto', g.categorias_propias()[0]['id'])
            # Simula una base anterior: sin columnas de moderación y user_version = 1.
            db = sqlite3.connect(ruta)
            db.executescript('''
                CREATE TABLE FRASE2 AS SELECT id,categoria_id,titulo,abreviatura,contenido,origen,actualizado FROM FRASE;
                DROP TABLE FRASE;
                CREATE TABLE FRASE (
                    id INTEGER PRIMARY KEY,
                    categoria_id INTEGER NOT NULL REFERENCES CATEGORIA(id) ON DELETE RESTRICT,
                    titulo TEXT NOT NULL, abreviatura TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    contenido TEXT NOT NULL, origen TEXT NOT NULL,
                    actualizado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                INSERT INTO FRASE SELECT * FROM FRASE2;
                DROP TABLE FRASE2;
                PRAGMA user_version = 1;''')
            db.close()
            with RepositorioSQLite(str(ruta)) as repo:
                frase = repo.listar_frases()[0]
                self.assertEqual(frase['estado_moderacion'], 'aprobada')
                self.assertEqual(repo.db.execute('PRAGMA user_version').fetchone()[0], 3)


class AnalisisTests(unittest.TestCase):
    def test_enlace_acortado_y_presion_son_de_riesgo_alto_y_medio(self):
        a = analizar('Promo', 'Aproveche, solo hoy, en bit.ly/oferta')
        self.assertEqual(a.nivel, 'Alto')
        self.assertEqual(len(a.fragmentos), 2)

    def test_datos_sensibles_son_de_riesgo_alto(self):
        self.assertEqual(analizar('Pago', 'Indíquenos el CVV y el número de la tarjeta').nivel, 'Alto')

    def test_amenaza_y_telefono_externo_son_de_riesgo_medio(self):
        self.assertEqual(analizar('Cobro', 'Tomaremos acciones legales').nivel, 'Medio')
        self.assertEqual(analizar('Contacto', 'Escriba al +57 300 123 4567').nivel, 'Medio')

    def test_texto_normal_es_bajo_y_sin_alertas(self):
        a = analizar('Saludo', 'Hola {nombre}, gracias por escribirnos.')
        self.assertEqual((a.nivel, a.alertas), ('Bajo', []))

    def test_variable_no_oficial_se_avisa(self):
        self.assertTrue(any('no oficiales' in t for _n, t in analizar('X', 'Hola {apodo}').alertas))


class ServicioTests(unittest.TestCase):
    def test_envia_lo_pendiente_una_sola_vez_y_trae_la_decision(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            ident = g.crear('Saludo', '!hola', 'Hola', g.categorias_propias()[0]['id'])
            cliente = ClienteFalso()
            servicio = ServicioModeracion(repo, cliente)
            servicio.sincronizar()
            servicio.sincronizar()
            self.assertEqual([f for f, _d in cliente.llamadas].count('fraseya_proponer'), 1)
            frase = repo.obtener_frase(ident)
            self.assertEqual((frase['estado_moderacion'], frase['moderacion_enviada']), ('pendiente', 1))
            propuesta = next(iter(cliente.propuestas.values()))
            propuesta['estado'] = 'aprobada'
            self.assertEqual(servicio.sincronizar(), 1)
            self.assertEqual(repo.obtener_frase(ident)['estado_moderacion'], 'aprobada')
            self.assertEqual(len(g.utilizables()), 1)

    def test_el_rechazo_trae_su_motivo(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            ident = g.crear('Promo', '!promo', 'bit.ly/x', g.categorias_propias()[0]['id'])
            cliente = ClienteFalso()
            servicio = ServicioModeracion(repo, cliente)
            servicio.sincronizar()
            propuesta = next(iter(cliente.propuestas.values()))
            propuesta.update(estado='rechazada', motivo='Los enlaces acortados no están permitidos.')
            servicio.sincronizar()
            frase = repo.obtener_frase(ident)
            self.assertEqual(frase['estado_moderacion'], 'rechazada')
            self.assertIn('enlaces acortados', frase['motivo_moderacion'])

    def test_editar_tras_un_rechazo_la_reenvia_con_la_misma_clave(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            cat = g.categorias_propias()[0]['id']
            ident = g.crear('Promo', '!promo', 'bit.ly/x', cat)
            cliente = ClienteFalso()
            servicio = ServicioModeracion(repo, cliente)
            servicio.sincronizar()
            clave = repo.obtener_frase(ident)['clave_remota']
            next(iter(cliente.propuestas.values())).update(estado='rechazada', motivo='No')
            servicio.sincronizar()
            g.editar(ident, 'Promo', '!promo', 'Oferta sin enlaces', cat)
            self.assertEqual(repo.obtener_frase(ident)['estado_moderacion'], 'pendiente')
            servicio.sincronizar()
            self.assertEqual(len(cliente.propuestas), 1)               # misma clave: se actualiza, no se duplica
            self.assertEqual(cliente.propuestas[clave]['contenido'], 'Oferta sin enlaces')
            self.assertEqual(cliente.propuestas[clave]['estado'], 'pendiente')

    def test_una_edicion_durante_el_envio_no_se_marca_como_enviada(self):
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            cat = g.categorias_propias()[0]['id']
            ident = g.crear('A', '!a', 'texto 1', cat)
            servicio = ServicioModeracion(repo, ClienteFalso())
            lote = servicio.preparar()
            enviadas, filas = servicio.transmitir(lote)
            g.editar(ident, 'A', '!a', 'texto 2', cat)                 # el usuario edita antes de que termine
            servicio.aplicar(enviadas, filas)
            self.assertEqual(repo.obtener_frase(ident)['moderacion_enviada'], 0)

    def test_sin_conexion_la_frase_sigue_pendiente_y_bloqueada(self):
        class Caido:
            def solicitar(self, *a, **k):
                raise ValueError('sin red')
        with RepositorioSQLite(':memory:') as repo:
            g = gestion(repo)
            g.crear('A', '!a', 'a', g.categorias_propias()[0]['id'])
            with self.assertRaises(ValueError):
                ServicioModeracion(repo, Caido()).sincronizar()
            self.assertEqual(g.utilizables(), [])
            self.assertEqual(len(repo.frases_por_enviar()), 1)


class BandejaTests(unittest.TestCase):
    def test_lista_con_analisis_y_resuelve(self):
        cliente = ClienteFalso()
        cliente.solicitar('POST', '/rpc/fraseya_proponer', {
            'p_clave': 'c' * 36, 'p_titulo': 'Promo', 'p_abreviatura': '!promo',
            'p_contenido': 'Entre a bit.ly/oferta solo hoy', 'p_categoria': 'Ventas'})
        bandeja = BandejaModeracion(cliente)
        pendientes = bandeja.listar('pendiente')
        self.assertEqual(len(pendientes), 1)
        self.assertEqual(pendientes[0].analisis.nivel, 'Alto')
        bandeja.resolver(pendientes[0].id, 'rechazada', 'Enlace acortado')
        self.assertEqual(bandeja.listar('pendiente'), [])
        self.assertEqual(bandeja.listar('rechazada')[0].motivo, 'Enlace acortado')

    def test_rechazar_o_pedir_cambios_exige_motivo(self):
        bandeja = BandejaModeracion(ClienteFalso())
        for estado in ('rechazada', 'cambios'):
            with self.assertRaises(ValueError):
                bandeja.resolver('x', estado, '   ')
        with self.assertRaises(ValueError):
            bandeja.resolver('x', 'pendiente', 'm')


if __name__ == '__main__':
    unittest.main()


class AutorYFechasTests(unittest.TestCase):
    def test_la_frase_creada_guarda_su_autor_y_su_fecha(self):
        with RepositorioSQLite(':memory:') as repo:
            g = GestionFrases(repo)
            g.autor_actual = 'admin@example.test'
            ident = g.crear('Saludo', '!hola', 'Hola', g.categorias_propias()[0]['id'])
            frase = repo.obtener_frase(ident)
            self.assertEqual(frase['autor'], 'admin@example.test')
            self.assertTrue(frase['creada'])

    def test_la_migracion_rellena_creada_con_la_fecha_existente(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'vieja.db'
            with RepositorioSQLite(str(ruta)) as repo:
                g = GestionFrases(repo)
                g.crear('Antigua', '!vieja', 'Texto', g.categorias_propias()[0]['id'])
            db = sqlite3.connect(ruta)
            db.executescript('''ALTER TABLE FRASE DROP COLUMN autor; ALTER TABLE FRASE DROP COLUMN creada; PRAGMA user_version = 2;''')
            db.close()
            with RepositorioSQLite(str(ruta)) as repo:
                frase = repo.listar_frases()[0]
                self.assertEqual(frase['autor'], '')
                self.assertEqual(frase['creada'], frase['actualizado'])


class MotivoObligatorioTests(unittest.TestCase):
    def test_toda_decision_exige_motivo_tambien_aprobar(self):
        bandeja = BandejaModeracion(ClienteFalso())
        for estado in ('aprobada', 'rechazada', 'cambios'):
            with self.assertRaises(ValueError):
                bandeja.resolver('x', estado, '   ')

    def test_listar_todas_trae_todos_los_estados_con_la_fecha_de_revision(self):
        cliente = ClienteFalso()
        for clave in ('a' * 36, 'b' * 36):
            cliente.solicitar('POST', '/rpc/fraseya_proponer', {
                'p_clave': clave, 'p_titulo': 'T', 'p_abreviatura': '!' + clave[:2], 'p_contenido': 'Hola', 'p_categoria': 'General'})
        primera = next(iter(cliente.propuestas.values()))
        primera.update(estado='aprobada', motivo='Cumple las normas', revisada='2026-10-12T10:00:00+00:00')

        original = cliente.solicitar

        def solicitar(metodo, ruta, datos=None, **kw):
            if ruta.endswith('fraseya_propuestas_listar') and datos['p_estado'] is None:
                return list(cliente.propuestas.values())
            return original(metodo, ruta, datos, **kw)
        cliente.solicitar = solicitar
        todas = BandejaModeracion(cliente).listar_todas()
        self.assertEqual(sorted(p.estado for p in todas), ['aprobada', 'pendiente'])
        self.assertEqual(next(p for p in todas if p.estado == 'aprobada').revisada, '2026-10-12T10:00:00+00:00')
