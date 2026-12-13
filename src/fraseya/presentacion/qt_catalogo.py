"""Catálogo compartido: asistente de tres pasos (revisar cambios, confirmar, publicado)."""
import difflib
import re
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel as _EtiquetaQt, QPushButton, QScrollArea,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .qt_ficha import TextoResaltado
from .qt_insignias import establecer_tono, insignia as _insignia
from .qt_paneles import QLabel, Trabajos, _cabecera_panel, boton

_TIPOS = {
    'nueva': ('Nueva', '#16a34a', 'ok'),
    'modificada': ('Modificada', '#f59e0b', 'aviso'),
    'retirada': ('Se retirará', '#dc2626', 'error'),
}
_FILTROS = (('todos', 'Todos'), ('nueva', 'Nuevas'), ('modificada', 'Modificadas'), ('retirada', 'Retiradas'))
_PASOS = ('Revisar cambios', 'Confirmar', 'Publicado')


def diferencia(antes, despues):
    """HTML seguro de dos textos con lo borrado (rojo) y lo agregado (verde) marcados por palabras."""
    a, b = re.findall(r'\s+|\S+', antes or ''), re.findall(r'\s+|\S+', despues or '')
    html_a, html_b = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        ta, tb = ''.join(a[i1:i2]), ''.join(b[j1:j2])
        if op == 'equal':
            html_a.append(escape(ta))
            html_b.append(escape(tb))
            continue
        if ta:
            html_a.append(f'<span style="background:#fecaca; text-decoration:line-through;">{escape(ta)}</span>')
        if tb:
            html_b.append(f'<span style="background:#bbf7d0; font-weight:700;">{escape(tb)}</span>')
    return ''.join(html_a).replace('\n', '<br>'), ''.join(html_b).replace('\n', '<br>')


def _texto(valor, css=''):
    e = QLabel(valor)
    e.setStyleSheet('background:transparent; border:0;' + css)
    return e


def _punto(color, tam=10):
    e = _EtiquetaQt(textFormat=Qt.PlainText)
    e.setFixedSize(tam, tam)
    e.setStyleSheet(f'background:{color}; border-radius:{tam // 2}px; border:0;')
    return e


class FilaCambio(QFrame):
    def __init__(self, cambio, seleccionada, al_elegir):
        super().__init__()
        self.setObjectName('fila_cambio')
        self.setCursor(Qt.PointingHandCursor)
        self._cambio, self._al_elegir = cambio, al_elegir
        fondo = '#eef4ff' if seleccionada else '#ffffff'
        borde = 'border-left:3px solid #2875e8;' if seleccionada else ''
        self.setStyleSheet(f'QFrame#fila_cambio{{background:{fondo}; border-bottom:1px solid #eef1f6; {borde}}}')
        fila = QHBoxLayout(self)
        fila.setContentsMargins(14, 9, 14, 9)
        fila.setSpacing(10)
        fila.addWidget(_punto(_TIPOS[cambio.tipo][1]))
        columna = QVBoxLayout()
        columna.setSpacing(0)
        columna.addWidget(_texto(cambio.titulo, 'font-size:13px; font-weight:700; color:#0f172a;'))
        columna.addWidget(_texto(f'{cambio.abreviatura} · {cambio.categoria}', 'font-size:11px; color:#64748b;'))
        fila.addLayout(columna, 1)

    def mousePressEvent(self, evento):
        self._al_elegir(self._cambio)
        super().mousePressEvent(evento)


