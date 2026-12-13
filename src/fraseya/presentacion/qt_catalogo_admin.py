"""Catálogo compartido (administrador): todas las frases con autor y fecha, y acciones sobre ellas."""
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel as _EtiquetaQt, QLineEdit, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QTextEdit, QVBoxLayout, QWidget,
)

from fraseya.aplicacion.catalogo_admin import ServicioCatalogoAdmin, calidad
from .qt_catalogo_detalle import DetalleFrase
from .qt_pestanas import Pestana
from .qt_insignias import insignia as _insignia
from .qt_moderacion import _avatar
from .qt_paneles import QLabel, boton

_LIMITE_FILAS = 200
_ESTADO = {'publicada': ('Publicada', 'ok'), 'nueva': ('Sin publicar', 'aviso')}
_PESTANAS = (('frases', 'Frases'), ('categorias', 'Categorías'), ('calidad', 'Calidad'), ('retiradas', 'Retiradas'))
_ICONOS_PESTANAS = {'frases': 'frases', 'categorias': 'categorias', 'calidad': 'moderacion', 'retiradas': 'salir'}


def fecha_corta(valor):
    """«2026-09-03T10:00:00+00:00» o «2026-09-03 10:00:00» -> «03/09/2026»; vacío si no hay dato."""
    if not valor:
        return ''
    try:
        return datetime.fromisoformat(str(valor).replace('Z', '+00:00')).strftime('%d/%m/%Y')
    except ValueError:
        return str(valor)[:10]


def _texto(valor, css=''):
    e = QLabel(valor)
    e.setStyleSheet('background:transparent; border:0;' + css)
    return e


def _seccion(texto):
    return _texto(texto.upper(), 'font-size:11px; font-weight:700; color:#64748b; letter-spacing:1px;')


def _tarjeta_kpi(titulo, valor, extra):
    marco = QFrame()
    marco.setObjectName('kpi_catalogo')
    marco.setStyleSheet('QFrame#kpi_catalogo{background:white; border:1px solid #e2e8f0; border-radius:12px;}')
    capa = QVBoxLayout(marco)
    capa.setContentsMargins(16, 12, 16, 12)
    capa.setSpacing(2)
    capa.addWidget(_seccion(titulo))
    etiqueta = _texto(valor, 'font-size:26px; font-weight:800; color:#0f172a;')
    capa.addWidget(etiqueta)
    detalle = _texto(extra, 'font-size:12px; color:#64748b;')
    capa.addWidget(detalle)
    return marco, etiqueta, detalle


class FilaFrase(QFrame):
    def mousePressEvent(self, evento):
        if self._al_abrir is not None and evento.button() == Qt.LeftButton:
            self._al_abrir(self._fila)
        super().mousePressEvent(evento)

    def __init__(self, fila, marcada, al_marcar, al_editar, al_retirar, al_abrir=None):
        super().__init__()
        self.setObjectName('fila_frase')
        self._fila, self._al_abrir = fila, al_abrir
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet('QFrame#fila_frase{background:white; border-bottom:1px solid #eef1f6;}')
        capa = QHBoxLayout(self)
        capa.setContentsMargins(16, 7, 16, 7)
        capa.setSpacing(10)
        self.caja = QCheckBox()
        self.caja.setChecked(marcada)
        self.caja.setEnabled(fila.estado == 'publicada')
        self.caja.toggled.connect(lambda marcado: al_marcar(fila, marcado))
        capa.addWidget(self.caja)
        titulos = QVBoxLayout()
        titulos.setSpacing(0)
        titulos.addWidget(_texto(fila.titulo, 'font-size:13px; font-weight:700; color:#0f172a;'))
        titulos.addWidget(_texto(fila.abreviatura, 'font-size:11px; font-family:Consolas; color:#64748b;'))
        capa.addLayout(titulos, 4)
        capa.addWidget(_texto(fila.categoria, 'font-size:12px; color:#334155;'), 2)
        autor = QHBoxLayout()
        if fila.autor:
            autor.addWidget(_avatar(fila.autor, 24))
            autor.addWidget(_texto(fila.autor.split('@')[0], 'font-size:12px; color:#334155;'))
        else:
            autor.addWidget(_texto('Sin registro', 'font-size:12px; color:#94a3b8;'))
        autor.addStretch()
        capa.addLayout(autor, 3)
        fechas = QVBoxLayout()
        fechas.setSpacing(0)
        fechas.addWidget(_texto(fecha_corta(fila.creada) or '—', 'font-size:12px; color:#334155;'))
        if fila.editada and fecha_corta(fila.editada) != fecha_corta(fila.creada):
            fechas.addWidget(_texto('editada ' + fecha_corta(fila.editada), 'font-size:11px; color:#64748b;'))
        capa.addLayout(fechas, 2)
        estado = QHBoxLayout()
        estado.addWidget(_insignia(*_ESTADO[fila.estado]))
        estado.addStretch()
        capa.addLayout(estado, 2)
        acciones = QHBoxLayout()
        acciones.setSpacing(6)
        acciones.addStretch()
        if fila.estado == 'publicada':
            acciones.addWidget(boton('Editar', lambda: al_editar(fila), estilo='ghost'))
            acciones.addWidget(boton('Retirar', lambda: al_retirar([fila]), estilo='ghost'))
        else:
            acciones.addWidget(_texto('Se publica con «Publicar»', 'font-size:11px; color:#64748b;'))
        capa.addLayout(acciones, 3)


