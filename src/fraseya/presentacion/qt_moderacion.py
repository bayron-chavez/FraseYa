"""Pantalla «Moderación» (solo administradores): lista, revisión de la frase y contexto del autor."""
import difflib
import re
from datetime import datetime, timezone
from html import escape

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel as _EtiquetaQt, QLineEdit, QPushButton, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from fraseya.aplicacion.moderacion import ETIQUETA_ESTADO
from .qt_ficha import BurbujaChat, TextoResaltado, VALORES_EJEMPLO, tarjeta
from .qt_insignias import establecer_tono, insignia as _insignia
from .qt_paneles import QLabel, boton
from .qt_pestanas import Pestana

_RIESGO = {'Alto': 'error', 'Medio': 'aviso', 'Bajo': 'ok'}
_PUNTO = {'Alto': '#dc2626', 'Medio': '#f59e0b'}
_ORDEN_RIESGO = {'Alto': 0, 'Medio': 1, 'Bajo': 2}
_ESTADOS = (('pendiente', 'Pendientes', 'moderacion'), ('aprobada', 'Aprobadas', 'frases'),
            ('rechazada', 'Rechazadas', 'salir'), ('cambios', 'Con cambios', 'sincronizar'))
_COLORES_AVATAR = ('#dbeafe', '#fce7f3', '#dcfce7', '#fef3c7', '#ede9fe', '#cffafe')
MOTIVOS = ('Cumple las normas', 'Enlace acortado', 'Pide datos sensibles', 'Tono amenazante',
           'Texto poco claro', 'Ya existe una parecida')
_UMBRAL_PARECIDAS = 0.55


def _texto(valor, css=''):
    e = QLabel(valor)
    e.setStyleSheet('background:transparent; border:0;' + css)
    return e


def _seccion_tarjeta(texto):
    return _texto(texto.upper(), 'font-size:11px; font-weight:700; color:#64748b; letter-spacing:1px;')


def _avatar(correo, tam=32):
    base = (correo or '?').split('@')[0]
    iniciales = ''.join(p[0] for p in base.replace('.', ' ').replace('_', ' ').split()[:2]).upper() or '?'
    e = _EtiquetaQt(textFormat=Qt.PlainText)
    e.setTextFormat(Qt.PlainText)
    e.setText(iniciales)
    e.setFixedSize(tam, tam)
    e.setAlignment(Qt.AlignCenter)
    color = _COLORES_AVATAR[sum(map(ord, base)) % len(_COLORES_AVATAR)]
    e.setStyleSheet(f'background:{color}; color:#1e293b; border-radius:{tam // 2}px; font-size:{int(tam * .36)}px; font-weight:800;')
    return e


def _fecha(valor):
    try:
        f = datetime.fromisoformat(str(valor).replace('Z', '+00:00'))
    except ValueError:
        return None
    return f if f.tzinfo else f.replace(tzinfo=timezone.utc)


def hace(valor, ahora=None):
    """«2026-10-12T09:40:00+00:00» -> «hace 12 min», «hace 3 h», «hace 2 días»."""
    f = _fecha(valor)
    if f is None:
        return ''
    segundos = max(0, int(((ahora or datetime.now(timezone.utc)) - f).total_seconds()))
    if segundos < 60:
        return 'hace un momento'
    if segundos < 3600:
        return f'hace {segundos // 60} min'
    if segundos < 86400:
        return f'hace {segundos // 3600} h'
    dias = segundos // 86400
    return f'hace {dias} día' + ('s' if dias != 1 else '')


def resaltar(contenido, fragmentos):
    """HTML seguro del mensaje con los fragmentos sospechosos marcados."""
    marcas = []
    for inicio, fin, nivel in sorted(fragmentos):
        if marcas and inicio < marcas[-1][1]:
            marcas[-1] = (marcas[-1][0], max(marcas[-1][1], fin), 'Alto' if 'Alto' in (marcas[-1][2], nivel) else nivel)
        else:
            marcas.append((inicio, fin, nivel))
    partes, cursor = [], 0
    for inicio, fin, nivel in marcas:
        partes.append(escape(contenido[cursor:inicio]))
        fondo = '#fecaca' if nivel == 'Alto' else '#fde68a'
        partes.append(f'<span style="background:{fondo}; font-weight:700;">{escape(contenido[inicio:fin])}</span>')
        cursor = fin
    partes.append(escape(contenido[cursor:]))
    return ''.join(partes).replace('\n', '<br>')


