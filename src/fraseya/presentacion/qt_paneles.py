"""Paneles Qt integrados dentro de la ventana principal, sin ventanas emergentes."""
import queue
from threading import Thread
from PySide6.QtCore import QSize, QTimer, Qt
from PySide6.QtGui import QIcon, QPixmap, QColor
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGridLayout,
    QLabel as _QtLabel, QPushButton, QLineEdit, QTextEdit, QComboBox, QSpinBox,
    QListWidget, QListWidgetItem, QFrame, QSplitter, QScrollArea, QFileDialog,
    QCheckBox, QHeaderView, QTableWidget, QTableWidgetItem,
)
from fraseya.aplicacion.resolver_variables import detectar, sustituir, valores_iniciales, faltantes
from fraseya.infraestructura.escritor_texto import VELOCIDAD_MAX_MS, VELOCIDAD_MIN_MS
from .qt_temas import ESTILO, ESTILO_OSCURO, hoja_estilo, paleta

PALETA_CATEGORIAS = [
    '#2875E8', '#0EA5E9', '#14B8A6', '#10B981', '#84CC16', '#EAB308',
    '#F97316', '#EF4444', '#EC4899', '#8B5CF6', '#6366F1', '#64748B',
]


def boton(texto, accion, principal=False, estilo=None):
    b = QPushButton(texto)
    if principal:
        b.setObjectName('primary')
    elif estilo:
        b.setObjectName(estilo)
    b.clicked.connect(accion)
    return b


