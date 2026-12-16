from unittest.mock import Mock

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.moderacion import ServicioModeracion, describir_cambios
from fraseya.infraestructura import RepositorioSQLite

FILA = {'clave': '11111111-1111-4111-8111-111111111111', 'estado': 'cambios', 'motivo': 'Falta el saludo',
        'titulo': 'Saludo', 'abreviatura': 'hola', 'contenido': 'Buenos días.', 'categoria': 'General'}


def _servicio(repo, filas):
    cliente = Mock()
    cliente.solicitar.return_value = filas
    return ServicioModeracion(repo, cliente)


def test_recupera_la_frase_con_cambios_pedidos_en_un_equipo_sin_ella():
    with RepositorioSQLite(':memory:') as repo:
        s = _servicio(repo, [dict(FILA)])
        assert s.sincronizar() == 1
        propias = repo.listar_frases('propia')
        assert [(f['titulo'], f['abreviatura'], f['estado_moderacion'], f['motivo_moderacion']) for f in propias] == [
            ('Saludo', 'hola', 'cambios', 'Falta el saludo')]
        assert propias[0]['clave_remota'] == FILA['clave'] and propias[0]['moderacion_enviada'] == 1
        assert 'Piden cambios en «Saludo»' in describir_cambios(s.ultimos_cambios)
        # Puede editarla: GestionFrases la trata como cualquier frase propia.
        g = GestionFrases(repo)
        g.exigir_aprobacion = True
        g.editar(propias[0]['id'], 'Saludo', 'hola', 'Buenos días, ¿en qué le ayudo?', propias[0]['categoria_id'])
        assert repo.obtener_frase(propias[0]['id'])['estado_moderacion'] == 'pendiente'
        # Al reenviarla, el servidor la deja en revisión; en la ronda siguiente no se duplica.
        s.cliente.solicitar.return_value = [dict(FILA, estado='pendiente', motivo='')]
        s.sincronizar()
        assert len(repo.listar_frases('propia')) == 1


def test_no_recupera_lo_aprobado_ni_lo_que_el_usuario_elimino():
    with RepositorioSQLite(':memory:') as repo:
        aprobada = dict(FILA, clave='22222222-2222-4222-8222-222222222222', abreviatura='otra', estado='aprobada')
        s = _servicio(repo, [dict(FILA), aprobada])
        s.sincronizar()
        assert [f['abreviatura'] for f in repo.listar_frases('propia')] == ['hola']
        ident = repo.listar_frases('propia')[0]['id']
        repo.eliminar_frase(ident)
        assert repo.claves_descartadas() == [FILA['clave']]
        s.sincronizar()
        assert repo.listar_frases('propia') == []       # no resucita


def test_no_pisa_una_abreviatura_que_ya_existe_y_tolera_un_servidor_sin_la_migracion():
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.crear('Mía', 'hola', 'Texto', g.categorias_propias()[0]['id'])
        s = _servicio(repo, [dict(FILA)])
        s.sincronizar()
        assert [f['titulo'] for f in repo.listar_frases('propia')] == ['Mía']
    with RepositorioSQLite(':memory:') as repo:
        sin_contenido = {k: FILA[k] for k in ('clave', 'estado', 'motivo')}
        assert _servicio(repo, [sin_contenido]).sincronizar() == 0
        assert repo.listar_frases('propia') == []
