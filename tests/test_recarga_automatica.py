import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
pytest.importorskip('PySide6')
from unittest.mock import Mock
from PySide6.QtWidgets import QApplication, QPushButton
from fraseya.aplicacion.cuentas import Cuenta
from fraseya.aplicacion.interacciones import Conversacion


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


class Hilo:
    def ejecutar(self, f, cb):
        cb(f(), None)


def _botones(panel):
    return [b.text() for b in panel.findChildren(QPushButton)]


def test_cuentas_se_recarga_sola_sin_repintar_si_nada_cambio(app):
    from fraseya.presentacion.qt_cuentas import PanelCuentas
    cuentas = [Cuenta('1', 'a@example.test', 'usuario', True, '2026-12-01T00:00:00+00:00', '', False)]
    servicio = Mock()
    servicio.cuentas.side_effect = lambda: list(cuentas)
    servicio.solicitudes.return_value = []
    p = PanelCuentas(servicio, trabajos=Hilo())
    assert 'Actualizar' not in _botones(p)
    p.recargar()
    p._pintar_todo = Mock(wraps=p._pintar_todo)
    p.recargar(silencioso=True)
    p._pintar_todo.assert_not_called()
    cuentas.append(Cuenta('2', 'b@example.test', 'usuario', True, '2026-12-02T00:00:00+00:00', '', False))
    p.recargar(silencioso=True)
    p._pintar_todo.assert_called_once()
    assert len(p.cuentas) == 2


def test_cuentas_error_en_recarga_silenciosa_no_molesta(app):
    from fraseya.presentacion.qt_cuentas import PanelCuentas
    servicio = Mock()
    servicio.cuentas.side_effect = OSError('sin red')
    servicio.solicitudes.return_value = []

    class HiloConError:
        def ejecutar(self, f, cb):
            try:
                cb(f(), None)
            except Exception as e:
                cb(None, e)

    p = PanelCuentas(servicio, trabajos=HiloConError())
    p.recargar(silencioso=True)
    assert p.aviso.text() == ''
    p.recargar()
    assert 'sin red' in p.aviso.text()


def test_interacciones_se_recarga_sola_sin_repintar_si_nada_cambio(app):
    from fraseya.presentacion.qt_interacciones import PanelInteracciones
    convs = [Conversacion('u1', 'a@example.test', 'c1', 'Cliente', 'hola', 'cliente', '2026-12-16T10:00:00+00:00',
                          '2026-12-16T10:05:00+00:00', 2, 0)]
    consulta = Mock()
    consulta.estado.return_value = (True, 90)
    consulta.conversaciones.side_effect = lambda desde: list(convs)
    consulta.mensajes.return_value = []
    p = PanelInteracciones(consulta, trabajos=Hilo())
    assert 'Actualizar' not in _botones(p)
    p.recargar()
    p._pintar_lista = Mock(wraps=p._pintar_lista)
    p.recargar(silencioso=True)
    p._pintar_lista.assert_not_called()
    convs.append(Conversacion('u2', 'b@example.test', 'c2', 'Otro', 'buenas', 'cliente', '2026-12-16T10:10:00+00:00',
                              '2026-12-16T10:11:00+00:00', 1, 0))
    p.recargar(silencioso=True)
    assert len(p._conversaciones) == 2
