from types import SimpleNamespace as N
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QApplication

from fraseya.aplicacion.cuentas import Cuenta, ServicioCuentas, Solicitud, correo_valido, pedir_cuenta
from fraseya.infraestructura.supabase import ClienteSupabase, ErrorSupabase

CLAVE_PUBLICA = 'sb_publishable_' + 'a' * 30


def servicio(respuestas):
    cliente = Mock()
    cliente.solicitar.side_effect = lambda metodo, ruta, datos=None, **_: respuestas(ruta, datos)
    return ServicioCuentas(cliente), cliente


def test_crear_cuenta_marca_la_solicitud_aprobada():
    s, cliente = servicio(lambda ruta, datos: {'id': 'x', 'clave': 'Ab3d-Ef5g-Hj7k'} if 'fraseya-cuentas' in ruta else True)
    r = s.crear(' Pedro@Example.test ', 'usuario', solicitud_id='sol-1')
    assert r['clave'] == 'Ab3d-Ef5g-Hj7k'
    rutas = [c.args[1] for c in cliente.solicitar.call_args_list]
    assert rutas == ['/functions/v1/fraseya-cuentas', '/rest/v1/rpc/fraseya_solicitud_resolver']
    assert cliente.solicitar.call_args_list[0].args[2] == {'accion': 'crear', 'correo': 'pedro@example.test', 'rol': 'usuario'}


def test_crear_valida_antes_de_llamar_al_servidor():
    s, cliente = servicio(lambda *_: {})
    for correo, rol in (('sin-arroba', 'usuario'), ('a@b.cl', 'dios')):
        with pytest.raises(ValueError):
            s.crear(correo, rol)
    cliente.solicitar.assert_not_called()


def test_los_codigos_del_servidor_se_traducen():
    def fallo(ruta, datos):
        error = ErrorSupabase('x', 409)
        error.motivo = 'correo_existente'
        raise error
    s, _ = servicio(fallo)
    with pytest.raises(ErrorSupabase, match='ya tiene una cuenta'):
        s.crear('a@b.cl', 'usuario')


def test_listados_ignoran_filas_raras():
    s, _ = servicio(lambda ruta, datos: [{'id': '1', 'correo': 'a@b.cl', 'rol': 'administrador', 'activo': True,
                                          'creada': '2026-01-01T00:00:00+00:00', 'clave_temporal': True}, 'basura', None]
                    if 'cuentas_listar' in ruta else [{'id': '9', 'correo': 'c@d.cl', 'estado': 'pendiente'}, 7])
    cuenta, = s.cuentas()
    assert cuenta == Cuenta('1', 'a@b.cl', 'administrador', True, '2026-01-01T00:00:00+00:00', '', True)
    solicitud, = s.solicitudes()
    assert solicitud.estado == 'pendiente' and solicitud.mensaje == ''


def test_rechazar_exige_motivo_y_cambiar_exige_rol():
    s, cliente = servicio(lambda *_: True)
    with pytest.raises(ValueError):
        s.rechazar('1', '   ')
    with pytest.raises(ValueError):
        s.cambiar('1', 'dios', True)
    s.rechazar('1', 'No es del equipo')
    assert cliente.solicitar.call_args.args[2] == {'p_id': '1', 'p_aprobada': False, 'p_motivo': 'No es del equipo'}


def test_pedir_cuenta_se_envia_sin_sesion_y_valida():
    cliente = Mock()
    pedir_cuenta(cliente, ' a@b.cl ', ' Soy nuevo ')
    cliente.solicitar.assert_called_once_with('POST', '/rest/v1/rpc/fraseya_solicitud_crear',
                                              {'p_correo': 'a@b.cl', 'p_mensaje': 'Soy nuevo'}, autenticado=False)
    for correo, mensaje in (('mal', ''), ('a@b.cl', 'x' * 301)):
        with pytest.raises(ValueError):
            pedir_cuenta(cliente, correo, mensaje)
    assert correo_valido('nombre@empresa.com') and not correo_valido('a b@c.cl')


def test_el_cliente_detecta_la_clave_temporal_sin_otra_consulta():
    llamadas = []

    def transporte(metodo, ruta, cuerpo, headers):
        llamadas.append(ruta)
        if 'grant_type=password' in ruta:
            return {'access_token': 'a' * 30, 'refresh_token': 'r' * 30, 'expires_in': 3600,
                    'user': {'user_metadata': {'cambiar_clave': True}}}
        if ruta.endswith('fraseya_perfil'):
            return [{'id': 'u', 'correo': 'a@b.cl', 'rol': 'usuario'}]
        return {}
    c = ClienteSupabase('https://proyecto.supabase.co', CLAVE_PUBLICA, transporte=transporte)
    c.entrar('a@b.cl', 'temporal-1')
    assert c.requiere_cambio_clave() and llamadas == ['/auth/v1/token?grant_type=password', '/rest/v1/rpc/fraseya_perfil']
    with pytest.raises(ErrorSupabase):
        c.cambiar_clave('corta')
    c.cambiar_clave('una-clave-larga')
    assert llamadas[-1] == '/auth/v1/user' and not c.requiere_cambio_clave()


def test_panel_cuentas_cuenta_pendientes_y_protege_la_propia_cuenta():
    from fraseya.presentacion.qt_cuentas import PanelCuentas
    from fraseya.presentacion.qt_temas import hoja_estilo
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(hoja_estilo())
    cuentas = [Cuenta('1', 'yo@example.test', 'administrador', True, '', '', False),
               Cuenta('2', 'otra@example.test', 'usuario', True, '', '', False)]
    sols = [Solicitud('a', 'nuevo@example.test', 'hola', 'pendiente', '', '', '', '')]
    cuenta = N(cuentas=lambda: cuentas, solicitudes=lambda: sols)
    conteo = []
    p = PanelCuentas(cuenta, trabajos=N(ejecutar=lambda op, fin: fin(op(), None)), al_contar=conteo.append, mi_correo='YO@example.test')
    p.recargar()
    assert conteo[-1] == 1 and 'Solicitudes · 1' in p.pestanas[1].text()
    assert not p.combo_rol.isEnabled() and not hasattr(p, 'btn_restablecer')     # es su propia cuenta
    p._elegir(cuentas[1])
    assert p.combo_rol.isEnabled() and p.btn_restablecer.isEnabled()
    p.close()
