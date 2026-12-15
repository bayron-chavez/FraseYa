from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.infraestructura.repositorio_sqlite import RepositorioSQLite


def test_orden_de_favoritas_se_guarda_y_sobrevive_al_cambiar_la_abreviatura():
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        categoria = g.categorias_propias()[0]['id']
        ids = [g.crear(t, f'/{t}', t, categoria) for t in ('a', 'b', 'c')]
        for ident in ids:
            g.alternar_favorita(ident)
        a, b, c = g.listar_favoritas()
        g.ordenar_favoritas([c, a, b])
        g.editar(c['id'], 'c', '/nueva', 'c', categoria)
        g.alternar_favorita(g.crear('d', '/d', 'd', categoria))
        assert [f['titulo'] for f in g.listar_favoritas()] == ['c', 'a', 'b', 'd']


def test_favoritas_guardadas_con_signo_siguen_valiendo_sin_el():
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.crear('a', 'hola', 'a', g.categorias_propias()[0]['id'])
        repo.guardar_configuracion('frases_favoritas', '["[\\"propia\\", \\"!hola\\"]"]')
        assert [f['titulo'] for f in g.listar_favoritas()] == ['a']


def test_ctrl_numero_solo_actua_en_whatsapp():
    from unittest.mock import Mock
    from fraseya.infraestructura.teclado_global import TecladoGlobal

    teclado = TecladoGlobal(Mock())
    teclado.al_favorita = Mock(return_value=True)
    teclado._modificadores = lambda: frozenset({'ctrl'})
    for titulo, esperado in (('WhatsApp', True), ('(3) WhatsApp - Google Chrome', True),
                             ('Cómo usar WhatsApp - Google Chrome', False), ('Documento - Word', False)):
        teclado._titulo_activo = lambda t=titulo: t
        assert teclado._es_atajo_de_favorita(0) is esperado
    teclado._titulo_activo = lambda: 'WhatsApp'
    teclado._modificadores = lambda: frozenset({'ctrl', 'shift'})
    assert teclado._es_atajo_de_favorita(0) is False

