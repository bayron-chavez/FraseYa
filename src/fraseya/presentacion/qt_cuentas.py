"""Pantalla «Cuentas» (solo administradores): quién puede entrar, solicitudes y contraseñas temporales."""
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from fraseya.aplicacion.cuentas import ROLES, correo_valido

from .qt_moderacion import _avatar, _fecha, _texto, hace
from .qt_paneles import QLabel, boton

_ROTULO = {'usuario': 'Usuario', 'administrador': 'Administrador'}
_PESTANA = ('QPushButton{padding:8px 14px; border-radius:10px; font-weight:700; border:1px solid #e2e8f0;'
            ' background:#ffffff; color:#334155;}'
            'QPushButton:checked{border:1px solid #8cb8f5; background:#eaf2fe; color:#1d4fb0;}')
# Colores de la app: azul marino y azul de acento, verde y rojo solo para estados.
_CHIPS = {'administrador': ('#0f2260', '#ffffff'), 'usuario': ('#e8f0fe', '#1d4fb0'), 'activa': ('#dcfce7', '#166534'),
          'suspendida': ('#fee2e2', '#991b1b'), 'pendiente': ('#fef3c7', '#92400e'), 'aprobada': ('#dcfce7', '#166534'),
          'rechazada': ('#fee2e2', '#991b1b')}


def _chip(clave, texto):
    fondo, color = _CHIPS[clave]
    etiqueta = _texto(texto, f'background:{fondo}; color:{color}; border-radius:6px; padding:2px 8px; font-size:10px; font-weight:700;')
    etiqueta.setAlignment(Qt.AlignCenter)
    return etiqueta


def _dia(valor):
    f = _fecha(valor)
    return f.astimezone().strftime('%d/%m/%Y') if f else '—'


def _ingreso(valor):
    return hace(valor) if _fecha(valor) else 'Nunca'


def _linea(texto, css):
    e = _texto(texto, css)
    e.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return e


def _desplazable():
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    s.setStyleSheet('QScrollArea, QScrollArea > QWidget > QWidget{background:transparent;}')
    return s