class PanelCatalogoAdmin(QWidget):
    """Pestañas Frases, Categorías, Calidad y Retiradas."""

    def __init__(self, gestion, autenticacion, sesion, *, trabajos, al_publicar=None, al_cambio=None,
                 al_categorias=None, al_biblioteca=None, al_abrir_propia=None, parent=None, servicio=None):
        super().__init__(parent)
        self.gestion = gestion
        self.trabajos = trabajos
        self._al_publicar, self._al_cambio, self._al_categorias = al_publicar, al_cambio, al_categorias
        self._al_biblioteca, self._al_abrir_propia = al_biblioteca, al_abrir_propia
        self._orden_detalle, self._detalle_abierto = [], None
        self._alertas = []
        self._volver_a = 0
        self.servicio = servicio or ServicioCatalogoAdmin(gestion.repo, autenticacion, sesion)
        self._filas, self._categorias, self._version = [], [], 0
        self._retiradas, self._meta = [], {}
        self._marcadas = {}
        self._pestana = 'frases'
        self._ocupado = False
        self._edicion = None

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(12)

        cab = QHBoxLayout()
        titulos = QVBoxLayout()
        titulos.setSpacing(3)
        encabezado = QLabel('Catálogo compartido')
        encabezado.setObjectName('heading')
        titulos.addWidget(encabezado)
        self.subtitulo = QLabel('Las frases oficiales que recibe su equipo. Editar o retirar una frase llega al equipo al instante.')
        self.subtitulo.setObjectName('muted')
        titulos.addWidget(self.subtitulo)
        cab.addLayout(titulos, 1)
        self.btn_publicar = boton('Publicar cambios', self._publicar, True)
        cab.addWidget(self.btn_publicar, 0, Qt.AlignBottom)
        self._cabecera = QWidget()
        self._cabecera.setObjectName('cabecera_catalogo')
        self._cabecera.setStyleSheet('QWidget#cabecera_catalogo{background:transparent;}')
        cab.setContentsMargins(0, 0, 0, 0)
        self._cabecera.setLayout(cab)
        raiz.addWidget(self._cabecera)

        self._cuerpo = QStackedWidget()
        self._cuerpo.addWidget(self._crear_vista())
        self._cuerpo.addWidget(self._crear_editor())
        self.detalle = DetalleFrase(
            al_volver=self._cerrar_detalle, al_mover=self._mover_detalle, al_editar=lambda fila: self._editar(fila, desde_detalle=True),
            al_retirar=self._retirar_desde_detalle, al_duplicar=self._duplicar, al_abrir_propia=self._abrir_propia,
            al_abrir_otra=self._abrir_por_abreviatura, al_publicar=self._publicar_frase)
        self._cuerpo.addWidget(self.detalle)
        self._cuerpo.currentChanged.connect(lambda i: self._cabecera.setVisible(i != 2))   # el detalle trae su propia barra
        raiz.addWidget(self._cuerpo, 1)

        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        raiz.addWidget(self.aviso)

    # ── construcción ─────────────────────────────────────────────
    def _crear_vista(self):
        pagina = QWidget()
        capa = QVBoxLayout(pagina)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(12)

        pestanas = QHBoxLayout()
        pestanas.setSpacing(8)
        self._botones = {}
        for clave, texto in _PESTANAS:
            b = Pestana(clave, texto, _ICONOS_PESTANAS[clave], self._ir_pestana)
            b.setChecked(clave == self._pestana)
            self._botones[clave] = b
            pestanas.addWidget(b)
        pestanas.addStretch()
        capa.addLayout(pestanas)

        self._paginas = QStackedWidget()
        self._paginas.addWidget(self._crear_frases())
        self._paginas.addWidget(self._crear_lista('categorias'))
        self._paginas.addWidget(self._crear_lista('calidad'))
        self._paginas.addWidget(self._crear_lista('retiradas'))
        capa.addWidget(self._paginas, 1)
        return pagina

    def _crear_frases(self):
        pagina = QWidget()
        capa = QVBoxLayout(pagina)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(10)

        kpis = QHBoxLayout()
        kpis.setSpacing(12)
        self._kpi_publicadas = _tarjeta_kpi('Frases publicadas', '0', '')
        self._kpi_sin_publicar = _tarjeta_kpi('Sin publicar', '0', 'se publican con «Publicar»')
        self._kpi_categorias = _tarjeta_kpi('Categorías', '0', '')
        self._kpi_retiradas = _tarjeta_kpi('Retiradas', '0', 'quedan en el registro')
        for k in (self._kpi_publicadas, self._kpi_sin_publicar, self._kpi_categorias, self._kpi_retiradas):
            kpis.addWidget(k[0])
        capa.addLayout(kpis)

        filtros = QHBoxLayout()
        filtros.setSpacing(8)
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText('Buscar por frase, abreviatura, contenido o autor…')
        self.busqueda.textChanged.connect(self._pintar_frases)
        filtros.addWidget(self.busqueda, 1)
        self.filtro_categoria, self.filtro_autor, self.filtro_estado = QComboBox(), QComboBox(), QComboBox()
        for combo in (self.filtro_categoria, self.filtro_autor, self.filtro_estado):
            combo.setMinimumWidth(160)
            filtros.addWidget(combo)
        self.filtro_estado.addItems(['Estado: todos', 'Publicadas', 'Sin publicar'])
        self._poblar_filtros()
        for combo in (self.filtro_categoria, self.filtro_autor, self.filtro_estado):
            combo.currentIndexChanged.connect(self._pintar_frases)
        capa.addLayout(filtros)

        tabla = QFrame()
        tabla.setObjectName('panel')
        tl = QVBoxLayout(tabla)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        cabecera = QFrame()
        cabecera.setObjectName('cabecera_tabla')
        cabecera.setStyleSheet('QFrame#cabecera_tabla{background:#f8fafc; border-bottom:1px solid #e2e8f0;'
                               ' border-top-left-radius:12px; border-top-right-radius:12px;}')
        ch = QHBoxLayout(cabecera)
        ch.setContentsMargins(16, 9, 16, 9)
        ch.setSpacing(10)
        self.todas = QCheckBox()
        self.todas.toggled.connect(self._marcar_todas)
        ch.addWidget(self.todas)
        for texto, peso in (('FRASE', 4), ('CATEGORÍA', 2), ('AUTOR', 3), ('CREADA', 2), ('ESTADO', 2), ('', 3)):
            e = _seccion(texto) if texto else QWidget()
            if texto:
                e.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            ch.addWidget(e, peso)
        tl.addWidget(cabecera)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tl.addWidget(self._scroll, 1)
        capa.addWidget(tabla, 1)

        # Confirmaciones en línea (sin ventanas emergentes)
        self.barra_retiro = self._crear_barra('retiro')
        self.barra_mover = self._crear_barra('mover')
        capa.addWidget(self.barra_retiro)
        capa.addWidget(self.barra_mover)

        self.barra_seleccion = QFrame()
        self.barra_seleccion.setObjectName('barra_seleccion')
        self.barra_seleccion.setStyleSheet('QFrame#barra_seleccion{background:#0a1f5c; border-radius:10px;}')
        bh = QHBoxLayout(self.barra_seleccion)
        bh.setContentsMargins(16, 8, 12, 8)
        self.texto_seleccion = _texto('', 'font-size:13px; font-weight:700; color:white;')
        bh.addWidget(self.texto_seleccion)
        bh.addStretch()
        for texto, accion in (('Mover de categoría', self._pedir_mover), ('Retirar', self._pedir_retiro_seleccion)):
            b = QPushButton(texto)
            b.setStyleSheet('QPushButton{background:rgba(255,255,255,0.14); color:white; border:0; border-radius:8px;'
                            ' padding:6px 12px; font-size:12px; font-weight:600;}'
                            'QPushButton:hover{background:rgba(255,255,255,0.24);}')
            b.clicked.connect(accion)
            bh.addWidget(b)
        self.barra_seleccion.hide()
        capa.addWidget(self.barra_seleccion)
        return pagina

    def _crear_barra(self, tipo):
        barra = QFrame()
        barra.setObjectName('inline_confirm')
        h = QHBoxLayout(barra)
        h.setContentsMargins(12, 8, 12, 8)
        texto = QLabel('')
        texto.setWordWrap(True)
        h.addWidget(texto, 1)
        if tipo == 'retiro':
            self.texto_retiro = texto
            self.motivo = QLineEdit()
            self.motivo.setPlaceholderText('Motivo (opcional)')
            self.motivo.setMaxLength(500)
            self.motivo.setMinimumWidth(220)
            h.addWidget(self.motivo)
            h.addWidget(boton('Confirmar retiro', self._confirmar_retiro, estilo='danger'))
            h.addWidget(boton('Cancelar', self._cancelar_barras, estilo='ghost'))
        else:
            self.texto_mover = texto
            self.destino = QComboBox()
            self.destino.setMinimumWidth(200)
            h.addWidget(self.destino)
            h.addWidget(boton('Mover', self._confirmar_mover, True))
            h.addWidget(boton('Cancelar', self._cancelar_barras, estilo='ghost'))
        barra.hide()
        return barra

    def _crear_lista(self, clave):
        marco = QFrame()
        marco.setObjectName('panel')
        capa = QVBoxLayout(marco)
        capa.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        capa.addWidget(scroll)
        setattr(self, f'_scroll_{clave}', scroll)
        return marco

    def _crear_editor(self):
        marco = QFrame()
        marco.setObjectName('panel')
        capa = QVBoxLayout(marco)
        capa.setContentsMargins(26, 20, 26, 18)
        capa.setSpacing(10)
        capa.addWidget(boton('← Volver al catálogo', self._cerrar_editor, estilo='ghost'), 0, Qt.AlignLeft)
        self.titulo_editor = QLabel('Editar frase')
        self.titulo_editor.setObjectName('titulo_editor')
        capa.addWidget(self.titulo_editor)
        capa.addWidget(QLabel('Título'))
        self.campo_titulo = QLineEdit()
        capa.addWidget(self.campo_titulo)
        fila = QHBoxLayout()
        fila.setSpacing(12)
        izq = QVBoxLayout()
        self.rotulo_abreviatura = QLabel('Abreviatura (no se puede cambiar)')
        izq.addWidget(self.rotulo_abreviatura)
        self.campo_abreviatura = QLineEdit()
        self.campo_abreviatura.setReadOnly(True)
        izq.addWidget(self.campo_abreviatura)
        der = QVBoxLayout()
        der.addWidget(QLabel('Categoría'))
        self.campo_categoria = QComboBox()
        der.addWidget(self.campo_categoria)
        fila.addLayout(izq, 1)
        fila.addLayout(der, 1)
        capa.addLayout(fila)
        capa.addWidget(QLabel('Contenido'))
        self.campo_contenido = QTextEdit()
        self.campo_contenido.setAcceptRichText(False)
        capa.addWidget(self.campo_contenido, 1)
        self.nota_editor = _texto('Al guardar se publica una versión nueva: su equipo recibe el cambio en la próxima sincronización.',
                                  'font-size:12px; color:#92400e; background:#fffbeb; border:1px solid #fde68a; border-radius:10px; padding:8px 12px;')
        self.nota_editor.setWordWrap(True)
        capa.addWidget(self.nota_editor)
        acciones = QHBoxLayout()
        acciones.addStretch()
        acciones.addWidget(boton('Cancelar', self._cerrar_editor, estilo='ghost'))
        self.btn_guardar = boton('Guardar y publicar', self._guardar, True)
        acciones.addWidget(self.btn_guardar)
        capa.addLayout(acciones)
        return marco

    # ── carga ────────────────────────────────────────────────────
    def recargar_local(self):
        """Relee la base local (tras sincronizar). Conserva autor y fechas ya descargados."""
        self._filas, self._categorias, self._version = self.servicio.instantanea()
        self.servicio.combinar(self._filas, self._meta)
        self._refrescar_todo()

    def recargar(self, *_):
        """Lee lo local y pide al servidor autor, fechas y retiradas."""
        if self._ocupado:
            return
        self._filas, self._categorias, self._version = self.servicio.instantanea()
        self._refrescar_todo()
        self._ocupado = True
        self.aviso.setText('Cargando autor y fechas…')

        def red():
            meta = self.servicio.metadatos()
            return meta, self.servicio.retiradas()

        self.trabajos.ejecutar(red, self._red_lista)

    def _red_lista(self, resultado, error):
        self._ocupado = False
        if error is not None:
            self.aviso.setText(f'No se pudo cargar el autor y las fechas: {error}')
            return
        self._meta, self._retiradas = resultado
        self.servicio.combinar(self._filas, self._meta)
        self.aviso.setText('')
        self._refrescar_todo()

    def _poblar_filtros(self):
        previo = (self.filtro_categoria.currentText(), self.filtro_autor.currentText())
        for combo, titulo, valores in ((self.filtro_categoria, 'Categoría: todas', sorted({c['nombre'] for c in self._categorias}, key=str.casefold)),
                                       (self.filtro_autor, 'Autor: todos', sorted({f.autor for f in self._filas if f.autor}, key=str.casefold))):
            combo.blockSignals(True)
            anterior = combo.currentText()
            combo.clear()
            combo.addItem(titulo)
            combo.addItems(valores)
            indice = combo.findText(anterior)
            combo.setCurrentIndex(indice if indice >= 0 else 0)
            combo.blockSignals(False)

    def _refrescar_todo(self):
        publicadas = [f for f in self._filas if f.estado == 'publicada']
        nuevas = [f for f in self._filas if f.estado == 'nueva']
        self._kpi_publicadas[1].setText(str(len(publicadas)))
        self._kpi_publicadas[2].setText(f'versión {self._version}' if self._version else 'sin versión publicada')
        self._kpi_sin_publicar[1].setText(str(len(nuevas)))
        self._kpi_categorias[1].setText(str(len(self._categorias)))
        self._kpi_retiradas[1].setText(str(len(self._retiradas)))
        self.btn_publicar.setText(f'Publicar {len(nuevas)} cambio{"s" if len(nuevas) != 1 else ""}' if nuevas else 'Publicar cambios')
        self.btn_publicar.setEnabled(bool(nuevas))
        self._alertas = calidad(publicadas)
        for clave, n in (('frases', len(publicadas)), ('categorias', len(self._categorias)),
                         ('calidad', len(self._alertas)), ('retiradas', len(self._retiradas))):
            self._botones[clave].establecer(n)
        existentes = {f.abreviatura for f in self._filas}
        self._marcadas = {a: f for a, f in self._marcadas.items() if a in existentes}
        self._poblar_filtros()
        self._pintar_frases()
        self._pintar_categorias()
        self._pintar_calidad()
        self._pintar_retiradas()
        self._refrescar_detalle()

    # ── pestañas ─────────────────────────────────────────────────
    def _ir_pestana(self, clave):
        self._pestana = clave
        for c, b in self._botones.items():
            b.setChecked(c == clave)
        self._paginas.setCurrentIndex([c for c, _ in _PESTANAS].index(clave))

    # ── Frases ───────────────────────────────────────────────────
    def _visibles(self):
        texto = self.busqueda.text().strip().casefold()
        categoria = self.filtro_categoria.currentText() if self.filtro_categoria.currentIndex() > 0 else None
        autor = self.filtro_autor.currentText() if self.filtro_autor.currentIndex() > 0 else None
        estado = {1: 'publicada', 2: 'nueva'}.get(self.filtro_estado.currentIndex())
        resultado = []
        for f in self._filas:
            if categoria and f.categoria != categoria or autor and f.autor != autor or estado and f.estado != estado:
                continue
            if texto and texto not in ' '.join((f.titulo, f.abreviatura, f.contenido, f.categoria, f.autor)).casefold():
                continue
            resultado.append(f)
        return resultado

    def _pintar_frases(self, *_):
        visibles = self._visibles()
        cuerpo = QWidget()
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        for f in visibles[:_LIMITE_FILAS]:
            capa.addWidget(FilaFrase(f, f.abreviatura in self._marcadas, self._marcar, self._editar, self._pedir_retiro, self._abrir_detalle))
        if not visibles:
            capa.addWidget(_texto('No hay frases que coincidan.', 'color:#64748b; padding:24px;'))
        elif len(visibles) > _LIMITE_FILAS:
            capa.addWidget(_texto(f'Se muestran {_LIMITE_FILAS} de {len(visibles)}. Afine la búsqueda para ver el resto.',
                                  'color:#64748b; padding:12px 16px;'))
        capa.addStretch(1)
        self._scroll.setWidget(cuerpo)
        self._actualizar_seleccion()

    def _marcar(self, fila, marcado):
        if marcado:
            self._marcadas[fila.abreviatura] = fila
        else:
            self._marcadas.pop(fila.abreviatura, None)
        self._actualizar_seleccion()

    def _marcar_todas(self, marcado):
        for f in self._visibles()[:_LIMITE_FILAS]:
            if f.estado == 'publicada':
                if marcado:
                    self._marcadas[f.abreviatura] = f
                else:
                    self._marcadas.pop(f.abreviatura, None)
        self._pintar_frases()

    def _actualizar_seleccion(self):
        n = len(self._marcadas)
        self.barra_seleccion.setVisible(n > 0 and not self.barra_retiro.isVisible() and not self.barra_mover.isVisible())
        self.texto_seleccion.setText(f'{n} frase{"s" if n != 1 else ""} seleccionada{"s" if n != 1 else ""}')

    # ── Categorías, Calidad, Retiradas ───────────────────────────
    @staticmethod
    def _llenar(scroll, filas):
        cuerpo = QWidget()
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        for f in filas:
            capa.addWidget(f)
        capa.addStretch(1)
        scroll.setWidget(cuerpo)

    @staticmethod
    def _fila_base():
        f = QFrame()
        f.setObjectName('fila_lista')
        f.setStyleSheet('QFrame#fila_lista{background:white; border-bottom:1px solid #eef1f6;}')
        h = QHBoxLayout(f)
        h.setContentsMargins(18, 10, 18, 10)
        h.setSpacing(12)
        return f, h

    def _pintar_categorias(self):
        filas = []
        for c in self._categorias:
            f, h = self._fila_base()
            punto = _EtiquetaQt(textFormat=Qt.PlainText)
            punto.setFixedSize(12, 12)
            punto.setStyleSheet(f'background:{c["color"]}; border-radius:6px; border:0;')
            h.addWidget(punto)
            h.addWidget(_texto(c['nombre'], 'font-size:14px; font-weight:700; color:#0f172a;'), 1)
            h.addWidget(_texto(f'{c["frases"]} frase{"s" if c["frases"] != 1 else ""}', 'font-size:13px; color:#475569;'))
            filas.append(f)
        pie, ph = self._fila_base()
        ph.addWidget(_texto('Para crear, renombrar o cambiar el color de una categoría use la pantalla Categorías.', 'font-size:13px; color:#64748b;'), 1)
        if self._al_categorias:
            ph.addWidget(boton('Gestionar categorías', self._al_categorias, estilo='ghost'))
        filas.append(pie)
        self._llenar(self._scroll_categorias, filas)

    def _pintar_calidad(self):
        filas = []
        for a in self._alertas:
            f, h = self._fila_base()
            h.addWidget(_insignia(a.nivel, 'error' if a.nivel == 'Alto' else 'aviso'))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(_texto(a.titulo, 'font-size:13px; font-weight:700; color:#0f172a;'))
            detalle = _texto(a.detalle, 'font-size:12px; color:#64748b;')
            detalle.setWordWrap(True)
            col.addWidget(detalle)
            h.addLayout(col, 1)
            filas.append(f)
        if not filas:
            f, h = self._fila_base()
            h.addWidget(_texto('No se detectaron problemas en el catálogo publicado.', 'font-size:13px; color:#15803d;'))
            filas.append(f)
        self._llenar(self._scroll_calidad, filas)

    def _pintar_retiradas(self):
        filas = []
        for r in self._retiradas:
            f, h = self._fila_base()
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(_texto(f'{r.get("titulo", "")}  ·  {r.get("abreviatura", "")}', 'font-size:13px; font-weight:700; color:#0f172a;'))
            quien = (r.get('retirada_por') or '').split('@')[0]
            meta = f'{r.get("categoria", "")} · retirada el {fecha_corta(r.get("retirada"))} por {quien}'
            if r.get('autor'):
                meta += f' · autor {r["autor"].split("@")[0]}'
            col.addWidget(_texto(meta, 'font-size:12px; color:#64748b;'))
            if r.get('motivo'):
                col.addWidget(_texto('Motivo: ' + r['motivo'], 'font-size:12px; color:#92400e;'))
            h.addLayout(col, 1)
            h.addWidget(boton('Restaurar', lambda checked=False, reg=r: self._restaurar(reg), estilo='ghost'))
            filas.append(f)
        if not filas:
            f, h = self._fila_base()
            h.addWidget(_texto('Todavía no se ha retirado ninguna frase. Las que retire quedarán aquí como registro.',
                               'font-size:13px; color:#64748b;'))
            filas.append(f)
        self._llenar(self._scroll_retiradas, filas)

    # ── acciones ─────────────────────────────────────────────────
    def _publicar(self):
        if self._al_publicar:
            self._al_publicar()

    def _color_de(self, categoria):
        return next((c['color'] for c in self._categorias if c['nombre'] == categoria), None)

    def _cancelar_barras(self):
        self.barra_retiro.hide()
        self.barra_mover.hide()
        self._actualizar_seleccion()

    def _pedir_retiro_seleccion(self):
        self._pedir_retiro(list(self._marcadas.values()))

    def _pedir_retiro(self, filas):
        if not filas or self._ocupado:
            return
        self._por_retirar = list(filas)
        nombres = ', '.join(f'«{f.titulo}»' for f in filas[:3]) + (f' y {len(filas) - 3} más' if len(filas) > 3 else '')
        self.texto_retiro.setText(f'¿Retirar {nombres}? Su equipo dejará de verla(s) y quedará(n) en Retiradas.')
        self.motivo.clear()
        self.barra_mover.hide()
        self.barra_retiro.show()
        self._actualizar_seleccion()

    def _confirmar_retiro(self):
        filas = [dict(titulo=f.titulo, abreviatura=f.abreviatura, contenido=f.contenido, categoria=f.categoria,
                      autor=f.autor, creada=f.creada or None) for f in self._por_retirar]
        motivo = self.motivo.text().strip()
        self._cancelar_barras()
        self._ejecutar(lambda: self.servicio.retirar(filas, motivo), f'{len(filas)} frase(s) retirada(s)',
                       al_terminar=lambda: self._quitar([f['abreviatura'] for f in filas]))

    def _pedir_mover(self):
        if not self._marcadas or self._ocupado:
            return
        self.destino.clear()
        self.destino.addItems([c['nombre'] for c in self._categorias])
        self.texto_mover.setText(f'Mover {len(self._marcadas)} frase(s) a la categoría:')
        self.barra_retiro.hide()
        self.barra_mover.show()
        self._actualizar_seleccion()

    def _confirmar_mover(self):
        categoria = self.destino.currentText()
        frases = [dict(titulo=f.titulo, abreviatura=f.abreviatura, contenido=f.contenido) for f in self._marcadas.values()]
        color = self._color_de(categoria)
        abreviaturas = [f['abreviatura'] for f in frases]
        self._cancelar_barras()
        self._ejecutar(lambda: self.servicio.mover(frases, categoria, color), f'{len(frases)} frase(s) movida(s) a {categoria}',
                       al_terminar=lambda: self._reubicar(abreviaturas, categoria))

    def _editar(self, fila, desde_detalle=False):
        if self._ocupado:
            return
        self._volver_a = 2 if desde_detalle else 0
        self._edicion = fila
        publicada = fila.estado == 'publicada'
        self.titulo_editor.setText('Editar frase compartida' if publicada else 'Editar frase sin publicar')
        self.campo_titulo.setText(fila.titulo)
        self.campo_abreviatura.setText(fila.abreviatura)
        self.campo_abreviatura.setReadOnly(publicada)
        self.campo_abreviatura.style().unpolish(self.campo_abreviatura)
        self.campo_abreviatura.style().polish(self.campo_abreviatura)
        self.rotulo_abreviatura.setText('Abreviatura (no se puede cambiar)' if publicada else 'Abreviatura')
        self.btn_guardar.setText('Guardar y publicar' if publicada else 'Guardar')
        self.nota_editor.setText('Al guardar se publica una versión nueva: su equipo recibe el cambio en la próxima sincronización.'
                                 if publicada else 'Se guarda en su biblioteca. Su equipo no la verá hasta que usted la publique.')
        self.campo_contenido.setPlainText(fila.contenido)
        self.campo_categoria.clear()
        self.campo_categoria.addItems([c['nombre'] for c in self._categorias] if publicada
                                      else [c['nombre'] for c in self.gestion.categorias_propias()])
        self.campo_categoria.setCurrentIndex(max(self.campo_categoria.findText(fila.categoria), 0))
        self._cuerpo.setCurrentIndex(1)

    def _cerrar_editor(self):
        self._cuerpo.setCurrentIndex(self._volver_a)

    def _guardar(self):
        fila = self._edicion
        if fila is None or self._ocupado:
            return
        titulo, contenido = self.campo_titulo.text(), self.campo_contenido.toPlainText()
        categoria = self.campo_categoria.currentText()
        if not titulo.strip() or not contenido.strip():
            self.aviso.setText('El título y el contenido no pueden estar vacíos.')
            return
        if fila.estado == 'nueva':
            self._guardar_sin_publicar(fila, titulo, self.campo_abreviatura.text(), contenido, categoria)
            return
        color = self._color_de(categoria)
        self._cerrar_editor()
        self._ejecutar(lambda: self.servicio.editar(fila.abreviatura, titulo, contenido, categoria, color),
                       f'«{titulo.strip()}» actualizada',
                       al_terminar=lambda: (self._actualizar(fila.abreviatura, titulo.strip(), contenido.strip(), categoria),
                                            self._refrescar_detalle()))

    def _guardar_sin_publicar(self, fila, titulo, abreviatura, contenido, categoria):
        """Edita la frase propia en la biblioteca local; no llega al equipo hasta publicarla."""
        repo = self.gestion.repo
        local = next((f for f in repo.listar_frases('propia') if f['abreviatura'].casefold() == fila.abreviatura.casefold()), None)
        destino = next((c for c in self.gestion.categorias_propias() if c['nombre'].casefold() == categoria.casefold()), None)
        if local is None or destino is None:
            self.aviso.setText('No se encontró la frase en su biblioteca. Sincronice e inténtelo de nuevo.')
            return
        try:
            self.gestion.editar(local['id'], titulo, abreviatura, contenido, destino['id'])
        except (ValueError, PermissionError, LookupError) as error:
            self.aviso.setText(str(error))
            return
        nueva = abreviatura.strip()
        self._orden_detalle = [nueva if a == fila.abreviatura else a for a in self._orden_detalle]
        self._detalle_abierto = nueva
        self.aviso.setText(f'«{titulo.strip()}» guardada. Su equipo la verá cuando la publique.')
        self._cerrar_editor()
        if self._al_biblioteca:
            self._al_biblioteca()
        else:
            self.recargar_local()

    def _publicar_frase(self, fila):
        """Publica solo esta frase (sin tocar las demás frases sin publicar)."""
        if self._ocupado:
            return
        datos = dict(titulo=fila.titulo, abreviatura=fila.abreviatura, contenido=fila.contenido, categoria=fila.categoria,
                     color=fila.color, autor=fila.autor, creada=fila.creada or None)
        self._ejecutar(lambda: self.servicio.publicar_frase(datos), f'«{fila.titulo}» publicada',
                       al_terminar=lambda: self._marcar_publicada(fila.abreviatura))

    def _marcar_publicada(self, abreviatura):
        for f in self._filas:
            if f.abreviatura == abreviatura:
                f.estado = 'publicada'
        self._recontar()
        self._refrescar_detalle()

    def _restaurar(self, registro):
        if self._ocupado:
            return
        color = self._color_de(registro.get('categoria', '')) or '#64748B'
        self._ejecutar(lambda: self.servicio.restaurar(registro, color), f'«{registro.get("titulo", "")}» restaurada',
                       al_terminar=lambda: self._sin_registro(registro.get('id')))

    # ── detalle de una frase ─────────────────────────────────────
    def _abrir_detalle(self, fila):
        self._orden_detalle = [f.abreviatura for f in self._visibles()] or [fila.abreviatura]
        self._mostrar_detalle(fila)

    def _fila_por_abreviatura(self, abreviatura):
        return next((f for f in self._filas if f.abreviatura.casefold() == abreviatura.casefold()), None)

    def _mostrar_detalle(self, fila):
        self._detalle_abierto = fila.abreviatura
        if fila.abreviatura not in self._orden_detalle:
            self._orden_detalle = [f.abreviatura for f in self._filas]
        posicion = self._orden_detalle.index(fila.abreviatura) + 1 if fila.abreviatura in self._orden_detalle else 1
        alertas = [a for a in self._alertas if fila.abreviatura in a.abreviaturas]
        self.detalle.mostrar(fila, posicion, len(self._orden_detalle), self._version, alertas)
        self._cuerpo.setCurrentIndex(2)

    def _refrescar_detalle(self):
        if self._cuerpo.currentIndex() != 2 or self._detalle_abierto is None:
            return
        fila = self._fila_por_abreviatura(self._detalle_abierto)
        if fila is None:
            self._cerrar_detalle()
        else:
            self._mostrar_detalle(fila)

    def _cerrar_detalle(self):
        self._detalle_abierto = None
        self._cuerpo.setCurrentIndex(0)

    def _mover_detalle(self, delta):
        if self._detalle_abierto is None or self._detalle_abierto not in self._orden_detalle:
            return
        destino = self._orden_detalle.index(self._detalle_abierto) + delta
        if 0 <= destino < len(self._orden_detalle):
            fila = self._fila_por_abreviatura(self._orden_detalle[destino])
            if fila is not None:
                self._mostrar_detalle(fila)

    def _abrir_por_abreviatura(self, abreviatura):
        fila = self._fila_por_abreviatura(abreviatura)
        if fila is not None:
            self._orden_detalle = [f.abreviatura for f in self._filas]
            self._mostrar_detalle(fila)

    def _retirar_desde_detalle(self, fila, motivo):
        if self._ocupado:
            return
        datos = dict(titulo=fila.titulo, abreviatura=fila.abreviatura, contenido=fila.contenido, categoria=fila.categoria,
                     autor=fila.autor, creada=fila.creada or None)
        self._cerrar_detalle()
        self._ejecutar(lambda: self.servicio.retirar([datos], motivo), f'«{fila.titulo}» retirada',
                       al_terminar=lambda: self._quitar([fila.abreviatura]))

    def _duplicar(self, fila):
        """Crea una copia propia (editable) en Mis frases con una abreviatura nueva."""
        local = next((f for f in self.gestion.repo.listar_frases('compartida')
                      if f['abreviatura'].casefold() == fila.abreviatura.casefold()), None)
        if local is None:
            self.aviso.setText('Sincronice para poder duplicar esta frase.')
            return
        try:
            nueva = self.gestion.repo.obtener_frase(self.gestion.duplicar(local['id']))
        except (ValueError, PermissionError, LookupError) as error:
            self.aviso.setText(str(error))
            return
        self.aviso.setText(f'Copia creada en Mis frases: «{nueva["titulo"]}» ({nueva["abreviatura"]}).')
        if self._al_biblioteca:
            self._al_biblioteca()

    def _abrir_propia(self, fila):
        if self._al_abrir_propia:
            self._al_abrir_propia(fila.abreviatura)

    # ── ejecución y actualización inmediata de la vista ──────────
    def _ejecutar(self, operacion, texto_ok, al_terminar=None):
        self._ocupado = True
        self.aviso.setText('Publicando en el catálogo compartido…')

        def terminado(resultado, error):
            self._ocupado = False
            if error is not None:
                self.aviso.setText(str(error))
                return
            if al_terminar:
                al_terminar()
            avisos = ' '.join(resultado.avisos) if resultado is not None and getattr(resultado, 'avisos', None) else ''
            self.aviso.setText(f'{texto_ok}. El equipo la recibe en la próxima sincronización.' + (' ' + avisos if avisos else ''))
            self._marcadas.clear()
            self.todas.blockSignals(True)
            self.todas.setChecked(False)
            self.todas.blockSignals(False)
            self._refrescar_todo()
            if self._al_cambio:
                self._al_cambio(getattr(resultado, 'version', 0))
            self.recargar_retiradas()

        self.trabajos.ejecutar(operacion, terminado)

    def _quitar(self, abreviaturas):
        self._filas = [f for f in self._filas if f.abreviatura not in abreviaturas]
        self._recontar()

    def _reubicar(self, abreviaturas, categoria):
        color = self._color_de(categoria)
        for f in self._filas:
            if f.abreviatura in abreviaturas:
                f.categoria, f.color = categoria, color or f.color
        self._recontar()

    def _actualizar(self, abreviatura, titulo, contenido, categoria):
        for f in self._filas:
            if f.abreviatura == abreviatura:
                f.titulo, f.contenido, f.categoria = titulo, contenido, categoria
                f.color = self._color_de(categoria) or f.color
                f.editada = datetime.now().isoformat()
        self._recontar()

    def _sin_registro(self, ident):
        self._retiradas = [r for r in self._retiradas if r.get('id') != ident]

    def _recontar(self):
        for c in self._categorias:
            c['frases'] = sum(1 for f in self._filas if f.categoria == c['nombre'] and f.estado == 'publicada')

    def recargar_retiradas(self):
        """Pide de nuevo solo el registro de retiradas (lo cambian retirar y restaurar)."""
        self.trabajos.ejecutar(self.servicio.retiradas, self._retiradas_listas)

    def _retiradas_listas(self, resultado, error):
        if error is None and resultado is not None:
            self._retiradas = resultado
            self._refrescar_todo()
