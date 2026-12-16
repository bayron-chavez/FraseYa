import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
pytest.importorskip('PySide6')
from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtWidgets import QApplication
from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.moderacion import Analisis, Propuesta
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_moderacion import PanelModeracion
from fraseya.presentacion.qt_vista import VentanaQt


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


class Hilo:
    def ejecutar(self, f, cb):
        try:
            cb(f(), None)
        except Exception as e:
            cb(None, e)


def _propuesta(abreviatura='hola'):
    return Propuesta('id-1', 'autor@example.test', 'Saludo', abreviatura, 'Buenos días.', 'General', 'pendiente', '',
                     '2026-12-16T10:00:00+00:00', Analisis())


def _panel(publicador, compartidas=()):
    orden = []
    bandeja = Mock()
    bandeja.listar_todas.return_value = [_propuesta()]
    bandeja.resolver.side_effect = lambda *a: orden.append('resolver')
    publicador.publicar_frase.side_effect = lambda *a: orden.append('publicar')
    p = PanelModeracion(bandeja, trabajos=Hilo(), publicador=publicador,
                        abreviaturas_compartidas=lambda: set(compartidas), color_categoria=lambda n: '#10b981')
    p.recargar()
    p.motivo.setText('Todo bien')
    return p, bandeja, orden


def test_aprobar_publica_primero_y_luego_resuelve(app):
    pub = Mock()
    p, bandeja, orden = _panel(pub)
    p._resolver('aprobada')
    assert orden == ['publicar', 'resolver']
    datos = pub.publicar_frase.call_args[0][0]
    assert (datos['abreviatura'], datos['categoria'], datos['color'], datos['autor']) == (
        'hola', 'General', '#10b981', 'autor@example.test')
    assert 'publicada' in p._aviso.text()


def test_si_la_abreviatura_ya_es_compartida_no_se_publica_ni_se_aprueba(app):
    pub = Mock()
    p, bandeja, orden = _panel(pub, compartidas={'HOLA'})
    p._resolver('aprobada')
    assert orden == []
    assert 'Ya existe una frase compartida' in p._aviso.text()


def test_si_falla_la_publicacion_no_se_aprueba(app):
    pub = Mock()
    p, bandeja, orden = _panel(pub)
    pub.publicar_frase.side_effect = ValueError('Sin conexión')
    p._resolver('aprobada')
    bandeja.resolver.assert_not_called()
    assert 'Sin conexión' in p._aviso.text()


def test_pedir_cambios_o_rechazar_no_publica(app):
    pub = Mock()
    p, bandeja, orden = _panel(pub)
    p._resolver('cambios')
    assert orden == ['resolver']
    pub.publicar_frase.assert_not_called()


def test_la_frase_que_crea_un_administrador_se_publica_al_guardarla(app):
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.autor_actual = 'admin@example.test'
        ident = g.crear('Saludo', 'hola', 'Buenos días.', g.categorias_propias()[0]['id'])
        publicar = Mock()
        avisos = []
        v = SimpleNamespace(gestion=g, panel_catalogo_admin=SimpleNamespace(servicio=SimpleNamespace(publicar_frase=publicar)),
                            trabajos=Hilo(), mostrar_aviso=lambda t, k='info': avisos.append(t))
        v._color_categoria = lambda nombre: None
        VentanaQt._publicar_creada(v, repo.obtener_frase(ident))
        datos = publicar.call_args[0][0]
        assert (datos['abreviatura'], datos['autor'], datos['titulo']) == ('hola', 'admin@example.test', 'Saludo')
        assert 'publicada' in avisos[-1]
        publicar.side_effect = ValueError('Sin conexión')
        VentanaQt._publicar_creada(v, repo.obtener_frase(ident))
        assert 'no se pudo publicar' in avisos[-1] and 'Sin conexión' in avisos[-1]


def test_una_frase_aprobada_antes_de_publicar_se_puede_compartir_con_un_clic(app):
    pub = Mock()
    bandeja = Mock()
    aprobada = _propuesta()
    aprobada.estado = 'aprobada'
    bandeja.listar_todas.return_value = [aprobada]
    compartidas = set()
    p = PanelModeracion(bandeja, trabajos=Hilo(), publicador=pub, abreviaturas_compartidas=lambda: compartidas,
                        color_categoria=lambda n: '#10b981')
    p.recargar()
    p.filtrar('aprobada')
    assert not p.btn_publicar.isHidden()
    p.btn_publicar.click()
    pub.publicar_frase.assert_called_once()
    assert pub.publicar_frase.call_args[0][0]['abreviatura'] == 'hola'
    assert p.btn_publicar.isHidden()
    # Si ya está compartida, el botón no aparece.
    compartidas.add('HOLA')
    p.filtrar('pendiente')
    p.filtrar('aprobada')
    assert p.btn_publicar.isHidden()
