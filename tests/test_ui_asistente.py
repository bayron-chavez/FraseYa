"""Sección «Asistente IA»: entrenamiento solo del administrador, preguntas, reglas y prueba."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from unittest.mock import Mock

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from fraseya.aplicacion import entrenamiento as ent
from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.sesion import Sesion
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_vista import VentanaQt

PERFIL = {'nombre': 'Mi Empresa', 'servicios': 'Internet', 'horarios': '', 'procedimientos': '', 'preguntas': 'Nota libre'}


def test_pares_y_reglas_ida_y_vuelta():
    texto = ent.escribir_pares([('¿Tienen garantía?', 'Sí, 6 meses.\nPor fallas.'), ('¿Envían?', 'Sí.')], 'Nota libre')
    pares, notas = ent.leer_pares(texto)
    assert pares == [('¿Tienen garantía?', 'Sí, 6 meses.\nPor fallas.'), ('¿Envían?', 'Sí.')] and notas == 'Nota libre'
    assert ent.leer_reglas('basura') == ent.REGLAS_DEFECTO
    assert ent.leer_reglas('{"largo":"media","emojis":"inventado"}')['emojis'] == 'pocos'


def ventana(repo, rol):
    perfil = dict(PERFIL)
    cliente = Mock()

    def solicitar(metodo, ruta, datos=None, **_):
        if ruta.endswith('empresa_ia_leer'):
            return dict(perfil)
        if ruta.endswith('empresa_ia_guardar'):
            perfil.clear()
            perfil.update(datos['p_perfil'])
            return None
        if ruta.endswith('fraseya-ia'):
            return {'tema': 'Garantía', 'opciones': [{'tono': 'Directa', 'texto': '<b>Sí</b> 👋', 'fuente': 'Preguntas'}]}
        return []
    cliente.solicitar.side_effect = solicitar
    auth = Mock()
    auth.cliente = cliente
    v = VentanaQt(GestionFrases(repo), demostracion=False, autenticacion=auth,
                  sesion=Sesion('uno@example.test', rol, 'token'))
    return v, perfil


def esperar(condicion):
    for _ in range(100):
        QApplication.processEvents()
        if condicion():
            return True
        QTest.qWait(30)
    return False


def test_el_administrador_guarda_preguntas_y_reglas_y_prueba():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, perfil = ventana(repo, 'administrador')
        v.abrir_ia()
        panel = v.panel_asistente
        assert v.paginas.currentWidget() is panel and esperar(lambda: panel.perfil is not None)
        panel.editar_par(None)
        panel.pregunta.setText('¿Tienen garantía?')
        panel.respuesta.setPlainText('Sí, 6 meses.')
        panel.guardar_par()
        assert esperar(lambda: 'garantía' in perfil.get('preguntas', ''))
        assert perfil['preguntas'].startswith('Nota libre') and perfil['nombre'] == 'Mi Empresa'
        assert esperar(lambda: not panel._ocupado)
        panel.combos['largo'].setCurrentIndex(panel.combos['largo'].findData('media'))
        panel.guardar_reglas()
        assert esperar(lambda: ent.leer_reglas(perfil.get('reglas'))['largo'] == 'media')
        assert 'garantía' in perfil['preguntas']
        assert esperar(lambda: not panel._ocupado)
        panel.abrir_varias()
        panel.varias.setPlainText('P: ¿Envían?\nR: Sí.\n\nP: ¿tienen garantía?\nR: Sí, 12 meses.')
        panel.guardar_varias()
        assert esperar(lambda: not panel._ocupado and len(panel._pares) == 2)
        assert '12 meses' in perfil['preguntas'] and '6 meses' not in perfil['preguntas']
        assert panel.cuadros['nombre'][1].text() == 'Listo' and panel.cuadros['precios'][1].text() == 'Falta'
        panel.abrir_tema('precios')
        panel.tema_texto.setPlainText('Plan 600: $13.990')
        panel.abrir_tema('horarios')
        panel.abrir_tema('precios')
        assert panel.tema_texto.toPlainText() == 'Plan 600: $13.990'
        assert esperar(lambda: not panel._ocupado)
        panel.guardar_tema()
        assert esperar(lambda: not panel._ocupado and panel.cuadros['precios'][1].text() == 'Listo')
        assert perfil['precios'] == 'Plan 600: $13.990' and 'garantía' in perfil['preguntas']
        panel.consulta.setText('¿Tienen garantía?')
        panel.probar()
        assert esperar(lambda: not panel._probando)
        textos = [e for e in panel.chat.widget().findChildren(QLabel) if e.text() == '<b>Sí</b> 👋']
        assert textos and textos[0].textFormat() == Qt.PlainText
        v.close()


def test_el_usuario_no_ve_el_entrenamiento():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, _ = ventana(repo, 'usuario')
        v.abrir_ia()
        panel = v.panel_asistente
        assert not hasattr(panel, 'pestanas') and panel.estado_titulo.text() == 'Asistente apagado'
        panel.btn_activar.click()
        assert v.panel_ia.btn_vivo.isChecked() and panel.estado_titulo.text() == 'Listo para ayudarle'
        v.close()


def test_importar_un_archivo_completo_pide_confirmacion(tmp_path):
    import json
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        v, perfil = ventana(repo, 'administrador')
        v.abrir_ia()
        panel = v.panel_asistente
        assert esperar(lambda: panel.perfil is not None)
        ruta = tmp_path / 'e.json'
        ruta.write_text(json.dumps({'precios': 'Plan $1', 'preguntas': 'P: ¿Envían?\nR: Sí.', 'reglas': 'x', 'otra': 1}), encoding='utf-8')
        panel.revisar_archivo(str(ruta))
        assert panel.confirmar_importacion.isVisibleTo(panel) and 'precios' not in perfil
        panel.aplicar_importacion()
        assert esperar(lambda: perfil.get('precios') == 'Plan $1')
        assert 'Envían' in perfil['preguntas'] and 'Nota libre' in perfil['preguntas'] and 'reglas' not in perfil
        assert panel.cuadros['precios'][1].text() == 'Listo'
        (tmp_path / 'mal.json').write_text('[1]', encoding='utf-8')
        panel.revisar_archivo(str(tmp_path / 'mal.json'))
        assert 'no es un entrenamiento' in panel.aviso.text()
        v.close()