def _normalizar(texto):
    return re.sub(r'\W+', ' ', texto.casefold()).strip()


def parecidas(contenido, catalogo, maximo=3):
    """Frases del catálogo con texto parecido: [(titulo, abreviatura, porcentaje)]."""
    base = _normalizar(contenido)
    resultado = []
    for f in catalogo:
        r = difflib.SequenceMatcher(None, base, _normalizar(f['contenido']), autojunk=False).ratio()
        if r >= _UMBRAL_PARECIDAS:
            resultado.append((f['titulo'], f['abreviatura'], round(r * 100)))
    return sorted(resultado, key=lambda x: -x[2])[:maximo]


class FilaPropuesta(QFrame):
    def __init__(self, propuesta, seleccionada, al_elegir):
        super().__init__()
        self.setObjectName('fila_propuesta')
        self.setCursor(Qt.PointingHandCursor)
        self._al_elegir, self._propuesta = al_elegir, propuesta
        fondo = '#eef4ff' if seleccionada else '#ffffff'
        borde = 'border-left:3px solid #2875e8;' if seleccionada else ''
        self.setStyleSheet(f'QFrame#fila_propuesta{{background:{fondo}; border-bottom:1px solid #eef1f6; {borde}}}')
        fila = QHBoxLayout(self)
        fila.setContentsMargins(14, 10, 14, 10)
        fila.setSpacing(10)
        fila.addWidget(_avatar(propuesta.autor), 0, Qt.AlignTop)
        columna = QVBoxLayout()
        columna.setSpacing(1)
        arriba = QHBoxLayout()
        titulo = _texto(propuesta.titulo, 'font-size:12px; font-weight:700; color:#0f172a;')
        titulo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        arriba.addWidget(titulo, 1)
        arriba.addWidget(_texto(hace(propuesta.creada), 'font-size:11px; color:#64748b;'))
        columna.addLayout(arriba)
        meta = _texto(f'{propuesta.autor.split("@")[0]} · {propuesta.categoria} · {propuesta.abreviatura}', 'font-size:11px; color:#64748b;')
        meta.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        columna.addWidget(meta)
        extracto = propuesta.contenido.replace('\n', ' ')
        resumen = _texto(extracto, 'font-size:11px; color:#475569;')
        resumen.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        columna.addWidget(resumen)
        fila.addLayout(columna, 1)
        fila.addWidget(_insignia(propuesta.analisis.nivel, _RIESGO[propuesta.analisis.nivel]), 0, Qt.AlignTop)

    def mousePressEvent(self, evento):
        self._al_elegir(self._propuesta)
        super().mousePressEvent(evento)


