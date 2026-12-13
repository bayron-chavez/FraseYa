"""Asistente dentro de WhatsApp Web: 3 opciones solo con datos de la empresa y puente local del panel."""
import json
import urllib.error
import urllib.request
from unittest.mock import Mock

import pytest

from fraseya.aplicacion.asistente_vivo import ServicioAsistenteVivo
from fraseya.aplicacion.empresa_ia import EmpresaIA
from fraseya.aplicacion.recomendaciones_ia import RecomendadorIA
from fraseya.infraestructura.puente_wsp import PuenteWhatsAppWeb
from fraseya.infraestructura.supabase import ErrorSupabase

WSP = 'https://web.whatsapp.com'
RESPUESTA = {'tema': 'Envíos', 'opciones': [{'tono': 'Directa', 'texto': 'Sí, enviamos.', 'fuente': 'Preguntas frecuentes'}]}


def servicio(cliente, **extra):
    resultados, errores = [], []
    s = ServicioAsistenteVivo(RecomendadorIA(cliente), lambda: [], resultados.append, al_error=errores.append, usar_opciones=True)
    s.activar()
    return s, resultados, errores


def test_opciones_usa_una_sola_consulta_y_oculta_telefonos():
    cliente = Mock()
    cliente.solicitar.return_value = RESPUESTA
    s, resultados, errores = servicio(cliente)
    s.analizar_mensajes(['Cliente: ¿Envían? Mi número es 300 123 4821'], asincrono=False)
    assert cliente.solicitar.call_count == 1 and not errores
    pedido = cliente.solicitar.call_args.args[2]
    assert pedido['modo'] == 'opciones' and '300 123' not in pedido['mensaje']
    assert resultados[0].opciones[0].motivo == 'Fuente: Preguntas frecuentes'


def test_sin_dato_de_la_empresa_no_inventa():
    cliente = Mock()
    cliente.solicitar.return_value = {'tema': 'Otro', 'opciones': []}
    s, resultados, errores = servicio(cliente)
    s.analizar_mensajes(['Cliente: ¿Venden pizzas?'], asincrono=False)
    assert not resultados and 'No tengo ese dato' in errores[0] and cliente.solicitar.call_count == 1


def test_si_el_servidor_es_antiguo_usa_el_camino_anterior():
    cliente = Mock()
    cliente.solicitar.side_effect = [ErrorSupabase('Formato inválido.', 400),
                                     {'titulo': 'Envío', 'categoria': 'General', 'contenido': 'Hola {nombre}, sí enviamos.'}]
    s, resultados, _ = servicio(cliente)
    s.analizar_mensajes(['Cliente: ¿Envían?'], asincrono=False)
    assert resultados and cliente.solicitar.call_args.args[2]['modo'] == 'generar'


def test_perfil_ampliado_solo_se_envia_si_tiene_datos():
    cliente = Mock()
    base = dict(nombre='A', servicios='B', horarios='', procedimientos='')
    EmpresaIA(cliente).guardar({**base, 'precios': '', 'preguntas': '', 'politicas': '', 'prohibido': ''})
    assert cliente.solicitar.call_args.args[2] == {'p_perfil': base}
    EmpresaIA(cliente).guardar({**base, 'precios': '$10'})
    assert cliente.solicitar.call_args.args[2]['p_perfil']['precios'] == '$10'


def pedir(puerto, ruta, origen=WSP, cuerpo=None):
    cabeceras = {'Origin': origen} if origen else {}
    if cuerpo is not None:
        cabeceras['Content-Type'] = 'application/json'
    p = urllib.request.Request(f'http://127.0.0.1:{puerto}{ruta}', data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                               headers=cabeceras)
    with urllib.request.urlopen(p, timeout=5) as r:
        return json.loads(r.read())


def test_el_panel_solo_lo_lee_whatsapp_web_y_avisa_que_esta_conectado():
    acciones = []
    puente = PuenteWhatsAppWeb(al_mensaje=None, puerto=0, al_accion=lambda a, chat: acciones.append((a, chat)))
    puerto = puente.iniciar()
    try:
        assert not puente.panel_conectado
        puente.publicar_panel('opciones', chat='Carlos', tema='Envíos', opciones=[])
        for origen in ('https://malo.example', None):
            with pytest.raises(urllib.error.HTTPError):
                pedir(puerto, '/panel', origen)
        assert not puente.panel_conectado
        assert pedir(puerto, '/panel')['chat'] == 'Carlos' and puente.panel_conectado
        pedir(puerto, '/accion', cuerpo={'accion': 'generar', 'chat': 'Carlos'})
        with pytest.raises(urllib.error.HTTPError):
            pedir(puerto, '/accion', cuerpo={'accion': 'enviar'})
    finally:
        puente.detener()
    assert acciones == [('generar', 'Carlos')]
