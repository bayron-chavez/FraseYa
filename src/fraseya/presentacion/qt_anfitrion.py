"""Ventana única de FraseYa: el acceso y la aplicación son páginas de la misma ventana."""
from PySide6.QtCore import Qt, QEventLoop, QEvent
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QDialog, QStackedWidget, QWidget

from .identidad import recurso
from .qt_barra import ControlesVentana, procesar_evento_nativo
from .qt_transiciones import aparecer


class VentanaUnica(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('FraseYa')
        self.setWindowIcon(QIcon(str(recurso('fraseya.ico'))))
        # Con sesión iniciada, cerrar la ventana la deja junto al reloj (ver «al_ocultar»).
        self.al_ocultar = None
        # Barra de título integrada: los botones de ventana flotan sobre el contenido.
        self.controles = ControlesVentana(self)
        self.controles.colocar()

    def nativeEvent(self, tipo, mensaje):
        resultado = procesar_evento_nativo(self, tipo, mensaje, self.controles)
        if resultado is not None:
            return resultado
        return super().nativeEvent(tipo, mensaje)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.controles.colocar()

    def changeEvent(self, evento):
        super().changeEvent(evento)
        if evento.type() == QEvent.WindowStateChange:
            self.controles.actualizar_estado()

    def mostrar(self, pagina):
        """Coloca la página (diálogo o ventana) en la ventana única y retira la anterior."""
        anterior = self.currentWidget()
        pagina.setWindowFlags(Qt.Widget)
        pagina.setWindowState(Qt.WindowNoState)
        self.addWidget(pagina)
        self.setCurrentWidget(pagina)
        pagina.show()
        self.controles.colocar()
        if anterior is not None:
            aparecer(pagina, 220)
        if anterior is not None and anterior is not pagina:
            self.quitar(anterior)
        if not self.isVisible():
            self.showMaximized()

    def quitar(self, pagina):
        if isinstance(pagina, QWidget):
            self.removeWidget(pagina)
            pagina.deleteLater()

    def pedir_acceso(self, acceso):
        """Equivale a acceso.exec(), sin abrir una ventana aparte."""
        if not isinstance(acceso, QWidget):  # dobles de prueba
            return acceso.exec()
        bucle = QEventLoop()
        acceso.finished.connect(bucle.quit)
        self.mostrar(acceso)
        acceso.usuario.setFocus()
        bucle.exec()
        return acceso.result()

    def closeEvent(self, event):
        pagina = self.currentWidget()
        if isinstance(pagina, QDialog):
            if getattr(pagina, 'ocupada', False):
                event.ignore()
                return
            pagina.reject()
        elif self.al_ocultar is not None and not QGuiApplication.instance().isSavingSession():
            # Sigue en marcha; para cerrarla del todo: icono junto al reloj, «Salir».
            event.ignore()
            self.hide()
            self.al_ocultar()
            return
        elif pagina is not None and not pagina.close():
            event.ignore()
            return
        event.accept()
