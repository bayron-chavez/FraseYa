"""Registro de interacciones: ocultado de datos, captura, puente local y pantalla del administrador."""
import json
import os
import urllib.request
from datetime import datetime, timezone
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.interacciones import (CapturaInteracciones, censurar, frase_usada, momento, nombre_cliente)
from fraseya.aplicacion.sesion import Sesion
from fraseya.infraestructura import RepositorioSQLite
from fraseya.infraestructura.puente_wsp import PuenteWhatsAppWeb
from fraseya.presentacion.qt_vista import VentanaQt


def test_oculta_telefonos_tarjetas_y_claves_pero_no_textos_normales():
    assert censurar('Mi número es +57 300 123 4821') == 'Mi número es ··· 4821'
    assert '4111' not in censurar('Tarjeta 4111 1111 1111 1111')
    assert censurar('mi clave es 9876') == 'mi clave es [oculto]'
    assert censurar('Pedido 4821 listo de 9 a 18') == 'Pedido 4821 listo de 9 a 18'
    assert nombre_cliente('+57 300 123 4821') == 'Cliente ··· 4821'
    assert nombre_cliente('Carlos Ruiz') == 'Carlos Ruiz'


def test_hora_de_whatsapp_y_frase_usada():
    ahora = datetime(2027, 1, 1, tzinfo=timezone.utc)
    assert momento('14:02, 12/12/2026', ahora).startswith('2026-12-1')
    assert momento('sin hora', ahora) == ahora.isoformat()
    frases = [{'abreviatura': '!horario', 'contenido': 'Hola {nombre}, atendemos de lunes a viernes.'}]
    assert frase_usada('Hola Carlos, atendemos de lunes a viernes.', frases) == '!horario'
    assert frase_usada('Otra cosa', frases) is None


def test_la_captura_no_guarda_nada_desactivada_y_no_repite_mensajes():
    cliente = Mock()
    cliente.solicitar.return_value = {'activo': False}
    captura = CapturaInteracciones(cliente)
    captura.consultar_estado()
    assert captura.recibir('Carlos', [{'rol': 'cliente', 'texto': 'Hola', 'id': '1'}]) == 0 and not captura.hay_pendientes()

    cliente.solicitar.return_value = {'activo': True}
    captura.consultar_estado()
    mensaje = [{'rol': 'cliente', 'texto': 'Llame al 3001234821', 'id': '1'}]
    assert captura.recibir('+57 300 123 4821', mensaje) == 1
    assert captura.recibir('+57 300 123 4821', mensaje) == 0
    assert captura.enviar() == 1
    enviado = json.dumps(cliente.solicitar.call_args.args[2], ensure_ascii=False)
    assert '3001234821' not in enviado and '300 123' not in enviado


def test_el_puente_recibe_el_registro_solo_desde_whatsapp_web():
    recibido = []
    puente = PuenteWhatsAppWeb(al_mensaje=None, puerto=0, al_registro=lambda chat, m: recibido.append((chat, m)))
    puerto = puente.iniciar()
    try:
        cuerpo = json.dumps({'chat': 'Carlos', 'mensajes': [{'rol': 'agente', 'texto': 'Hola', 'id': 'x', 'hora': '14:02, 1/1/2027'},
                                                            {'rol': 'otro', 'texto': 'no'}]}).encode()
        peticion = urllib.request.Request(f'http://127.0.0.1:{puerto}/registro', data=cuerpo,
                                          headers={'Content-Type': 'application/json', 'Origin': 'https://web.whatsapp.com'})
        assert urllib.request.urlopen(peticion, timeout=5).status == 200
    finally:
        puente.detener()
    assert recibido[0][0] == 'Carlos' and [m['rol'] for m in recibido[0][1]] == ['agente']


def test_el_administrador_ve_la_lista_y_el_chat_y_activar_pide_confirmacion():
    app = QApplication.instance() or QApplication([])
    estado = {'activo': False, 'dias': 90}
    cliente = Mock()

    def solicitar(metodo, ruta, datos=None, **_):
        f = ruta.rsplit('/', 1)[-1]
        if f == 'fraseya_interacciones_estado':
            return dict(estado)
        if f == 'fraseya_interacciones_configurar':
            estado['activo'] = datos['p_activo']
        if f == 'fraseya_interacciones_conversaciones':
            return [{'autor': 'a', 'autor_correo': 'ana@example.test', 'chat_clave': 'c', 'cliente': 'Carlos', 'ultimo': 'Gracias',
                     'ultimo_rol': 'cliente', 'inicio': '2026-12-12T14:00:00+00:00', 'fin': '2026-12-12T14:05:00+00:00', 'mensajes': 2, 'frases': 0}]
        if f == 'fraseya_interacciones_mensajes':
            return [{'rol': 'cliente', 'texto': '<b>Hola</b>', 'frase': None, 'enviado': '2026-12-12T14:00:00+00:00'},
                    {'rol': 'agente', 'texto': 'Buenas tardes', 'frase': None, 'enviado': '2026-12-12T14:05:00+00:00'}]
        return []
    cliente.solicitar.side_effect = solicitar
    with RepositorioSQLite(':memory:') as repo:
        auth = Mock()
        auth.cliente = cliente
        v = VentanaQt(GestionFrases(repo), demostracion=False, autenticacion=auth,
                      sesion=Sesion('admin@example.test', 'administrador', 't'))
        v.interacciones()
        panel = v.panel_interacciones
        for _ in range(100):
            QApplication.processEvents()
            if panel._mensajes:
                break
            QTest.qWait(30)
        assert v.nav_interacciones.isChecked() and not v._nav_botones['frases'].isChecked()
        assert [m['rol'] for m in panel._mensajes] == ['cliente', 'agente']
        etiquetas = panel._chat.widget().findChildren(type(panel.titulo_chat))
        assert any(e.text() == '<b>Hola</b>' and e.textFormat() == Qt.PlainText for e in etiquetas)
        panel.btn_registro.click()
        assert panel.confirmacion.isVisibleTo(panel) and estado['activo'] is False and 'informe' in panel.txt_confirmacion.text()
        panel.btn_confirmar.click()
        for _ in range(100):
            QApplication.processEvents()
            if estado['activo']:
                break
            QTest.qWait(30)
        assert estado['activo'] is True
        v.close()