class PanelModeracion(QWidget):
    """Pestañas por estado, lista con filtros, detalle con decisión y contexto del autor."""

    def __init__(self, bandeja, *, trabajos, al_contar=None, al_resuelta=None, repo=None,
                 publicador=None, abreviaturas_compartidas=None, color_categoria=None, parent=None):
        super().__init__(parent)
        self.bandeja = bandeja
        # Aprobar una frase la publica en el catálogo compartido: todos la ven. `publicador` es quien publica
        # (publicar_frase); el resto se consulta en el hilo principal antes de enviar nada.
        self._publicador = publicador
        self._abreviaturas_compartidas = abreviaturas_compartidas or (lambda: set())
        self._color_categoria = color_categoria or (lambda nombre: None)
        self.trabajos = trabajos
        self.repo = repo
        self._al_contar = al_contar
        self._al_resuelta = al_resuelta
        self._estado = 'pendiente'
        self._todas = []
        self._propuestas = []          # propuestas del estado elegido (sin filtrar)
        self._actual = None
        self._ocupado = False
        self._silencioso = False
        self._mensaje_resultado = ''   # lo último que se decidió: no lo borra la recarga que sigue
        self._ultima_carga = None
        self._catalogo = []

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(12)

        cab = QHBoxLayout()
        titulos = QVBoxLayout()
        titulos.setSpacing(3)
        encabezado = QLabel('Moderación')
        encabezado.setObjectName('heading')
        titulos.addWidget(encabezado)
        subtitulo = QLabel('Revise las frases propuestas por el equipo. Hasta que usted las apruebe, sus autores no pueden usarlas.')
        subtitulo.setObjectName('muted')
        subtitulo.setWordWrap(True)
        titulos.addWidget(subtitulo)
        cab.addLayout(titulos, 1)
        self.reloj = QLabel('')
        self.reloj.setObjectName('muted')
        cab.addWidget(self.reloj, 0, Qt.AlignBottom)
        raiz.addLayout(cab)

        pestanas = QHBoxLayout()
        pestanas.setSpacing(8)
        self._botones = {}
        for clave, texto, icono in _ESTADOS:
            b = Pestana(clave, texto, icono, self.filtrar)
            b.setChecked(clave == self._estado)
            self._botones[clave] = b
            pestanas.addWidget(b)
        pestanas.addStretch()
        raiz.addLayout(pestanas)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(12)

        # ── izquierda: búsqueda, filtros y lista
        izquierda = QVBoxLayout()
        izquierda.setSpacing(8)
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText('Buscar por frase, autor o abreviatura…')
        self.busqueda.textChanged.connect(self._pintar_lista)
        izquierda.addWidget(self.busqueda)
        filtros = QHBoxLayout()
        filtros.setSpacing(6)
        self.filtro_riesgo = QComboBox()
        self.filtro_riesgo.addItems(['Riesgo: todos', 'Riesgo alto', 'Riesgo medio', 'Riesgo bajo'])
        self.orden = QComboBox()
        self.orden.addItems(['Más urgentes', 'Más recientes', 'Más antiguas'])
        for c in (self.filtro_riesgo, self.orden):
            c.currentIndexChanged.connect(self._pintar_lista)
            filtros.addWidget(c, 1)
        izquierda.addLayout(filtros)
        marco = QFrame()
        marco.setObjectName('panel')
        ml = QVBoxLayout(marco)
        ml.setContentsMargins(0, 0, 0, 0)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        ml.addWidget(self._scroll)
        izquierda.addWidget(marco, 1)
        lado_izq = QWidget()
        lado_izq.setLayout(izquierda)
        lado_izq.setFixedWidth(390)
        cuerpo.addWidget(lado_izq)

        # ── centro: la frase y la decisión
        self._detalle = QFrame()
        self._detalle.setObjectName('panel')
        dl = QVBoxLayout(self._detalle)
        dl.setContentsMargins(22, 18, 22, 16)
        dl.setSpacing(10)
        self._vacio = QLabel('')
        self._vacio.setObjectName('muted')
        self._vacio.setAlignment(Qt.AlignCenter)
        self._vacio.setWordWrap(True)
        dl.addWidget(self._vacio, 1)
        self._contenido = QWidget()
        self._contenido.setObjectName('detalle_moderacion')
        self._contenido.setStyleSheet('QWidget#detalle_moderacion{background:transparent;}')
        cl = QVBoxLayout(self._contenido)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(10)
        cab_d = QHBoxLayout()
        self._avatar_caja = QVBoxLayout()
        cab_d.addLayout(self._avatar_caja)
        titulos_d = QVBoxLayout()
        titulos_d.setSpacing(1)
        self._titulo = _texto('', 'font-size:21px; font-weight:800; color:#0f172a;')
        self._meta = _texto('', 'font-size:11px; color:#64748b;')
        titulos_d.addWidget(self._titulo)
        titulos_d.addWidget(self._meta)
        cab_d.addLayout(titulos_d, 1)
        self._riesgo = _insignia('', 'ok')
        cab_d.addWidget(self._riesgo, 0, Qt.AlignTop)
        cl.addLayout(cab_d)
        cl.addWidget(self._seccion('Mensaje propuesto'))
        self._marco_mensaje = QFrame()
        self._marco_mensaje.setObjectName('mensaje_propuesto')
        mf = QVBoxLayout(self._marco_mensaje)
        mf.setContentsMargins(16, 14, 16, 14)
        self._mensaje = TextoResaltado('font-size:15px; color:#1e293b;')
        mf.addWidget(self._mensaje)
        cl.addWidget(self._marco_mensaje)
        cl.addWidget(self._seccion('Cómo lo verá el cliente'))
        self.vista_previa = BurbujaChat()
        cl.addWidget(self.vista_previa)
        cl.addWidget(self._seccion('Revisión automática'))
        self._alertas = QVBoxLayout()
        self._alertas.setSpacing(6)
        cl.addLayout(self._alertas)
        cl.addStretch(1)

        self._decision = QWidget()
        self._decision.setObjectName('decision_moderacion')
        self._decision.setStyleSheet('QWidget#decision_moderacion{background:transparent;}')
        dec = QVBoxLayout(self._decision)
        dec.setContentsMargins(0, 0, 0, 0)
        dec.setSpacing(8)
        dec.addWidget(_texto('Motivo de la decisión (obligatorio; lo verá el autor). Un clic en un motivo frecuente lo completa:',
                             'font-size:11px; color:#64748b;'))
        chips = QGridLayout()
        chips.setHorizontalSpacing(6)
        chips.setVerticalSpacing(6)
        self._chips = []
        for indice, m in enumerate(MOTIVOS):
            b = QPushButton(m)
            b.setObjectName('chip_motivo')
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet('QPushButton#chip_motivo{padding:5px 12px; border-radius:14px; font-size:11px; font-weight:600;'
                            'background:white; color:#334155; border:1px solid #cbd5e1;}'
                            'QPushButton#chip_motivo:hover{background:#eff5fe; border:1px solid #cfe0f7; color:#246bcc;}')
            b.clicked.connect(lambda _=False, t=m: self._usar_motivo(t))
            self._chips.append(b)
            chips.addWidget(b, indice // 3, indice % 3)
        dec.addLayout(chips)
        self.motivo = QLineEdit()
        self.motivo.setMaxLength(500)
        self.motivo.setPlaceholderText('Ej.: Los enlaces acortados no están permitidos.')
        dec.addWidget(self.motivo)
        acciones = QHBoxLayout()
        self.btn_rechazar = boton('Rechazar', lambda: self._resolver('rechazada'), estilo='danger')
        self.btn_cambios = boton('Pedir cambios', lambda: self._resolver('cambios'), estilo='ghost')
        self.btn_aprobar = boton('Aprobar', lambda: self._resolver('aprobada'), True)
        acciones.addWidget(self.btn_rechazar)
        acciones.addWidget(self.btn_cambios)
        acciones.addStretch()
        acciones.addWidget(self.btn_aprobar)
        dec.addLayout(acciones)
        cl.addWidget(self._decision)
        self._resultado = _texto('', 'font-size:12px; color:#475569;')
        self._resultado.setWordWrap(True)
        cl.addWidget(self._resultado)
        # Frases aprobadas antes de que aprobar publicara: se pueden compartir con un clic.
        self.btn_publicar = boton('Publicar para todo el equipo', self._publicar_aprobada, True)
        self.btn_publicar.hide()
        cl.addWidget(self.btn_publicar, 0, Qt.AlignLeft)
        dl.addWidget(self._contenido, 1)
        cuerpo.addWidget(self._detalle, 1)

        # ── derecha: contexto
        derecha = QVBoxLayout()
        derecha.setSpacing(12)
        self._tarjeta_autor, self._autor_capa = tarjeta('Sobre el autor')
        self._tarjeta_parecidas, self._parecidas_capa = tarjeta('Parecidas en el catálogo')
        atajos, al = tarjeta('Atajos de teclado')
        for tecla, texto in (('Alt+A', 'Aprobar'), ('Alt+R', 'Rechazar'), ('Alt+C', 'Pedir cambios'), ('Alt+↑ ↓', 'Anterior / siguiente')):
            fila = QHBoxLayout()
            fila.addWidget(_texto(tecla, 'font-size:11px; font-weight:800; color:#334155; background:#eef2f7; border:1px solid #d5deeb; border-radius:5px; padding:1px 8px;'))
            fila.addWidget(_texto(texto, 'font-size:11px; color:#475569;'))
            fila.addStretch()
            al.addLayout(fila)
        derecha.addWidget(self._tarjeta_autor)
        derecha.addWidget(self._tarjeta_parecidas)
        derecha.addWidget(atajos)
        derecha.addStretch(1)
        self._lado_derecho = QWidget()
        self._lado_derecho.setLayout(derecha)
        self._lado_derecho.setFixedWidth(270)
        cuerpo.addWidget(self._lado_derecho)
        raiz.addLayout(cuerpo, 1)

        self._aviso = QLabel('')
        self._aviso.setObjectName('muted')
        self._aviso.setWordWrap(True)
        raiz.addWidget(self._aviso)

        # Atajos con Alt: no chocan con lo que se escribe en el motivo.
        for secuencia, accion in (('Alt+A', lambda: self._resolver('aprobada')), ('Alt+R', lambda: self._resolver('rechazada')),
                                  ('Alt+C', lambda: self._resolver('cambios')), ('Alt+Down', lambda: self._mover(1)),
                                  ('Alt+Up', lambda: self._mover(-1))):
            atajo = QShortcut(QKeySequence(secuencia), self)
            atajo.setContext(Qt.WidgetWithChildrenShortcut)
            atajo.activated.connect(accion)
        self._temporizador_reloj = QTimer(self)
        self._temporizador_reloj.timeout.connect(self.actualizar_reloj)
        self._temporizador_reloj.start(30_000)
        self._mostrar_detalle(None)

    @staticmethod
    def _seccion(texto):
        return _seccion_tarjeta(texto)

    # ── carga ────────────────────────────────────────────────────
    def filtrar(self, estado):
        self._estado = estado
        self._mensaje_resultado = ''
        for clave, b in self._botones.items():
            b.setChecked(clave == estado)
        self._actual = None
        self._aplicar_estado()

    def recargar(self, *_, silencioso=False):
        """Con `silencioso`, la recarga automática no muestra «Cargando…» ni repinta si nada cambió."""
        if self._ocupado:
            return
        self._ocupado = True
        self._silencioso = silencioso
        if not silencioso:
            self._aviso.setText('Cargando…')
        self.trabajos.ejecutar(self.bandeja.listar_todas, self._cargadas)

    @staticmethod
    def _firma(propuestas):
        return tuple((p.id, p.estado, p.motivo, p.titulo, p.contenido) for p in propuestas)

    def _cargadas(self, propuestas, error):
        self._ocupado = False
        silencioso, self._silencioso = self._silencioso, False
        if error is not None:
            if not silencioso:
                self._aviso.setText(str(error))
            return
        self._aviso.setText(self._mensaje_resultado)
        if silencioso and self._firma(propuestas or []) == self._firma(self._todas):
            self._ultima_carga = datetime.now(timezone.utc)
            self.reloj.setText('Actualizado hace un momento')
            return
        self._todas = propuestas or []
        self._ultima_carga = datetime.now(timezone.utc)
        self.reloj.setText('Actualizado hace un momento')
        self._cargar_catalogo()
        if self._al_contar:
            self._al_contar(sum(1 for p in self._todas if p.estado == 'pendiente'))
        for clave, _t, _i in _ESTADOS:
            self._botones[clave].establecer(sum(1 for p in self._todas if p.estado == clave))
        actual = self._actual.id if self._actual else None
        self._propuestas = [p for p in self._todas if p.estado == self._estado]
        self._actual = next((p for p in self._propuestas if p.id == actual), None)
        if self._actual is None:
            visibles = self._visibles()
            self._actual = visibles[0] if visibles else None
        self._pintar_lista()
        if not silencioso or self._actual is None or getattr(self, '_detalle_id', None) != self._actual.id:
            self._mostrar_detalle(self._actual)

    def _aplicar_estado(self):
        self._propuestas = [p for p in self._todas if p.estado == self._estado]
        visibles = self._visibles()
        self._actual = visibles[0] if visibles else None
        self._pintar_lista()
        self._mostrar_detalle(self._actual)

    def actualizar_reloj(self):
        if self._ultima_carga is not None:
            self.reloj.setText('Actualizado ' + (hace(self._ultima_carga.isoformat()) or 'hace un momento'))

    def contar_pendientes(self):
        """Actualiza solo el contador del menú (sin cambiar lo que se ve)."""
        def listar():
            return len(self.bandeja.listar('pendiente'))
        self.trabajos.ejecutar(listar, lambda n, e: self._al_contar(n) if e is None and self._al_contar else None)

    def _cargar_catalogo(self):
        if self.repo is None:
            self._catalogo = []
            return
        try:
            self._catalogo = [dict(titulo=f['titulo'], abreviatura=f['abreviatura'], contenido=f['contenido'])
                              for f in self.repo.listar_frases('compartida')]
        except Exception:
            self._catalogo = []

    # ── lista ────────────────────────────────────────────────────
    def _visibles(self):
        texto = self.busqueda.text().strip().casefold()
        riesgo = {1: 'Alto', 2: 'Medio', 3: 'Bajo'}.get(self.filtro_riesgo.currentIndex())
        resultado = [p for p in self._propuestas
                     if (riesgo is None or p.analisis.nivel == riesgo)
                     and (not texto or texto in ' '.join((p.titulo, p.autor, p.abreviatura, p.contenido, p.categoria)).casefold())]
        modo = self.orden.currentIndex()
        if modo == 0:
            return sorted(resultado, key=lambda p: (_ORDEN_RIESGO[p.analisis.nivel], p.creada))
        return sorted(resultado, key=lambda p: p.creada, reverse=(modo == 1))

    def _pintar_lista(self, *_):
        cuerpo = QWidget()
        capa = QVBoxLayout(cuerpo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        visibles = self._visibles()
        for p in visibles:
            capa.addWidget(FilaPropuesta(p, self._actual is not None and p.id == self._actual.id, self._elegir))
        if not visibles:
            capa.addWidget(_texto('No hay frases en este estado.' if not self._propuestas else 'Ninguna coincide con la búsqueda.',
                                  'color:#64748b; padding:24px;'))
        capa.addStretch(1)
        self._scroll.setWidget(cuerpo)

    def _elegir(self, propuesta):
        self._actual = propuesta
        self.motivo.clear()
        self._pintar_lista()
        self._mostrar_detalle(propuesta)

    def _mover(self, delta):
        visibles = self._visibles()
        if not visibles:
            return
        indice = next((i for i, p in enumerate(visibles) if self._actual and p.id == self._actual.id), -1) + delta
        if 0 <= indice < len(visibles):
            self._elegir(visibles[indice])

    # ── detalle ──────────────────────────────────────────────────
    @staticmethod
    def _vaciar(capa):
        while capa.count():
            item = capa.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                PanelModeracion._vaciar(item.layout())

    def _mostrar_detalle(self, p):
        self._detalle_id = p.id if p is not None else None
        self._contenido.setVisible(p is not None)
        self._vacio.setVisible(p is None)
        self._tarjeta_autor.setVisible(p is not None)
        self._tarjeta_parecidas.setVisible(p is not None)
        if p is None:
            self._vacio.setText('No hay frases en este estado.' if not self._propuestas
                                else 'No hay frases que coincidan con los filtros.')
            return
        self._vaciar(self._avatar_caja)
        self._avatar_caja.addWidget(_avatar(p.autor, 40), 0, Qt.AlignTop)
        self._titulo.setText(p.titulo)
        self._meta.setText(f'Propuesta por {p.autor} · {hace(p.creada)} · {p.categoria} · {p.abreviatura}')
        self._riesgo.setText(p.analisis.nivel)
        establecer_tono(self._riesgo, _RIESGO[p.analisis.nivel])
        borde = '#ef4444' if p.analisis.nivel == 'Alto' else '#f59e0b' if p.analisis.nivel == 'Medio' else '#2875e8'
        self._marco_mensaje.setStyleSheet('QFrame#mensaje_propuesto{background:#f8fafc; border:1px solid #e2e8f0;'
                                          f' border-left:3px solid {borde}; border-radius:10px;}}')
        self._mensaje.setText(resaltar(p.contenido, p.analisis.fragmentos))
        self.vista_previa.setContenido(p.contenido, VALORES_EJEMPLO)
        self._llenar_alertas(p)
        pendiente = p.estado == 'pendiente'
        self._decision.setVisible(pendiente)
        self._resultado.setVisible(not pendiente)
        if not pendiente:
            texto = ETIQUETA_ESTADO.get(p.estado, p.estado)
            fecha = f' ({hace(p.revisada)})' if p.revisada else ''
            self._resultado.setText(f'{texto}{fecha}: {p.motivo}' if p.motivo else f'{texto}{fecha}.')
        self.btn_publicar.setVisible(
            p.estado == 'aprobada' and self._publicador is not None
            and p.abreviatura.casefold() not in {a.casefold() for a in self._abreviaturas_compartidas()})
        self._llenar_autor(p)
        self._llenar_parecidas(p)

    def _datos_publicacion(self, p):
        return {'titulo': p.titulo, 'abreviatura': p.abreviatura, 'contenido': p.contenido,
                'categoria': p.categoria or 'General', 'color': self._color_categoria(p.categoria),
                'autor': p.autor, 'creada': p.creada}

    def _publicar_aprobada(self):
        p = self._actual
        if p is None or self._ocupado or self._publicador is None or p.estado != 'aprobada':
            return
        if p.abreviatura.casefold() in {a.casefold() for a in self._abreviaturas_compartidas()}:
            self._aviso.setText(f'Ya existe una frase compartida con la abreviatura «{p.abreviatura}».')
            self.btn_publicar.hide()
            return
        datos = self._datos_publicacion(p)
        self._ocupado = True
        self._aviso.setText('Publicando…')
        self.trabajos.ejecutar(lambda: self._publicador.publicar_frase(datos), self._publicada)

    def _publicada(self, _resultado, error):
        self._ocupado = False
        if error is not None:
            self._aviso.setText(str(error))
            return
        self.btn_publicar.hide()
        self._mensaje_resultado = 'Frase publicada: todos la verán en unos segundos.'
        self._aviso.setText(self._mensaje_resultado)

    def _llenar_alertas(self, p):
        self._vaciar(self._alertas)
        alertas = list(p.analisis.alertas)
        existentes = {f['abreviatura'].casefold() for f in self._catalogo}
        choque = p.abreviatura.casefold() in existentes
        if choque:
            alertas.append(('Medio', f'La abreviatura {p.abreviatura} ya existe en el catálogo compartido'))
        if not alertas:
            self._alertas.addLayout(self._fila_alerta('#16a34a', 'No se detectaron señales de riesgo.'))
        for nivel, descripcion in alertas:
            self._alertas.addLayout(self._fila_alerta(_PUNTO.get(nivel, '#16a34a'), descripcion))
        if alertas and not choque:
            self._alertas.addLayout(self._fila_alerta('#16a34a', f'Abreviatura {p.abreviatura} disponible'))

    @staticmethod
    def _fila_alerta(color, texto):
        fila = QHBoxLayout()
        punto = _EtiquetaQt(textFormat=Qt.PlainText)
        punto.setFixedSize(10, 10)
        punto.setStyleSheet(f'background:{color}; border-radius:5px; border:0;')
        fila.addWidget(punto)
        fila.addWidget(_texto(texto, 'font-size:12px; color:#334155;'))
        fila.addStretch()
        return fila

    def _llenar_autor(self, p):
        self._vaciar(self._autor_capa)
        self._autor_capa.addWidget(_seccion_tarjeta('Sobre el autor'))
        suyas = [x for x in self._todas if x.autor == p.autor]
        aprobadas = sum(1 for x in suyas if x.estado == 'aprobada')
        rechazadas = sum(1 for x in suyas if x.estado == 'rechazada')
        revisadas = aprobadas + rechazadas
        cab = QHBoxLayout()
        cab.addWidget(_avatar(p.autor, 36))
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(_texto(p.autor.split('@')[0], 'font-size:13px; font-weight:800; color:#0f172a;'))
        correo = _texto(p.autor, 'font-size:11px; color:#64748b;')
        correo.setWordWrap(True)
        col.addWidget(correo)
        cab.addLayout(col, 1)
        self._autor_capa.addLayout(cab)
        for clave, valor in (('Propuestas', len(suyas)), ('Aprobadas', aprobadas), ('Rechazadas', rechazadas)):
            fila = QHBoxLayout()
            fila.addWidget(_texto(clave, 'font-size:11px; color:#64748b;'))
            fila.addStretch()
            fila.addWidget(_texto(str(valor), 'font-size:12px; font-weight:700; color:#0f172a;'))
            self._autor_capa.addLayout(fila)
        if revisadas:
            self._autor_capa.addWidget(_texto(f'{round(100 * aprobadas / revisadas)} % de aprobación', 'font-size:11px; color:#64748b;'))
        else:
            self._autor_capa.addWidget(_texto('Todavía sin frases revisadas.', 'font-size:11px; color:#64748b;'))

    def _llenar_parecidas(self, p):
        self._vaciar(self._parecidas_capa)
        self._parecidas_capa.addWidget(_seccion_tarjeta('Parecidas en el catálogo'))
        encontradas = parecidas(p.contenido, self._catalogo)
        if not encontradas:
            self._parecidas_capa.addWidget(_texto('Ninguna frase del catálogo se le parece.', 'font-size:11px; color:#64748b;'))
        for titulo, abreviatura, porcentaje in encontradas:
            fila = QHBoxLayout()
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(_texto(titulo, 'font-size:12px; font-weight:700; color:#0f172a;'))
            col.addWidget(_texto(abreviatura, 'font-size:11px; color:#64748b;'))
            fila.addLayout(col, 1)
            fila.addWidget(_insignia(f'{porcentaje} %', 'aviso' if porcentaje >= 75 else 'neutro'))
            self._parecidas_capa.addLayout(fila)

    # ── decisión ─────────────────────────────────────────────────
    def _usar_motivo(self, texto):
        self.motivo.setText(texto)
        self.motivo.setFocus()

    def _resolver(self, estado):
        p = self._actual
        if p is None or self._ocupado or p.estado != 'pendiente':
            return
        motivo = self.motivo.text().strip()
        if not motivo:
            self._aviso.setText('Escriba el motivo de la decisión: el autor lo verá.')
            self.motivo.setFocus()
            return
        publicar = estado == 'aprobada' and self._publicador is not None
        if publicar and p.abreviatura.casefold() in {a.casefold() for a in self._abreviaturas_compartidas()}:
            # Publicarla pisaría la frase compartida que ya usa esa abreviatura.
            self._aviso.setText(f'Ya existe una frase compartida con la abreviatura «{p.abreviatura}». '
                                'Pida cambios al autor para que use otra.')
            return
        color = self._color_categoria(p.categoria) if publicar else None
        self._mensaje_resultado = ''
        self._ocupado = True
        self._aviso.setText('Publicando…' if publicar else 'Guardando…')

        def operacion():
            if publicar:
                # Primero se publica y después se aprueba: si fallara lo segundo, la frase ya está compartida y la
                # aplicación del autor la reconoce (mismo texto) al sincronizar.
                self._publicador.publicar_frase({
                    'titulo': p.titulo, 'abreviatura': p.abreviatura, 'contenido': p.contenido,
                    'categoria': p.categoria or 'General', 'color': color, 'autor': p.autor, 'creada': p.creada})
            return self.bandeja.resolver(p.id, estado, motivo)

        self.trabajos.ejecutar(operacion, lambda _r, e: self._resuelta(estado, e, publicar))

    def _resuelta(self, estado, error, publicada=False):
        self._ocupado = False
        if error is not None:
            self._aviso.setText(str(error))
            return
        self._aviso.setText({'aprobada': ('Frase aprobada y publicada: todos la verán en unos segundos.' if publicada
                                          else 'Frase aprobada. Su autor ya puede usarla.'),
                             'rechazada': 'Frase rechazada. Su autor verá el motivo.',
                             'cambios': 'Se pidieron cambios al autor.'}[estado])
        self._mensaje_resultado = self._aviso.text()
        self._actual = None
        self.motivo.clear()
        if self._al_resuelta:
            self._al_resuelta()
        self.recargar()
