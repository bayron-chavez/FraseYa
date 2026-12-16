from unittest.mock import Mock

from fraseya.aplicacion.servicio_sincronizacion import COMPROBACION_RAPIDA_S, ServicioSincronizacion
from fraseya.infraestructura import RepositorioSQLite


class _Version:
    def __init__(self, version):
        self.version, self.autor, self.fecha, self.cantidad_frases = version, 'a@example.test', '2026-12-16', 1


class LectorRapido:
    identificador = 'supabase:prueba'

    def __init__(self, version):
        self.version = version
        self.remota_llamadas = self.completas = 0

    def version_remota(self):
        self.remota_llamadas += 1
        return self.version

    def leer_version(self):
        self.completas += 1
        return _Version(self.version)

    def leer(self):
        self.completas += 1
        return _Version(self.version), [{'nombre': 'General', 'color': '#2875e8', 'frases': [
            {'titulo': 'Hola', 'abreviatura': 'hola', 'contenido': 'Hola.'}]}]


def _servicio(repo, lector):
    return ServicioSincronizacion(repo, crear_lector=lambda: lector)


def test_sin_novedades_la_comprobacion_rapida_no_descarga_ni_escribe():
    with RepositorioSQLite(':memory:') as repo:
        lector = LectorRapido(1)
        s = _servicio(repo, lector)
        assert s.sincronizar().estado == 'actualizada'
        filas = len(repo.listar_sincronizaciones())
        lector.completas = 0
        r = s.sincronizar(rapida=True)
        assert r.silencioso and r.estado == 'sin_cambios'
        assert lector.completas == 0                              # no bajó el catálogo
        assert len(repo.listar_sincronizaciones()) == filas       # no llenó el historial


def test_si_hay_version_nueva_la_comprobacion_rapida_actualiza():
    with RepositorioSQLite(':memory:') as repo:
        lector = LectorRapido(1)
        s = _servicio(repo, lector)
        s.sincronizar()
        lector.version = 2
        r = s.sincronizar(rapida=True)
        assert r.estado == 'actualizada' and not r.silencioso
        assert max(c['version'] for c in repo.listar_catalogos('compartida')) == 2


def test_si_falla_la_consulta_rapida_sigue_el_camino_normal():
    with RepositorioSQLite(':memory:') as repo:
        lector = LectorRapido(1)
        s = _servicio(repo, lector)
        s.sincronizar()
        lector.version_remota = Mock(side_effect=OSError('sin red'))
        r = s.sincronizar(rapida=True)
        assert not r.silencioso            # la ruta normal decide (aquí: ya está al día) y lo registra


def test_el_ciclo_espera_pocos_segundos_cuando_el_origen_lo_permite():
    with RepositorioSQLite(':memory:') as repo:
        esperas = []
        s = ServicioSincronizacion(repo, crear_lector=lambda: LectorRapido(1),
                                   esperar=lambda seg: (esperas.append(seg), s._parada.set()))
        s._crear_local = lambda: RepositorioSQLite(':memory:')
        s.iniciar()
        s._hilo.join(timeout=5)
        assert esperas and esperas[0] == COMPROBACION_RAPIDA_S


def test_version_remota_lee_solo_el_numero():
    from fraseya.infraestructura.supabase import RepositorioSupabase
    cliente = Mock()
    cliente.solicitar.return_value = [{'version': 7}]
    r = RepositorioSupabase.__new__(RepositorioSupabase)
    r.cliente = cliente
    assert r.version_remota() == 7
    assert 'select=version' in cliente.solicitar.call_args[0][1]
    cliente.solicitar.return_value = []
    assert r.version_remota() is None


def test_tras_un_error_el_ciclo_usa_la_espera_de_reintento_y_no_los_5_segundos():
    from fraseya.aplicacion.servicio_sincronizacion import ESPERAS_TRAS_ERROR
    with RepositorioSQLite(':memory:') as repo:
        lector = LectorRapido(1)
        lector.version_remota = Mock(side_effect=OSError('sin red'))
        lector.leer_version = Mock(side_effect=OSError('sin red'))
        esperas = []
        s = ServicioSincronizacion(repo, crear_lector=lambda: lector,
                                   esperar=lambda seg: (esperas.append(seg), s._parada.set()))
        s._crear_local = lambda: RepositorioSQLite(':memory:')
        s.iniciar()
        s._hilo.join(timeout=5)
        assert esperas == [ESPERAS_TRAS_ERROR[0]]


def test_al_pedir_sincronizar_se_responde_aunque_no_haya_novedades(tmp_path):
    resultados = []
    with RepositorioSQLite(tmp_path / 'sync.db') as repo:
        lector = LectorRapido(1)
        s = ServicioSincronizacion(repo, crear_lector=lambda: lector, al_resultado=resultados.append,
                                   esperar=lambda seg: s._parada.set())
        assert s.sincronizar().estado == 'actualizada'
        s.solicitar()                      # el botón «Sincronizar ahora»
        s.iniciar()
        s._hilo.join(timeout=5)
    assert [r.estado for r in resultados] == ['sin_cambios']      # la interfaz deja de decir «Comprobando…»
    assert not resultados[0].silencioso