class EtiquetaSegura(_QtLabel):
    """Los textos de usuarios y del modelo se muestran literalmente, sin HTML."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setTextFormat(Qt.PlainText)


QLabel = EtiquetaSegura


class Trabajos:
    def __init__(self, parent):
        self.cola = queue.Queue()
        self.activo = True
        self.pendientes = 0
        self.timer = QTimer(parent)
        self.timer.timeout.connect(self.atender)
        self.timer.start(50)
        parent.destroyed.connect(self.detener)

    def ejecutar(self, operacion, terminado):
        if not self.activo:
            return
        self.pendientes += 1

        def trabajar():
            try:
                resultado, error = operacion(), None
            except Exception as e:
                resultado, error = None, e
            self.cola.put((terminado, resultado, error))

        Thread(target=trabajar, daemon=True).start()

    def atender(self):
        while self.activo:
            try:
                callback, resultado, error = self.cola.get_nowait()
            except queue.Empty:
                return
            self.pendientes -= 1
            callback(resultado, error)

    def detener(self, *_):
        self.activo = False
        self.timer.stop()


def _cabecera_panel(titulo, subtitulo, al_volver=None, texto_volver='← Volver a Mis frases', accion_derecha=None):
    fila = QHBoxLayout()
    fila.setSpacing(12)
    titulos = QVBoxLayout()
    titulos.setSpacing(4)
    if al_volver is not None:
        volver = boton(texto_volver, al_volver, estilo='ghost')
        volver.setFixedHeight(34)
        fila_volver = QHBoxLayout()
        fila_volver.addWidget(volver)
        fila_volver.addStretch()
        titulos.addLayout(fila_volver)
    enc = QLabel(titulo)
    enc.setObjectName('heading')
    titulos.addWidget(enc)
    sub = QLabel(subtitulo)
    sub.setObjectName('muted')
    sub.setWordWrap(True)
    titulos.addWidget(sub)
    fila.addLayout(titulos, 1)
    if accion_derecha is not None:
        fila.addWidget(accion_derecha, 0, Qt.AlignBottom)
    return fila, enc, sub


class PanelIA(QWidget):
    """Asistente IA integrado en la ventana principal."""
    def __init__(self, gestion, cliente, administrador=False, *, al_elegir=None,
                 al_actualizar=None, al_abrir_empresa=None, al_copiar=None,
                 al_toggle_vivo=None, al_probar_vivo=None, al_analizar_portapapeles=None,
                 parent=None, trabajos=None):
        super().__init__(parent)
        from fraseya.aplicacion.recomendaciones_ia import RecomendadorIA
        self.gestion = gestion
        self.servicio = RecomendadorIA(cliente)
        self._al_elegir = al_elegir
        self._al_actualizar = al_actualizar
        self._al_abrir_empresa = al_abrir_empresa
        self._al_copiar = al_copiar
        self._al_toggle_vivo = al_toggle_vivo
        self._al_probar_vivo = al_probar_vivo
        self._al_analizar_portapapeles = al_analizar_portapapeles
        self.trabajos = trabajos or Trabajos(self)
        self._trabajos_propios = trabajos is None
        self.ocupada = False
        self.al_estado = None          # avisa a la pantalla principal del asistente

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(14)

        self.btn_empresa = None
        if administrador and al_abrir_empresa is not None:
            self.btn_empresa = boton('Perfil de empresa', al_abrir_empresa)
        cab, _, _ = _cabecera_panel(
            'Asistente IA',
            'Una respuesta que parte del contexto. Al consultar se envían a Gemini el mensaje, hasta 40 frases y el perfil de empresa.',
            accion_derecha=self.btn_empresa,
        )
        raiz.addLayout(cab)

        tarjeta_vivo = QFrame()
        tarjeta_vivo.setObjectName('card')
        vl_vivo = QVBoxLayout(tarjeta_vivo)
        vl_vivo.setContentsMargins(18, 14, 18, 14)
        vl_vivo.setSpacing(8)

        fila_vivo_sup = QHBoxLayout()
        fila_vivo_sup.setSpacing(10)
        tit_vivo = QLabel('Asistente en vivo sobre WhatsApp (Web y Desktop)')
        tit_vivo.setObjectName('section')
        fila_vivo_sup.addWidget(tit_vivo, 1)

        self.btn_vivo = QPushButton('Activar asistente')
        self.btn_vivo.setObjectName('theme_toggle')
        self.btn_vivo.setCheckable(True)
        self.btn_vivo.clicked.connect(self._alternar_vivo)
        fila_vivo_sup.addWidget(self.btn_vivo)

        self.btn_demo_vivo = boton('Probar', self._probar_vivo)
        fila_vivo_sup.addWidget(self.btn_demo_vivo)

        self.btn_portapapeles_vivo = boton('Analizar portapapeles', self._analizar_portapapeles_vivo, estilo='ghost')
        fila_vivo_sup.addWidget(self.btn_portapapeles_vivo)
        vl_vivo.addLayout(fila_vivo_sup)

        desc_vivo = QLabel(
            'Al abrir WhatsApp Web, la extensión de FraseYa muestra hasta 3 opciones de respuesta en su panel lateral '
            'para insertarlas en el chat. Nunca envía mensajes automáticamente.'
        )
        desc_vivo.setObjectName('muted')
        desc_vivo.setWordWrap(True)
        vl_vivo.addWidget(desc_vivo)

        self.estado_vivo = QLabel('Estado: Pausado (opt-in). Activa el asistente: las sugerencias salen en la extensión de WhatsApp Web.')
        self.estado_vivo.setObjectName('muted')
        self.estado_vivo.setWordWrap(True)
        vl_vivo.addWidget(self.estado_vivo)
        raiz.addWidget(tarjeta_vivo)

        divisor = QSplitter(Qt.Horizontal)

        entrada = QFrame()
        entrada.setObjectName('panel')
        el = QVBoxLayout(entrada)
        el.setContentsMargins(22, 18, 22, 18)
        el.setSpacing(12)
        t_in = QLabel('Contexto de la conversación')
        t_in.setObjectName('section')
        el.addWidget(t_in)
        info = QLabel('Pega el mensaje del cliente. Si no hay coincidencias en la biblioteca, se generará y guardará una frase propia para que la revises.')
        info.setObjectName('muted')
        info.setWordWrap(True)
        el.addWidget(info)

        self.mensaje = QTextEdit()
        self.mensaje.setAcceptRichText(False)
        self.mensaje.setPlaceholderText('Cliente: …\nAgente: …')
        self.mensaje.setMinimumHeight(140)
        el.addWidget(self.mensaje, 1)

        acciones = QHBoxLayout()
        acciones.addWidget(boton('Pegar mensaje', self.pegar))
        acciones.addWidget(boton('Limpiar', self.limpiar, estilo='ghost'))
        acciones.addStretch()
        self.consultar = boton('Preparar respuesta', self.sugerir, True)
        acciones.addWidget(self.consultar)
        el.addLayout(acciones)

        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        el.addWidget(self.aviso)
        divisor.addWidget(entrada)

        salida = QFrame()
        salida.setObjectName('panel')
        sl = QVBoxLayout(salida)
        sl.setContentsMargins(22, 18, 22, 18)
        sl.setSpacing(12)
        t_out = QLabel('Propuestas sugeridas')
        t_out.setObjectName('section')
        sl.addWidget(t_out)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        cuerpo = QWidget()
        cuerpo.setObjectName('scroll_content')
        self.resultados = QVBoxLayout(cuerpo)
        self.resultados.setContentsMargins(0, 0, 6, 0)
        self.resultados.setSpacing(12)
        self.resultados.setAlignment(Qt.AlignTop)
        scroll.setWidget(cuerpo)
        sl.addWidget(scroll, 1)
        divisor.addWidget(salida)
        divisor.setSizes([430, 520])
        raiz.addWidget(divisor, 1)

        self._mostrar_placeholder()

    def _alternar_vivo(self, activo=False):
        estado = bool(activo)
        self.btn_vivo.setText('Pausar asistente' if estado else 'Activar asistente')
        if self.al_estado is not None:
            self.al_estado(estado)
        if self._al_toggle_vivo is not None:
            self._al_toggle_vivo(estado)
        else:
            self.estado_vivo.setText(
                'Estado: Activo. Observando ventanas de WhatsApp.'
                if estado else 'Estado: Pausado (opt-in).'
            )

    def establecer_estado_vivo(self, activo, texto_estado=None):
        estado = bool(activo)
        self.btn_vivo.blockSignals(True)
        self.btn_vivo.setChecked(estado)
        self.btn_vivo.setText('Pausar asistente' if estado else 'Activar asistente')
        self.btn_vivo.blockSignals(False)
        if self.al_estado is not None:
            self.al_estado(estado)
        if texto_estado is not None:
            self.estado_vivo.setText(str(texto_estado))

    def _probar_vivo(self):
        if self._al_probar_vivo is not None:
            self._al_probar_vivo()
        else:
            self.estado_vivo.setText('Las sugerencias salen en el panel de la extensión de WhatsApp Web.')

    def _analizar_portapapeles_vivo(self):
        if self._al_analizar_portapapeles is not None:
            self._al_analizar_portapapeles()
            return
        texto = QApplication.clipboard().text()
        if not texto.strip():
            self.estado_vivo.setText('Portapapeles vacío. Copia un mensaje del cliente primero.')
            return
        if len(texto) > 4000:
            self.estado_vivo.setText('El mensaje del portapapeles supera 4.000 caracteres.')
            return
        self.mensaje.setPlainText(texto)
        self.estado_vivo.setText('Mensaje del portapapeles pegado en el contexto. Pulsa «Preparar respuesta».')

    def _limpiar_resultados(self):
        while self.resultados.count():
            item = self.resultados.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def _mostrar_placeholder(self):
        self._limpiar_resultados()
        vacio = QLabel('Las respuestas recomendadas o generadas aparecerán aquí. Podrás copiarlas directamente o abrirlas en el editor.')
        vacio.setObjectName('muted')
        vacio.setWordWrap(True)
        self.resultados.addWidget(vacio)

    def limpiar(self):
        if self.ocupada:
            return
        self.mensaje.clear()
        self.aviso.setText('')
        self._mostrar_placeholder()

    def pegar(self):
        texto = QApplication.clipboard().text()
        if len(texto) > 4000:
            self.aviso.setText('El mensaje supera 4.000 caracteres.')
            return
        self.mensaje.setPlainText(texto)
        self.aviso.setText('')

    def sugerir(self):
        if self.ocupada:
            return
        from fraseya.aplicacion.recomendaciones_ia import preparar
        texto = self.mensaje.toPlainText()
        frases = self.gestion.utilizables()
        try:
            preparar(texto, frases)
        except ValueError as e:
            self.aviso.setText(str(e))
            return
        self.ocupada = True
        self.consultar.setEnabled(False)
        self.aviso.setText('Preparando propuesta…')
        self._limpiar_resultados()
        cargando = QLabel('Consultando al asistente…')
        cargando.setObjectName('muted')
        self.resultados.addWidget(cargando)

        def consultar():
            sugerencias = self.servicio.sugerir(texto, frases) if frases else []
            return (sugerencias, None) if sugerencias else ([], self.servicio.generar(texto, frases))

        self.trabajos.ejecutar(consultar, self.terminar)

    def terminar(self, resultado, error):
        from fraseya.aplicacion.recomendaciones_ia import guardar_generada, Sugerencia
        self.ocupada = False
        self.consultar.setEnabled(True)
        self._limpiar_resultados()
        if error:
            self.aviso.setText(str(error) if isinstance(error, (ValueError, PermissionError)) else 'No se pudo consultar la IA.')
            self._mostrar_placeholder()
            return
        sugerencias, generada = resultado
        try:
            if generada:
                f = guardar_generada(self.gestion, generada)
                sugerencias = [Sugerencia(f, 'Generada y guardada como propia. Revise contenido y datos personales.')]
                if self._al_actualizar:
                    self._al_actualizar()
        except ValueError as e:
            self.aviso.setText(str(e))
            self._mostrar_placeholder()
            return
        self.aviso.setText('Revise la respuesta antes de usarla.')
        for s in sugerencias:
            tarjeta = QFrame()
            tarjeta.setObjectName('card')
            tl = QVBoxLayout(tarjeta)
            tl.setContentsMargins(16, 14, 16, 14)
            tl.setSpacing(8)
            titulo = QLabel(s.frase['titulo'])
            titulo.setObjectName('section')
            tl.addWidget(titulo)
            motivo = QLabel(s.motivo)
            motivo.setObjectName('muted')
            motivo.setWordWrap(True)
            tl.addWidget(motivo)
            vista = QTextEdit()
            vista.setReadOnly(True)
            vista.setPlainText(s.frase['contenido'])
            vista.setMinimumHeight(90)
            vista.setMaximumHeight(140)
            tl.addWidget(vista)
            fila_b = QHBoxLayout()
            fila_b.addWidget(boton('Elegir esta frase', lambda checked=False, f=s.frase: self.elegir(f), True))
            if self._al_copiar is not None:
                fila_b.addWidget(boton('Completar y copiar', lambda checked=False, f=s.frase: self._al_copiar(f['contenido'], f['titulo'])))
            fila_b.addStretch()
            tl.addLayout(fila_b)
            self.resultados.addWidget(tarjeta)

    def elegir(self, frase):
        try:
            actual = self.gestion.repo.obtener_frase(frase['id'])
            if any(actual[c] != frase[c] for c in ('origen', 'abreviatura', 'contenido')):
                raise ValueError()
        except (ValueError, KeyError, LookupError):
            self.aviso.setText('La frase cambió. Solicite nuevas recomendaciones.')
            return
        if self._al_elegir:
            self._al_elegir(actual['id'])

    def detener(self):
        if self._trabajos_propios:
            self.trabajos.detener()


class PanelEmpresa(QWidget):
    """Perfil de empresa integrado para administradores."""
    def __init__(self, cliente, *, al_volver=None, parent=None, trabajos=None):
        super().__init__(parent)
        from fraseya.aplicacion.empresa_ia import EmpresaIA, CAMPOS, ETIQUETAS
        self.servicio = EmpresaIA(cliente)
        self.trabajos = trabajos or Trabajos(self)
        self._trabajos_propios = trabajos is None
        self.ocupada = False
        self._cargado = False
        self.campos = {}
        self._contadores = {}

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(16)

        cab, _, _ = _cabecera_panel(
            'Perfil de empresa',
            'Contexto compartido con Gemini para mejorar las respuestas. No incluya claves ni datos personales.',
            al_volver=al_volver,
            texto_volver='← Volver al Asistente IA',
        )
        raiz.addLayout(cab)

        panel = QFrame()
        panel.setObjectName('panel')
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(24, 20, 24, 20)
        pl.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        contenido = QWidget()
        contenido.setObjectName('scroll_content')
        form = QVBoxLayout(contenido)
        form.setContentsMargins(0, 0, 14, 0)
        form.setSpacing(10)
        self._extra = {}
        for k, maximo in CAMPOS.items():
            if k == 'reglas':
                continue              # se editan en Asistente IA
            fila_lbl = QHBoxLayout()
            et = QLabel(ETIQUETAS[k])
            et.setObjectName('section')
            contador = QLabel(f'0 / {maximo} caracteres')
            contador.setObjectName('muted')
            contador.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            contador.setMinimumWidth(155)
            fila_lbl.addWidget(et)
            fila_lbl.addStretch()
            fila_lbl.addWidget(contador)
            form.addLayout(fila_lbl)
            e = QTextEdit()
            e.setAcceptRichText(False)
            e.setMinimumHeight(75)
            e.setMaximumHeight(120)
            e.textChanged.connect(lambda clave=k, lim=maximo: self._actualizar_contador(clave, lim))
            self.campos[k] = e
            self._contadores[k] = contador
            form.addWidget(e)
        scroll.setWidget(contenido)
        pl.addWidget(scroll, 1)

        pie = QHBoxLayout()
        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        pie.addWidget(self.aviso, 1)
        self.btn_recargar = boton('Recargar', self.recargar)
        pie.addWidget(self.btn_recargar)
        self.boton = boton('Guardar perfil', self.guardar, True)
        self.boton.setEnabled(False)
        pie.addWidget(self.boton)
        pl.addLayout(pie)
        raiz.addWidget(panel, 1)

    def _actualizar_contador(self, clave, maximo):
        largo = len(self.campos[clave].toPlainText())
        self._contadores[clave].setText(f'{largo} / {maximo} caracteres')

    def activar(self):
        if not self._cargado and not self.ocupada:
            self.recargar()

    def recargar(self):
        if self.ocupada:
            return
        self.ocupada = True
        self.boton.setEnabled(False)
        self.btn_recargar.setEnabled(False)
        self.aviso.setText('Cargando perfil de empresa…')
        self.trabajos.ejecutar(self.servicio.leer, self.cargar)

    def cargar(self, perfil, error):
        self.ocupada = False
        self.btn_recargar.setEnabled(True)
        if error:
            self.aviso.setText('No se pudo cargar el perfil. Pulsa Recargar para reintentar.')
            return
        self._cargado = True
        for k, e in self.campos.items():
            e.setPlainText(perfil.get(k, ''))
        self._extra = {k: v for k, v in perfil.items() if k not in self.campos}
        self.boton.setEnabled(True)
        self.aviso.setText('')

    def guardar(self):
        if self.ocupada:
            return
        perfil = {**self._extra, **{k: e.toPlainText() for k, e in self.campos.items()}}
        self.ocupada = True
        self.boton.setEnabled(False)
        self.btn_recargar.setEnabled(False)
        self.aviso.setText('Guardando perfil…')
        self.trabajos.ejecutar(lambda: self.servicio.guardar(perfil), self.guardado)

    def guardado(self, _, error):
        self.ocupada = False
        self.boton.setEnabled(True)
        self.btn_recargar.setEnabled(True)
        self.aviso.setText(str(error) if error else 'Perfil guardado correctamente.')

    def detener(self):
        if self._trabajos_propios:
            self.trabajos.detener()


class PanelAjustes(QWidget):
    """Configuración integrada de expansión y sincronización."""
    def __init__(self, configuracion, *, al_guardar=None, parent=None):
        super().__init__(parent)
        from fraseya.infraestructura.teclado_global import TECLAS_CONFIRMACION
        self.configuracion = configuracion
        self._al_guardar = al_guardar

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(16)

        cab, _, _ = _cabecera_panel(
            'Configuración',
            'Personaliza cómo se expanden las abreviaturas y la frecuencia de sincronización.',
        )
        raiz.addLayout(cab)

        panel = QFrame()
        panel.setObjectName('panel')
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(28, 24, 28, 24)
        pl.setSpacing(16)

        form = QFormLayout()
        form.setSpacing(14)
        form.setLabelAlignment(Qt.AlignLeft)
        self.tecla = QComboBox()
        self.tecla.addItems(list(TECLAS_CONFIRMACION))
        form.addRow(QLabel('Tecla de expansión'), self.tecla)

        self.atajo = QLineEdit()
        form.addRow(QLabel('Buscador rápido'), self.atajo)

        self.velocidad = QSpinBox()
        self.velocidad.setRange(VELOCIDAD_MIN_MS, VELOCIDAD_MAX_MS)
        form.addRow(QLabel('Velocidad de escritura (ms)'), self.velocidad)

        self.intervalo = QSpinBox()
        self.intervalo.setRange(1, 1440)
        # La sincronización con Supabase es automática (comprueba cada pocos segundos); el valor se conserva
        # solo para el modo sin Supabase y no se muestra.

        pl.addLayout(form)

        ayuda = QLabel('Atajo recomendado: ctrl+alt+espacio. Los cambios se aplican al instante sin reiniciar.')
        ayuda.setObjectName('muted')
        ayuda.setWordWrap(True)
        pl.addWidget(ayuda)

        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        pl.addWidget(self.aviso)

        acciones = QHBoxLayout()
        acciones.addWidget(boton('Restablecer valores', self.restablecer, estilo='ghost'))
        acciones.addStretch()
        acciones.addWidget(boton('Guardar ajustes', self.guardar, True))
        pl.addLayout(acciones)

        raiz.addWidget(panel)
        raiz.addStretch(1)
        self.cargar()

    def cargar(self):
        ajustes = self.configuracion.leer()
        self.tecla.setCurrentText(ajustes.tecla_confirmacion)
        self.atajo.setText(ajustes.atajo_buscador)
        self.velocidad.setValue(ajustes.velocidad_ms)
        self.intervalo.setValue(ajustes.intervalo_sincronizacion_min)
        self.aviso.setText('')

    def restablecer(self):
        from fraseya.aplicacion.configuracion import Ajustes
        base = Ajustes()
        self.tecla.setCurrentText(base.tecla_confirmacion)
        self.atajo.setText(base.atajo_buscador)
        self.velocidad.setValue(base.velocidad_ms)
        self.intervalo.setValue(base.intervalo_sincronizacion_min)
        self.aviso.setText('Valores predeterminados cargados. Pulsa "Guardar ajustes" para aplicarlos.')

    def guardar(self):
        try:
            cambios = self.configuracion.guardar({
                'tecla_confirmacion': self.tecla.currentText(),
                'atajo_buscador': self.atajo.text(),
                'velocidad_ms': self.velocidad.value(),
                'intervalo_sincronizacion_min': self.intervalo.value(),
            })
        except ValueError as e:
            self.aviso.setText(str(e))
            return False
        if self._al_guardar:
            self._al_guardar(cambios)
        self.aviso.setText('Ajustes guardados y aplicados.')
        return True


class ZonaArchivo(QFrame):
    """Recuadro donde soltar la planilla (o elegirla con el botón)."""
    def __init__(self, al_soltar):
        super().__init__()
        self.setObjectName('zona_archivo')
        self._al_soltar = al_soltar
        self.setAcceptDrops(True)
        self.resaltar(False)

    def resaltar(self, activo):
        borde, fondo = ('#2875e8', '#eff5fe') if activo else ('#cbd5e1', '#f8fafc')
        self.setStyleSheet(f'QFrame#zona_archivo{{background:{fondo}; border:2px dashed {borde}; border-radius:14px;}}')

    @staticmethod
    def _ruta(evento):
        for url in evento.mimeData().urls():
            if url.isLocalFile() and url.toLocalFile().lower().endswith('.xlsx'):
                return url.toLocalFile()
        return ''

    def dragEnterEvent(self, evento):
        if self._ruta(evento):
            self.resaltar(True)
            evento.acceptProposedAction()

    def dragLeaveEvent(self, evento):
        self.resaltar(False)

    def dropEvent(self, evento):
        self.resaltar(False)
        ruta = self._ruta(evento)
        if ruta:
            evento.acceptProposedAction()
            self._al_soltar(ruta)


class PanelImportar(QWidget):
    """Importación desde Excel en dos pasos: revisar la planilla y luego importar lo válido."""
    def __init__(self, gestion, autenticacion=None, sesion=None, *, al_importar=None, parent=None):
        super().__init__(parent)
        self.gestion = gestion
        self.autenticacion = autenticacion
        self.sesion = sesion
        self._al_importar = al_importar
        self.filas = []

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(14)

        cab, _, _ = _cabecera_panel(
            'Importar Excel',
            'Agregue muchas frases de una vez desde una planilla .xlsx. Primero se revisa; nada se guarda hasta que usted importe.',
            accion_derecha=boton('Descargar plantilla', self.descargar_plantilla, estilo='ghost'),
        )
        raiz.addLayout(cab)

        self.zona = ZonaArchivo(self.cargar)
        zl = QVBoxLayout(self.zona)
        zl.setContentsMargins(24, 18, 24, 18)
        zl.setSpacing(10)
        self.titulo_zona = QLabel('Arrastre aquí su archivo .xlsx')
        self.titulo_zona.setAlignment(Qt.AlignCenter)
        self.titulo_zona.setStyleSheet('font-size:17px; font-weight:800; background:transparent;')
        zl.addWidget(self.titulo_zona)
        fila = QHBoxLayout()
        self.ruta = QLineEdit()
        self.ruta.setPlaceholderText('…o pegue aquí la ruta completa y pulse Enter')
        self.ruta.returnPressed.connect(self.revisar)
        fila.addWidget(self.ruta, 1)
        fila.addWidget(boton('Examinar…', self.examinar))
        fila.addWidget(boton('Revisar', self.revisar))
        zl.addLayout(fila)
        columnas = QHBoxLayout()
        columnas.setSpacing(6)
        columnas.addStretch()
        nota = QLabel('Columnas, en este orden:')
        nota.setStyleSheet('font-size:11px; color:#64748b; background:transparent;')
        columnas.addWidget(nota)
        for n, nombre in enumerate(('categoría', 'título', 'abreviatura', 'contenido'), 1):
            chip = QLabel(f'{n} · {nombre}')
            chip.setStyleSheet('font-size:11px; font-weight:700; color:#1d4fb0; background:#e8f0fe; border-radius:10px; padding:3px 10px;')
            columnas.addWidget(chip)
        limites = QLabel('Máximo 10 MB y 10.000 filas, sin fórmulas.')
        limites.setStyleSheet('font-size:11px; color:#64748b; background:transparent;')
        columnas.addWidget(limites)
        columnas.addStretch()
        zl.addLayout(columnas)
        raiz.addWidget(self.zona)

        res = QFrame()
        res.setObjectName('panel')
        rl = QVBoxLayout(res)
        rl.setContentsMargins(20, 16, 20, 16)
        rl.setSpacing(10)
        cab_res = QHBoxLayout()
        self.resumen = QLabel('Elija un archivo para ver aquí su contenido antes de importarlo.')
        self.resumen.setObjectName('section')
        self.resumen.setWordWrap(True)
        cab_res.addWidget(self.resumen, 1)
        self.solo_errores = QCheckBox('Ver solo errores')
        self.solo_errores.toggled.connect(self._pintar_tabla)
        self.solo_errores.hide()
        cab_res.addWidget(self.solo_errores)
        rl.addLayout(cab_res)
        self.tabla = QTableWidget(0, 6)
        self.tabla.setHorizontalHeaderLabels(['Fila', 'Categoría', 'Título', 'Abreviatura', 'Contenido', 'Estado'])
        self.tabla.verticalHeader().hide()
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabla.setShowGrid(False)
        self.tabla.setStyleSheet(
            'QTableWidget{background:#ffffff; border:1px solid #e2e8f0; border-radius:10px; color:#0f172a;}'
            'QTableWidget::item{padding:6px 8px; border-bottom:1px solid #eef1f6;}'
            'QTableWidget::item:selected{background:#eef4ff; color:#0f172a;}'
            'QHeaderView::section{background:#f8fafc; color:#64748b; font-size:11px; font-weight:700;'
            ' border:0; border-bottom:1px solid #e2e8f0; padding:8px;}')
        self.tabla.verticalHeader().setDefaultSectionSize(38)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for col, ancho in ((0, 50), (1, 130), (2, 190), (3, 120), (5, 300)):
            self.tabla.setColumnWidth(col, ancho)
        cabecera.setSectionResizeMode(4, QHeaderView.Stretch)
        rl.addWidget(self.tabla, 1)
        acciones = QHBoxLayout()
        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        acciones.addWidget(self.aviso, 1)
        self.btn_cancelar = boton('Elegir otro', self.limpiar, estilo='ghost')
        self.btn_cancelar.hide()
        acciones.addWidget(self.btn_cancelar)
        self.btn_importar = boton('Importar frases', self.ejecutar, True)
        self.btn_importar.setEnabled(False)
        acciones.addWidget(self.btn_importar)
        rl.addLayout(acciones)
        raiz.addWidget(res, 1)
        self.ruta.textEdited.connect(self._descartar_revision)

    def _puede_crear_categorias(self):
        return self.autenticacion is not None and getattr(self.sesion, 'rol', None) == 'administrador'

    def examinar(self):
        ruta, _ = QFileDialog.getOpenFileName(self, 'Seleccionar archivo Excel', '', 'Excel (*.xlsx)')
        if ruta:
            self.cargar(ruta)

    def cargar(self, ruta):
        self.ruta.setText(ruta)
        self.revisar()

    def revisar(self):
        from fraseya.aplicacion.importacion_excel import analizar_excel, limpiar_ruta
        ruta = limpiar_ruta(self.ruta.text())
        self._descartar_revision()
        if not ruta:
            self.aviso.setText('Selecciona primero un archivo .xlsx.')
            return
        try:
            self.filas = analizar_excel(ruta, self.gestion, self._puede_crear_categorias())
        except SyntaxError:
            self.resumen.setText('No se pudo leer el archivo.')
            self.aviso.setText('El archivo Excel no es válido.')
            return
        except (ValueError, PermissionError, OSError) as e:
            self.resumen.setText('No se pudo leer el archivo.')
            self.aviso.setText(str(e))
            return
        validas = sum(1 for f in self.filas if not f.error)
        errores = len(self.filas) - validas
        nuevas = len({f.categoria.casefold() for f in self.filas if not f.error and f.categoria_nueva})
        if not self.filas:
            self.resumen.setText('La planilla no tiene frases debajo de los encabezados.')
        else:
            partes = [f'{validas} lista' + ('' if validas == 1 else 's'), f'{errores} con error' + ('' if errores == 1 else 'es')]
            if nuevas:
                partes.append(f'{nuevas} categoría' + ('' if nuevas == 1 else 's') + ' nueva' + ('' if nuevas == 1 else 's'))
            self.resumen.setText(' · '.join(partes))
        self.titulo_zona.setText(ruta.replace('\\', '/').rsplit('/', 1)[-1])
        self.solo_errores.setVisible(errores > 0)
        self.btn_cancelar.show()
        self.btn_importar.setEnabled(validas > 0)
        self.btn_importar.setText(f'Importar {validas} frase' + ('' if validas == 1 else 's') if validas else 'Importar frases')
        self._pintar_tabla()

    def _pintar_tabla(self, *_):
        visibles = [f for f in self.filas if f.error or not self.solo_errores.isChecked()]
        visibles = visibles[:500]
        self.tabla.setRowCount(len(visibles))
        for r, f in enumerate(visibles):
            estado = f.error or ('Lista · categoría nueva' if f.categoria_nueva else 'Lista')
            valores = (str(f.numero), f.categoria, f.titulo, f.abreviatura, f.contenido.replace('\n', ' '), estado)
            for c, valor in enumerate(valores):
                celda = QTableWidgetItem(valor)
                if c == 5:
                    celda.setForeground(QColor('#b91c1c' if f.error else '#15803d'))
                self.tabla.setItem(r, c, celda)

    def _descartar_revision(self, *_):
        self.filas = []
        self.tabla.setRowCount(0)
        self.solo_errores.setChecked(False)
        self.solo_errores.hide()
        self.btn_cancelar.hide()
        self.btn_importar.setEnabled(False)
        self.btn_importar.setText('Importar frases')
        self.titulo_zona.setText('Arrastre aquí su archivo .xlsx')
        self.resumen.setText('Elija un archivo para ver aquí su contenido antes de importarlo.')
        self.aviso.setText('')

    def limpiar(self):
        self.ruta.clear()
        self._descartar_revision()

    def ejecutar(self):
        from fraseya.aplicacion.importacion_excel import importar_excel
        ruta = self.ruta.text().strip()
        if not ruta:
            self.aviso.setText('Selecciona primero un archivo .xlsx.')
            return
        try:
            resultado = importar_excel(ruta, self.gestion, self.autenticacion, self.sesion)
        except (ValueError, PermissionError, OSError) as e:
            self.aviso.setText(str(e))
            return
        self.btn_importar.setEnabled(False)
        self.btn_importar.setText('Importar frases')
        self.btn_cancelar.show()
        n = resultado.importadas
        self.resumen.setText(f'Importadas: {n} · Rechazadas: {len(resultado.rechazadas)}')
        en_revision = n and self.gestion.estado_inicial() == 'pendiente'
        self.aviso.setText('Importación finalizada. Las frases quedan en revisión hasta que un administrador las apruebe.'
                           if en_revision else 'Importación finalizada. Ya están en Mis frases.')
        rechazadas = dict(resultado.rechazadas)
        for f in self.filas:
            f.error = rechazadas.get(f.numero, '')
        self._pintar_tabla()
        for r in range(self.tabla.rowCount()):
            if int(self.tabla.item(r, 0).text()) not in rechazadas:
                self.tabla.item(r, 5).setText('Importada')
        if self._al_importar:
            self._al_importar()

    def descargar_plantilla(self):
        from fraseya.aplicacion.importacion_excel import crear_plantilla
        ruta, _ = QFileDialog.getSaveFileName(self, 'Guardar plantilla', 'plantilla_frases.xlsx', 'Excel (*.xlsx)')
        if not ruta:
            return
        if not ruta.lower().endswith('.xlsx'):
            ruta += '.xlsx'
        try:
            crear_plantilla(ruta)
        except OSError as e:
            self.aviso.setText(str(e))
            return
        self.aviso.setText('Plantilla guardada. Reemplace los ejemplos por sus frases.')


class PanelCategorias(QWidget):
    """Gestión de categorías para administradores integrada con paleta visual de colores."""
    def __init__(self, gestion, autenticacion, sesion, *, al_cambiar=None, parent=None):
        super().__init__(parent)
        self.gestion = gestion
        self.autenticacion = autenticacion
        self.sesion = sesion
        self._al_cambiar = al_cambiar
        self._actual = None

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(16)

        cab, _, _ = _cabecera_panel(
            'Gestionar categorías',
            'Organice sus frases con nombre y color. Solo se pueden eliminar categorías vacías.',
            accion_derecha=boton('Nueva categoría', self.nueva, True),
        )
        raiz.addLayout(cab)

        divisor = QSplitter(Qt.Horizontal)
        divisor.setHandleWidth(16)
        divisor.setStyleSheet('QSplitter::handle{background:transparent;}')

        izq = QFrame()
        izq.setObjectName('panel')
        il = QVBoxLayout(izq)
        il.setContentsMargins(0, 14, 0, 8)
        il.setSpacing(8)
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText('Buscar categoría…')
        self.busqueda.textChanged.connect(lambda _t: self.recargar(self._actual['id'] if self._actual else None))
        caja_busqueda = QHBoxLayout()
        caja_busqueda.setContentsMargins(14, 0, 14, 0)
        caja_busqueda.addWidget(self.busqueda)
        il.addLayout(caja_busqueda)
        self.lista = QListWidget()
        self.lista.currentItemChanged.connect(self._seleccionar)
        self.lista.setStyleSheet('QListWidget::item{padding:0; margin:0; border-bottom:1px solid #eef1f6;}')
        il.addWidget(self.lista)
        divisor.addWidget(izq)

        der = QFrame()
        der.setObjectName('panel')
        dl = QVBoxLayout(der)
        dl.setContentsMargins(24, 22, 24, 22)
        dl.setSpacing(12)

        cab_edicion = QHBoxLayout()
        cab_edicion.setSpacing(12)
        self.avatar = _QtLabel('')
        self.avatar.setTextFormat(Qt.PlainText)
        self.avatar.setFixedSize(44, 44)
        self.avatar.setAlignment(Qt.AlignCenter)
        cab_edicion.addWidget(self.avatar)
        titulos_edicion = QVBoxLayout()
        titulos_edicion.setSpacing(0)
        self.titulo_modo = QLabel('Editar categoría')
        self.titulo_modo.setStyleSheet('font-size:20px; font-weight:800; background:transparent;')
        titulos_edicion.addWidget(self.titulo_modo)
        self.subtitulo_modo = QLabel('')
        self.subtitulo_modo.setObjectName('muted')
        titulos_edicion.addWidget(self.subtitulo_modo)
        cab_edicion.addLayout(titulos_edicion, 1)
        self.chip = _QtLabel('')
        self.chip.setTextFormat(Qt.PlainText)
        cab_edicion.addWidget(self.chip, 0, Qt.AlignVCenter)
        dl.addLayout(cab_edicion)
        dl.addSpacing(14)

        etiqueta_nombre = QLabel('NOMBRE')
        etiqueta_nombre.setObjectName('muted')
        dl.addWidget(etiqueta_nombre)
        self.nombre = QLineEdit()
        self.nombre.setPlaceholderText('Ej. Soporte técnico')
        self.nombre.textChanged.connect(self._actualizar_muestra)
        dl.addWidget(self.nombre)

        dl.addSpacing(12)
        etiqueta_color = QLabel('COLOR')
        etiqueta_color.setObjectName('muted')
        dl.addWidget(etiqueta_color)
        fila_paleta = QHBoxLayout()
        fila_paleta.setSpacing(8)
        self._botones_color = {}
        for codigo in PALETA_CATEGORIAS:
            b = QPushButton('')
            b.setToolTip(codigo)
            b.setFixedSize(32, 32)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda checked=False, c=codigo: self.color.setText(c))
            self._botones_color[codigo.upper()] = b
            fila_paleta.addWidget(b)
        fila_paleta.addStretch()
        dl.addLayout(fila_paleta)

        dl.addSpacing(6)
        fila_color = QHBoxLayout()
        fila_color.setSpacing(12)
        etiqueta_codigo = QLabel('Código')
        etiqueta_codigo.setObjectName('muted')
        fila_color.addWidget(etiqueta_codigo)
        self.color = QLineEdit('#2875E8')
        self.color.setFixedWidth(140)
        self.color.setPlaceholderText('#RRGGBB')
        self.color.textChanged.connect(self._actualizar_muestra)
        fila_color.addWidget(self.color)
        fila_color.addStretch()
        dl.addLayout(fila_color)

        self.confirmacion = QFrame()
        self.confirmacion.setObjectName('inline_confirm')
        cl = QHBoxLayout(self.confirmacion)
        cl.setContentsMargins(14, 10, 14, 10)
        self.txt_confirmacion = QLabel('')
        self.txt_confirmacion.setWordWrap(True)
        cl.addWidget(self.txt_confirmacion, 1)
        cl.addWidget(boton('Confirmar eliminación', self._confirmar_eliminar, estilo='danger'))
        cl.addWidget(boton('Cancelar', self._ocultar_confirmacion, estilo='ghost'))
        self.confirmacion.hide()
        dl.addWidget(self.confirmacion)

        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        dl.addWidget(self.aviso)

        dl.addStretch()
        acciones = QHBoxLayout()
        self.btn_eliminar = boton('Eliminar', self._pedir_eliminar, estilo='danger')
        acciones.addWidget(self.btn_eliminar)
        self.nota_eliminar = QLabel('')
        self.nota_eliminar.setObjectName('muted')
        acciones.addWidget(self.nota_eliminar)
        acciones.addStretch()
        self.btn_descartar = boton('Descartar', self._descartar, estilo='ghost')
        acciones.addWidget(self.btn_descartar)
        self.btn_guardar = boton('Guardar cambios', self.guardar, True)
        acciones.addWidget(self.btn_guardar)
        dl.addLayout(acciones)

        divisor.addWidget(der)
        divisor.setSizes([380, 620])
        raiz.addWidget(divisor, 1)
        self.recargar()

    def _color_valido(self):
        col = QColor(self.color.text().strip())
        return col if col.isValid() else None

    def _actualizar_muestra(self, *_):
        """Avatar, chip y paleta siguen en vivo el nombre y el color escritos."""
        col = self._color_valido()
        if col is None:
            return
        codigo = col.name()
        nombre = self.nombre.text().strip() or 'Categoría'
        self.avatar.setText(nombre[:1].upper())
        self.avatar.setStyleSheet(f'background:{codigo}; color:#ffffff; border-radius:22px; font-size:18px; font-weight:800;')
        self.chip.setText(nombre)
        self.chip.setStyleSheet(
            f'background:rgba({col.red()},{col.green()},{col.blue()},0.14); color:{codigo};'
            f' border:1px solid rgba({col.red()},{col.green()},{col.blue()},0.45); border-radius:12px;'
            ' padding:3px 12px; font-size:11px; font-weight:700;')
        for clave, b in self._botones_color.items():
            borde = '#0f172a' if clave == codigo.upper() else 'transparent'
            b.setStyleSheet(f'QPushButton {{background:{clave}; border:3px solid {borde}; border-radius:16px;}}')

    def _contar_frases(self, categoria_id):
        try:
            return len(self.gestion.repo.listar_frases(categoria_id=categoria_id))
        except Exception:
            return 0

    def recargar(self, seleccionar_id=None):
        self._ocultar_confirmacion()
        filtro = self.busqueda.text().strip().casefold()
        self.lista.blockSignals(True)
        self.lista.clear()
        elegida = None
        for c in self.gestion.categorias_propias():
            if filtro and filtro not in c['nombre'].casefold():
                continue
            item = QListWidgetItem()
            item.setData(Qt.UserRole, c)
            item.setSizeHint(QSize(0, 56))
            self.lista.addItem(item)
            self.lista.setItemWidget(item, self._fila(c))
            if seleccionar_id is not None and c['id'] == seleccionar_id:
                elegida = item
        self.lista.blockSignals(False)
        if elegida is not None:
            self.lista.setCurrentItem(elegida)
            self._seleccionar(elegida)
        elif self.lista.count():
            self.lista.setCurrentRow(0)
            self._seleccionar(self.lista.item(0))
        else:
            self.nueva()

    def _fila(self, c):
        fila = QWidget()
        fila.setAttribute(Qt.WA_TransparentForMouseEvents)
        fila.setStyleSheet('background:transparent;')
        h = QHBoxLayout(fila)
        h.setContentsMargins(14, 6, 14, 6)
        h.setSpacing(12)
        avatar = _QtLabel(c['nombre'][:1].upper())
        avatar.setTextFormat(Qt.PlainText)
        avatar.setFixedSize(34, 34)
        avatar.setAlignment(Qt.AlignCenter)
        avatar.setStyleSheet(f"background:{c['color']}; color:#ffffff; border-radius:17px; font-size:13px; font-weight:800;")
        h.addWidget(avatar)
        col = QVBoxLayout()
        col.setSpacing(0)
        nombre = QLabel(c['nombre'])
        nombre.setStyleSheet('font-size:13px; font-weight:700; background:transparent;')
        n = self._contar_frases(c['id'])
        cuenta = QLabel(f'{n} frase' + ('' if n == 1 else 's'))
        cuenta.setObjectName('muted')
        cuenta.setStyleSheet('background:transparent;')
        col.addWidget(nombre)
        col.addWidget(cuenta)
        h.addLayout(col, 1)
        return fila

    def _descartar(self):
        item = self.lista.currentItem()
        if item is not None:
            self._seleccionar(item)
        else:
            self.nueva()

    def _seleccionar(self, item, *_):
        if item is None:
            return
        self._ocultar_confirmacion()
        self._actual = item.data(Qt.UserRole)
        self.titulo_modo.setText(self._actual['nombre'])
        n = self._contar_frases(self._actual['id'])
        self.subtitulo_modo.setText(f'Categoría propia · {n} frase' + ('' if n == 1 else 's'))
        self.nombre.setText(self._actual['nombre'])
        self.color.setText(self._actual['color'])
        self.btn_guardar.setText('Guardar cambios')
        self.btn_eliminar.setEnabled(True)
        self.nota_eliminar.setText('Solo se puede eliminar si no tiene frases.' if n else '')
        self.aviso.setText('')
        self._actualizar_muestra()

    def nueva(self):
        self._ocultar_confirmacion()
        self._actual = None
        self.lista.clearSelection()
        self.titulo_modo.setText('Nueva categoría')
        self.subtitulo_modo.setText('Elija un nombre y un color')
        self.nombre.clear()
        self.color.setText('#2875E8')
        self.btn_guardar.setText('Crear categoría')
        self.btn_eliminar.setEnabled(False)
        self.nota_eliminar.setText('')
        self.aviso.setText('')
        self._actualizar_muestra()
        self.nombre.setFocus()

    def guardar(self):
        self._ocultar_confirmacion()
        try:
            if self._actual is None:
                nuevo_id = self.gestion.crear_categoria(self.nombre.text(), self.autenticacion, self.sesion, self.color.text())
                self.aviso.setText('Categoría creada.')
                self.recargar(seleccionar_id=nuevo_id)
            else:
                ident = self._actual['id']
                self.gestion.editar_categoria(ident, self.nombre.text(), self.color.text(), self.autenticacion, self.sesion)
                self.aviso.setText('Categoría actualizada.')
                self.recargar(seleccionar_id=ident)
        except (ValueError, PermissionError) as e:
            self.aviso.setText(str(e))
            return
        if self._al_cambiar:
            self._al_cambiar()

    def _pedir_eliminar(self):
        if not self._actual:
            return
        self.txt_confirmacion.setText(f'¿Eliminar la categoría «{self._actual["nombre"]}»? Solo se eliminará si no tiene frases.')
        self.confirmacion.show()

    def _ocultar_confirmacion(self):
        self.confirmacion.hide()

    def _confirmar_eliminar(self):
        if not self._actual:
            return
        try:
            self.gestion.editar_categoria(self._actual['id'], self._actual['nombre'], self._actual['color'], self.autenticacion, self.sesion, eliminar=True)
        except (ValueError, PermissionError) as e:
            self._ocultar_confirmacion()
            self.aviso.setText(str(e))
            return
        self.aviso.setText('Categoría eliminada.')
        self.recargar()
        if self._al_cambiar:
            self._al_cambiar()


class FormularioVariablesQt:
    """Constructor reutilizable de campos y vista previa en vivo para variables de una frase."""

    def __init__(self, scroll: QScrollArea, preview: QTextEdit, *, al_confirmar=None):
        self._scroll = scroll
        self._preview = preview
        self._al_confirmar = al_confirmar
        self.contenido = ''
        self.nombres = []
        self.entradas = {}

    def cargar(self, contenido, nombres=None, iniciales=None):
        self.contenido = contenido
        self.nombres = list(nombres) if nombres is not None else detectar(contenido)
        valores_ini = iniciales if iniciales is not None else valores_iniciales(self.nombres)
        cuerpo = QWidget()
        cuerpo.setObjectName('scroll_content')
        form = QFormLayout(cuerpo)
        form.setContentsMargins(0, 0, 8, 0)
        form.setSpacing(12)
        self.entradas = {}
        primera = None
        for n in self.nombres:
            entrada = QLineEdit(valores_ini.get(n, ''))
            entrada.textChanged.connect(self.actualizar_preview)
            if self._al_confirmar is not None:
                entrada.returnPressed.connect(self._al_confirmar)
            self.entradas[n] = entrada
            form.addRow(QLabel(n.replace('_', ' ').capitalize()), entrada)
            if primera is None:
                primera = entrada
        self._scroll.setWidget(cuerpo)
        self.actualizar_preview()
        if primera is not None:
            primera.setFocus()

    def valores_crudos(self):
        return {n: e.text() for n, e in self.entradas.items()}

    def valores_limpios(self):
        return {n: e.text().strip() for n, e in self.entradas.items()}

    def campos_faltantes(self):
        return faltantes(self.nombres, self.valores_limpios())

    def actualizar_preview(self):
        valores = self.valores_crudos()
        self._preview.setPlainText(sustituir(self.contenido, valores))
        foco = self._scroll.focusWidget()
        for n, e in self.entradas.items():
            if e is foco:
                cursor = self._preview.document().find(e.text() or '{' + n + '}')
                if not cursor.isNull():
                    self._preview.setTextCursor(cursor)
                break


class PanelVariables(QWidget):
    """Panel integrado para completar variables de una frase y copiar la respuesta."""
    def __init__(self, *, al_copiar=None, al_cancelar=None, parent=None):
        super().__init__(parent)
        self._al_copiar = al_copiar
        self._al_cancelar = al_cancelar

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(16)

        cab, self.titulo, self.subtitulo = _cabecera_panel(
            'Completar campos',
            'Completa las variables de la frase y revisa la vista previa antes de copiarla.',
            al_volver=al_cancelar,
        )
        raiz.addLayout(cab)

        divisor = QSplitter(Qt.Horizontal)

        izq = QFrame()
        izq.setObjectName('panel')
        il = QVBoxLayout(izq)
        il.setContentsMargins(22, 20, 22, 20)
        il.setSpacing(12)
        t_campos = QLabel('Valores a completar')
        t_campos.setObjectName('section')
        il.addWidget(t_campos)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        il.addWidget(self._scroll, 1)

        self.aviso = QLabel('')
        self.aviso.setObjectName('muted')
        self.aviso.setWordWrap(True)
        il.addWidget(self.aviso)

        acciones = QHBoxLayout()
        acciones.addWidget(boton('Cancelar', self._cancelar, estilo='ghost'))
        acciones.addStretch()
        acciones.addWidget(boton('Copiar respuesta', self.confirmar, True))
        il.addLayout(acciones)
        divisor.addWidget(izq)

        der = QFrame()
        der.setObjectName('panel')
        dl = QVBoxLayout(der)
        dl.setContentsMargins(22, 20, 22, 20)
        dl.setSpacing(12)
        t_prev = QLabel('Vista previa de la respuesta')
        t_prev.setObjectName('section')
        dl.addWidget(t_prev)
        self.preview = QTextEdit()
        self.preview.setObjectName('preview')
        self.preview.setReadOnly(True)
        dl.addWidget(self.preview, 1)
        divisor.addWidget(der)
        divisor.setSizes([430, 520])
        raiz.addWidget(divisor, 1)

        self._formulario = FormularioVariablesQt(self._scroll, self.preview, al_confirmar=self.confirmar)

    @property
    def entradas(self):
        return self._formulario.entradas

    def cargar(self, contenido, titulo=''):
        self.subtitulo.setText(f'Frase: {titulo}' if titulo else 'Completa las variables y revisa la vista previa.')
        self.aviso.setText('')
        self._formulario.cargar(contenido)

    def confirmar(self):
        if self._formulario.campos_faltantes():
            self.aviso.setText('Complete todos los campos antes de copiar.')
            return False
        texto = sustituir(self._formulario.contenido, self._formulario.valores_limpios())
        QApplication.clipboard().setText(texto)
        if self._al_copiar:
            self._al_copiar(texto)
        return True

    def _cancelar(self):
        if self._al_cancelar:
            self._al_cancelar()
