"""Sección «Asistente IA»: el administrador entrena y prueba; el usuario solo activa y usa."""
import json
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QFontMetrics, QColor, QPainter
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QStackedWidget, QTextEdit, QVBoxLayout, QWidget,
)

from fraseya.aplicacion import entrenamiento as ent
from fraseya.aplicacion.empresa_ia import CAMPOS, ETIQUETAS, EmpresaIA
from fraseya.aplicacion.recomendaciones_ia import RecomendadorIA
from .qt_paneles import QLabel, boton

# clave: (título del cuadro, qué escribir)
_TEMAS = {
    'nombre': ('Nombre', 'Ejemplo: Mi Empresa'),
    'servicios': ('Qué vende', 'Ejemplo: Internet fibra, televisión y telefonía para el hogar'),
    'precios': ('Precios', 'Un producto por línea. Ejemplo: Plan 600 Mbps: $13.990 al mes por 12 meses, luego $23.990'),
    'horarios': ('Horarios', 'Ejemplo: Call center las 24 horas. Oficinas de lunes a viernes de 9:00 a 13:00'),
    'politicas': ('Envíos y garantía', 'Envíos, cambios, garantías y devoluciones, tal como se lo diría a un cliente'),
    'procedimientos': ('Trámites', 'Cómo se hace cada trámite. Ejemplo: Para dar de baja, se necesita…'),
    'prohibido': ('No responder', 'Temas que la IA no debe contestar. Ejemplo: deudas de otras personas, la competencia'),
}
# clave: (título, explicación, {valor: texto corto del botón})
_SELECTORES = {
    'largo': ('Largo', 'Cuánto escribe', {'corta': 'Corta', 'media': 'Media', 'detallada': 'Detallada'}),
    'emojis': ('Emojis', 'Qué tan expresiva', {'ninguno': 'Ninguno', 'pocos': 'Pocos', 'frecuentes': 'Frecuentes'}),
    'tono': ('Tono', 'Cómo trata al cliente', {'cercano': 'Cercano', 'formal': 'Formal', 'vendedor': 'Vendedor'}),
}
_SALUDOS_EJEMPLO = {'cercano': '¡Hola!', 'formal': 'Buenos días.', 'vendedor': '¡Hola! Qué gusto saludarle.'}


def _texto(valor, css='', ajustar=False):
    e = QLabel(valor)
    e.setStyleSheet('background:transparent; border:0;' + css)
    e.setWordWrap(ajustar)
    return e


def _caja(nombre, css):
    f = QFrame()
    f.setObjectName(nombre)
    f.setStyleSheet(f'QFrame#{nombre}{{{css}}}')
    return f


def _desplazable(ancho_cero=True):
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    s.setStyleSheet('QScrollArea, QScrollArea > QWidget > QWidget{background:transparent;}')
    if ancho_cero:
        s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return s


def ejemplo_de_estilo(reglas):
    """Muestra orientativa de cómo sonará una respuesta con esas reglas (no consulta a la IA)."""
    saludo = reglas.get('saludo') or _SALUDOS_EJEMPLO[reglas['tono']]
    frase = 'Sí, los equipos tienen 6 meses de garantía.'
    if reglas['largo'] != 'corta':
        frase += ' Cubre fallas de fábrica. ¿Me cuenta qué problema presenta?'
    if reglas['largo'] == 'detallada':
        frase += ' Con ese dato le indicamos los pasos y los plazos de revisión.'
    emojis = {'ninguno': ('', ''), 'pocos': (' 👋', ' 🔧'), 'frecuentes': (' 👋😊', ' 🔧✅')}[reglas['emojis']]
    return f'{saludo}{emojis[0]} {frase}{emojis[1]}'


class Interruptor(QPushButton):
    """Interruptor deslizante con su etiqueta: sin recuadro, como los de ajustes del sistema."""
    PISTA = (42, 24)

    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setText('Asistente apagado')

    def sizeHint(self):
        letra = self.font()
        letra.setBold(True)                     # se dibuja en negrita: se mide igual
        ancho = QFontMetrics(letra).horizontalAdvance('Asistente activado')
        return QSize(ancho + self.PISTA[0] + 16, 32)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        ancho, alto = self.PISTA
        x, y = self.width() - ancho - 1, (self.height() - alto) / 2
        letra = p.font()
        letra.setBold(True)
        p.setFont(letra)
        p.setPen(QColor('#0f172a' if self.isChecked() else '#64748b'))
        p.drawText(QRectF(0, 0, x - 10, self.height()), Qt.AlignRight | Qt.AlignVCenter, self.text())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#2875e8' if self.isChecked() else '#cbd5e1'))
        p.drawRoundedRect(QRectF(x, y, ancho, alto), alto / 2, alto / 2)
        p.setBrush(QColor('#ffffff'))
        lado = alto - 6
        p.drawEllipse(QRectF(x + (ancho - lado - 3 if self.isChecked() else 3), y + 3, lado, lado))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QColor('#8cb8f5'))
            p.drawRoundedRect(QRectF(x - 2, y - 2, ancho + 4, alto + 4), alto / 2 + 2, alto / 2 + 2)


