"""Ficha de una frase compartida: lectura, variables a completar y vista previa tipo chat."""
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel as _EtiquetaQt, QLineEdit, QSizePolicy, QTextBrowser, QVBoxLayout, QWidget,
)

from fraseya.aplicacion.resolver_variables import detectar, faltantes, sustituir, valores_iniciales
from fraseya.dominio.reglas import MARCADOR_VARIABLE
from .qt_frases import EstadoEditor, barra_acciones, marcar_favorita
from .qt_paneles import boton

AZUL = '#1d4ed8'
EJEMPLOS = {'nombre': 'Carolina', 'pedido': '1024', 'fecha': '15/10/2026'}


class TextoResaltado(QTextBrowser):
    """Texto de solo lectura con las variables resaltadas.

    No es una etiqueta (las etiquetas de la aplicación muestran siempre texto plano): el HTML
    que recibe ya viene escapado por texto_en_html, y no abre enlaces. Su alto sigue al contenido.
    """

    def __init__(self, css=''):
        super().__init__()
        self._html = ''
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.setStyleSheet('QTextBrowser{background:transparent; border:0; padding:0; margin:0;' + css + '}')
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def setText(self, html):
        self._html = html
        self.setHtml(html)
        self._ajustar()

    def text(self):
        return self._html

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._ajustar()

    def _ajustar(self):
        ancho = self.viewport().width()
        if ancho <= 0:
            return
        self.document().setTextWidth(ancho)
        alto = int(self.document().size().height()) + 2
        if alto != self.height():
            self.setFixedHeight(alto)


def _caja_texto(css_texto, estilo_marco):
    """Texto resaltado dentro de un marco con borde; devuelve (marco, texto)."""
    marco = QFrame()
    marco.setObjectName('caja_texto')
    marco.setStyleSheet('QFrame#caja_texto{' + estilo_marco + '}')
    capa = QVBoxLayout(marco)
    capa.setContentsMargins(16, 16, 16, 16)
    texto = TextoResaltado(css_texto)
    capa.addWidget(texto)
    return marco, texto


def _simple(texto, css=''):
    e = _EtiquetaQt(textFormat=Qt.PlainText)
    e.setTextFormat(Qt.PlainText)
    e.setText(texto)
    e.setStyleSheet('background:transparent; border:0;' + css)
    return e


def _seccion(texto):
    return _simple(texto.upper(), 'font-size:11px; font-weight:700; color:#64748b; letter-spacing:1px;')


def _chip(texto, css):
    e = _simple(texto, css + 'border-radius:8px; padding:3px 10px; font-size:12px; font-weight:600;')
    return e


def nombre_legible(nombre):
    """{nombre_2} se muestra como «Nombre 2»."""
    return nombre.replace('_', ' ').strip().capitalize()


def texto_en_html(contenido, valores):
    """Contenido seguro para mostrar: valores escritos en normal, pendientes en azul."""
    partes, cursor = [], 0
    for m in MARCADOR_VARIABLE.finditer(contenido):
        partes.append(escape(contenido[cursor:m.start()]))
        valor = (valores.get(m.group(1)) or '').strip()
        if valor:
            partes.append(escape(valor))
        else:
            partes.append(f'<span style="color:{AZUL}; font-weight:700;">{escape(m.group(0))}</span>')
        cursor = m.end()
    partes.append(escape(contenido[cursor:]))
    return ''.join(partes).replace('\n', '<br>')


