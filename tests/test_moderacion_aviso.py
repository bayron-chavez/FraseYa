from types import SimpleNamespace
from unittest.mock import Mock

import pytest
pytest.importorskip('PySide6')
from fraseya.presentacion.qt_vista import VentanaQt as V


def _ventana(pagina='frases'):
    return SimpleNamespace(_insignia_moderacion=None, nav_moderacion=None, _poner_insignia=Mock(),
                           mostrar_aviso=Mock(), _pagina_actual=pagina, panel_moderacion=Mock())


def test_primera_lectura_con_pendientes_avisa_cuantas_hay():
    v = _ventana()
    V.mostrar_pendientes_moderacion(v, 2)
    v.mostrar_aviso.assert_called_once()
    assert '2' in v.mostrar_aviso.call_args[0][0]


def test_primera_lectura_sin_pendientes_no_avisa():
    v = _ventana()
    V.mostrar_pendientes_moderacion(v, 0)
    v.mostrar_aviso.assert_not_called()


def test_llega_una_frase_nueva_avisa():
    v = _ventana(pagina='moderacion')
    V.mostrar_pendientes_moderacion(v, 0)
    V.mostrar_pendientes_moderacion(v, 1)
    v.mostrar_aviso.assert_called_once()


def test_si_no_aumenta_no_avisa_otra_vez():
    v = _ventana()
    V.mostrar_pendientes_moderacion(v, 1)
    v.mostrar_aviso.reset_mock()
    V.mostrar_pendientes_moderacion(v, 1)
    V.mostrar_pendientes_moderacion(v, 0)
    v.mostrar_aviso.assert_not_called()


def test_recarga_automatica_no_repinta_si_nada_cambio_y_conserva_el_detalle():
    import os
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from fraseya.aplicacion.moderacion import BandejaModeracion
    from fraseya.presentacion.qt_moderacion import PanelModeracion

    def fila(i, estado='pendiente'):
        return {'id': f'6f0c1d3e-0000-4000-8000-00000000000{i}', 'autor_correo': 'x@example.test', 'titulo': f'T{i}',
                'abreviatura': f'a{i}', 'contenido': 'Hola.', 'categoria': 'General', 'estado': estado, 'motivo': '',
                'creada': '2026-12-16T13:02:29+00:00', 'revisada': None}

    filas = [fila(1)]
    cliente = Mock()
    cliente.solicitar.side_effect = lambda *a, **k: list(filas)

    class Hilo:
        def ejecutar(self, f, cb):
            cb(f(), None)

    p = PanelModeracion(BandejaModeracion(cliente), trabajos=Hilo())
    p.recargar()
    p.motivo.setText('escrito a medias')
    p._pintar_lista = Mock(wraps=p._pintar_lista)
    p.recargar(silencioso=True)
    p._pintar_lista.assert_not_called()          # nada cambió: no se repinta
    assert p.motivo.text() == 'escrito a medias'
    filas.append(fila(2))
    p.recargar(silencioso=True)
    p._pintar_lista.assert_called_once()         # llegó una frase: la lista se actualiza
    assert len(p._propuestas) == 2
    assert p._actual.id.endswith('1')            # sigue seleccionada la que estaba revisando
    assert p.motivo.text() == 'escrito a medias'
    assert app is not None