class Segmentado(QFrame):
    """Elegir una opción entre pocas, todas a la vista."""
    currentIndexChanged = Signal(int)

    def __init__(self, opciones):
        super().__init__()
        self.setObjectName('segmentado')
        self.setStyleSheet('QFrame#segmentado{background:#eef2f7; border-radius:10px;}')
        h = QHBoxLayout(self)
        h.setContentsMargins(4, 4, 4, 4)
        h.setSpacing(4)
        self._valores = list(opciones)
        self._indice = 0
        self.botones = []
        for i, texto in enumerate(opciones.values()):
            b = QPushButton(texto)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumWidth(104)
            b.setStyleSheet('QPushButton{padding:6px 8px; border:1px solid transparent; border-radius:8px; font-weight:700; background:transparent; color:#475569;}'
                            'QPushButton:checked{background:#ffffff; color:#1d4fb0;}'
                            'QPushButton:focus{border:1px solid #8cb8f5;}')
            b.clicked.connect(lambda _=False, n=i: self.setCurrentIndex(n))
            self.botones.append(b)
            h.addWidget(b)
        self.botones[0].setChecked(True)

    def findData(self, valor):
        return self._valores.index(valor) if valor in self._valores else -1

    def currentData(self):
        return self._valores[self._indice]

    def setCurrentIndex(self, indice):
        indice = max(indice, 0)
        cambia = indice != self._indice
        self._indice = indice
        for i, b in enumerate(self.botones):
            b.setChecked(i == indice)
        if cambia:
            self.currentIndexChanged.emit(indice)