class DialogoCuenta(QDialog):
    """Dos pasos: datos de la cuenta nueva y contraseña temporal. Con `resultado` abre directo el segundo."""

    def __init__(self, parent, *, correo='', rol='usuario', crear=None, resultado=None, titulo='Cuenta creada'):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(440)
        self._crear, self._rol, self._titulo = crear, rol, titulo
        self.setStyleSheet(QApplication.instance().styleSheet())
        exterior = QVBoxLayout(self)
        exterior.setContentsMargins(0, 0, 0, 0)
        marco = QFrame()
        marco.setObjectName('marco_cuenta')
        marco.setStyleSheet('QFrame#marco_cuenta{background:#ffffff; border:1px solid #cbd5e1; border-radius:14px;}')
        exterior.addWidget(marco)
        self._capa = QVBoxLayout(marco)
        self._capa.setContentsMargins(22, 20, 22, 18)
        self._capa.setSpacing(8)
        self._correo = correo
        if resultado is not None:
            self.mostrar_clave(resultado)
        else:
            self._paso_datos()

    def _limpiar(self):
        while self._capa.count():
            item = self._capa.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                self._vaciar(item.layout())

    def _vaciar(self, capa):
        while capa.count():
            item = capa.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _pasos(self, actual):
        fila = QHBoxLayout()
        fila.setSpacing(8)
        for n, texto in ((1, 'Datos'), (2, 'Contraseña')):
            hecho = n < actual
            punto = _texto('✓' if hecho else str(n),
                           'background:%s; color:#ffffff; border-radius:10px; font-size:10px; font-weight:800;'
                           % ('#2875e8' if n <= actual else '#cbd5e1'))
            punto.setFixedSize(20, 20)
            punto.setAlignment(Qt.AlignCenter)
            fila.addWidget(punto)
            fila.addWidget(_texto(texto, 'font-size:11px; font-weight:%s; color:%s;' % (
                ('700', '#0f172a') if n == actual else ('400', '#64748b'))))
            if n == 1:
                fila.addWidget(_texto('—', 'color:#cbd5e1;'))
        fila.addStretch()
        self._capa.addLayout(fila)

    def _paso_datos(self):
        self._limpiar()
        self._pasos(1)
        self._capa.addSpacing(8)
        self._capa.addWidget(_texto('Nueva cuenta', 'font-size:17px; font-weight:800; color:#0f172a;'))
        self._capa.addWidget(_texto('Correo', 'font-size:11px; color:#64748b;'))
        self.campo_correo = QLineEdit(self._correo)
        self.campo_correo.setPlaceholderText('nombre@empresa.com')
        self.campo_correo.setMinimumHeight(40)
        self._capa.addWidget(self.campo_correo)
        self._capa.addWidget(_texto('Rol', 'font-size:11px; color:#64748b;'))
        roles = QHBoxLayout()
        self.botones_rol = {}
        for rol in ROLES:
            b = QPushButton(_ROTULO[rol])
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setChecked(rol == self._rol)
            b.setAutoDefault(False)
            b.setStyleSheet('QPushButton{padding:9px 6px; border-radius:8px; border:1px solid #dfe4ee; background:#ffffff; color:#334155;}'
                            'QPushButton:checked{background:#2875e8; border-color:#2875e8; color:#ffffff; font-weight:700;}')
            b.clicked.connect(lambda _=False, r=rol: setattr(self, '_rol', r))
            self.botones_rol[rol] = b
            roles.addWidget(b, 1)
        self._capa.addLayout(roles)
        nota = _texto('Quien use la app necesita aprobación para usar frases nuevas; los administradores no.',
                      'font-size:11px; color:#64748b;')
        nota.setWordWrap(True)
        self._capa.addWidget(nota)
        self.aviso = _texto('', 'font-size:11px; color:#b91c1c;')
        self.aviso.setWordWrap(True)
        self._capa.addWidget(self.aviso)
        pie = QHBoxLayout()
        pie.addStretch()
        self.btn_cancelar = boton('Cancelar', self.reject, estilo='ghost')
        self.btn_cancelar.setAutoDefault(False)
        self.btn_crear = boton('Crear cuenta', self._enviar, True)
        self.btn_crear.setAutoDefault(False)
        pie.addWidget(self.btn_cancelar)
        pie.addWidget(self.btn_crear)
        self._capa.addLayout(pie)
        self.campo_correo.returnPressed.connect(self._enviar)
        self.campo_correo.setFocus()

    def _enviar(self):
        if not self.btn_crear.isEnabled():
            return
        correo = self.campo_correo.text().strip()
        if not correo_valido(correo):
            self.aviso.setText('Escribe un correo válido.')
            return
        self._correo = correo
        self.aviso.setText('Creando la cuenta…')
        self.btn_crear.setEnabled(False)
        self._crear(correo, self._rol, self._terminado)

    def _terminado(self, resultado, error):
        if error is not None:
            self.btn_crear.setEnabled(True)
            self.aviso.setText(str(error))
            return
        self.mostrar_clave(resultado)

    def mostrar_clave(self, resultado):
        self._limpiar()
        self._pasos(2)
        self._capa.addSpacing(8)
        self.resultado = resultado
        t = _texto(self._titulo, 'font-size:17px; font-weight:800; color:#0f172a;')
        t.setAlignment(Qt.AlignCenter)
        self._capa.addWidget(t)
        c = _texto(resultado.get('correo') or self._correo, 'font-size:12px; color:#64748b;')
        c.setAlignment(Qt.AlignCenter)
        self._capa.addWidget(c)
        caja = QFrame()
        caja.setObjectName('caja_clave')
        caja.setStyleSheet('QFrame#caja_clave{background:#f6f7fb; border:1px dashed #94a3b8; border-radius:10px;}')
        v = QVBoxLayout(caja)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(3)
        rotulo = _texto('Contraseña temporal', 'font-size:11px; color:#64748b;')
        rotulo.setAlignment(Qt.AlignCenter)
        v.addWidget(rotulo)
        self.clave = _texto(resultado['clave'], 'font-family:Consolas; font-size:20px; font-weight:700; color:#0f172a;')
        self.clave.setAlignment(Qt.AlignCenter)
        self.clave.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.clave)
        self._capa.addWidget(caja)
        aviso = QFrame()
        aviso.setObjectName('aviso_clave')
        aviso.setStyleSheet('QFrame#aviso_clave{background:#fff7ed; border:1px solid #fed7aa; border-radius:8px;}')
        a = QVBoxLayout(aviso)
        a.setContentsMargins(10, 8, 10, 8)
        texto = _texto('Se muestra una sola vez. Cópiala y envíala por un canal privado; la persona la cambia al entrar.',
                       'font-size:11px; color:#7c2d12;')
        texto.setWordWrap(True)
        a.addWidget(texto)
        self._capa.addWidget(aviso)
        pie = QHBoxLayout()
        pie.addStretch()
        self.btn_copiar = boton('Copiar', self._copiar, estilo='ghost')
        self.btn_copiar.setAutoDefault(False)
        pie.addWidget(self.btn_copiar)
        listo = boton('Listo', self.accept, True)
        listo.setAutoDefault(False)
        pie.addWidget(listo)
        self._capa.addLayout(pie)

    def _copiar(self):
        QApplication.clipboard().setText(self.resultado['clave'])
        self.btn_copiar.setText('Copiada ✓')

    def showEvent(self, evento):
        super().showEvent(evento)
        padre = self.parentWidget().window() if self.parentWidget() else None
        if padre is not None:
            centro = padre.frameGeometry().center()
            self.move(centro.x() - self.width() // 2, max(centro.y() - self.height() // 2, padre.frameGeometry().top() + 40))


class _FilaCuenta(QFrame):
    def __init__(self, c, seleccionada, al_elegir):
        super().__init__()
        self.setObjectName('fila_cuenta')
        self.setCursor(Qt.PointingHandCursor)
        self._c, self._al_elegir = c, al_elegir
        fondo, borde = ('#eef4ff', '#2875e8') if seleccionada else ('transparent', 'transparent')
        self.setStyleSheet(f'QFrame#fila_cuenta{{background:{fondo}; border:0; border-bottom:1px solid #eef1f6; border-left:3px solid {borde};}}')
        h = QHBoxLayout(self)
        h.setContentsMargins(11, 8, 10, 8)
        h.setSpacing(10)
        h.addWidget(_avatar(c.correo, 28))
        h.addWidget(_linea(c.correo, 'font-size:12px; font-weight:700; color:#0f172a;'), 1)
        for ancho, widget in ((100, _chip(c.rol, _ROTULO[c.rol])), (80, _chip('activa' if c.activo else 'suspendida',
                                                                                 'Activa' if c.activo else 'Suspendida'))):
            widget.setFixedWidth(ancho)
            h.addWidget(widget)
        h.addWidget(self._ancho(_texto(_ingreso(c.ultimo_ingreso), 'font-size:11px; color:#64748b;'), 88))

    @staticmethod
    def _ancho(widget, ancho):
        widget.setFixedWidth(ancho)
        return widget

    def mousePressEvent(self, evento):
        self._al_elegir(self._c)
        super().mousePressEvent(evento)


class PanelCuentas(QWidget):
    def __init__(self, servicio, *, trabajos, al_contar=None, mi_correo='', parent=None):
        super().__init__(parent)
        self.servicio, self.trabajos = servicio, trabajos
        self._al_contar = al_contar
        self._mi_correo = (mi_correo or '').lower()
        self.cuentas, self.solicitudes = [], []
        self._elegida = None
        self._ocupado = False
        self._silencioso = False
        self._accion = None
        self._rechazando = None

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(12)
        cab = QHBoxLayout()
        titulos = QVBoxLayout()
        titulos.setSpacing(3)
        t = QLabel('Cuentas')
        t.setObjectName('heading')
        titulos.addWidget(t)
        s = QLabel('Quién puede entrar a FraseYa y con qué permisos.')
        s.setObjectName('muted')
        titulos.addWidget(s)
        cab.addLayout(titulos, 1)
        self.btn_nueva = boton('+ Nueva cuenta', self.nueva_cuenta, True)
        cab.addWidget(self.btn_nueva, 0, Qt.AlignBottom)
        raiz.addLayout(cab)

        barra = QHBoxLayout()
        barra.setSpacing(8)
        self.pestanas = []
        for i, nombre in enumerate(('Cuentas', 'Solicitudes')):
            b = QPushButton(nombre)
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(_PESTANA)
            b.clicked.connect(lambda _=False, n=i: self.abrir_pestana(n))
            self.pestanas.append(b)
            barra.addWidget(b)
        barra.addStretch()
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText('Buscar correo…')
        self.busqueda.setFixedWidth(190)
        self.busqueda.textChanged.connect(self._pintar_cuentas)
        self.filtro_rol = QComboBox()
        self.filtro_rol.addItem('Todos los roles', '')
        self.filtro_rol.addItem('Usuarios', 'usuario')
        self.filtro_rol.addItem('Administradores', 'administrador')
        self.filtro_rol.setFixedWidth(170)
        self.filtro_rol.currentIndexChanged.connect(self._pintar_cuentas)
        self.controles = QWidget()
        cl = QHBoxLayout(self.controles)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(8)
        cl.addWidget(self.busqueda)
        cl.addWidget(self.filtro_rol)
        barra.addWidget(self.controles)
        raiz.addLayout(barra)

        self.paginas = QWidget()
        self._capa_paginas = QVBoxLayout(self.paginas)
        self._capa_paginas.setContentsMargins(0, 0, 0, 0)
        raiz.addWidget(self.paginas, 1)
        self.pagina_cuentas = self._crear_pagina_cuentas()
        self.pagina_solicitudes = self._crear_pagina_solicitudes()
        self._capa_paginas.addWidget(self.pagina_cuentas)
        self._capa_paginas.addWidget(self.pagina_solicitudes)

        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        raiz.addWidget(self.aviso)
        self.abrir_pestana(0)

    # ── construcción ─────────────────────────────────────────
    def _crear_pagina_cuentas(self):
        pagina = QWidget()
        h = QHBoxLayout(pagina)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        tabla = QFrame()
        tabla.setObjectName('panel')
        tl = QVBoxLayout(tabla)
        tl.setContentsMargins(0, 0, 0, 6)
        tl.setSpacing(0)
        cab = QHBoxLayout()
        cab.setContentsMargins(14, 10, 10, 8)
        cab.setSpacing(10)
        cab.addSpacing(38)
        cab.addWidget(_texto('PERSONA', 'font-size:10px; font-weight:700; color:#64748b;'), 1)
        for rotulo, ancho in (('ROL', 100), ('ESTADO', 80), ('INGRESO', 88)):
            e = _texto(rotulo, 'font-size:10px; font-weight:700; color:#64748b;')
            e.setFixedWidth(ancho)
            cab.addWidget(e)
        tl.addLayout(cab)
        self.filas = _desplazable()
        tl.addWidget(self.filas, 1)
        h.addWidget(tabla, 1)

        self.ficha = QFrame()
        self.ficha.setObjectName('panel')
        self.ficha.setFixedWidth(224)
        self._capa_ficha = QVBoxLayout(self.ficha)
        self._capa_ficha.setContentsMargins(16, 16, 16, 14)
        self._capa_ficha.setSpacing(4)
        h.addWidget(self.ficha)
        return pagina

    def _crear_pagina_solicitudes(self):
        pagina = QWidget()
        v = QVBoxLayout(pagina)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.contadores = QHBoxLayout()
        self.contadores.setSpacing(10)
        v.addLayout(self.contadores)
        self.lista_solicitudes = _desplazable()
        v.addWidget(self.lista_solicitudes, 1)
        return pagina

    def abrir_pestana(self, indice):
        for i, b in enumerate(self.pestanas):
            b.setChecked(i == indice)
        self.pagina_cuentas.setVisible(indice == 0)
        self.pagina_solicitudes.setVisible(indice == 1)
        self.controles.setVisible(indice == 0)
        self._indice = indice

    # ── carga ────────────────────────────────────────────────
    def recargar(self, *_, silencioso=False):
        """Con `silencioso` (recarga automática) no muestra «Cargando…» ni repinta si nada cambió."""
        if self._ocupado:
            return
        self._ocupado = True
        self._silencioso = silencioso
        if not silencioso:
            self.aviso.setText('Cargando…')
        self.trabajos.ejecutar(lambda: (self.servicio.cuentas(), self.servicio.solicitudes()), self._cargadas)

    def _cargadas(self, resultado, error):
        self._ocupado = False
        silencioso, self._silencioso = self._silencioso, False
        if error is not None:
            if not silencioso:
                self.aviso.setText(str(error))
            return
        self.aviso.setText('')
        if silencioso and resultado == (self.cuentas, self.solicitudes):
            return
        self.cuentas, self.solicitudes = resultado
        if self._elegida is not None:
            self._elegida = next((c for c in self.cuentas if c.id == self._elegida.id), None)
        if self._elegida is None and self.cuentas:
            self._elegida = self.cuentas[0]
        self._pintar_todo()

    def _pintar_todo(self):
        pendientes = [s for s in self.solicitudes if s.estado == 'pendiente']
        self.pestanas[0].setText(f'Cuentas · {len(self.cuentas)}')
        self.pestanas[1].setText('Solicitudes' + (f' · {len(pendientes)}' if pendientes else ''))
        if self._al_contar is not None:
            self._al_contar(len(pendientes))
        self._pintar_cuentas()
        self._pintar_solicitudes()

    # ── cuentas ──────────────────────────────────────────────
    def _visibles(self):
        texto = self.busqueda.text().strip().casefold()
        rol = self.filtro_rol.currentData()
        return [c for c in self.cuentas if (not rol or c.rol == rol) and (not texto or texto in c.correo.casefold())]

    def _pintar_cuentas(self, *_):
        cuerpo = QWidget()
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        visibles = self._visibles()
        for c in visibles:
            capa.addWidget(_FilaCuenta(c, self._elegida is not None and c.id == self._elegida.id, self._elegir))
        if not visibles:
            vacio = _texto('Todavía no hay cuentas.' if not self.cuentas else 'Ninguna cuenta coincide.',
                           'color:#64748b; padding:24px;')
            capa.addWidget(vacio)
        capa.addStretch(1)
        self.filas.setWidget(cuerpo)
        self._pintar_ficha()

    def _elegir(self, cuenta):
        self._elegida = cuenta
        self._accion = None
        self._pintar_cuentas()

    def _pintar_ficha(self):
        while self._capa_ficha.count():
            item = self._capa_ficha.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                while item.layout().count():
                    sub = item.layout().takeAt(0)
                    if sub.widget() is not None:
                        sub.widget().deleteLater()
        c = self._elegida
        if c is None:
            self._capa_ficha.addStretch(1)
            vacio = _texto('Elige una cuenta para ver su ficha.', 'color:#64748b;')
            vacio.setWordWrap(True)
            vacio.setAlignment(Qt.AlignCenter)
            self._capa_ficha.addWidget(vacio)
            self._capa_ficha.addStretch(1)
            return
        propia = c.correo.lower() == self._mi_correo
        self._capa_ficha.addWidget(_avatar(c.correo, 46), 0, Qt.AlignHCenter)
        nombre = _texto(c.correo.split('@')[0], 'font-size:14px; font-weight:800; color:#0f172a;')
        nombre.setAlignment(Qt.AlignCenter)
        self._capa_ficha.addWidget(nombre)
        correo = _linea(c.correo, 'font-size:11px; color:#64748b;')
        correo.setAlignment(Qt.AlignCenter)
        correo.setToolTip(c.correo)
        self._capa_ficha.addWidget(correo)
        if c.clave_temporal:
            temporal = _chip('pendiente', 'Aún no cambia su contraseña')
            self._capa_ficha.addWidget(temporal, 0, Qt.AlignHCenter)

        def dato(rotulo, widget):
            fila = QHBoxLayout()
            fila.setContentsMargins(0, 8, 0, 0)
            fila.addWidget(_texto(rotulo, 'font-size:11px; color:#64748b;'))
            fila.addStretch()
            fila.addWidget(widget)
            self._capa_ficha.addLayout(fila)

        self._capa_ficha.addSpacing(8)
        self.combo_rol = QComboBox()
        for rol in ROLES:
            self.combo_rol.addItem(_ROTULO[rol], rol)
        self.combo_rol.setCurrentIndex(ROLES.index(c.rol))
        self.combo_rol.setEnabled(not propia)
        self.combo_rol.setFixedWidth(130)
        self.combo_rol.activated.connect(self._rol_elegido)
        dato('Rol', self.combo_rol)
        dato('Acceso', _texto('Activo' if c.activo else 'Suspendido',
                              'font-size:12px; font-weight:700; color:%s;' % ('#166534' if c.activo else '#991b1b')))
        dato('Creada', _texto(_dia(c.creada), 'font-size:12px; color:#0f172a;'))
        self._capa_ficha.addSpacing(12)
        if propia:
            nota = _texto('Esta es tu cuenta: no puedes cambiar tu rol ni suspenderte.', 'font-size:11px; color:#64748b;')
            nota.setWordWrap(True)
            self._capa_ficha.addWidget(nota)
        else:
            self.btn_restablecer = boton('Restablecer contraseña', self._pedir_restablecer, estilo='ghost')
            self._capa_ficha.addWidget(self.btn_restablecer)
            self.btn_acceso = boton('Suspender acceso' if c.activo else 'Reactivar acceso', self._pedir_acceso, estilo='ghost')
            if c.activo:
                self.btn_acceso.setStyleSheet('QPushButton{color:#b91c1c;}')
            self._capa_ficha.addWidget(self.btn_acceso)
        self.confirmar = QFrame()
        self.confirmar.setObjectName('inline_confirm')
        cf = QVBoxLayout(self.confirmar)
        cf.setContentsMargins(10, 8, 10, 8)
        self.texto_confirmar = _texto('', 'font-size:11px;')
        self.texto_confirmar.setWordWrap(True)
        cf.addWidget(self.texto_confirmar)
        botones = QHBoxLayout()
        botones.addWidget(boton('Cancelar', self._cancelar_accion, estilo='ghost'))
        self.btn_confirmar = boton('Confirmar', self._confirmar_accion, True)
        botones.addWidget(self.btn_confirmar)
        cf.addLayout(botones)
        self.confirmar.hide()
        self._capa_ficha.addWidget(self.confirmar)
        self._capa_ficha.addStretch(1)

    # ── acciones sobre una cuenta ────────────────────────────
    def _preguntar(self, texto, accion):
        self._accion = accion
        self.texto_confirmar.setText(texto)
        self.confirmar.show()

    def _cancelar_accion(self):
        self._accion = None
        self.confirmar.hide()
        if self._elegida is not None:
            self.combo_rol.setCurrentIndex(ROLES.index(self._elegida.rol))

    def _rol_elegido(self, _indice):
        c, rol = self._elegida, self.combo_rol.currentData()
        if c is None or rol == c.rol:
            return
        extra = ' Tendrá acceso a Moderación, Cuentas e Interacciones.' if rol == 'administrador' else ''
        self._preguntar(f'¿Cambiar el rol de {c.correo.split("@")[0]} a {_ROTULO[rol]}?{extra}',
                        ('rol', rol))

    def _pedir_acceso(self):
        c = self._elegida
        if c is None:
            return
        if c.activo:
            self._preguntar(f'¿Suspender el acceso de {c.correo.split("@")[0]}? No podrá entrar hasta que la reactives.', ('acceso', False))
        else:
            self._preguntar(f'¿Reactivar el acceso de {c.correo.split("@")[0]}?', ('acceso', True))

    def _pedir_restablecer(self):
        c = self._elegida
        if c is not None:
            self._preguntar(f'¿Crear una contraseña temporal para {c.correo.split("@")[0]}? La actual dejará de servir.', ('clave', None))

    def _confirmar_accion(self):
        c, accion = self._elegida, self._accion
        if c is None or accion is None or self._ocupado:
            return
        tipo, valor = accion
        self.btn_confirmar.setEnabled(False)
        if tipo == 'clave':
            self._correr(lambda: self.servicio.restablecer(c.id),
                         lambda r: self._mostrar_clave(c.correo, r, 'Contraseña restablecida'))
        else:
            rol = valor if tipo == 'rol' else c.rol
            activo = valor if tipo == 'acceso' else c.activo
            self._correr(lambda: self.servicio.cambiar(c.id, rol, activo), lambda _r: self._aviso_hecho('Cambio guardado.'))

    def _correr(self, operacion, al_terminar):
        self._ocupado = True
        self.aviso.setText('Guardando…')

        def terminado(resultado, error):
            self._ocupado = False
            self._accion = None
            if error is not None:
                self.aviso.setText(str(error))
                self._pintar_cuentas()
                return
            self.aviso.setText('')
            al_terminar(resultado)

        self.trabajos.ejecutar(operacion, terminado)

    def _aviso_hecho(self, texto):
        self.aviso.setText(texto)
        self.recargar()

    def _mostrar_clave(self, correo, resultado, titulo):
        self.recargar()
        resultado = {**resultado, 'correo': correo}
        DialogoCuenta(self.window(), resultado=resultado, titulo=titulo).exec()

    # ── nueva cuenta ─────────────────────────────────────────
    def nueva_cuenta(self, correo=''):
        def crear(correo_nuevo, rol, terminado):
            def listo(resultado, error):
                if error is None:
                    self.recargar()
                terminado(resultado, error)
            self.trabajos.ejecutar(lambda: self.servicio.crear(correo_nuevo, rol), listo)

        self.dialogo = DialogoCuenta(self.window(), correo=correo if isinstance(correo, str) else '', crear=crear)
        self.dialogo.exec()

    # ── solicitudes ──────────────────────────────────────────
    def _pintar_solicitudes(self):
        while self.contadores.count():
            item = self.contadores.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for estado, rotulo in (('pendiente', 'Pendientes'), ('aprobada', 'Aprobadas'), ('rechazada', 'Rechazadas')):
            caja = QFrame()
            caja.setObjectName('panel')
            v = QVBoxLayout(caja)
            v.setContentsMargins(14, 10, 14, 10)
            v.setSpacing(0)
            v.addWidget(_texto(str(sum(s.estado == estado for s in self.solicitudes)), 'font-size:20px; font-weight:800; color:#0f172a;'))
            v.addWidget(_texto(rotulo, 'font-size:11px; color:#64748b;'))
            self.contadores.addWidget(caja, 1)

        cuerpo = QWidget()
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(10)
        pendientes = [s for s in self.solicitudes if s.estado == 'pendiente']
        for s in pendientes:
            capa.addWidget(self._tarjeta(s))
        if not pendientes:
            capa.addWidget(_texto('No hay solicitudes pendientes.', 'color:#64748b; padding:16px 4px;'))
        resueltas = [s for s in self.solicitudes if s.estado != 'pendiente'][:8]
        if resueltas:
            capa.addWidget(_texto('Resueltas recientes', 'font-size:12px; font-weight:700; color:#0f172a; padding-top:6px;'))
            marco = QFrame()
            marco.setObjectName('panel')
            filas = QVBoxLayout(marco)
            filas.setContentsMargins(0, 4, 0, 4)
            filas.setSpacing(0)
            for s in resueltas:
                fila = QHBoxLayout()
                fila.setContentsMargins(14, 7, 14, 7)
                fila.setSpacing(10)
                fila.addWidget(_linea(s.correo, 'font-size:12px; font-weight:700; color:#0f172a;'), 1)
                if s.motivo:
                    fila.addWidget(_linea(s.motivo, 'font-size:11px; color:#64748b;'), 1)
                chip = _chip(s.estado, s.estado.capitalize())
                chip.setFixedWidth(82)
                fila.addWidget(chip)
                fila.addWidget(self._fijo(_texto(hace(s.resuelta), 'font-size:11px; color:#64748b;'), 84))
                filas.addLayout(fila)
            capa.addWidget(marco)
        capa.addStretch(1)
        self.lista_solicitudes.setWidget(cuerpo)

    @staticmethod
    def _fijo(widget, ancho):
        widget.setFixedWidth(ancho)
        return widget

    def _tarjeta(self, s):
        tarjeta = QFrame()
        tarjeta.setObjectName('panel')
        v = QVBoxLayout(tarjeta)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)
        fila = QHBoxLayout()
        fila.setSpacing(12)
        fila.addWidget(_avatar(s.correo, 36), 0, Qt.AlignTop)
        datos = QVBoxLayout()
        datos.setSpacing(2)
        datos.addWidget(_linea(s.correo, 'font-size:13px; font-weight:700; color:#0f172a;'))
        detalle = f'Pedida {hace(s.creada)}' + (f' · «{s.mensaje}»' if s.mensaje else '')
        d = _texto(detalle, 'font-size:11px; color:#64748b;')
        d.setWordWrap(True)
        datos.addWidget(d)
        fila.addLayout(datos, 1)
        v.addLayout(fila)
        acciones = QHBoxLayout()
        acciones.setSpacing(8)
        acciones.addStretch()
        rol = QComboBox()
        for r in ROLES:
            rol.addItem('Rol: ' + _ROTULO[r], r)
        rol.setFixedWidth(190)
        acciones.addWidget(rol)
        rechazar = boton('Rechazar', lambda *_: self._abrir_rechazo(s), estilo='ghost')
        rechazar.setStyleSheet('QPushButton{color:#b91c1c;}')
        acciones.addWidget(rechazar)
        acciones.addWidget(boton('Aprobar y crear', lambda *_: self._aprobar(s, rol.currentData()), True))
        v.addLayout(acciones)
        if self._rechazando == s.id:
            motivo = QLineEdit()
            motivo.setPlaceholderText('Motivo corto (lo ve solo el equipo de administración)')
            motivo.setMaxLength(300)
            v.addWidget(motivo)
            confirmar = QHBoxLayout()
            confirmar.addStretch()
            confirmar.addWidget(boton('Cancelar', self._cerrar_rechazo, estilo='ghost'))
            confirmar.addWidget(boton('Confirmar rechazo', lambda *_: self._rechazar(s, motivo.text()), True))
            v.addLayout(confirmar)
            motivo.setFocus()
        return tarjeta

    def _abrir_rechazo(self, s):
        self._rechazando = s.id
        self._pintar_solicitudes()

    def _cerrar_rechazo(self):
        self._rechazando = None
        self._pintar_solicitudes()

    def _rechazar(self, s, motivo):
        if not motivo.strip():
            self.aviso.setText('Escribe un motivo para rechazar.')
            return
        self._rechazando = None
        self._correr(lambda: self.servicio.rechazar(s.id, motivo), lambda _r: self._aviso_hecho('Solicitud rechazada.'))

    def _aprobar(self, s, rol):
        if self._ocupado:
            return
        self._correr(lambda: self.servicio.crear(s.correo, rol, solicitud_id=s.id),
                     lambda r: self._mostrar_clave(s.correo, r, 'Cuenta creada'))
