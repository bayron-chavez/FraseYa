import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from unittest.mock import Mock

from fraseya.aplicacion.configuracion import Configuracion, INTERVALO_PREDETERMINADO
from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.moderacion import ServicioModeracion, describir_cambios
from fraseya.infraestructura import RepositorioSQLite


def test_describir_cambios_incluye_titulo_y_motivo():
    t = describir_cambios([('Saludo', 'cambios', 'Falta el nombre')])
    assert t == 'Piden cambios en «Saludo»: Falta el nombre.'
    assert describir_cambios([('A', 'aprobada', '')]) == '«A» fue aprobada.'
    assert 'rechazada: Es spam' in describir_cambios([('B', 'rechazada', 'Es spam')])
    assert describir_cambios([]) == ''


def test_describir_cambios_resume_cuando_son_muchos():
    cambios = [(f'F{i}', 'aprobada', '') for i in range(5)]
    assert describir_cambios(cambios).endswith('y 3 más.')


def test_aplicar_registra_que_cambio_para_avisar_al_usuario():
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.exigir_aprobacion = True
        ident = g.crear('Titulo', 'abc', 'Contenido', g.categorias_propias()[0]['id'])
        clave = {}

        def solicitar(metodo, ruta, datos=None):
            if ruta.endswith('fraseya_proponer'):
                clave['v'] = datos['p_clave']
                return {}
            return [{'clave': clave['v'], 'estado': 'cambios', 'motivo': 'Falta el saludo'}]

        cliente = Mock()
        cliente.solicitar.side_effect = solicitar
        servicio = ServicioModeracion(repo, cliente)
        assert servicio.sincronizar() == 1
        assert servicio.ultimos_cambios == [('Titulo', 'cambios', 'Falta el saludo')]
        # La frase sigue ahí, con su estado y el motivo, para que el autor la corrija.
        assert [f['titulo'] for f in g.listar()] == ['Titulo']
        assert repo.obtener_frase(ident)['motivo_moderacion'] == 'Falta el saludo'
        assert servicio.sincronizar() == 0
        assert servicio.ultimos_cambios == []


def test_sincronizacion_pasa_de_15_a_1_minuto_una_sola_vez():
    with RepositorioSQLite(':memory:') as repo:
        repo.guardar_configuracion('intervalo_sincronizacion_min', '15')
        Configuracion(repo).migrar_intervalo()
        assert Configuracion(repo).leer().intervalo_sincronizacion_min == INTERVALO_PREDETERMINADO == 1
        repo.guardar_configuracion('intervalo_sincronizacion_min', '15')   # ahora es una elección del usuario
        Configuracion(repo).migrar_intervalo()
        assert Configuracion(repo).leer().intervalo_sincronizacion_min == 15


def test_quien_eligio_otro_intervalo_lo_conserva():
    with RepositorioSQLite(':memory:') as repo:
        repo.guardar_configuracion('intervalo_sincronizacion_min', '30')
        Configuracion(repo).migrar_intervalo()
        assert Configuracion(repo).leer().intervalo_sincronizacion_min == 30


def _frase_con_estado(estado, motivo='Texto poco claro'):
    repo = RepositorioSQLite(':memory:')
    g = GestionFrases(repo)
    g.exigir_aprobacion = True
    cat = g.categorias_propias()[0]['id']
    ident = g.crear('Saludo', 'hola', 'Buenos días.', cat)
    repo.establecer_moderacion(ident, estado, motivo, enviada=True, clave='11111111-1111-4111-8111-111111111111')
    return repo, g, ident, cat


def test_guardar_una_frase_con_cambios_pedidos_la_reenvia_aunque_el_texto_sea_el_mismo():
    repo, g, ident, cat = _frase_con_estado('cambios')
    with repo:
        g.editar(ident, 'Saludo', 'hola', 'Buenos días.', cat)
        f = repo.obtener_frase(ident)
        assert (f['estado_moderacion'], f['motivo_moderacion'], f['moderacion_enviada']) == ('pendiente', '', 0)
        assert [x['id'] for x in repo.frases_por_enviar()] == [ident]


def test_guardar_una_frase_rechazada_tambien_la_reenvia():
    repo, g, ident, cat = _frase_con_estado('rechazada', 'No cumple')
    with repo:
        g.editar(ident, 'Saludo', 'hola', 'Buenos días, ¿en qué le ayudo?', cat)
        assert repo.obtener_frase(ident)['estado_moderacion'] == 'pendiente'


def test_una_frase_en_revision_o_aprobada_sin_cambios_no_cambia_de_estado():
    repo, g, ident, cat = _frase_con_estado('pendiente', '')
    with repo:
        g.editar(ident, 'Saludo', 'hola', 'Buenos días.', cat)
        f = repo.obtener_frase(ident)
        assert f['estado_moderacion'] == 'pendiente' and f['moderacion_enviada'] == 1   # no se reenvía sin motivo
