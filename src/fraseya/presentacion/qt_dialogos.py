"""Diálogos Qt de arranque y expansión global."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtCore import QPointF, QRectF
from fraseya.aplicacion.cuentas import correo_valido, pedir_cuenta
from fraseya.infraestructura.supabase import ErrorSupabase
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QDialog, QStackedWidget, QVBoxLayout, QHBoxLayout, QWidget, QLineEdit,
    QTextEdit, QDialogButtonBox, QMessageBox, QScrollArea, QCheckBox, QFrame,
)
from .identidad import recurso
from .qt_paneles import (
    boton, EtiquetaSegura as QLabel, FormularioVariablesQt, Trabajos,
)
from .qt_temas import estilo_actual


def _maximizar(dialogo):
    dialogo.setWindowFlags(dialogo.windowFlags() | Qt.WindowMinMaxButtonsHint)
    dialogo.setWindowState(Qt.WindowMaximized)


class DialogoRed(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(estilo_actual())
        self.trabajos = Trabajos(self)
        self.ocupada = False
        self.setWindowIcon(QIcon(str(recurso('fraseya.ico'))))

    def reject(self):
        if self.ocupada:
            return
        self.trabajos.detener()
        super().reject()

    def closeEvent(self, event):
        if self.ocupada:
            event.ignore()
        else:
            self.trabajos.detener()
            event.accept()


def _icono_ojo(tachado, color='#64748b'):
    """Ojo abierto (mostrar contraseña) u ojo tachado (ocultarla), dibujado sin archivos."""
    lado = 40
    imagen = QPixmap(lado, lado)
    imagen.fill(Qt.transparent)
    p = QPainter(imagen)
    p.setRenderHint(QPainter.Antialiasing)
    lapiz = QPen(QColor(color), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(lapiz)
    contorno = QPainterPath(QPointF(4, 20))
    contorno.quadTo(20, 4, 36, 20)
    contorno.quadTo(20, 36, 4, 20)
    p.drawPath(contorno)
    p.drawEllipse(QRectF(14, 14, 12, 12))
    if tachado:
        p.setPen(QPen(QColor(color), 3.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(8, 33), QPointF(32, 7))
    p.end()
    return QIcon(imagen)


def _panel_marca():
    panel = QFrame()
    panel.setObjectName('marca')
    panel.setStyleSheet('QFrame#marca {background:#0a1f5c;}')
    l = QVBoxLayout(panel)
    l.setContentsMargins(80, 40, 60, 40)
    l.setSpacing(18)
    l.addStretch()
    logo = QLabel()
    logo.setPixmap(QPixmap(str(recurso('logo.png'))).scaled(130, 130, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    l.addWidget(logo)
    textos = [('Las palabras,\na su tiempo.', 'color:#ffffff; font-size:44px; font-weight:700;')]
    textos += [('✓   ' + t, 'color:#dbeafe; font-size:18px;') for t in (
        'Expande frases con una abreviatura', 'Encuentra tus textos al instante',
        'Completa variables antes de copiar')]
    for texto, estilo in textos:
        etiqueta = QLabel(texto)
        etiqueta.setWordWrap(True)
        etiqueta.setStyleSheet(estilo)
        l.addWidget(etiqueta)
    l.addStretch()
    return panel


class AccesoQt(DialogoRed):
    def __init__(self, autenticacion):
        super().__init__()
        self.auth = autenticacion
        self.sesion = None
        self.recordar = False
        self.credenciales = None
        self._intento = None
        self.setWindowTitle('FraseYa · Iniciar sesión')
        self.resize(1100, 720)
        exterior = QHBoxLayout(self)
        exterior.setContentsMargins(0, 0, 0, 0)
        exterior.setSpacing(0)
        exterior.addWidget(_panel_marca(), 1)

        # Columna centrada de ancho fijo: el formulario no se estira al maximizar.
        columna = QWidget()
        columna.setFixedWidth(400)
        lado = QHBoxLayout()
        lado.addStretch()
        lado.addWidget(columna)
        lado.addStretch()
        exterior.addLayout(lado, 1)
        self.paginas = QStackedWidget()
        cuerpo_columna = QVBoxLayout(columna)
        cuerpo_columna.setContentsMargins(0, 0, 0, 0)
        cuerpo_columna.addWidget(self.paginas)
        pagina_login = QWidget()
        l = QVBoxLayout(pagina_login)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(12)
        l.addStretch()
        titulo = QLabel('Iniciar sesión')
        titulo.setObjectName('heading')
        l.addWidget(titulo)
        l.addWidget(QLabel('Entra con la cuenta de tu equipo.'))
        l.addSpacing(14)
        l.addWidget(QLabel('Correo electrónico'))
        self.usuario = QLineEdit()
        self.usuario.setPlaceholderText('nombre@empresa.com')
        self.usuario.setMinimumHeight(44)
        l.addWidget(self.usuario)
        l.addWidget(QLabel('Contraseña'))
        self.clave = QLineEdit()
        self.clave.setPlaceholderText('Tu contraseña')
        self.clave.setEchoMode(QLineEdit.Password)
        self.clave.setMinimumHeight(44)
        # Ojo a la derecha, dentro del campo: mantiene pulsado el estado hasta volver a pulsar.
        self.ver_clave = self.clave.addAction(_icono_ojo(False), QLineEdit.TrailingPosition)
        self.ver_clave.setCheckable(True)
        self.ver_clave.setToolTip('Mostrar contraseña')
        self.ver_clave.toggled.connect(self._mostrar_clave)
        l.addWidget(self.clave)
        self.casilla_recordar = QCheckBox('Recordar sesión en este equipo')
        l.addWidget(self.casilla_recordar)
        self.aviso = QLabel('')
        self.aviso.setWordWrap(True)
        l.addWidget(self.aviso)
        self.entrar = boton('Iniciar sesión', self.iniciar, True)
        self.entrar.setMinimumHeight(46)
        l.addWidget(self.entrar)
        self.pedir = boton('¿No tienes cuenta? Pedir una cuenta', self.pedir_cuenta, estilo='enlace')
        l.addWidget(self.pedir, 0, Qt.AlignHCenter)
        l.addStretch()
        self.clave.returnPressed.connect(self.iniciar)
        self.paginas.addWidget(pagina_login)
        self.paginas.addWidget(self._crear_pagina_pedido())
        self.paginas.addWidget(self._crear_pagina_enviada())

    def iniciar(self):
        if self.ocupada:
            return
        correo, clave = self.usuario.text(), self.clave.text()
        self.clave.clear()
        self._intento = (correo, clave)
        self.ocupada = True
        self.entrar.setEnabled(False)
        self.aviso.setText('Conectando…')
        self.trabajos.ejecutar(lambda: self.auth.iniciar_sesion(correo, clave), self.terminar)

    def _mostrar_clave(self, visible):
        self.clave.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)
        self.ver_clave.setIcon(_icono_ojo(visible))
        self.ver_clave.setToolTip('Ocultar contraseña' if visible else 'Mostrar contraseña')

    # ── pedir una cuenta ─────────────────────────────────────
    def _crear_pagina_pedido(self):
        pagina = QWidget()
        v = QVBoxLayout(pagina)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        v.addStretch()
        t = QLabel('Pedir una cuenta')
        t.setObjectName('heading')
        v.addWidget(t)
        explica = QLabel('Un administrador revisará tu solicitud. Si la aprueba, te entregará una contraseña temporal.')
        explica.setWordWrap(True)
        v.addWidget(explica)
        v.addSpacing(10)
        v.addWidget(QLabel('Correo electrónico'))
        self.pedido_correo = QLineEdit()
        self.pedido_correo.setPlaceholderText('nombre@empresa.com')
        self.pedido_correo.setMinimumHeight(44)
        v.addWidget(self.pedido_correo)
        v.addWidget(QLabel('Mensaje (opcional)'))
        self.pedido_mensaje = QTextEdit()
        self.pedido_mensaje.setAcceptRichText(False)
        self.pedido_mensaje.setPlaceholderText('¿Quién eres o para qué la necesitas?')
        self.pedido_mensaje.setFixedHeight(96)
        self.pedido_mensaje.textChanged.connect(self._limitar_mensaje)
        v.addWidget(self.pedido_mensaje)
        self.pedido_aviso = QLabel('')
        self.pedido_aviso.setWordWrap(True)
        v.addWidget(self.pedido_aviso)
        self.pedido_enviar = boton('Enviar solicitud', self.enviar_pedido, True)
        self.pedido_enviar.setMinimumHeight(46)
        v.addWidget(self.pedido_enviar)
        volver = boton('← Volver a iniciar sesión', self.volver_a_login, estilo='enlace')
        v.addWidget(volver, 0, Qt.AlignHCenter)
        v.addStretch()
        return pagina

    def _crear_pagina_enviada(self):
        pagina = QWidget()
        v = QVBoxLayout(pagina)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        v.addStretch()
        marca = QLabel('✓')
        marca.setAlignment(Qt.AlignCenter)
        marca.setFixedSize(64, 64)
        marca.setStyleSheet('background:#dcfce7; color:#166534; border-radius:32px; font-size:30px; font-weight:700;')
        v.addWidget(marca, 0, Qt.AlignHCenter)
        t = QLabel('Solicitud enviada')
        t.setObjectName('heading')
        t.setAlignment(Qt.AlignCenter)
        v.addWidget(t)
        self.enviada_correo = QLabel('')
        self.enviada_correo.setAlignment(Qt.AlignCenter)
        self.enviada_correo.setStyleSheet('color:#64748b;')
        v.addWidget(self.enviada_correo)
        texto = QLabel('Un administrador la revisará. Cuando la apruebe, te entregará tu contraseña temporal '
                       'por un canal privado, y la cambiarás al entrar.')
        texto.setWordWrap(True)
        texto.setAlignment(Qt.AlignCenter)
        v.addWidget(texto)
        v.addSpacing(10)
        self.enviada_volver = boton('Volver a iniciar sesión', self.volver_a_login, True)
        self.enviada_volver.setMinimumHeight(46)
        v.addWidget(self.enviada_volver)
        v.addStretch()
        return pagina

    def _limitar_mensaje(self):
        if len(self.pedido_mensaje.toPlainText()) > 300:
            self.pedido_mensaje.setPlainText(self.pedido_mensaje.toPlainText()[:300])
            self.pedido_mensaje.moveCursor(self.pedido_mensaje.textCursor().MoveOperation.End)

    def pedir_cuenta(self):
        self.pedido_correo.setText(self.usuario.text().strip())
        self.pedido_aviso.setText('')
        self.paginas.setCurrentIndex(1)
        (self.pedido_mensaje if self.pedido_correo.text() else self.pedido_correo).setFocus()

    def volver_a_login(self):
        self.paginas.setCurrentIndex(0)
        self.usuario.setFocus()

    def enviar_pedido(self):
        if self.ocupada:
            return
        correo, mensaje = self.pedido_correo.text().strip(), self.pedido_mensaje.toPlainText().strip()
        if not correo_valido(correo):
            self.pedido_aviso.setText('Escribe un correo válido.')
            return
        self.ocupada = True
        self.pedido_enviar.setEnabled(False)
        self.pedido_aviso.setText('Enviando…')

        def terminado(_resultado, error):
            self.ocupada = False
            self.pedido_enviar.setEnabled(True)
            if error:
                texto = str(error) if isinstance(error, (ValueError, ErrorSupabase)) else 'No se pudo enviar la solicitud.'
                self.pedido_aviso.setText(texto)
                return
            self.pedido_aviso.setText('')
            self.pedido_mensaje.clear()
            self.enviada_correo.setText(correo)
            self.paginas.setCurrentIndex(2)

        self.trabajos.ejecutar(lambda: pedir_cuenta(self.auth.cliente, correo, mensaje), terminado)

    def precargar(self, correo, clave):
        self.usuario.setText(correo)
        self.clave.setText(clave)
        self.casilla_recordar.setChecked(True)

    def terminar(self, sesion, error):
        intento, self._intento = self._intento, None
        self.ocupada = False
        self.entrar.setEnabled(True)
        if error:
            self.aviso.setText(str(error) if isinstance(error, (ValueError, PermissionError)) else 'No se pudo iniciar sesión.')
            return
        self.sesion = sesion
        self.recordar = self.casilla_recordar.isChecked()
        self.credenciales = intento if self.recordar else None
        self.trabajos.detener()
        # Abrir la aplicación tarda un par de segundos con la ventana ocupada: se avisa antes.
        self.entrar.setEnabled(False)
        self.aviso.setText('Entrando…')
        QApplication.processEvents()
        self.accept()


class CambiarClaveQt(DialogoRed):
    """Primer ingreso con una contraseña temporal: la persona crea la suya antes de usar la aplicación."""

    def __init__(self, cliente):
        super().__init__()
        self.cliente = cliente
        self.setWindowTitle('FraseYa · Crea tu contraseña')
        self.resize(1100, 720)
        exterior = QHBoxLayout(self)
        exterior.setContentsMargins(0, 0, 0, 0)
        exterior.setSpacing(0)
        exterior.addWidget(_panel_marca(), 1)
        columna = QWidget()
        columna.setFixedWidth(400)
        lado = QHBoxLayout()
        lado.addStretch()
        lado.addWidget(columna)
        lado.addStretch()
        exterior.addLayout(lado, 1)
        l = QVBoxLayout(columna)
        l.setSpacing(12)
        l.addStretch()
        titulo = QLabel('Crea tu contraseña')
        titulo.setObjectName('heading')
        l.addWidget(titulo)
        explica = QLabel('Entraste con una contraseña temporal. Elige una propia para continuar.')
        explica.setWordWrap(True)
        l.addWidget(explica)
        l.addSpacing(10)
        self.campos = []
        for rotulo, marcador in (('Contraseña nueva', 'Mínimo 8 caracteres'), ('Repite la contraseña', 'Escríbela otra vez')):
            l.addWidget(QLabel(rotulo))
            campo = QLineEdit()
            campo.setPlaceholderText(marcador)
            campo.setEchoMode(QLineEdit.Password)
            campo.setMinimumHeight(44)
            ojo = campo.addAction(_icono_ojo(False), QLineEdit.TrailingPosition)
            ojo.setCheckable(True)
            ojo.setToolTip('Mostrar contraseña')
            ojo.toggled.connect(lambda visible, c=campo, o=ojo: (
                c.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password), o.setIcon(_icono_ojo(visible))))
            l.addWidget(campo)
            self.campos.append(campo)
        self.nueva, self.repetida = self.campos
        self.usuario = self.nueva            # el anfitrión da el foco a este campo
        self.aviso = QLabel('')
        self.aviso.setWordWrap(True)
        l.addWidget(self.aviso)
        self.guardar = boton('Guardar y entrar', self.guardar_clave, True)
        self.guardar.setMinimumHeight(46)
        l.addWidget(self.guardar)
        l.addStretch()
        self.repetida.returnPressed.connect(self.guardar_clave)
        self.nueva.returnPressed.connect(self.repetida.setFocus)

    def guardar_clave(self):
        if self.ocupada:
            return
        nueva, repetida = self.nueva.text(), self.repetida.text()
        if len(nueva) < 8:
            self.aviso.setText('La contraseña debe tener al menos 8 caracteres.')
            return
        if nueva != repetida:
            self.aviso.setText('Las dos contraseñas no coinciden.')
            return
        self.ocupada = True
        self.guardar.setEnabled(False)
        self.aviso.setText('Guardando…')

        def terminado(_resultado, error):
            self.ocupada = False
            self.guardar.setEnabled(True)
            if error:
                self.aviso.setText(str(error) if isinstance(error, (ValueError, ErrorSupabase)) else 'No se pudo guardar la contraseña.')
                return
            self.nueva.clear()
            self.repetida.clear()
            self.trabajos.detener()
            self.accept()

        self.trabajos.ejecutar(lambda: self.cliente.cambiar_clave(nueva), terminado)


def configurar_conexion(ruta, parent=None):
    from fraseya.infraestructura.supabase import validar_conexion
    import json
    d = QDialog(parent)
    d.setStyleSheet(estilo_actual())
    d.setWindowTitle('Conexión de FraseYa')
    d.resize(570, 280)
    _maximizar(d)
    l = QVBoxLayout(d)
    l.setAlignment(Qt.AlignTop)
    l.addWidget(QLabel('URL de Supabase y clave pública publishable o anon.'))
    url, clave = QLineEdit(), QLineEdit()
    url.setPlaceholderText('https://proyecto.supabase.co')
    clave.setPlaceholderText('Clave pública')
    l.addWidget(url)
    l.addWidget(clave)
    aviso = QLabel()
    aviso.setWordWrap(True)
    l.addWidget(aviso)
    botones = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    l.addWidget(botones)

    def guardar():
        try:
            direccion, publica = validar_conexion(url.text(), clave.text())
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
            Path(ruta).write_text(json.dumps({'url': direccion, 'clave_publica': publica}), encoding='utf8')
        except (ValueError, OSError) as e:
            aviso.setText(str(e))
            return
        d.accept()

    botones.accepted.connect(guardar)
    botones.rejected.connect(d.reject)
    return d.exec() == QDialog.Accepted


def completar_variables(parent, contenido, nombres=None, iniciales=None, flotante=False):
    """Usado por la expansión global desde aplicaciones externas."""
    usar_flotante = bool(flotante or parent is None)
    d = QDialog(None if usar_flotante else parent)
    if usar_flotante:
        d.setWindowFlags(d.windowFlags() | Qt.WindowStaysOnTopHint)
    d.setWindowTitle('Completar campos')
    d.setStyleSheet(estilo_actual())
    d.resize(570, 450)
    l = QVBoxLayout(d)
    l.addWidget(QLabel('Vista previa de la respuesta'))
    preview = QTextEdit()
    preview.setObjectName('preview')
    preview.setReadOnly(True)
    l.addWidget(preview)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    l.addWidget(scroll)
    botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    l.addWidget(botones)

    def aceptar():
        if formulario.campos_faltantes():
            QMessageBox.warning(d, 'Campos pendientes', 'Complete todos los campos.')
            return
        d.accept()

    formulario = FormularioVariablesQt(scroll, preview, al_confirmar=aceptar)
    formulario.cargar(contenido, nombres=nombres, iniciales=iniciales)

    botones.accepted.connect(aceptar)
    botones.rejected.connect(d.reject)
    if usar_flotante:
        d.show()
        try:
            from fraseya.infraestructura.teclado_global import forzar_primer_plano
            forzar_primer_plano(int(d.winId()))
        except OSError:
            pass
        d.raise_()
        d.activateWindow()
        if formulario.nombres and formulario.nombres[0] in formulario.entradas:
            formulario.entradas[formulario.nombres[0]].setFocus()
    if d.exec() != QDialog.Accepted:
        return None
    return formulario.valores_limpios()