class FichaFrase(QFrame):
    def __init__(self, al_favorita, al_duplicar, al_copiar):
        super().__init__()
        self.setObjectName('panel')
        self._al_copiar = al_copiar
        self._frase = None
        self._campos = {}
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(22, 16, 22, 16)
        raiz.setSpacing(10)

        cab = QHBoxLayout()
        izq = QVBoxLayout()
        izq.setSpacing(3)
        titulo = _simple('Ver frase')
        titulo.setObjectName('titulo_editor')
        izq.addWidget(titulo)
        self.estado = EstadoEditor()
        self.estado.mostrar('compartida')
        izq.addWidget(self.estado, 0, Qt.AlignLeft)
        cab.addLayout(izq)
        cab.addStretch()
        self.favorita = boton('', lambda *_: al_favorita())
        marcar_favorita(self.favorita, False)
        cab.addWidget(barra_acciones([self.favorita]))
        self.favorita.setObjectName('segmento')       # el último botón de la barra sale en rojo
        self.favorita.setStyleSheet('border-right:0;')
        raiz.addLayout(cab)
        raiz.addSpacing(2)
        sep = QFrame()
        sep.setObjectName('separador_editor')
        sep.setFixedHeight(1)
        raiz.addWidget(sep)

        self.chips = QHBoxLayout()
        self.chips.setSpacing(8)
        raiz.addLayout(self.chips)
        self.titulo = _simple('', 'font-size:24px; font-weight:800; color:#0f172a;')
        raiz.addWidget(self.titulo)

        raiz.addSpacing(2)
        raiz.addWidget(_seccion('Plantilla'))
        marco_plantilla, self.plantilla = _caja_texto(
            'font-size:15px; color:#1e293b;',
            'background:#f8fafc; border:1px solid #e2e8f0; border-left:3px solid #2875e8; border-radius:10px;')
        raiz.addWidget(marco_plantilla)
        raiz.addSpacing(4)

        self.seccion_variables = _seccion('Variables a completar')
        raiz.addWidget(self.seccion_variables)
        self.rejilla = QGridLayout()
        self.rejilla.setHorizontalSpacing(12)
        self.rejilla.setVerticalSpacing(6)
        raiz.addLayout(self.rejilla)
        self.aviso = _simple('', 'font-size:12px; color:#b45309;')
        self.aviso.hide()
        raiz.addWidget(self.aviso)

        raiz.addSpacing(4)
        raiz.addWidget(_seccion('Vista previa del mensaje'))
        chat = QFrame()
        chat.setObjectName('chat_vista_previa')
        chat.setStyleSheet('QFrame#chat_vista_previa{background:#e6efe9; border:1px solid #d3e2d9; border-radius:14px;}')
        cl = QVBoxLayout(chat)
        cl.setContentsMargins(20, 16, 20, 16)
        cl.addStretch(1)
        burbuja = QFrame()
        burbuja.setObjectName('burbuja_vista_previa')
        burbuja.setStyleSheet('QFrame#burbuja_vista_previa{background:#d9fdd3; border-radius:12px;'
                              ' border-top-right-radius:2px;}')
        bl = QVBoxLayout(burbuja)
        bl.setContentsMargins(16, 12, 16, 10)
        self.mensaje = TextoResaltado('font-size:16px; color:#111b21;')
        bl.addWidget(self.mensaje)
        fila = QHBoxLayout()
        fila.addStretch(1)
        fila.addWidget(burbuja, 5)
        cl.addLayout(fila)
        cl.addStretch(1)
        raiz.addWidget(chat, 1)

        pie = QHBoxLayout()
        self.btn_copiar = boton('Copiar respuesta', self.copiar, True)
        pie.addWidget(self.btn_copiar)
        pie.addStretch()
        self.btn_duplicar = boton('Duplicar y editar', lambda *_: al_duplicar())
        pie.addWidget(self.btn_duplicar)
        raiz.addLayout(pie)

    # ── datos ───────────────────────────────────────────────────
    def mostrar(self, frase, categoria, favorita):
        self._frase = frase
        marcar_favorita(self.favorita, favorita)
        while self.chips.count():
            item = self.chips.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.chips.addWidget(_chip(frase['abreviatura'], 'background:#eef2f7; color:#334155; font-family:Consolas;'))
        if categoria:
            self.chips.addWidget(_chip(categoria, 'background:#e8f0fe; color:#1d4ed8;'))
        self.chips.addStretch()
        self.titulo.setText(frase['titulo'])
        self._crear_campos(detectar(frase['contenido']))
        self.actualizar()

    def _crear_campos(self, nombres):
        while self.rejilla.count():
            item = self.rejilla.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._campos = {}
        self.seccion_variables.setVisible(bool(nombres))
        iniciales = valores_iniciales(nombres)
        for i, nombre in enumerate(nombres):
            fila, col = divmod(i, 2)
            etiqueta = QWidget()
            etiqueta.setObjectName('etiqueta_variable')
            etiqueta.setStyleSheet('QWidget#etiqueta_variable{background:transparent;}')
            el = QHBoxLayout(etiqueta)
            el.setContentsMargins(0, 0, 0, 0)
            el.setSpacing(6)
            el.addWidget(_simple(nombre_legible(nombre), 'font-size:12px; font-weight:700; color:#0f172a;'))
            el.addWidget(_simple('{' + nombre + '}', f'font-size:11px; font-family:Consolas; color:{AZUL};'))
            el.addStretch()
            campo = QLineEdit(iniciales.get(nombre, ''))
            campo.setPlaceholderText('Ejemplo: ' + EJEMPLOS[nombre.lower()] if nombre.lower() in EJEMPLOS else 'Ingrese el valor')
            campo.textChanged.connect(lambda *_: self.actualizar())
            campo.returnPressed.connect(self.copiar)
            bloque = QWidget()
            bloque.setObjectName('bloque_variable')
            bloque.setStyleSheet('QWidget#bloque_variable{background:transparent;}')
            bl = QVBoxLayout(bloque)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(3)
            bl.addWidget(etiqueta)
            bl.addWidget(campo)
            self.rejilla.addWidget(bloque, fila, col)
            self._campos[nombre] = campo
        self.rejilla.setColumnStretch(0, 1)
        self.rejilla.setColumnStretch(1, 1)

    def valores(self):
        return {n: c.text() for n, c in self._campos.items()}

    def actualizar(self):
        if self._frase is None:
            return
        contenido = self._frase['contenido']
        self.plantilla.setText(texto_en_html(contenido, {}))
        self.mensaje.setText(texto_en_html(contenido, self.valores()))
        self.aviso.hide()

    def copiar(self, *_):
        if self._frase is None:
            return
        contenido = self._frase['contenido']
        pendientes = faltantes(list(self._campos), self.valores())
        if pendientes:
            self.aviso.setText('Complete los campos pendientes: ' + ', '.join(nombre_legible(n) for n in pendientes) + '.')
            self.aviso.show()
            self._campos[pendientes[0]].setFocus()
            return
        valores = {n: v.strip() for n, v in self.valores().items()}
        self._al_copiar(sustituir(contenido, valores))