class PanelCatalogo(QWidget):
    """Publicación y retiro de frases del catálogo compartido, paso a paso y con comparación."""

    def __init__(self, gestion, autenticacion, sesion, *, al_publicado=None, al_volver=None, parent=None, trabajos=None):
        super().__init__(parent)
        self.gestion = gestion
        self.autenticacion = autenticacion
        self.sesion = sesion
        self._al_publicado = al_publicado
        self._al_volver = al_volver
        self.trabajos = trabajos or Trabajos(self)
        self._trabajos_propios = trabajos is None
        self.ocupada = False
        self._modo_eliminar = False
        self._vista_previa = None
        self._servicio = None
        self._filtro = 'todos'
        self._elegido = None
        self._metadatos = []

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(14)

        cab, self.titulo, self.subtitulo = _cabecera_panel(
            'Publicar catálogo', 'Revise cada cambio antes de que llegue a su equipo.', al_volver=al_volver,
            texto_volver='← Volver al catálogo')
        raiz.addLayout(cab)

        modos = QHBoxLayout()
        self.btn_modo_publicar = boton('Publicar cambios', lambda: self.abrir(eliminar=False))
        self.btn_modo_retirar = boton('Retirar una frase', lambda: self.abrir(eliminar=True))
        for b in (self.btn_modo_publicar, self.btn_modo_retirar):
            b.setObjectName('theme_toggle')
            b.setCheckable(True)
            b.hide()      # retirar y editar se hacen ahora en la pantalla del catálogo
            modos.addWidget(b)
        modos.addStretch()
        raiz.addLayout(modos)

        self.panel_retiro = QFrame()
        self.panel_retiro.setObjectName('panel')
        prl = QVBoxLayout(self.panel_retiro)
        prl.setContentsMargins(24, 16, 24, 16)
        prl.setSpacing(10)
        t_ret = QLabel('Seleccione la frase compartida a retirar')
        t_ret.setObjectName('section')
        prl.addWidget(t_ret)
        fila_ret = QHBoxLayout()
        self.selector_retiro = QComboBox()
        fila_ret.addWidget(self.selector_retiro, 1)
        self.btn_preparar_retiro = boton('Preparar retiro', self._preparar)
        fila_ret.addWidget(self.btn_preparar_retiro)
        prl.addLayout(fila_ret)
        self.panel_retiro.hide()
        raiz.addWidget(self.panel_retiro)

        # Indicador de pasos
        self._pasos = []
        pasos = QHBoxLayout()
        pasos.setSpacing(10)
        for i, nombre in enumerate(_PASOS):
            circulo = _EtiquetaQt(textFormat=Qt.PlainText)
            circulo.setTextFormat(Qt.PlainText)
            circulo.setText(str(i + 1))
            circulo.setFixedSize(26, 26)
            circulo.setAlignment(Qt.AlignCenter)
            etiqueta = _texto(nombre)
            self._pasos.append((circulo, etiqueta))
            pasos.addWidget(circulo)
            pasos.addWidget(etiqueta)
            if i < len(_PASOS) - 1:
                linea = QFrame()
                linea.setFixedSize(60, 2)
                linea.setStyleSheet('background:#cbd5e1;')
                pasos.addWidget(linea)
        pasos.addStretch()
        raiz.addLayout(pasos)

        self._paginas = QStackedWidget()
        self._paginas.addWidget(self._crear_revision())
        self._paginas.addWidget(self._crear_confirmacion())
        self._paginas.addWidget(self._crear_publicado())
        raiz.addWidget(self._paginas, 1)

        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        raiz.addWidget(self.aviso)
        self._ir_paso(0)
        self._mostrar_cambio(None)

    # ── construcción ─────────────────────────────────────────────
    def _crear_revision(self):
        pagina = QWidget()
        capa = QVBoxLayout(pagina)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(12)
        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(14)

        izquierda = QFrame()
        izquierda.setObjectName('panel')
        izquierda.setFixedWidth(360)
        il = QVBoxLayout(izquierda)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(0)
        filtros = QHBoxLayout()
        filtros.setContentsMargins(12, 10, 12, 10)
        filtros.setSpacing(6)
        self._grupo = QButtonGroup(self)
        self._botones_filtro = {}
        for clave, texto in _FILTROS:
            b = QPushButton(texto)
            b.setCheckable(True)
            b.setChecked(clave == 'todos')
            b.setObjectName('filtro_cambios')
            b.setStyleSheet('QPushButton#filtro_cambios{padding:5px 10px; border-radius:14px; font-size:11px; font-weight:600;'
                            'background:white; color:#334155; border:1px solid #cbd5e1;}'
                            'QPushButton#filtro_cambios:checked{background:#0a1f5c; color:white; border:1px solid #0a1f5c;}')
            b.clicked.connect(lambda _=False, c=clave: self._filtrar(c))
            self._grupo.addButton(b)
            self._botones_filtro[clave] = b
            filtros.addWidget(b)
        filtros.addStretch()
        il.addLayout(filtros)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        il.addWidget(self._scroll, 1)
        cuerpo.addWidget(izquierda)

        derecha = QFrame()
        derecha.setObjectName('panel')
        dl = QVBoxLayout(derecha)
        dl.setContentsMargins(22, 18, 22, 16)
        dl.setSpacing(10)
        self._vacio = QLabel('')
        self._vacio.setObjectName('muted')
        self._vacio.setAlignment(Qt.AlignCenter)
        self._vacio.setWordWrap(True)
        dl.addWidget(self._vacio, 1)
        self._detalle = QWidget()
        self._detalle.setObjectName('detalle_cambio')
        self._detalle.setStyleSheet('QWidget#detalle_cambio{background:transparent;}')
        cl = QVBoxLayout(self._detalle)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(10)
        cab = QHBoxLayout()
        self._titulo_cambio = _texto('', 'font-size:20px; font-weight:800; color:#0f172a;')
        cab.addWidget(self._titulo_cambio)
        self._tipo_cambio = _insignia('', 'neutro')
        cab.addWidget(self._tipo_cambio)
        cab.addStretch()
        self._abreviatura = _texto('', 'font-size:12px; font-family:Consolas; color:#334155; background:#eef2f7; border-radius:6px; padding:1px 8px;')
        cab.addWidget(self._abreviatura)
        cl.addLayout(cab)
        self._meta = _texto('', 'font-size:12px; color:#64748b;')
        self._meta.setWordWrap(True)
        cl.addWidget(self._meta)
        columnas = QHBoxLayout()
        columnas.setSpacing(12)
        self._col_antes = self._crear_columna()
        self._col_despues = self._crear_columna()
        columnas.addLayout(self._col_antes[0], 1)
        columnas.addLayout(self._col_despues[0], 1)
        cl.addLayout(columnas)
        cl.addStretch(1)
        dl.addWidget(self._detalle, 1)
        cuerpo.addWidget(derecha, 1)
        capa.addLayout(cuerpo, 1)

        barra = QFrame()
        barra.setObjectName('panel')
        bh = QHBoxLayout(barra)
        bh.setContentsMargins(16, 10, 16, 10)
        resumen = QVBoxLayout()
        resumen.setSpacing(1)
        self.resumen_version = _texto('Preparando vista previa…', 'font-size:13px; font-weight:700; color:#0f172a;')
        self.resumen_detalle = _texto('', 'font-size:12px; color:#64748b;')
        resumen.addWidget(self.resumen_version)
        resumen.addWidget(self.resumen_detalle)
        bh.addLayout(resumen, 1)
        self.btn_recomprobar = boton('Volver a comprobar', self._preparar, estilo='ghost')
        bh.addWidget(self.btn_recomprobar)
        self.btn_continuar = boton('Continuar a confirmar', self._continuar, True)
        self.btn_continuar.setEnabled(False)
        bh.addWidget(self.btn_continuar)
        capa.addWidget(barra)
        return pagina

    @staticmethod
    def _crear_columna():
        caja = QVBoxLayout()
        caja.setSpacing(6)
        rotulo = _texto('', 'font-size:11px; font-weight:700; color:#64748b; letter-spacing:1px;')
        marco = QFrame()
        marco.setObjectName('col_cambio')
        ml = QVBoxLayout(marco)
        ml.setContentsMargins(14, 12, 14, 12)
        texto = TextoResaltado('font-size:14px; color:#1e293b;')
        ml.addWidget(texto)
        caja.addWidget(rotulo)
        caja.addWidget(marco)
        caja.addStretch(1)
        return caja, rotulo, marco, texto

    def _crear_confirmacion(self):
        pagina = QWidget()
        capa = QVBoxLayout(pagina)
        capa.setContentsMargins(0, 0, 0, 0)
        marco = QFrame()
        marco.setObjectName('panel')
        ml = QVBoxLayout(marco)
        ml.setContentsMargins(28, 24, 28, 24)
        ml.setSpacing(10)
        self.titulo_confirmacion = _texto('Todo listo para publicar', 'font-size:20px; font-weight:800; color:#0f172a;')
        ml.addWidget(self.titulo_confirmacion)
        self.texto_confirmacion = _texto('', 'font-size:14px; color:#334155;')
        self.texto_confirmacion.setWordWrap(True)
        ml.addWidget(self.texto_confirmacion)
        self.advertencia_confirmacion = _texto('Al publicar, el catálogo compartido cambia para todo su equipo en la próxima sincronización.',
                                               'font-size:13px; color:#92400e; background:#fffbeb; border:1px solid #fde68a; border-radius:10px; padding:10px 14px;')
        self.advertencia_confirmacion.setWordWrap(True)
        ml.addWidget(self.advertencia_confirmacion)
        ml.addWidget(_texto('QUÉ CAMBIA', 'font-size:11px; font-weight:700; color:#64748b; letter-spacing:1px;'))
        zona = QScrollArea()
        zona.setWidgetResizable(True)
        zona.setFrameShape(QFrame.NoFrame)
        zona.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._lista_confirmacion = zona
        ml.addWidget(zona, 1)
        acciones = QHBoxLayout()
        acciones.addWidget(boton('Volver a revisar', self._volver_a_revisar, estilo='ghost'))
        acciones.addStretch()
        self.btn_confirmar = boton('Confirmar y publicar', self._confirmar, True)
        self.btn_confirmar.setEnabled(False)
        acciones.addWidget(self.btn_confirmar)
        ml.addLayout(acciones)
        capa.addWidget(marco, 1)
        return pagina

    def _crear_publicado(self):
        pagina = QWidget()
        capa = QVBoxLayout(pagina)
        capa.setContentsMargins(0, 0, 0, 0)
        marco = QFrame()
        marco.setObjectName('panel')
        ml = QVBoxLayout(marco)
        ml.setContentsMargins(28, 24, 28, 24)
        ml.setSpacing(10)
        ml.addStretch(1)
        self.titulo_publicado = _texto('', 'font-size:22px; font-weight:800; color:#15803d;')
        self.titulo_publicado.setAlignment(Qt.AlignCenter)
        ml.addWidget(self.titulo_publicado)
        self.texto_publicado = _texto('', 'font-size:14px; color:#334155;')
        self.texto_publicado.setAlignment(Qt.AlignCenter)
        self.texto_publicado.setWordWrap(True)
        ml.addWidget(self.texto_publicado)
        acciones = QHBoxLayout()
        acciones.addStretch()
        acciones.addWidget(boton('Preparar otra publicación', lambda: self.abrir(eliminar=False), estilo='ghost'))
        if self._al_volver is not None:
            acciones.addWidget(boton('Volver al catálogo', self._al_volver, True))
        acciones.addStretch()
        ml.addLayout(acciones)
        ml.addStretch(1)
        capa.addWidget(marco, 1)
        return pagina

    # ── pasos y lista ────────────────────────────────────────────
    def _ir_paso(self, indice):
        self._paginas.setCurrentIndex(indice)
        for i, (circulo, etiqueta) in enumerate(self._pasos):
            activo, hecho = i == indice, i < indice
            circulo.setStyleSheet(
                f'background:{"#0a1f5c" if activo else "#16a34a" if hecho else "#e2e8f0"};'
                f' color:{"white" if activo or hecho else "#64748b"}; border-radius:13px; font-weight:800; font-size:12px;')
            etiqueta.setStyleSheet(
                f'background:transparent; border:0; font-size:13px; font-weight:{"800" if activo else "600"};'
                f' color:{"#0f172a" if activo else "#64748b"};')

    def _continuar(self):
        self._ir_paso(1)
        self.aviso.setText('Confirme para publicar: el cambio llega a todo el equipo en la próxima sincronización.')

    def _volver_a_revisar(self):
        self._ir_paso(0)
        self.aviso.setText('Revise los cambios y pulse «Continuar a confirmar».')

    def _pintar_confirmacion(self):
        cuerpo = QWidget()
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        for c in self._cambios():
            etiqueta, color, tono = _TIPOS[c.tipo]
            fila = QHBoxLayout()
            fila.setContentsMargins(0, 6, 0, 6)
            fila.setSpacing(10)
            fila.addWidget(_punto(color))
            fila.addWidget(_texto(c.titulo, 'font-size:13px; font-weight:700; color:#0f172a;'))
            fila.addWidget(_texto(c.abreviatura, 'font-size:11px; font-family:Consolas; color:#334155;'))
            fila.addStretch()
            fila.addWidget(_insignia(etiqueta, tono))
            capa.addLayout(fila)
        capa.addStretch(1)
        self._lista_confirmacion.setWidget(cuerpo)

    def _filtrar(self, clave):
        self._filtro = clave
        self._pintar_lista()

    def _cambios(self):
        return list(getattr(self._vista_previa, 'cambios', ())) if self._vista_previa is not None else []

    def _pintar_lista(self):
        cambios = self._cambios()
        for clave, texto in _FILTROS:
            n = len(cambios) if clave == 'todos' else sum(c.tipo == clave for c in cambios)
            self._botones_filtro[clave].setText(f'{texto} {n}' if cambios else texto)
        visibles = [c for c in cambios if self._filtro in ('todos', c.tipo)]
        cuerpo = QWidget()
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        for c in visibles:
            capa.addWidget(FilaCambio(c, c is self._elegido, self._elegir))
        if not visibles:
            capa.addWidget(_texto('No hay cambios para mostrar.', 'color:#64748b; padding:20px;'))
        capa.addStretch(1)
        self._scroll.setWidget(cuerpo)

    def _elegir(self, cambio):
        self._elegido = cambio
        self._pintar_lista()
        self._mostrar_cambio(cambio)

    def _mostrar_cambio(self, c):
        self._detalle.setVisible(c is not None)
        self._vacio.setVisible(c is None)
        if c is None:
            self._vacio.setText('No hay cambios por publicar.' if self._vista_previa is not None and not self._cambios()
                                else 'Seleccione un cambio de la lista para ver el detalle.')
            return
        etiqueta, _color, tono = _TIPOS[c.tipo]
        self._titulo_cambio.setText(c.titulo)
        self._tipo_cambio.setText(etiqueta)
        establecer_tono(self._tipo_cambio, tono)
        self._abreviatura.setText(c.abreviatura)
        antes, despues = c.antes, c.despues
        notas = [f'Categoría {c.categoria}']
        if antes and despues and antes['categoria'] != despues['categoria']:
            notas = [f'Categoría: {antes["categoria"]} → {despues["categoria"]}']
        if antes and despues and antes['titulo'] != despues['titulo']:
            notas.append(f'Título: «{antes["titulo"]}» → «{despues["titulo"]}»')
        version_actual = self._vista_previa.version_anterior if self._vista_previa else 0
        self._meta.setText(' · '.join(notas))
        css_antes = 'QFrame#col_cambio{background:#fff7f7; border:1px solid #fca5a5; border-radius:10px;}'
        css_despues = 'QFrame#col_cambio{background:#f6fff9; border:1px solid #86efac; border-radius:10px;}'
        css_neutro = 'QFrame#col_cambio{background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px;}'
        html_a, html_d = diferencia(antes['contenido'] if antes else '', despues['contenido'] if despues else '')
        _c1, rot_a, marco_a, txt_a = self._col_antes
        _c2, rot_d, marco_d, txt_d = self._col_despues
        rot_a.setText(f'PUBLICADA · VERSIÓN {version_actual}')
        rot_d.setText(f'SU VERSIÓN · {self._vista_previa.version if self._vista_previa else ""}')
        if c.tipo == 'nueva':
            marco_a.setStyleSheet(css_neutro)
            txt_a.setText('<span style="color:#64748b;">No existe todavía en el catálogo compartido.</span>')
            marco_d.setStyleSheet(css_despues)
            txt_d.setText(escape(despues['contenido']).replace('\n', '<br>'))
        elif c.tipo == 'retirada':
            marco_a.setStyleSheet(css_antes)
            txt_a.setText(escape(antes['contenido']).replace('\n', '<br>'))
            marco_d.setStyleSheet(css_neutro)
            txt_d.setText('<span style="color:#64748b;">Se retirará del catálogo compartido.</span>')
        else:
            marco_a.setStyleSheet(css_antes)
            txt_a.setText(html_a)
            marco_d.setStyleSheet(css_despues)
            txt_d.setText(html_d)

    # ── flujo ────────────────────────────────────────────────────
    def abrir(self, eliminar=False, frase_seleccionada=None):
        if self.ocupada:
            self.aviso.setText('Ya hay una operación de catálogo en curso.')
            self.btn_modo_publicar.setChecked(not self._modo_eliminar)
            self.btn_modo_retirar.setChecked(self._modo_eliminar)
            return
        self._modo_eliminar = eliminar
        self.btn_modo_publicar.setChecked(not eliminar)
        self.btn_modo_retirar.setChecked(eliminar)
        self._vista_previa = None
        self._elegido = None
        self.btn_confirmar.setEnabled(False)
        self.btn_continuar.setEnabled(False)
        self._ir_paso(0)
        self._pintar_lista()
        self._mostrar_cambio(None)
        if eliminar:
            self.titulo.setText('Retirar del catálogo')
            self.subtitulo.setText('Elija una frase compartida y revise su retiro antes de confirmarlo.')
            self.btn_confirmar.setText('Confirmar retiro')
            self.btn_confirmar.setObjectName('danger')
            self.btn_confirmar.style().unpolish(self.btn_confirmar)
            self.btn_confirmar.style().polish(self.btn_confirmar)
            self.panel_retiro.show()
            self.selector_retiro.clear()
            compartidas = [f for f in self.gestion.listar() if f['origen'] == 'compartida']
            indice_elegido = 0
            for idx, f in enumerate(compartidas):
                self.selector_retiro.addItem(f"{f['titulo']}  ({f['abreviatura']})", f['abreviatura'])
                if frase_seleccionada and frase_seleccionada.get('id') == f['id']:
                    indice_elegido = idx
            if not compartidas:
                self.btn_preparar_retiro.setEnabled(False)
                self.btn_recomprobar.setEnabled(False)
                self.resumen_version.setText('No hay frases compartidas para retirar.')
                self.resumen_detalle.setText('')
                self.aviso.setText('Primero publique frases en el catálogo compartido.')
                return
            self.btn_preparar_retiro.setEnabled(True)
            self.btn_recomprobar.setEnabled(True)
            self.selector_retiro.setCurrentIndex(indice_elegido)
        else:
            self.titulo.setText('Publicar catálogo')
            self.subtitulo.setText('Revise cada cambio antes de que llegue a su equipo.')
            self.btn_confirmar.setText('Confirmar y publicar')
            self.btn_confirmar.setObjectName('primary')
            self.btn_confirmar.style().unpolish(self.btn_confirmar)
            self.btn_confirmar.style().polish(self.btn_confirmar)
            self.panel_retiro.hide()
            self.btn_recomprobar.setEnabled(True)
        self._preparar()

    def _preparar(self):
        from fraseya.aplicacion.publicacion_supabase import PublicacionSupabase
        if self.ocupada or not self.sesion or self.sesion.token == 'offline':
            return
        if self._modo_eliminar and self.selector_retiro.count() == 0:
            return
        self._servicio = PublicacionSupabase(self.gestion.repo, self.autenticacion, self.sesion)
        categorias = [] if self._modo_eliminar else self._servicio.recoger_categorias()
        recoger = getattr(self._servicio, 'recoger_metadatos', None)
        datos = [] if self._modo_eliminar or recoger is None else recoger()
        self._metadatos = list(datos) if isinstance(datos, (list, tuple)) else []
        operaciones = self.gestion.operaciones_categorias()
        eliminadas = (self.selector_retiro.currentData(),) if self._modo_eliminar else ()
        self._vista_previa = None
        self._elegido = None
        self.ocupada = True
        self.btn_confirmar.setEnabled(False)
        self.btn_continuar.setEnabled(False)
        self.btn_recomprobar.setEnabled(False)
        self.btn_preparar_retiro.setEnabled(False)
        self._ir_paso(0)
        self.resumen_version.setText('Preparando vista previa…')
        self.resumen_detalle.setText('')
        self._pintar_lista()
        self._mostrar_cambio(None)
        self.aviso.setText('Comprobando cambios con Supabase…')

        def vista_lista(vista, error):
            self.ocupada = False
            self.btn_recomprobar.setEnabled(True)
            self.btn_preparar_retiro.setEnabled(self.selector_retiro.count() > 0)
            if error:
                self.resumen_version.setText('No se pudo preparar la publicación.')
                self.resumen_detalle.setText('')
                self.aviso.setText(str(error))
                return
            self._vista_previa = vista
            self.resumen_version.setText(f'Versión {vista.version} · {vista.cantidad_frases} frases en total')
            self.resumen_detalle.setText(
                f'Nuevas: {vista.nuevas}   ·   Modificadas: {vista.modificadas}   ·   Eliminadas: {vista.eliminadas}')
            self.texto_confirmacion.setText(
                f'Se publicará la versión {vista.version} con {vista.cantidad_frases} frases en {getattr(vista, "cantidad_categorias", 0)} categorías. '
                f'Nuevas: {vista.nuevas}, modificadas: {vista.modificadas}, eliminadas: {vista.eliminadas}.')
            cambios = self._cambios()
            self._pintar_confirmacion()
            self._elegido = cambios[0] if cambios else None
            self._pintar_lista()
            self._mostrar_cambio(self._elegido)
            self.btn_continuar.setEnabled(bool(cambios) or vista.cantidad_frases == 0)
            self.btn_confirmar.setEnabled(True)
            self.aviso.setText('Revise los cambios y pulse «Continuar a confirmar».' if cambios
                               else 'No hay cambios por publicar.')

        self.trabajos.ejecutar(
            lambda: self._servicio.preparar(categorias, eliminar=eliminadas, operaciones_categorias=operaciones),
            vista_lista)

    def _confirmar(self):
        if self.ocupada or self._vista_previa is None or self._servicio is None:
            return
        vista = self._vista_previa
        self.ocupada = True
        self.btn_confirmar.setEnabled(False)
        self.btn_recomprobar.setEnabled(False)
        self.btn_preparar_retiro.setEnabled(False)
        self.aviso.setText('Publicando cambios en Supabase…')

        def publicado(resultado, error):
            self.ocupada = False
            self.btn_recomprobar.setEnabled(True)
            self.btn_preparar_retiro.setEnabled(self.selector_retiro.count() > 0)
            if error:
                self.btn_confirmar.setEnabled(True)
                self.aviso.setText(str(error))
                return
            self._vista_previa = None
            self.gestion.limpiar_operaciones_categorias()
            self.resumen_version.setText(f'Publicado correctamente · Versión {resultado.version}')
            self.titulo_publicado.setText(f'Publicado correctamente · Versión {resultado.version}')
            self.texto_publicado.setText('El catálogo compartido se actualizó. Su equipo lo recibirá en la próxima sincronización.')
            self._ir_paso(2)
            self.aviso.setText('')
            if self._al_publicado:
                self._al_publicado(resultado.version)

        servicio, metadatos = self._servicio, list(self._metadatos)

        def publicar():
            resultado = servicio.publicar(vista, confirmar_vacio=vista.cantidad_frases == 0)
            registrar = getattr(servicio, 'registrar_metadatos', None)
            if registrar is not None:
                try:
                    registrar(metadatos)
                except ValueError:
                    pass   # el registro de autor es secundario; la publicación ya se hizo
            return resultado

        self.trabajos.ejecutar(publicar, publicado)

    def detener(self):
        if self._trabajos_propios:
            self.trabajos.detener()
