import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
pytest.importorskip('PySide6')
from unittest.mock import Mock
from PySide6.QtWidgets import QApplication, QWidget
from fraseya.presentacion import qt_extension
from fraseya.presentacion.qt_extension import (
    CONECTADA, NO_INSTALADA, SIN_CONEXION, DialogoExtension, estado_extension,
)


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_estado_segun_conexion_y_si_se_vio_antes():
    assert estado_extension(True, False) == CONECTADA
    assert estado_extension(True, True) == CONECTADA
    assert estado_extension(False, True) == SIN_CONEXION
    assert estado_extension(False, False) == NO_INSTALADA


def _dialogo(conectada, **kw):
    estado = {'v': conectada}
    padre = QWidget()
    kw.setdefault('instalada', lambda: False)   # no leer los navegadores reales en las pruebas
    d = DialogoExtension(padre, conectada=lambda: estado['v'], **kw)
    d._padre = padre  # el padre debe seguir vivo mientras dure la prueba
    return d, estado


def test_no_instalada_muestra_los_pasos(app):
    d, _ = _dialogo(False)
    assert d.estado() == NO_INSTALADA
    assert d.titulo.text() == 'Falta la extensión'
    assert not d.pasos.isHidden()
    assert 'No detectada' in d.etiqueta.text()
    d.close()


def test_instalada_sin_conexion_pide_recargar(app):
    d, _ = _dialogo(False, vista_antes=True)
    assert d.estado() == SIN_CONEXION
    assert d.titulo.text() == 'Recarga la extensión'
    assert 'Recargar' in d.explicacion.text()
    d.close()


def test_al_conectarse_cambia_a_todo_listo_y_avisa_una_sola_vez(app):
    avisos = Mock()
    ir = Mock()
    d, estado = _dialogo(False, al_conectada=avisos, al_asistente=ir)
    estado['v'] = True
    d.actualizar()
    d.actualizar()
    assert d.estado() == CONECTADA
    assert d.titulo.text() == 'Todo listo'
    assert d.pasos.isHidden()
    assert not d.btn_asistente.isHidden()
    avisos.assert_called_once()
    d.btn_asistente.click()
    ir.assert_called_once()
    d.close()


def test_copiar_direccion_segun_navegador(app):
    d, _ = _dialogo(False)
    d.copiar_direccion()
    assert QApplication.clipboard().text() == 'chrome://extensions'
    d.elegir_navegador('Edge')
    assert d.btn_copiar.text() == 'Copiar edge://extensions'
    d.copiar_direccion()
    assert QApplication.clipboard().text() == 'edge://extensions'
    d.close()


def test_carpeta_inexistente_avisa_en_lugar_de_fallar(app, tmp_path):
    d, _ = _dialogo(False, carpeta=tmp_path / 'no_existe')
    d.abrir_carpeta()
    assert not d.nota_carpeta.isHidden()
    d.close()


def test_carpeta_existente_se_abre(app, tmp_path, monkeypatch):
    abierta = Mock()
    monkeypatch.setattr(qt_extension.os, 'startfile', abierta, raising=False)
    d, _ = _dialogo(False, carpeta=tmp_path)
    d.abrir_carpeta()
    abierta.assert_called_once_with(str(tmp_path))
    assert d.nota_carpeta.isHidden()
    d.close()


def test_la_carpeta_de_la_extension_del_proyecto_existe():
    assert (qt_extension.carpeta_extension() / 'manifest.json').is_file()


def _ventana_falsa(repo, conectada, monkeypatch, vista=False, instalada_navegador=False):
    """Un objeto con lo mínimo de VentanaQt para probar la lógica del tutorial automático."""
    from types import SimpleNamespace
    from fraseya.presentacion.qt_vista import VentanaQt as V
    monkeypatch.setattr('fraseya.presentacion.qt_vista.extension_instalada', lambda: instalada_navegador)
    v = SimpleNamespace(panel_asistente=object(), gestion=SimpleNamespace(repo=repo),
                        extension_conectada=lambda: conectada, abrir_tutorial_extension=Mock())
    v._extension_conectada = lambda: V._extension_conectada(v)
    v._extension_vista = lambda: V._extension_vista(v)
    v._marcar_extension_vista = lambda: V._marcar_extension_vista(v)
    if vista:
        repo.guardar_configuracion('extension_vista', '1')
    return v, V


def test_tutorial_automatico_se_abre_una_sola_vez_si_nunca_se_conecto(monkeypatch):
    from fraseya.infraestructura import RepositorioSQLite
    with RepositorioSQLite(':memory:') as repo:
        v, V = _ventana_falsa(repo, False, monkeypatch)
        V.tutorial_extension_automatico(v)
        V.tutorial_extension_automatico(v)
        v.abrir_tutorial_extension.assert_called_once()


def test_tutorial_automatico_no_se_abre_si_la_extension_ya_esta_conectada(monkeypatch):
    from fraseya.infraestructura import RepositorioSQLite
    with RepositorioSQLite(':memory:') as repo:
        v, V = _ventana_falsa(repo, True, monkeypatch)
        V.tutorial_extension_automatico(v)
        v.abrir_tutorial_extension.assert_not_called()
        assert repo.leer_configuracion('extension_vista') == '1'


def test_tutorial_automatico_no_se_abre_si_ya_se_conecto_antes(monkeypatch):
    from fraseya.infraestructura import RepositorioSQLite
    with RepositorioSQLite(':memory:') as repo:
        v, V = _ventana_falsa(repo, False, monkeypatch, vista=True)
        V.tutorial_extension_automatico(v)
        v.abrir_tutorial_extension.assert_not_called()


def test_tutorial_automatico_no_se_abre_si_el_navegador_ya_la_tiene_cargada(monkeypatch):
    from fraseya.infraestructura import RepositorioSQLite
    with RepositorioSQLite(':memory:') as repo:
        v, V = _ventana_falsa(repo, False, monkeypatch, instalada_navegador=True)
        V.tutorial_extension_automatico(v)
        v.abrir_tutorial_extension.assert_not_called()


def test_instalada_en_el_navegador_cuenta_como_instalada_sin_conexion(app):
    d, _ = _dialogo(False, instalada=lambda: True)
    assert d.estado() == SIN_CONEXION
    assert d.titulo.text() == 'Recarga la extensión'
    d.close()


def test_extension_instalada_lee_los_perfiles_del_navegador(tmp_path):
    import json
    perfil = tmp_path / 'User Data' / 'Default'
    perfil.mkdir(parents=True)
    assert qt_extension.extension_instalada([tmp_path / 'User Data']) is False
    ajustes = {'extensions': {'settings': {
        'abc': {'path': 'C:\\\\otra\\\\cosa', 'manifest': {'name': 'Otra extensión'}},
        'def': {'path': 'C:\\\\Users\\\\u\\\\FraseYa\\\\extension_wsp', 'manifest': {'name': 'FraseYa · Lector WhatsApp Web'}}}}}
    (perfil / 'Secure Preferences').write_text(json.dumps(ajustes), encoding='utf-8')
    assert qt_extension.extension_instalada([tmp_path / 'User Data']) is True


def test_extension_instalada_ignora_archivos_dañados(tmp_path):
    perfil = tmp_path / 'User Data' / 'Profile 1'
    perfil.mkdir(parents=True)
    (perfil / 'Preferences').write_text('no es json', encoding='utf-8')
    assert qt_extension.extension_instalada([tmp_path / 'User Data']) is False
    assert qt_extension.extension_instalada([tmp_path / 'no_existe']) is False
