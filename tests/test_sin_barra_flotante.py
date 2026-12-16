import importlib

import pytest

from fraseya.presentacion.qt_aplicacion import _SinBarra


def test_ya_no_existe_el_modulo_de_la_barra_flotante():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module('fraseya.presentacion.qt_flotante')


def test_las_llamadas_antiguas_a_la_barra_no_hacen_nada_ni_la_muestran():
    barra = _SinBarra()
    assert barra.barra.isVisible() is False
    assert barra.mostrar_barra(None) is False
    assert barra.mostrar_sugerencias(object(), None) is False
    assert barra.esta_visible() is False and barra.esta_en_foco_propio() is False
    barra.detener()