class PanelAsistente(QWidget):
    def __init__(self, gestion, cliente, administrador, *, trabajos, al_alternar, extension_conectada=None,
                 al_tutorial=None, al_conectada=None, parent=None):
        super().__init__(parent)
        self.gestion = gestion
        self.administrador = administrador
        self.trabajos = trabajos
        self.empresa = EmpresaIA(cliente)
        self.recomendador = RecomendadorIA(cliente)
        self._al_alternar = al_alternar
        self.extension_conectada = extension_conectada
        self._al_tutorial = al_tutorial
        self._al_conectada = al_conectada
        self._conexion_avisada = False
        self.perfil = None
        self._pares, self._notas = [], ''
        self._editando = None
        self._ocupado = False
        self._probando = False

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(12)
        cab = QHBoxLayout()
        titulos = QVBoxLayout()
        titulos.setSpacing(3)
        t = QLabel('Asistente IA')
        t.setObjectName('heading')
        titulos.addWidget(t)
        sub = QLabel('Entrene a la izquierda y compruebe a la derecha antes de que lo use su equipo.' if administrador
                     else 'Le sugiere respuestas mientras atiende en WhatsApp Web.')
        sub.setObjectName('muted')
        titulos.addWidget(sub)
        cab.addLayout(titulos, 1)
        if al_tutorial is not None:
            self.btn_extension = boton('Conectar WhatsApp Web', al_tutorial)
            cab.addWidget(self.btn_extension, 0, Qt.AlignVCenter)
        self.btn_activar = Interruptor()
        self.btn_activar.clicked.connect(lambda activo: self._al_alternar(activo))
        cab.addWidget(self.btn_activar, 0, Qt.AlignVCenter)
        raiz.addLayout(cab)

        if administrador:
            self._construir_admin(raiz)
        else:
            self._construir_usuario(raiz)

        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        raiz.addWidget(self.aviso)
        self.mostrar_estado(False)

        self._reloj = QTimer(self)
        self._reloj.timeout.connect(self._revisar_conexion)
        self._reloj.start(3000)

    # ── estado de activación ─────────────────────────────────
    def mostrar_estado(self, activo):
        self.btn_activar.blockSignals(True)
        self.btn_activar.setChecked(activo)
        self.btn_activar.blockSignals(False)
        self.btn_activar.setText('Asistente activado' if activo else 'Asistente apagado')
        self.btn_activar.update()
        self._revisar_conexion()

    def _revisar_conexion(self):
        if self.administrador or not hasattr(self, 'conexion'):
            return
        activo = self.btn_activar.isChecked()
        conectada = bool(self.extension_conectada and self.extension_conectada() is True)
        if conectada and not self._conexion_avisada:
            self._conexion_avisada = True
            if self._al_conectada:
                self._al_conectada()
        self.estado_titulo.setText('Listo para ayudarle' if activo else 'Asistente apagado')
        if not activo:
            texto, color = 'Actívelo para recibir sugerencias.', '#64748b'
        elif conectada:
            texto, color = 'WhatsApp Web conectado · extensión activa', '#15803d'
        else:
            texto, color = 'Abra WhatsApp Web con la extensión de FraseYa para ver las sugerencias.', '#b45309'
        self.conexion.setText(texto)
        self.conexion.setStyleSheet(f'font-size:12px; font-weight:600; color:{color}; background:transparent;')

    # ── vista del usuario ────────────────────────────────────
    def _construir_usuario(self, raiz):
        tarjeta = _caja('tarjeta_estado', 'background:#ffffff; border:1px solid #e2e8f0; border-radius:12px;')
        v = QVBoxLayout(tarjeta)
        v.setContentsMargins(30, 26, 30, 26)
        self.estado_titulo = _texto('', 'font-size:24px; font-weight:800; color:#0f172a;')
        self.conexion = _texto('', '', True)
        v.addWidget(self.estado_titulo)
        v.addWidget(self.conexion)
        raiz.addWidget(tarjeta)
        fila = QHBoxLayout()
        fila.setSpacing(12)
        for n, titulo, detalle in (('1', 'Abra WhatsApp Web', 'Entre al chat del cliente.'),
                                   ('2', 'Espere el mensaje', 'Las 3 respuestas aparecen a la derecha.'),
                                   ('3', 'Elija y revise', 'Pulse Usar y envíe usted.')):
            paso = _caja('paso', 'background:#ffffff; border:1px solid #e2e8f0; border-radius:12px;')
            p = QVBoxLayout(paso)
            p.setContentsMargins(20, 18, 20, 18)
            p.addWidget(_texto(f'Paso {n}', 'font-size:11px; font-weight:800; color:#1d4fb0;'))
            p.addWidget(_texto(titulo, 'font-size:15px; font-weight:700; color:#0f172a;'))
            p.addWidget(_texto(detalle, 'font-size:11px; color:#64748b;', True))
            fila.addWidget(paso, 1)
        raiz.addLayout(fila)
        raiz.addStretch(1)

    # ── vista del administrador ──────────────────────────────
    def _construir_admin(self, raiz):
        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(14)
        izq = QFrame()
        izq.setObjectName('panel')
        il = QVBoxLayout(izq)
        il.setContentsMargins(18, 14, 18, 14)
        il.setSpacing(10)
        pestanas = QHBoxLayout()
        pestanas.setSpacing(8)
        self.pestanas = []
        for i, nombre in enumerate(('Preguntas y respuestas', 'Empresa', 'Reglas')):
            b = QPushButton(nombre)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet('QPushButton{padding:8px 4px; font-size:11px; border-radius:10px; font-weight:700; border:1px solid #e2e8f0; background:#ffffff; color:#334155;}'
                            'QPushButton:checked{border:1px solid #8cb8f5; background:#eaf2fe; color:#1d4fb0;}')
            b.clicked.connect(lambda _=False, n=i: self.abrir_pestana(n))
            self.pestanas.append(b)
            pestanas.addWidget(b)
        pestanas.addStretch()
        self.btn_importar = boton('Importar archivo', self.elegir_archivo, estilo='ghost')
        pestanas.addWidget(self.btn_importar)
        il.addLayout(pestanas)
        self.confirmar_importacion = _caja('confirmar_importacion', 'background:#fff7ed; border:1px solid #fed7aa; border-radius:10px;')
        ci = QHBoxLayout(self.confirmar_importacion)
        ci.setContentsMargins(12, 8, 12, 8)
        self.texto_importacion = _texto('', 'font-size:11px; color:#7c2d12;', True)
        ci.addWidget(self.texto_importacion, 1)
        ci.addWidget(boton('Cancelar', self.confirmar_importacion.hide, estilo='ghost'))
        ci.addWidget(boton('Importar', self.aplicar_importacion, True))
        self.confirmar_importacion.hide()
        il.addWidget(self.confirmar_importacion)
        self._por_importar = None
        self.paginas = QStackedWidget()
        self.paginas.setStyleSheet('QStackedWidget, QStackedWidget > QWidget{background:transparent;}')
        self.paginas.addWidget(self._pagina_preguntas())
        self.paginas.addWidget(self._pagina_empresa())
        self.paginas.addWidget(self._pagina_reglas())
        il.addWidget(self.paginas, 1)
        cuerpo.addWidget(izq, 3)
        cuerpo.addWidget(self._panel_prueba())
        raiz.addLayout(cuerpo, 1)
        self.abrir_pestana(0)
        self._habilitar(False)

    def abrir_pestana(self, indice):
        self.paginas.setCurrentIndex(indice)
        for i, b in enumerate(self.pestanas):
            b.setChecked(i == indice)

    def _pagina_preguntas(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        fila = QHBoxLayout()
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText('Buscar pregunta…')
        self.busqueda.textChanged.connect(self._pintar_pares)
        fila.addWidget(self.busqueda, 1)
        self.btn_varias = boton('Pegar varias', self.abrir_varias, estilo='ghost')
        fila.addWidget(self.btn_varias)
        self.btn_nueva = boton('Nueva pregunta', lambda: self.editar_par(None), True)
        fila.addWidget(self.btn_nueva)
        v.addLayout(fila)
        self.editor_varias = _caja('editor_varias', 'background:#f8fafc; border:1px solid #cfe0f7; border-radius:10px;')
        ev = QVBoxLayout(self.editor_varias)
        ev.setContentsMargins(12, 10, 12, 10)
        ev.addWidget(_texto('Pegue una lista: cada pregunta en una línea que empiece con «P:» y su respuesta en otra con «R:».',
                            'font-size:11px; color:#475569;', True))
        self.varias = QTextEdit()
        self.varias.setAcceptRichText(False)
        self.varias.setPlaceholderText('P: ¿Tienen garantía?\nR: Sí, 6 meses.')
        self.varias.setFixedHeight(170)
        ev.addWidget(self.varias)
        bv = QHBoxLayout()
        bv.addStretch()
        bv.addWidget(boton('Cancelar', self.editor_varias.hide, estilo='ghost'))
        self.btn_guardar_varias = boton('Agregar preguntas', self.guardar_varias, True)
        bv.addWidget(self.btn_guardar_varias)
        ev.addLayout(bv)
        self.editor_varias.hide()
        v.addWidget(self.editor_varias)
        self.editor = _caja('editor_par', 'background:#f8fafc; border:1px solid #cfe0f7; border-radius:10px;')
        e = QVBoxLayout(self.editor)
        e.setContentsMargins(12, 10, 12, 10)
        self.pregunta = QLineEdit()
        self.pregunta.setMaxLength(300)
        self.pregunta.setPlaceholderText('Pregunta del cliente. Ej.: ¿Tienen garantía?')
        self.respuesta = QTextEdit()
        self.respuesta.setAcceptRichText(False)
        self.respuesta.setPlaceholderText('Respuesta correcta, con los datos exactos.')
        self.respuesta.setFixedHeight(80)
        e.addWidget(self.pregunta)
        e.addWidget(self.respuesta)
        botones = QHBoxLayout()
        botones.addStretch()
        botones.addWidget(boton('Cancelar', self.editor.hide, estilo='ghost'))
        self.btn_guardar_par = boton('Guardar pregunta', self.guardar_par, True)
        botones.addWidget(self.btn_guardar_par)
        e.addLayout(botones)
        self.editor.hide()
        v.addWidget(self.editor)
        self.lista = _desplazable()
        v.addWidget(self.lista, 1)
        return w

    def _pagina_empresa(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addWidget(_texto('Elija un tema para completarlo.', 'font-size:12px; color:#475569;'))
        rejilla = QGridLayout()
        rejilla.setSpacing(10)
        self.cuadros = {}
        for i, clave in enumerate(_TEMAS):
            b = QPushButton()
            b.setObjectName('cuadro_tema')
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(78)
            b.setStyleSheet('QPushButton#cuadro_tema{background:#ffffff; border:1px solid #e2e8f0; border-radius:12px;}'
                            'QPushButton#cuadro_tema:hover{border:1px solid #8cb8f5;}'
                            'QPushButton#cuadro_tema:checked{background:#f8fbff; border:2px solid #2875e8;}')
            b.clicked.connect(lambda _=False, c=clave: self.abrir_tema(c))
            dentro = QVBoxLayout(b)
            dentro.setContentsMargins(14, 10, 12, 10)
            arriba = QHBoxLayout()
            titulo = _texto(_TEMAS[clave][0], 'font-size:13px; font-weight:700; color:#0f172a;')
            estado = _texto('', '')
            resumen = _texto('', 'font-size:11px; color:#64748b;')
            for e in (titulo, estado, resumen):
                e.setAttribute(Qt.WA_TransparentForMouseEvents)
            arriba.addWidget(titulo, 1)
            arriba.addWidget(estado)
            dentro.addLayout(arriba)
            dentro.addWidget(resumen)
            self.cuadros[clave] = (b, estado, resumen)
            rejilla.addWidget(b, i // 3, i % 3)
        for columna in range(3):
            rejilla.setColumnStretch(columna, 1)
        v.addLayout(rejilla)

        caja = _caja('editor_tema', 'background:#f8fafc; border:1px solid #cfe0f7; border-radius:12px;')
        c = QVBoxLayout(caja)
        c.setContentsMargins(16, 12, 16, 12)
        c.setSpacing(8)
        self.tema_titulo = _texto('', 'font-size:16px; font-weight:800; color:#0f172a;')
        self.tema_ayuda = _texto('', 'font-size:11px; color:#64748b;', True)
        self.tema_texto = QTextEdit()
        self.tema_texto.setAcceptRichText(False)
        self.tema_texto.textChanged.connect(self._anotar_borrador)
        c.addWidget(self.tema_titulo)
        c.addWidget(self.tema_ayuda)
        c.addWidget(self.tema_texto, 1)
        fila = QHBoxLayout()
        self.tema_cuenta = _texto('', 'font-size:11px; color:#64748b;')
        fila.addWidget(self.tema_cuenta)
        fila.addStretch()
        fila.addWidget(boton('Deshacer', self.deshacer_tema, estilo='ghost'))
        self.btn_guardar_empresa = boton('Guardar', self.guardar_tema, True)
        fila.addWidget(self.btn_guardar_empresa)
        c.addLayout(fila)
        v.addWidget(caja, 1)
        self._borradores = {}
        self.tema = None
        self.abrir_tema('nombre')
        return w

    def abrir_tema(self, clave):
        self.tema = clave
        for otra, (b, _e, _r) in self.cuadros.items():
            b.setChecked(otra == clave)
        titulo, ayuda = _TEMAS[clave]
        self.tema_titulo.setText(titulo)
        self.tema_ayuda.setText(ayuda)
        self.tema_texto.blockSignals(True)
        self.tema_texto.setPlainText(self._borradores.get(clave, (self.perfil or {}).get(clave, '')))
        self.tema_texto.blockSignals(False)
        self._contar_tema()

    def _anotar_borrador(self):
        # Lo escrito no se pierde al cambiar de cuadro aunque aún no se haya guardado.
        self._borradores[self.tema] = self.tema_texto.toPlainText()
        self._contar_tema()

    def _contar_tema(self):
        self.tema_cuenta.setText(f'{len(self.tema_texto.toPlainText())} / {CAMPOS[self.tema]} caracteres')

    def deshacer_tema(self):
        self._borradores.pop(self.tema, None)
        self.abrir_tema(self.tema)
        self._pintar_cuadros()

    # ── importar un entrenamiento completo ───────────────────
    def elegir_archivo(self):
        ruta, _ = QFileDialog.getOpenFileName(self, 'Importar entrenamiento', '', 'Entrenamiento (*.json)')
        if ruta:
            self.revisar_archivo(ruta)

    def revisar_archivo(self, ruta):
        """Lee y valida el archivo; no guarda nada hasta que el administrador confirme."""
        self.confirmar_importacion.hide()
        try:
            if Path(ruta).stat().st_size > 200_000:
                raise ValueError()
            datos = json.loads(Path(ruta).read_text(encoding='utf-8-sig'))
            validos = {k: v.strip() for k, v in datos.items() if k in CAMPOS and k != 'reglas' and isinstance(v, str) and v.strip()}
            if not validos:
                raise ValueError()
        except (OSError, ValueError, AttributeError):
            self.aviso.setText('Ese archivo no es un entrenamiento válido.')
            return
        largos = [ETIQUETAS[k] for k, v in validos.items() if len(v) > CAMPOS[k]]
        if largos:
            self.aviso.setText('Superan el tamaño máximo: ' + ', '.join(largos) + '.')
            return
        self._por_importar = validos
        temas = sum(1 for k in validos if k != 'preguntas')
        preguntas = len(ent.leer_pares(validos.get('preguntas', ''))[0])
        self.texto_importacion.setText(f'Se reemplazarán {temas} temas de la empresa y se sumarán {preguntas} preguntas. '
                                       'Las preguntas con el mismo texto se actualizan.')
        self.confirmar_importacion.show()

    def aplicar_importacion(self):
        if not self._por_importar:
            return
        cambios = dict(self._por_importar)
        pares = self._pares
        if 'preguntas' in cambios:
            combinadas = {p.casefold(): (p, r) for p, r in self._pares}
            combinadas.update({p.casefold(): (p, r) for p, r in ent.leer_pares(cambios['preguntas'])[0]})
            pares = list(combinadas.values())
            cambios['preguntas'] = ent.escribir_pares(pares, self._notas)

        def hecho():
            self._pares = pares
            self._por_importar = None
            self.confirmar_importacion.hide()
            self._borradores.clear()
            self.abrir_tema(self.tema)
            self._pintar_cuadros()
            self._pintar_pares()

        self._guardar(cambios, 'Entrenamiento importado.', hecho)

    def guardar_tema(self):
        clave = self.tema
        valor = self.tema_texto.toPlainText().strip()

        def hecho():
            self._borradores.pop(clave, None)
            self._pintar_cuadros()

        self._guardar({clave: valor}, f'«{_TEMAS[clave][0]}» guardado.', hecho)

    def _pintar_cuadros(self):
        for clave, (_b, estado, resumen) in self.cuadros.items():
            valor = ' '.join((self.perfil or {}).get(clave, '').split())
            texto, color, fondo = (('Listo', '#15803d', '#dcfce7') if valor else
                                   ('Opcional', '#475569', '#eef2f7') if clave == 'prohibido' else
                                   ('Falta', '#b91c1c', '#fee2e2'))
            estado.setText(texto)
            estado.setStyleSheet(f'font-size:11px; font-weight:700; color:{color}; background:{fondo}; border-radius:9px; padding:2px 10px;')
            resumen.setText((valor[:30] + '…' if len(valor) > 30 else valor) or 'Sin datos')

    def _pagina_reglas(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        v.addWidget(_texto('Así responderá (ejemplo orientativo)', 'font-size:11px; font-weight:700; color:#334155;'))
        fondo = _caja('fondo_ejemplo', 'background:#efeae2; border-radius:12px;')
        f = QVBoxLayout(fondo)
        f.setContentsMargins(14, 12, 14, 12)
        f.setSpacing(8)
        cliente = _caja('ejemplo_cliente', 'background:#ffffff; border-radius:12px;')
        c = QVBoxLayout(cliente)
        c.setContentsMargins(14, 8, 14, 8)
        c.addWidget(_texto('¿Tienen garantía los equipos?', 'font-size:12px; color:#111b21;'))
        f.addWidget(cliente, 0, Qt.AlignLeft)
        caja = _caja('ejemplo_estilo', 'background:#d9fdd3; border-radius:12px;')
        r = QVBoxLayout(caja)
        r.setContentsMargins(14, 10, 14, 10)
        self.ejemplo = _texto('', 'font-size:12px; color:#111b21;', True)
        r.addWidget(self.ejemplo)
        f.addWidget(caja)
        v.addWidget(fondo)

        self.combos = {}
        for clave, (titulo, detalle, opciones) in _SELECTORES.items():
            fila = _caja('fila_regla', 'background:#ffffff; border:1px solid #e2e8f0; border-radius:11px;')
            h = QHBoxLayout(fila)
            h.setContentsMargins(14, 9, 10, 9)
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(_texto(titulo, 'font-size:13px; font-weight:700; color:#0f172a;'))
            col.addWidget(_texto(detalle, 'font-size:11px; color:#64748b;'))
            h.addLayout(col, 1)
            selector = Segmentado(opciones)
            selector.currentIndexChanged.connect(self._pintar_ejemplo)
            self.combos[clave] = selector
            h.addWidget(selector)
            v.addWidget(fila)

        self.saludo, self.despedida = QLineEdit(), QLineEdit()
        for campo, titulo, ejemplo in ((self.saludo, 'Saludo (opcional)', '¡Hola! Gracias por escribir a Mi Empresa'),
                                       (self.despedida, 'Despedida (opcional)', 'Quedamos atentos, que tenga un gran día')):
            v.addWidget(_texto(titulo, 'font-size:11px; font-weight:700; color:#334155;'))
            campo.setMaxLength(ent.MAXIMO_SALUDO)
            campo.setPlaceholderText('Ej.: ' + ejemplo)
            campo.textChanged.connect(self._pintar_ejemplo)
            v.addWidget(campo)
        v.addStretch(1)
        pie = QHBoxLayout()
        pie.addStretch()
        pie.addWidget(boton('Deshacer', self.deshacer_reglas, estilo='ghost'))
        self.btn_guardar_reglas = boton('Guardar reglas', self.guardar_reglas, True)
        pie.addWidget(self.btn_guardar_reglas)
        v.addLayout(pie)
        self._pintar_ejemplo()
        return w

    def mostrar_reglas(self, reglas):
        for clave, selector in self.combos.items():
            selector.setCurrentIndex(selector.findData(reglas[clave]))
        self.saludo.setText(reglas['saludo'])
        self.despedida.setText(reglas['despedida'])

    def deshacer_reglas(self):
        self.mostrar_reglas(ent.leer_reglas((self.perfil or {}).get('reglas', '')))

    def _panel_prueba(self):
        der = QFrame()
        der.setObjectName('panel')
        der.setFixedWidth(420)
        v = QVBoxLayout(der)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(8)
        cab = QHBoxLayout()
        cab.addWidget(_texto('Probar como cliente', 'font-size:15px; font-weight:700; color:#0f172a;'))
        cab.addStretch()
        cab.addWidget(boton('Limpiar', self.limpiar_prueba, estilo='ghost'))
        v.addLayout(cab)
        self.chat = _desplazable()
        self.chat.setObjectName('chat_prueba')
        self.chat.setStyleSheet('QScrollArea#chat_prueba{background:#efeae2; border-radius:12px;}')
        v.addWidget(self.chat, 1)
        fila = QHBoxLayout()
        self.consulta = QLineEdit()
        self.consulta.setMaxLength(500)
        self.consulta.setPlaceholderText('Escriba como si fuera el cliente…')
        self.consulta.returnPressed.connect(self.probar)
        fila.addWidget(self.consulta, 1)
        self.btn_probar = boton('Probar', self.probar, True)
        fila.addWidget(self.btn_probar)
        v.addLayout(fila)
        v.addWidget(_texto('Usa lo que ya está guardado. Cada prueba gasta una consulta.', 'font-size:11px; color:#64748b;', True))
        self.limpiar_prueba()
        return der

    # ── carga y guardado ─────────────────────────────────────
    def activar(self):
        """Al abrir la sección: trae el perfil guardado (solo administrador)."""
        self._revisar_conexion()
        if self.administrador and not self._ocupado:
            self._ocupado = True
            self.aviso.setText('Cargando el entrenamiento…')
            self.trabajos.ejecutar(self.empresa.leer, self._cargado)

    def _habilitar(self, activo):
        for b in (self.btn_importar, self.btn_nueva, self.btn_varias, self.btn_guardar_varias, self.btn_guardar_par, self.btn_guardar_empresa,
                  self.btn_guardar_reglas):
            b.setEnabled(activo)

    def _cargado(self, perfil, error):
        self._ocupado = False
        if error is not None:
            self.aviso.setText('No se pudo cargar el entrenamiento. Vuelva a abrir la sección.')
            return
        self.perfil = dict(perfil)
        self.aviso.setText('')
        self._pares, self._notas = ent.leer_pares(self.perfil.get('preguntas', ''))
        self._borradores.clear()
        self.abrir_tema(self.tema)
        self._pintar_cuadros()
        self.mostrar_reglas(ent.leer_reglas(self.perfil.get('reglas', '')))
        self._habilitar(True)
        self._pintar_pares()

    def _guardar(self, cambios, mensaje, al_terminar=None):
        if self.perfil is None or self._ocupado:
            return
        nuevo = {**self.perfil, **cambios}
        for clave, valor in cambios.items():
            if len(valor) > CAMPOS[clave]:
                self.aviso.setText(f'«{ETIQUETAS[clave]}» supera el máximo de {CAMPOS[clave]} caracteres.')
                return
        self._ocupado = True
        self._habilitar(False)
        self.aviso.setText('Guardando…')

        def terminado(_resultado, error):
            self._ocupado = False
            self._habilitar(True)
            if error is not None:
                self.aviso.setText(f'No se guardó: {error}')
                return
            self.perfil = nuevo
            self.aviso.setText(mensaje)
            if al_terminar:
                al_terminar()

        self.trabajos.ejecutar(lambda: self.empresa.guardar(nuevo), terminado)

    def reglas_elegidas(self):
        return {**{k: c.currentData() for k, c in self.combos.items()},
                'saludo': self.saludo.text().strip(), 'despedida': self.despedida.text().strip()}

    def guardar_reglas(self):
        self._guardar({'reglas': ent.escribir_reglas(self.reglas_elegidas())}, 'Reglas guardadas.')

    def _pintar_ejemplo(self, *_):
        if hasattr(self, 'ejemplo') and len(self.combos) == 3:
            self.ejemplo.setText(ejemplo_de_estilo(self.reglas_elegidas()))

    # ── preguntas y respuestas ───────────────────────────────
    def editar_par(self, indice):
        self._editando = indice
        pregunta, respuesta = self._pares[indice] if indice is not None else ('', '')
        self.pregunta.setText(pregunta)
        self.respuesta.setPlainText(respuesta)
        self.editor_varias.hide()
        self.editor.show()
        self.pregunta.setFocus()

    def abrir_varias(self):
        self.editor.hide()
        self.editor_varias.show()
        self.varias.setFocus()

    def guardar_varias(self):
        """Agrega las preguntas pegadas; si una ya existía, se queda con la respuesta nueva."""
        nuevas, _ = ent.leer_pares(self.varias.toPlainText())
        if not nuevas:
            self.aviso.setText('No encontré preguntas. Use una línea «P: …» y debajo otra «R: …».')
            return
        combinadas = {p.casefold(): (p, r) for p, r in self._pares}
        combinadas.update({p.casefold(): (p, r) for p, r in nuevas})
        self._guardar_pares(list(combinadas.values()), f'{len(nuevas)} preguntas agregadas.')

    def guardar_par(self):
        pregunta, respuesta = self.pregunta.text().strip(), self.respuesta.toPlainText().strip()
        if not pregunta or not respuesta:
            self.aviso.setText('Escriba la pregunta y su respuesta.')
            return
        pares = list(self._pares)
        if self._editando is None:
            pares.insert(0, (pregunta, respuesta))
        else:
            pares[self._editando] = (pregunta, respuesta)
        self._guardar_pares(pares, 'Pregunta guardada.')

    def quitar_par(self, indice):
        self._guardar_pares([p for i, p in enumerate(self._pares) if i != indice], 'Pregunta quitada.')

    def _guardar_pares(self, pares, mensaje):
        def hecho():
            self._pares = pares
            self.editor.hide()
            self.editor_varias.hide()
            self.varias.clear()
            self._pintar_pares()
        self._guardar({'preguntas': ent.escribir_pares(pares, self._notas)}, mensaje, hecho)

    def _pintar_pares(self, *_):
        cuerpo = QWidget()
        v = QVBoxLayout(cuerpo)
        v.setContentsMargins(0, 0, 6, 0)
        v.setSpacing(8)
        filtro = self.busqueda.text().strip().casefold()
        visibles = [(i, p) for i, p in enumerate(self._pares) if not filtro or filtro in f'{p[0]} {p[1]}'.casefold()]
        for i, (pregunta, respuesta) in visibles:
            fila = _caja('par', 'background:#ffffff; border:1px solid #e2e8f0; border-radius:10px;')
            h = QHBoxLayout(fila)
            h.setContentsMargins(12, 9, 12, 9)
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(_texto(pregunta, 'font-size:12px; font-weight:700; color:#0f172a;', True))
            col.addWidget(_texto(respuesta, 'font-size:11px; color:#475569;', True))
            h.addLayout(col, 1)
            h.addWidget(boton('Editar', lambda _=False, n=i: self.editar_par(n), estilo='ghost'))
            h.addWidget(boton('Quitar', lambda _=False, n=i: self.quitar_par(n), estilo='ghost'))
            v.addWidget(fila)
        if not visibles:
            v.addWidget(_texto('Ninguna coincide.' if self._pares else
                               'Todavía no hay preguntas. Agregue las que más le hacen sus clientes.', 'color:#64748b; padding:20px;', True))
        v.addStretch(1)
        self.lista.setWidget(cuerpo)

    # ── probar ───────────────────────────────────────────────
    def limpiar_prueba(self):
        cuerpo = QWidget()
        cuerpo.setStyleSheet('background:#efeae2;')
        self._conversacion = QVBoxLayout(cuerpo)
        self._conversacion.setContentsMargins(12, 12, 12, 12)
        self._conversacion.setSpacing(8)
        self._conversacion.addStretch(1)
        self.chat.setWidget(cuerpo)

    def _agregar(self, widget):
        self._conversacion.insertWidget(self._conversacion.count() - 1, widget)

    def _burbuja(self, titulo, texto, fuente='', borde='#ffffff'):
        caja = _caja('burbuja_prueba', f'background:#ffffff; border:1px solid {borde}; border-radius:10px;')
        v = QVBoxLayout(caja)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(3)
        if titulo:
            v.addWidget(_texto(titulo, 'font-size:11px; font-weight:800; color:#2875e8;'))
        t = _texto(texto, 'font-size:12.5px; color:#1e293b;', True)
        t.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(t)
        if fuente:
            v.addWidget(_texto('Fuente: ' + fuente, 'font-size:10px; color:#64748b;'))
        return caja

    def probar(self):
        pregunta = self.consulta.text().strip()
        if not pregunta or self._probando:
            return
        self._probando = True
        self.btn_probar.setEnabled(False)
        self.consulta.clear()
        self._agregar(self._burbuja('Cliente', pregunta))
        frases = self.gestion.utilizables()

        def respondido(respuesta, error):
            self._probando = False
            self.btn_probar.setEnabled(True)
            if error is not None:
                self._agregar(self._burbuja('', f'No se pudo probar: {error}', borde='#fecaca'))
            elif not respuesta['opciones']:
                self._agregar(self._burbuja('', 'No tengo ese dato. Agréguelo en Preguntas y respuestas.', borde='#fde68a'))
            else:
                for i, o in enumerate(respuesta['opciones'], 1):
                    self._agregar(self._burbuja(f'{i} · {o["tono"]}', o['texto'], o['fuente'], '#cfe0f7'))

        self.trabajos.ejecutar(lambda: self.recomendador.opciones('Cliente: ' + pregunta, frases), respondido)