VALORES_EJEMPLO = {'nombre': 'Carolina', 'pedido': '1024', 'fecha': '15/10/2026'}


def tarjeta(titulo):
    """Bloque con borde suave y un rótulo en mayúsculas; devuelve (marco, layout)."""
    marco = QFrame()
    marco.setObjectName('tarjeta_editor')
    marco.setStyleSheet('QFrame#tarjeta_editor{background:#fbfcfe; border:1px solid #e2e8f0; border-radius:12px;}')
    capa = QVBoxLayout(marco)
    capa.setContentsMargins(16, 10, 16, 12)
    capa.setSpacing(6)
    capa.addWidget(_seccion(titulo))
    return marco, capa


class BurbujaChat(QFrame):
    """Cómo llegará el mensaje al cliente, con datos de ejemplo."""

    def __init__(self):
        super().__init__()
        self.setObjectName('chat_vista_previa')
        self.setStyleSheet('QFrame#chat_vista_previa{background:#e6efe9; border:1px solid #d3e2d9; border-radius:12px;}')
        fila = QHBoxLayout(self)
        fila.setContentsMargins(16, 8, 16, 8)
        fila.addStretch(1)
        burbuja = QFrame()
        burbuja.setObjectName('burbuja_vista_previa')
        burbuja.setStyleSheet('QFrame#burbuja_vista_previa{background:#d9fdd3; border-radius:12px;'
                              ' border-top-right-radius:2px;}')
        capa = QVBoxLayout(burbuja)
        capa.setContentsMargins(14, 8, 14, 8)
        self._etiqueta = TextoResaltado('font-size:14px; color:#111b21;')
        capa.addWidget(self._etiqueta)
        fila.addWidget(burbuja, 5)
        self._plano = ''

    def setContenido(self, contenido, valores):
        if not contenido.strip():
            self._plano = ''
            self._etiqueta.setText('<span style="color:#667781;">La vista previa aparecerá al escribir el mensaje.</span>')
            return
        self._plano = sustituir(contenido, valores)
        self._etiqueta.setText(texto_en_html(contenido, valores))

    def toPlainText(self):
        return self._plano
