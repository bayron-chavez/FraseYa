"""Con sesión iniciada, cerrar la ventana la oculta junto al reloj; «Salir» la cierra de verdad."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication, QWidget

from fraseya.presentacion.qt_anfitrion import VentanaUnica


def test_cerrar_oculta_la_ventana_solo_cuando_hay_bandeja():
    app = QApplication.instance() or QApplication([])
    anfitrion, avisos = VentanaUnica(), []
    anfitrion.addWidget(QWidget())
    anfitrion.show()
    anfitrion.al_ocultar = lambda: avisos.append(1)
    assert anfitrion.close() is False and not anfitrion.isVisible() and avisos == [1]
    anfitrion.al_ocultar = None
    anfitrion.show()
    assert anfitrion.close() is True and avisos == [1]


def test_la_tarjeta_muestra_el_estado_y_sus_botones_actuan():
    from fraseya.presentacion.qt_bandeja import TarjetaBandeja, lineas
    app = QApplication.instance() or QApplication([])
    estado = {'sincronizacion': ('Al día', 'Versión 28 · 18:53'), 'asistente': True, 'conectado': False, 'registro': True}
    assert [t for _c, t, _d in lineas(estado)] == ['Frases al día', 'Asistente activado', 'Registro de conversaciones']
    assert len(lineas({'sincronizacion': ('Sin conexión', ''), 'asistente': None})) == 1
    hechas = []
    tarjeta = TarjetaBandeja(lambda: estado, lambda: hechas.append('abrir'), lambda: hechas.append('sinc'), lambda: hechas.append('salir'))
    tarjeta.mostrar_junto_al_reloj()
    tarjeta.btn_sincronizar.click()
    tarjeta.btn_abrir.click()
    assert hechas == ['sinc', 'abrir'] and not tarjeta.isVisible()
    tarjeta.btn_salir.click()
    assert hechas[-1] == 'salir'
