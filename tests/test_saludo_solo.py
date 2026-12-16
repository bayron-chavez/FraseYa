from unittest.mock import Mock

import pytest

from fraseya.aplicacion.asistente_vivo import ServicioAsistenteVivo, es_solo_saludo


@pytest.mark.parametrize('texto', ['Holaa', 'Cliente: me compras una Pepsi\nCliente: Holaa', 'Buenas tardes', 'wena', 'HOLA!'])
def test_detecta_solo_saludo(texto):
    assert es_solo_saludo(texto)


@pytest.mark.parametrize('texto', ['hola quiero precio de tarjetas', 'Cliente: hola\nCliente: cuÃ¡nto cuesta el flyer', '', 'Holanda'])
def test_no_confunde_consultas_con_saludo(texto):
    assert not es_solo_saludo(texto)


def test_saludo_sin_datos_de_empresa_ofrece_tres_respuestas():
    recibido = []
    asistente = ServicioAsistenteVivo.__new__(ServicioAsistenteVivo)
    asistente._puede_emitir = lambda epoca: True
    asistente._notificar_resultado = recibido.append
    asistente._notificar_error = Mock()
    resultado = asistente._emitir_opciones({'tema': 'x', 'opciones': []}, 'Cliente: Holaa', 'Neutral', 'Normal', 0)
    assert resultado is not None and len(resultado.opciones) == 3
    assert not any('{nombre}' in o.frase['contenido'] for o in resultado.opciones)
    asistente._notificar_error.assert_not_called()


def test_consulta_real_sin_datos_sigue_avisando():
    asistente = ServicioAsistenteVivo.__new__(ServicioAsistenteVivo)
    asistente._puede_emitir = lambda epoca: True
    asistente._notificar_resultado = Mock()
    asistente._notificar_error = Mock()
    assert asistente._emitir_opciones({'tema': 'x', 'opciones': []}, 'Cliente: cuÃ¡nto cuesta un letrero', 'Neutral', 'Normal', 0) is None
    asistente._notificar_error.assert_called_once()

