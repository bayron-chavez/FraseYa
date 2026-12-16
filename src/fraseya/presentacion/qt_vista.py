"""Interfaz nativa Qt unificada: todas las secciones viven dentro de la misma ventana."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QKeySequence, QShortcut, QFontDatabase
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QTextEdit, QComboBox, QListWidget, QListWidgetItem,
    QFrame, QScrollArea, QLayout, QSizePolicy, QStackedWidget,
)
from fraseya.aplicacion.buscador import buscar as buscar_frases
from fraseya.aplicacion.configuracion import Configuracion, TEMA_PREDETERMINADO
from fraseya.aplicacion.resolver_variables import detectar, sustituir
from fraseya.dominio.reglas import VARIABLES_OFICIALES
from . import qt_desplegables, qt_lateral
from .qt_scroll import DesplazamientoSuave
from .qt_ficha import BurbujaChat, FichaFrase, VALORES_EJEMPLO, tarjeta
from .qt_moderacion import PanelModeracion
from .qt_cuentas import PanelCuentas
from .qt_favoritas import PanelFavoritas
from .qt_interacciones import PanelInteracciones
from .qt_asistente import PanelAsistente
from .qt_extension import DialogoExtension, extension_instalada
from .qt_catalogo import PanelCatalogo
from .qt_catalogo_admin import PanelCatalogoAdmin
from .qt_transiciones import aparecer
from .identidad import recurso
from .qt_frases import (
    ESTADOS_ATENCION, ColumnaFiltros, DelegadoFrase, DeseleccionarAlHacerClic, barra_acciones, EstadoEditor, PieEstado, marcar_favorita, poner_icono,
)
from .qt_paneles import (
    boton, EtiquetaSegura, EtiquetaSegura as QLabel, Trabajos,
    PanelIA, PanelEmpresa, PanelAjustes, PanelImportar, PanelCategorias,
    PanelVariables,
)
from .qt_temas import ESTILO, ESTILO_OSCURO, hoja_estilo, paleta

# «Importar Excel» está bloqueada por ahora: el botón se ve en el menú pero no se puede abrir.
# Poner en True para habilitarla de nuevo.
IMPORTACION_EXCEL_HABILITADA = False


class VentanaQt(QMainWindow):
    def __init__(self, gestion, demostracion=False, autenticacion=None, sesion=None):
        super().__init__()
        qt_desplegables.activar()
        for archivo in ('verdana.ttf', 'verdanab.ttf'):
            fuente = Path('C:/Windows/Fonts') / archivo
            if fuente.exists():
                QFontDatabase.addApplicationFont(str(fuente))
        self.gestion = gestion
        self.demostracion = demostracion
        self.seleccion = None
        self.nav_moderacion = None
        self.nav_cuentas = None
        self._insignia_moderacion = None
        self._insignia_cuentas = None
        self.panel_cuentas = None
        self._modo_nueva = False
        self._previa = None
        self.autenticacion, self.sesion = autenticacion, sesion
        self.al_cambiar = None
        self.al_configurar = None
        self.al_toggle_vivo = None
        self.al_probar_vivo = None
        self.al_analizar_portapapeles = None
        self.al_sincronizar = None
        self.al_salir = None
        self._cerrando = False
        self.solicito_cerrar_sesion = False
        self._ia = None
        self._controlador_vivo_demo = None
        self.favoritas = False
        self.cargando = False
        self._pagina_actual = 'frases'
        self._origen_variables = 'frases'
        self._var_pendiente = None
        self._nav_botones = {}
        self._paginas = {}
        self.tema_actual = TEMA_PREDETERMINADO

        self.setWindowTitle('FraseYa · Interfaz Qt' + (' · Demostración' if demostracion else ''))
        self.resize(1200, 820)
        self.setMinimumSize(1060, 720)
        self.setWindowIcon(QIcon(str(recurso('fraseya.ico'))))

        self.trabajos = Trabajos(self)
        online = bool(sesion and sesion.token != 'offline')
        es_admin = bool(online and sesion.rol == 'administrador')

        central = QWidget()
        self.setCentralWidget(central)
        base = QHBoxLayout(central)
        base.setContentsMargins(0, 0, 0, 0)
        base.setSpacing(0)

        # Barra lateral
        lateral = QFrame()
        lateral.setObjectName('lateral')
        lateral.setFixedWidth(qt_lateral.ANCHO - 2)
        nav = QVBoxLayout(lateral)
        nav.setContentsMargins(14, 18, 14, 14)
        nav.setSpacing(2)
        nav.addLayout(qt_lateral.marca())
        nav.addSpacing(10)

        def grupo(texto):
            nav.addSpacing(14)
            nav.addWidget(qt_lateral.etiqueta(texto, 'lateral_grupo'))

        grupo('BIBLIOTECA')
        self.nav_frases = self._agregar_nav(nav, 'frases', 'Mis frases', lambda: self.cambiar_vista(False))
        # Avisa al usuario de frases propias a las que un administrador pidió cambios o rechazó.
        self._insignia_frases = QLabel('', self.nav_frases)
        self._insignia_frases.setStyleSheet('background:#f59e0b; color:#ffffff; border-radius:11px;'
                                            ' font-size:11px; font-weight:800; padding:0;')
        self._insignia_frases.setAlignment(Qt.AlignCenter)
        self._insignia_frases.setFixedHeight(22)
        self._insignia_frases.hide()
        self.nav_favoritas = self._agregar_nav(nav, 'favoritas', 'Favoritas', lambda: self.cambiar_vista(True))

        if not demostracion:
            grupo('HERRAMIENTAS')
            self.nav_ia = self._agregar_nav(nav, 'ia', 'Asistente IA', self.abrir_ia)
            self.nav_ia.setEnabled(online)
            self.nav_importar = self._agregar_nav(nav, 'importar', 'Importar Excel', self.importar_excel)
            if not IMPORTACION_EXCEL_HABILITADA:
                # Visible pero bloqueada: se deja ver en el menú sin poder abrirla.
                self.nav_importar.setEnabled(False)
                self.nav_importar.setToolTip('Función no disponible por ahora.')

            if es_admin:
                grupo('ADMINISTRACIÓN')
                self.nav_catalogo = self._agregar_nav(nav, 'publicar', 'Catálogo compartido', self.catalogo)
                self.nav_categorias = self._agregar_nav(nav, 'categorias', 'Categorías', self.categorias_admin)
                self.nav_moderacion = self._agregar_nav(nav, 'moderacion', 'Moderación', self.moderacion)
                self.nav_interacciones = self._agregar_nav(nav, 'interacciones', 'Interacciones', self.interacciones)
                self._insignia_moderacion = QLabel('', self.nav_moderacion)
                self._insignia_moderacion.setStyleSheet('background:#e8f0fe; color:#1d4fb0; border-radius:11px;'
                                                        ' font-size:11px; font-weight:800; padding:0;')
                self._insignia_moderacion.setAlignment(Qt.AlignCenter)
                self._insignia_moderacion.setFixedHeight(22)
                self._insignia_moderacion.hide()
                self.nav_cuentas = self._agregar_nav(nav, 'cuentas', 'Cuentas', self.cuentas)
                self._insignia_cuentas = QLabel('', self.nav_cuentas)
                self._insignia_cuentas.setStyleSheet(self._insignia_moderacion.styleSheet())
                self._insignia_cuentas.setAlignment(Qt.AlignCenter)
                self._insignia_cuentas.setFixedHeight(22)
                self._insignia_cuentas.hide()

        nav.addStretch()
        if demostracion:
            nav.addWidget(qt_lateral.etiqueta('Demostración · datos temporales', 'lateral_tenue'))
        else:
            self.nav_configuracion = self._agregar_nav(nav, 'configuracion', 'Configuración', self.ajustes)
            self.sincronizacion = qt_lateral.TarjetaSync(self.sincronizar)
            nav.addSpacing(6)
            nav.addWidget(self.sincronizacion)
            self._aviso_registro = qt_lateral.etiqueta('● Sus conversaciones de WhatsApp Web se registran y un administrador puede verlas.', 'lateral_tenue')
            self._aviso_registro.setTextFormat(Qt.PlainText)
            self._aviso_registro.setWordWrap(True)
            self._aviso_registro.hide()
            nav.addSpacing(6)
            nav.addWidget(self._aviso_registro)
            if sesion:
                nav.addSpacing(8)
                nav.addWidget(qt_lateral.separador())
                nav.addSpacing(8)
                nav.addLayout(qt_lateral.perfil(sesion.usuario, sesion.rol, self.cerrar_sesion))

        desplazamiento = QScrollArea()
        desplazamiento.setWidgetResizable(True)
        desplazamiento.setFrameShape(QFrame.NoFrame)
        desplazamiento.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        desplazamiento.setFixedWidth(qt_lateral.ANCHO)
        desplazamiento.setWidget(lateral)
        base.addWidget(desplazamiento)

        # Área principal unificada con banner de avisos + stack de vistas
        area = QWidget()
        cuerpo = QVBoxLayout(area)
        cuerpo.setContentsMargins(32, 36, 32, 18)   # deja libre la barra de título integrada
        cuerpo.setSpacing(14)

        self.banner = QFrame()
        self.banner.setObjectName('banner_info')
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(16, 10, 12, 10)
        self._banner_texto = QLabel('')
        self._banner_texto.setWordWrap(True)
        bl.addWidget(self._banner_texto, 1)
        cerrar_banner = boton('Cerrar', self.ocultar_aviso, estilo='ghost')
        cerrar_banner.setFixedHeight(30)
        bl.addWidget(cerrar_banner)
        self.banner.hide()
        cuerpo.addWidget(self.banner)

        self.paginas = QStackedWidget()
        cuerpo.addWidget(self.paginas, 1)

        self.estado = PieEstado()
        cuerpo.addWidget(self.estado)
        base.addWidget(area, 1)

        # Página 1: Mis frases / Favoritas
        self._registrar_pagina('frases', self._crear_pagina_frases())

        self.panel_favoritas = PanelFavoritas(
            self.gestion, al_copiar=self._copiar_favorita, al_quitar=self._quitar_favorita,
            al_abrir=self._abrir_favorita, al_ir_a_frases=lambda: self.cambiar_vista(False),
            al_ordenar=self.frases_cambiaron, parent=self)
        self._registrar_pagina('favoritas', self.panel_favoritas)

        # Página 2: Completar variables y copiar
        self.panel_variables = PanelVariables(
            al_copiar=self._variables_copiadas,
            al_cancelar=self._volver_de_variables,
            parent=self,
        )
        self._registrar_pagina('variables', self.panel_variables)

        # Páginas integradas del programa completo
        self.panel_ia = None
        self.panel_asistente = None
        self.panel_empresa = None
        self.extension_conectada = None
        self.panel_ajustes = None
        self.panel_importar = None
        self.panel_categorias = None
        self.panel_catalogo = None
        self.panel_moderacion = None
        self.panel_interacciones = None
        self.panel_catalogo_admin = None

        if not demostracion:
            self.panel_ajustes = PanelAjustes(
                Configuracion(self.gestion.repo),
                al_guardar=self._ajustes_guardados,
                parent=self,
            )
            self._registrar_pagina('configuracion', self.panel_ajustes)

            self.panel_importar = PanelImportar(
                self.gestion, self.autenticacion, self.sesion,
                al_importar=self._despues_de_importar,
                parent=self,
            )
            self._registrar_pagina('importar', self.panel_importar)

            if online and self.autenticacion is not None:
                self.panel_ia = PanelIA(
                    self.gestion, self.autenticacion.cliente, es_admin,
                    al_elegir=self._elegir_desde_ia,
                    al_actualizar=self._actualizar_biblioteca,
                    al_abrir_empresa=self.abrir_empresa if es_admin else None,
                    al_copiar=lambda txt, tit: self._iniciar_copia(txt, tit, origen='ia'),
                    al_toggle_vivo=self._manejar_toggle_vivo,
                    al_probar_vivo=self._manejar_probar_vivo,
                    al_analizar_portapapeles=self._manejar_analizar_portapapeles,
                    parent=self, trabajos=self.trabajos,
                )
                self._ia = self.panel_ia
                self._registrar_pagina('ia_manual', self.panel_ia)

                self.panel_asistente = PanelAsistente(
                    self.gestion, self.autenticacion.cliente, es_admin, trabajos=self.trabajos,
                    al_alternar=lambda _activo: self.panel_ia.btn_vivo.click(),
                    extension_conectada=lambda: self.extension_conectada() if self.extension_conectada else False,
                    al_tutorial=self.abrir_tutorial_extension, al_conectada=self._marcar_extension_vista,
                    parent=self)
                self.panel_ia.al_estado = self.panel_asistente.mostrar_estado
                self._registrar_pagina('ia', self.panel_asistente)

            if es_admin and self.autenticacion is not None:
                self.panel_empresa = PanelEmpresa(
                    self.autenticacion.cliente,
                    al_volver=self.abrir_ia,
                    parent=self, trabajos=self.trabajos,
                )
                self._registrar_pagina('empresa', self.panel_empresa)

                self.panel_categorias = PanelCategorias(
                    self.gestion, self.autenticacion, self.sesion,
                    al_cambiar=self._actualizar_biblioteca,
                    parent=self,
                )
                self._registrar_pagina('categorias', self.panel_categorias)

                self.panel_catalogo = PanelCatalogo(
                    self.gestion, self.autenticacion, self.sesion,
                    al_publicado=self._catalogo_publicado,
                    al_volver=self.catalogo,
                    parent=self, trabajos=self.trabajos,
                )
                self._registrar_pagina('publicar', self.panel_catalogo)

                self.panel_catalogo_admin = PanelCatalogoAdmin(
                    self.gestion, self.autenticacion, self.sesion, trabajos=self.trabajos,
                    al_publicar=lambda: self.publicar(False), al_cambio=self._catalogo_publicado,
                    al_categorias=self.categorias_admin, al_biblioteca=self._actualizar_biblioteca,
                    al_abrir_propia=self.ir_a_frase, parent=self)
                self._registrar_pagina('catalogo', self.panel_catalogo_admin)

                from fraseya.aplicacion.moderacion import BandejaModeracion
                self.panel_moderacion = PanelModeracion(
                    BandejaModeracion(self.autenticacion.cliente),
                    trabajos=self.trabajos, al_contar=self.mostrar_pendientes_moderacion, repo=self.gestion.repo,
                    publicador=self.panel_catalogo_admin.servicio if self.panel_catalogo_admin is not None else None,
                    abreviaturas_compartidas=self._abreviaturas_compartidas, color_categoria=self._color_categoria,
                    parent=self)
                self._registrar_pagina('moderacion', self.panel_moderacion)

                from fraseya.aplicacion.interacciones import ConsultaInteracciones
                self.panel_interacciones = PanelInteracciones(
                    ConsultaInteracciones(self.autenticacion.cliente), trabajos=self.trabajos, parent=self)
                self._registrar_pagina('interacciones', self.panel_interacciones)

                from fraseya.aplicacion.cuentas import ServicioCuentas
                self.panel_cuentas = PanelCuentas(
                    ServicioCuentas(self.autenticacion.cliente), trabajos=self.trabajos,
                    al_contar=self.mostrar_pendientes_cuentas, mi_correo=self.sesion.usuario, parent=self)
                self._registrar_pagina('cuentas', self.panel_cuentas)


        QShortcut(QKeySequence('Ctrl+K'), self, activated=self._enfocar_busqueda)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self._escape)
        self._filtro_clic = DeseleccionarAlHacerClic(self, self.lista, self._zona_editor, self.deseleccionar)
        QApplication.instance().installEventFilter(self._filtro_clic)
        # La hoja de estilo ya suele estar puesta al arrancar: repetirla tarda casi un segundo.
        qss = hoja_estilo(self.tema_actual)
        if QApplication.instance().styleSheet() != qss:
            QApplication.instance().setStyleSheet(qss)
        self.categorias()
        self.cambiar_vista(False)

    def _manejar_toggle_vivo(self, activo):
        if self.al_toggle_vivo is not None:
            self.al_toggle_vivo(bool(activo))
            return
        if self._controlador_vivo_demo is not None:
            self._controlador_vivo_demo.establecer_activo(bool(activo))
        if self.panel_ia is not None:
            self.panel_ia.establecer_estado_vivo(
                bool(activo),
                'Estado: Activo. Observando ventanas de WhatsApp.'
                if activo else 'Estado: Pausado (opt-in).',
            )

    def _manejar_probar_vivo(self):
        if self.al_probar_vivo is not None:
            self.al_probar_vivo()
            return
        # Sin barra flotante no hay vista previa local: las sugerencias salen en la extensión de WhatsApp Web.
        if self.panel_ia is not None:
            self.panel_ia.estado_vivo.setText('Las sugerencias salen en el panel de la extensión, dentro de WhatsApp Web.')

    def _manejar_analizar_portapapeles(self):
        if self.al_analizar_portapapeles is not None:
            self.al_analizar_portapapeles()
            return
        if self.panel_ia is None:
            return
        texto = QApplication.clipboard().text()
        if not texto.strip():
            self.panel_ia.estado_vivo.setText('Portapapeles vacío. Copia un mensaje del cliente primero.')
            return
        if len(texto) > 4000:
            self.panel_ia.estado_vivo.setText('El mensaje del portapapeles supera 4.000 caracteres.')
            return
        self.panel_ia.mensaje.setPlainText(texto)
        self.panel_ia.estado_vivo.setText('Mensaje del portapapeles cargado. Pulsa «Preparar respuesta».')

    def _agregar_nav(self, layout, clave, texto, accion):
        b = boton('  ' + texto, accion)
        b.setObjectName('nav')
        qt_lateral.poner_icono(b, clave)
        b.setCheckable(True)
        layout.addWidget(b)
        self._nav_botones[clave] = b
        return b

    def _registrar_pagina(self, clave, widget):
        self._paginas[clave] = widget
        self.paginas.addWidget(widget)

    def _marcar_nav(self, clave):
        for k, b in self._nav_botones.items():
            b.setChecked(k == clave)

    def mostrar_pagina(self, clave, nav_clave=None):
        if clave not in self._paginas:
            return
        cambia = clave != getattr(self, '_pagina_actual', None)
        self._pagina_actual = clave
        self.paginas.setCurrentWidget(self._paginas[clave])
        if cambia and self.isVisible():
            aparecer(self._paginas[clave])
        self._marcar_nav(nav_clave if nav_clave is not None else clave)

    def mostrar_aviso_registro(self, activo):
        """Aviso permanente para el usuario mientras el registro de interacciones esté activo."""
        etiqueta = getattr(self, '_aviso_registro', None)
        if etiqueta is not None:
            etiqueta.setVisible(activo)

    def mostrar_aviso(self, texto, tipo='info'):
        mapa = {'info': 'banner_info', 'ok': 'banner_ok', 'aviso': 'banner_aviso', 'error': 'banner_error'}
        self.banner.setObjectName(mapa.get(tipo, 'banner_info'))
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self._banner_texto.setText(texto)
        self.banner.show()

    def ocultar_aviso(self):
        self.banner.hide()

    def _enfocar_busqueda(self):
        if self.favoritas:
            self.cambiar_vista(False)
        self.mostrar_pagina('frases', 'frases')
        self.busqueda.setFocus()

    def _crear_pagina_frases(self):
        pagina = QWidget()
        pagina.setObjectName('pagina_frases')
        cuerpo = QVBoxLayout(pagina)
        cuerpo.setContentsMargins(0, 0, 0, 0)
        cuerpo.setSpacing(14)

        cabecera = QHBoxLayout()
        titulos = QVBoxLayout()
        titulos.setSpacing(2)
        self.encabezado = QLabel('Mis frases')
        self.encabezado.setObjectName('heading')
        titulos.addWidget(self.encabezado)
        subtitulo = QLabel('Organiza y edita tu biblioteca')
        subtitulo.setObjectName('muted')
        titulos.addWidget(subtitulo)
        cabecera.addLayout(titulos)
        cabecera.addStretch()
        cabecera.addWidget(boton('Nueva frase', lambda *_: self.nueva(), True))
        cuerpo.addLayout(cabecera)

        columnas = QHBoxLayout()
        columnas.setSpacing(12)

        # Estado de los filtros; se manejan desde la columna de la izquierda.
        self.filtro = QComboBox(pagina)
        self.filtro.addItems(['Todas', *ESTADOS_ATENCION])
        self.filtro.currentIndexChanged.connect(self.refrescar)
        self.filtro.hide()
        self.filtro_categoria = QComboBox(pagina)
        self.filtro_categoria.addItem('Todas las categorías')
        self.filtro_categoria.currentIndexChanged.connect(self.refrescar)
        self.filtro_categoria.hide()
        self.columna_filtros = ColumnaFiltros(self._filtrar_categoria, self._filtrar_origen)
        columnas.addWidget(self.columna_filtros)

        biblioteca = QFrame()
        biblioteca.setObjectName('panel')
        biblioteca.setMinimumWidth(232)
        biblioteca.setMaximumWidth(380)
        lista_layout = QVBoxLayout(biblioteca)
        lista_layout.setContentsMargins(1, 12, 1, 8)
        buscador_layout = QHBoxLayout()
        buscador_layout.setContentsMargins(11, 0, 11, 4)
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText('Buscar…  (Ctrl+K)')
        self.busqueda.setToolTip('Buscar por título, contenido o abreviatura')
        self.busqueda.textChanged.connect(self.refrescar)
        buscador_layout.addWidget(self.busqueda)
        lista_layout.addLayout(buscador_layout)
        self.lista = QListWidget()
        self.lista.setItemDelegate(DelegadoFrase(self.lista))
        self.lista.setMouseTracking(True)
        self._scroll_lista = DesplazamientoSuave(self.lista)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.currentItemChanged.connect(self.seleccionar)
        lista_layout.addWidget(self.lista)
        columnas.addWidget(biblioteca, 2)

        editor = QFrame()
        editor.setObjectName('panel')
        campos = QVBoxLayout(editor)
        campos.setContentsMargins(14, 14, 14, 14)
        campos.setSpacing(8)
        superior = QVBoxLayout()           # las acciones van bajo el título: al lado no caben
        superior.setSpacing(8)
        self.titulo_editor = QLabel('Nueva frase')
        self.titulo_editor.setObjectName('titulo_editor')
        encabezado_editor = QVBoxLayout()
        encabezado_editor.setSpacing(3)
        fila_titulo = QHBoxLayout()
        fila_titulo.addWidget(self.titulo_editor)
        fila_titulo.addStretch()
        self.origen = EstadoEditor()
        fila_titulo.addWidget(self.origen)
        encabezado_editor.addLayout(fila_titulo)
        self.subtitulo_editor = QLabel('')
        self.subtitulo_editor.setObjectName('subtitulo_editor')
        self.subtitulo_editor.setStyleSheet('font-size:12px; color:#475569;')
        encabezado_editor.addWidget(self.subtitulo_editor)
        self.subtitulo_editor.setWordWrap(True)
        superior.addLayout(encabezado_editor)
        self.favorita = boton('', self.alternar)
        marcar_favorita(self.favorita, False)
        self.btn_duplicar = boton(' Duplicar', self.duplicar)
        poner_icono(self.btn_duplicar, 'duplicar')
        self.eliminar = boton(' Eliminar', self.eliminar_frase)
        poner_icono(self.eliminar, 'borrar', '#dc2626')
        self.barra_editor = barra_acciones([self.favorita, self.btn_duplicar, self.eliminar])
        superior.addWidget(self.barra_editor, 0, Qt.AlignLeft)
        campos.addLayout(superior)
        separador = QFrame()
        separador.setObjectName('separador_editor')
        separador.setFixedHeight(1)
        campos.addSpacing(2)
        campos.addWidget(separador)

        # Estado de moderación (solo cuando la frase no está aprobada)
        self.aviso_moderacion = QFrame()
        self.aviso_moderacion.setObjectName('aviso_moderacion')
        am = QHBoxLayout(self.aviso_moderacion)
        am.setContentsMargins(14, 10, 14, 10)
        self.texto_moderacion = QLabel('')
        self.texto_moderacion.setWordWrap(True)
        am.addWidget(self.texto_moderacion)
        self.aviso_moderacion.hide()
        campos.addWidget(self.aviso_moderacion)

        # Identificación
        t_ident, l_ident = tarjeta('Identificación')
        l_ident.addWidget(QLabel('Título'))
        self.titulo = QLineEdit()
        l_ident.addWidget(self.titulo)
        fila = QHBoxLayout()
        fila.setSpacing(12)
        abre = QVBoxLayout()
        abre.setSpacing(4)
        abre_rotulo = QHBoxLayout()
        abre_rotulo.addWidget(QLabel('Abreviatura'))
        ayuda = QLabel('Ej.: hola')
        ayuda.setObjectName('muted')
        abre_rotulo.addWidget(ayuda)
        abre_rotulo.addStretch()
        abre.addLayout(abre_rotulo)
        self.abreviatura = QLineEdit()
        abre.addWidget(self.abreviatura)
        cate = QVBoxLayout()
        cate.setSpacing(4)
        cate.addWidget(QLabel('Categoría'))
        self.categoria = QComboBox()
        cate.addWidget(self.categoria)
        fila.addLayout(abre, 1)
        fila.addLayout(cate, 1)
        l_ident.addLayout(fila)
        campos.addWidget(t_ident)

        # Mensaje: barra de variables pegada al cuadro de texto
        t_msg, l_msg = tarjeta('Mensaje')
        caja = QFrame()
        caja.setObjectName('caja_mensaje')
        caja.setStyleSheet('QFrame#caja_mensaje{background:white; border:1px solid #d9e0ea; border-radius:10px;}')
        cl = QVBoxLayout(caja)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        barra_vars = QWidget()
        barra_vars.setObjectName('barra_variables')
        barra_vars.setStyleSheet('QWidget#barra_variables{background:#f8fafc; border-top-left-radius:10px;'
                                 ' border-top-right-radius:10px; border-bottom:1px solid #e2e8f0;}')
        variables = QHBoxLayout(barra_vars)
        variables.setContentsMargins(6, 6, 6, 6)
        variables.setSpacing(4)
        texto_vars = QLabel('Insertar variable')
        texto_vars.setObjectName('muted')
        l_msg.addWidget(texto_vars)
        for nombre in VARIABLES_OFICIALES[:3]:
            variables.addWidget(boton('{' + nombre + '}', lambda checked=False, n=nombre: self.insertar_variable(n),
                                      estilo='variable'))
        otras = QComboBox()
        otras.addItems(['Otra…', *VARIABLES_OFICIALES[3:]])
        otras.setMaximumWidth(112)
        otras.activated.connect(lambda index: (self.insertar_variable(otras.itemText(index)), otras.setCurrentIndex(0)) if index else None)
        variables.addWidget(otras)
        variables.addStretch()
        cl.addWidget(barra_vars)
        self.contenido = QTextEdit()
        self.contenido.setMinimumHeight(56)
        self.contenido.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)  # su altura se reparte, no empuja
        self.contenido.setAcceptRichText(False)
        self.contenido.setStyleSheet('QTextEdit{border:0; background:transparent;}')
        self.contenido.textChanged.connect(self.previsualizar)
        cl.addWidget(self.contenido, 1)
        self.contador = QLabel('')
        self.contador.setObjectName('muted')
        self.contador.setAlignment(Qt.AlignRight)
        self.contador.setContentsMargins(12, 0, 12, 8)
        cl.addWidget(self.contador)
        l_msg.addWidget(caja, 1)
        campos.addWidget(t_msg, 1)

        # Barra inline para variable repetida (reemplaza QMessageBox)
        self.barra_var_repetida = QFrame()
        self.barra_var_repetida.setObjectName('inline_confirm')
        vl = QHBoxLayout(self.barra_var_repetida)
        vl.setContentsMargins(12, 8, 12, 8)
        self._txt_var_repetida = QLabel('')
        self._txt_var_repetida.setWordWrap(True)
        vl.addWidget(self._txt_var_repetida, 1)
        vl.addWidget(boton('Mismo valor', lambda: self._resolver_var_repetida(False)))
        self._btn_var_otra = boton('Otro valor', lambda: self._resolver_var_repetida(True), True)
        vl.addWidget(self._btn_var_otra)
        vl.addWidget(boton('Cancelar', self._ocultar_confirmaciones_editor, estilo='ghost'))
        self.barra_var_repetida.hide()
        campos.addWidget(self.barra_var_repetida)

        # Vista previa con datos de ejemplo
        t_prev, l_prev = tarjeta('Vista previa')
        self.preview = BurbujaChat()
        l_prev.addWidget(self.preview)
        campos.addWidget(t_prev)

        # Barra inline para confirmar eliminación (reemplaza QMessageBox)
        self.confirmar_eliminacion = QFrame()
        self.confirmar_eliminacion.setObjectName('inline_confirm')
        el = QHBoxLayout(self.confirmar_eliminacion)
        el.setContentsMargins(12, 8, 12, 8)
        self._txt_eliminar = QLabel('')
        self._txt_eliminar.setWordWrap(True)
        el.addWidget(self._txt_eliminar, 1)
        el.addWidget(boton('Confirmar eliminación', self._confirmar_eliminar_frase, estilo='danger'))
        el.addWidget(boton('Cancelar', self._ocultar_confirmaciones_editor, estilo='ghost'))
        self.confirmar_eliminacion.hide()
        campos.addWidget(self.confirmar_eliminacion)

        acciones = QHBoxLayout()
        acciones.addStretch()
        self.deshacer = boton('Deshacer', self.deshacer_frase, estilo='enlace')
        acciones.addWidget(self.deshacer)
        self.btn_copiar = boton('Completar y copiar', self.copiar)
        acciones.addWidget(self.btn_copiar)
        self.cancelar = boton('Cancelar', lambda *_: self.cancelar_nueva(), estilo='ghost')
        self.cancelar.hide()
        acciones.addWidget(self.cancelar)
        self.guardar = boton('Guardar cambios', self.guardar_frase, True)
        acciones.addWidget(self.guardar)
        campos.addLayout(acciones)

        campos.setSizeConstraint(QLayout.SetMinimumSize)
        editor_scroll = QScrollArea()
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setFrameShape(QFrame.NoFrame)
        editor_scroll.setMinimumWidth(440)
        editor_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        editor_scroll.setWidget(editor)
        vacio = QFrame()
        vacio.setObjectName('panel')
        vl_vacio = QVBoxLayout(vacio)
        vl_vacio.addStretch(1)
        t_vacio = QLabel('Ninguna frase seleccionada')
        t_vacio.setObjectName('titulo_editor')
        t_vacio.setAlignment(Qt.AlignCenter)
        s_vacio = QLabel('Seleccione una frase de la lista o cree una nueva.')
        s_vacio.setObjectName('muted')
        s_vacio.setAlignment(Qt.AlignCenter)
        vl_vacio.addWidget(t_vacio)
        vl_vacio.addWidget(s_vacio)
        vl_vacio.addStretch(1)
        self._pila_editor = QStackedWidget()
        self._pila_editor.addWidget(vacio)
        self._pila_editor.addWidget(editor_scroll)
        self._ficha = FichaFrase(self.alternar, self.duplicar, self._copiar_resuelto)
        self._pila_editor.addWidget(self._ficha)
        self._pila_editor.setCurrentIndex(0)
        self._zona_editor = self._pila_editor
        columnas.addWidget(self._pila_editor, 3)
        cuerpo.addLayout(columnas, 1)
        return pagina

    def _filtrar_categoria(self, nombre):
        indice = self.filtro_categoria.findText(nombre) if nombre else 0
        if indice == self.filtro_categoria.currentIndex():
            self.refrescar()
        else:
            self.filtro_categoria.setCurrentIndex(max(indice, 0))

    def _filtrar_origen(self, nombre):
        # Pulsar de nuevo el origen activo vuelve a mostrar todos.
        self.filtro.setCurrentText('Todas' if self.filtro.currentText() == nombre else nombre)

    def _ocultar_confirmaciones_editor(self):
        self.confirmar_eliminacion.hide()
        self.barra_var_repetida.hide()
        self._var_pendiente = None

    def categorias(self):
        self.categoria.blockSignals(True)
        self.categoria.clear()
        for c in self.gestion.categorias_propias():
            self.categoria.addItem(c['nombre'], c['id'])
        self.categoria.blockSignals(False)
        if hasattr(self, 'filtro_categoria'):
            actual = self.filtro_categoria.currentText()
            self.filtro_categoria.blockSignals(True)
            self.filtro_categoria.clear()
            self.filtro_categoria.addItem('Todas las categorías')
            for nombre in sorted({c['nombre'] for c in self.gestion.repo.listar_categorias()}):
                self.filtro_categoria.addItem(nombre)
            self.filtro_categoria.setCurrentText(actual)
            self.filtro_categoria.blockSignals(False)
        if self.panel_categorias is not None:
            self.panel_categorias.recargar()
        if self.panel_catalogo_admin is not None:
            self.panel_catalogo_admin.recargar_local()

    def cambiar_vista(self, favoritas):
        self.favoritas = favoritas
        self.encabezado.setText('Favoritas' if favoritas else 'Mis frases')
        self.mostrar_pagina('favoritas' if favoritas else 'frases')
        self.refrescar()
        if favoritas:
            self.panel_favoritas.setFocus()

    def refrescar(self, *_):
        self.actualizar_insignia_frases()
        self._ocultar_confirmaciones_editor()
        ident = self.seleccion['id'] if self.seleccion else None
        self.lista.blockSignals(True)
        self.lista.clear()
        consulta = self.busqueda.text().strip()
        filtro = self.filtro.currentText()
        categoria_filtro = self.filtro_categoria.currentText() if self.filtro_categoria.currentIndex() > 0 else None
        frases = self.gestion.listar()
        atencion = {nombre: sum(1 for f in frases if f['origen'] == 'propia' and f.get('estado_moderacion') == estado)
                    for nombre, estado in ESTADOS_ATENCION.items()}
        if filtro in ESTADOS_ATENCION and not atencion[filtro]:
            # Ya no queda nada en esa lista (la corrigió o se aprobó): vuelve a verse todo.
            filtro = 'Todas'
            self.filtro.blockSignals(True)
            self.filtro.setCurrentText('Todas')
            self.filtro.blockSignals(False)
        visibles = [f for f in frases if not self.favoritas or f.get('favorita')]
        cantidades = {c['nombre']: 0 for c in self.gestion.repo.listar_categorias()}
        for f in visibles:
            nombre = f.get('categoria', 'General')
            cantidades[nombre] = cantidades.get(nombre, 0) + 1
        self.columna_filtros.actualizar(cantidades, len(visibles), categoria_filtro, filtro, atencion)
        if consulta:
            frases = buscar_frases(frases, consulta)
        for f in frases:
            favorita = bool(f.get('favorita'))
            if self.favoritas and not favorita:
                continue
            if categoria_filtro is not None and f.get('categoria') != categoria_filtro:
                continue
            if filtro in ESTADOS_ATENCION and not (f['origen'] == 'propia'
                                                   and f.get('estado_moderacion') == ESTADOS_ATENCION[filtro]):
                continue
            item = QListWidgetItem(
                ('[Favorita]  ' if favorita else '') + f['titulo'] + '\n'
                + f['contenido'].replace('\n', ' ')[:65] + '…\n'
                + f['abreviatura'] + '   ·   ' + f.get('categoria', 'General')
            )
            item.setData(Qt.UserRole, f)
            self.lista.addItem(item)
            if f['id'] == ident:
                self.lista.setCurrentItem(item)
        self.lista.blockSignals(False)
        en_revision = sum(1 for i in range(self.lista.count())
                          if self.lista.item(i).data(Qt.UserRole).get('estado_moderacion', 'aprobada') == 'pendiente')
        self.estado.mostrar_recuento(self.lista.count(), en_revision,
                                     'Demostración · datos temporales' if self.demostracion else None)
        self.deshacer.setEnabled(self.gestion.puede_deshacer())
        if self.favoritas:
            self.panel_favoritas.pintar()
        if self.lista.currentItem():
            self.seleccionar(self.lista.currentItem())
        elif self._modo_nueva:
            pass  # hay una frase nueva en curso: no se pisa lo que se está escribiendo
        else:
            self._mostrar_vacio()

    def seleccionar(self, item, *_):
        if item is None:
            return
        self._ocultar_confirmaciones_editor()
        self._modo_nueva = False
        self.cancelar.hide()
        self.guardar.setText('Guardar cambios')
        self.seleccion = item.data(Qt.UserRole)
        f = self.seleccion
        propia = f['origen'] == 'propia'
        self.titulo.setText(f['titulo'])
        self.abreviatura.setText(f['abreviatura'])
        self.contenido.setPlainText(f['contenido'])
        self.titulo.setReadOnly(not propia)
        self.abreviatura.setReadOnly(not propia)
        self.contenido.setReadOnly(not propia)
        self.categoria.setEnabled(propia)
        self.categoria.setCurrentIndex(self.categoria.findData(f['categoria_id']))
        self.guardar.setEnabled(propia)
        self.eliminar.setEnabled(propia)
        self.favorita.setEnabled(True)
        marcar_favorita(self.favorita, self.gestion.es_favorita(f))
        self.btn_duplicar.setEnabled(True)
        self.titulo_editor.setText('Editar frase' if propia else 'Ver frase')
        self.subtitulo_editor.setText('Modifique los datos y guarde los cambios.' if propia
                                      else 'Frase del equipo: solo la edita un administrador.')
        self.barra_editor.show()
        self.btn_copiar.setVisible(propia)
        if propia:
            estado = f.get('estado_moderacion', 'aprobada')
            self.origen.mostrar('propia' if estado == 'aprobada' else estado)
            self._mostrar_moderacion(estado, f.get('motivo_moderacion', ''))
            if self.gestion.exigir_aprobacion and estado in ('cambios', 'rechazada'):
                self.guardar.setText('Guardar y reenviar a revisión')
            self.btn_copiar.setEnabled(estado == 'aprobada')
            self._ver_editor(1)
        else:
            self.origen.mostrar('compartida')
            self._mostrar_moderacion('aprobada', '')
            self._ficha.mostrar(f, f.get('categoria', ''), self.gestion.es_favorita(f))
            self._ver_editor(2)

    def deseleccionar(self):
        """Quita la selección de la lista y deja el editor vacío."""
        if self._pagina_actual != 'frases' or self.seleccion is None:
            return
        self.lista.blockSignals(True)
        self.lista.clearSelection()
        self.lista.setCurrentItem(None)
        self.lista.blockSignals(False)
        self._mostrar_vacio()
        self.lista.viewport().update()

    def _mostrar_moderacion(self, estado, motivo):
        """Aviso sobre el estado de revisión de una frase propia."""
        if estado == 'aprobada':
            self.aviso_moderacion.hide()
            return
        textos = {
            'pendiente': 'Esta frase está en revisión. No podrá usarla hasta que un administrador la apruebe.',
            'rechazada': 'Un administrador rechazó esta frase' + (f': «{motivo}».' if motivo else '.')
                         + ' Puede modificarla y pulsar «Guardar y reenviar a revisión».',
            'cambios': 'Un administrador pidió cambios' + (f': «{motivo}».' if motivo else '.')
                       + ' Corrija la frase y pulse «Guardar y reenviar a revisión».',
        }
        rojo = estado == 'rechazada'
        self.aviso_moderacion.setStyleSheet(
            'QFrame#aviso_moderacion{background:%s; border:1px solid %s; border-radius:10px;}' %
            (('#fef2f2', '#fecaca') if rojo else ('#fffbeb', '#fde68a')))
        self.texto_moderacion.setStyleSheet('background:transparent; border:0; font-size:12px; color:%s;' %
                                            ('#991b1b' if rojo else '#92400e'))
        self.texto_moderacion.setText(textos.get(estado, ''))
        self.aviso_moderacion.show()

    def _ver_editor(self, indice):
        """Cambia entre el panel vacío y el editor con un fundido suave."""
        if self._pila_editor.currentIndex() != indice:
            self._pila_editor.setCurrentIndex(indice)
            if self.isVisible():
                aparecer(self._pila_editor.currentWidget(), 150)

    def _mostrar_vacio(self):
        """Nada seleccionado: la lista sin fila marcada y el panel derecho sin contenido."""
        self._ocultar_confirmaciones_editor()
        self.seleccion = None
        self._modo_nueva = False
        self._previa = None
        self.cancelar.hide()
        self.guardar.setText('Guardar cambios')
        self.lista.blockSignals(True)
        self.lista.clearSelection()
        self.lista.setCurrentItem(None)
        self.lista.blockSignals(False)
        for campo in (self.titulo, self.abreviatura):
            campo.setReadOnly(False)
            campo.clear()
        self.contenido.setReadOnly(False)
        self.contenido.clear()
        self.favorita.setEnabled(False)
        marcar_favorita(self.favorita, False)
        self.btn_duplicar.setEnabled(False)
        self.eliminar.setEnabled(False)
        self.titulo_editor.setText('Nueva frase')
        self.subtitulo_editor.setText('Cree una respuesta reutilizable para su biblioteca.')
        self.barra_editor.hide()
        self.btn_copiar.hide()
        self._mostrar_moderacion('aprobada', '')
        self.origen.mostrar('nueva')
        self._ver_editor(0)

    def _escape(self):
        if self._pagina_actual != 'frases':
            return
        enfocado = QApplication.focusWidget()
        if enfocado is not None and self._zona_editor.isAncestorOf(enfocado):
            enfocado.clearFocus()  # primero se sale del campo; otro Esc deselecciona
            return
        self.deseleccionar()

    def nueva(self, foco=True):
        self._ocultar_confirmaciones_editor()
        if self.favoritas:
            self.cambiar_vista(False)
        self.mostrar_pagina('frases', 'frases')
        if self.seleccion is not None:
            self._previa = self.seleccion['id']
        self.seleccion = None
        self._modo_nueva = True
        self._ver_editor(1)
        self.cancelar.show()
        self.guardar.setText('Guardar frase')
        self.lista.blockSignals(True)
        self.lista.clearSelection()
        self.lista.setCurrentItem(None)
        self.lista.blockSignals(False)
        for campo in [self.titulo, self.abreviatura]:
            campo.setReadOnly(False)
            campo.clear()
        self.contenido.setReadOnly(False)
        self.contenido.clear()
        self.categoria.setEnabled(True)
        self.categoria.setCurrentIndex(0)
        self.guardar.setEnabled(True)
        self.eliminar.setEnabled(False)
        self.favorita.setEnabled(False)
        marcar_favorita(self.favorita, False)
        self.btn_duplicar.setEnabled(False)
        self.titulo_editor.setText('Nueva frase')
        self.subtitulo_editor.setText('Cree una respuesta reutilizable para su biblioteca.')
        self.barra_editor.hide()
        self.btn_copiar.hide()
        self._mostrar_moderacion('aprobada', '')
        self.origen.mostrar('nueva')
        if foco:
            self.titulo.setFocus()

    def cancelar_nueva(self):
        """Descarta la frase en curso y vuelve a la que estaba abierta antes (o a nada seleccionado)."""
        if not self._modo_nueva:
            return
        self._modo_nueva = False
        previa, self._previa = self._previa, None
        self._mostrar_vacio()
        if previa is not None:
            self.mostrar_id(previa)

    def previsualizar(self):
        texto = self.contenido.toPlainText()
        self.preview.setContenido(texto, VALORES_EJEMPLO)
        variables = len(detectar(texto))
        self.contador.setText(
            f"{len(texto)} {'carácter' if len(texto) == 1 else 'caracteres'} · "
            f"{variables} {'variable' if variables == 1 else 'variables'}")

    def insertar_variable(self, nombre):
        if self.contenido.isReadOnly():
            return
        existentes = set(detectar(self.contenido.toPlainText()))
        if nombre in existentes:
            n = 2
            while f'{nombre}_{n}' in existentes:
                n += 1
            self._var_pendiente = (nombre, f'{nombre}_{n}')
            self._txt_var_repetida.setText(f'La variable {{{nombre}}} ya está en la frase. ¿Reutilizar el mismo valor o crear {{{nombre}_{n}}}?')
            self._btn_var_otra.setText(f'Otro valor ({{{nombre}_{n}}})')
            self.barra_var_repetida.show()
            return
        self.contenido.insertPlainText('{' + nombre + '}')
        self.contenido.setFocus()

    def _resolver_var_repetida(self, distinta):
        if not self._var_pendiente:
            return
        original, alternativa = self._var_pendiente
        elegida = alternativa if distinta else original
        self._ocultar_confirmaciones_editor()
        self.contenido.insertPlainText('{' + elegida + '}')
        self.contenido.setFocus()

    def operar(self, accion):
        try:
            accion()
        except (ValueError, PermissionError, LookupError) as error:
            self.mostrar_aviso(str(error), 'aviso')
            return False
        self.ocultar_aviso()
        self.refrescar()
        self.frases_cambiaron()
        return True

    def guardar_frase(self):
        creada = []

        def guardar():
            argumentos = (self.titulo.text(), self.abreviatura.text(), self.contenido.toPlainText(), self.categoria.currentData())
            if self.seleccion:
                self.gestion.editar(self.seleccion['id'], *argumentos)
            else:
                self.seleccion = self.gestion.repo.obtener_frase(self.gestion.crear(*argumentos))
                creada.append(self.seleccion)
                self._modo_nueva = False
                self._mostrar_frase_creada()
        if not self.operar(guardar):
            return
        if self.gestion.exigir_aprobacion:
            if self.seleccion and self.seleccion.get('estado_moderacion') == 'pendiente':
                self.mostrar_aviso('Frase enviada a revisión. Podrá usarla cuando un administrador la apruebe.', 'info')
        elif creada:
            self._publicar_creada(creada[0])

    def _publicar_creada(self, frase):
        """Todas las frases son del equipo: la que crea un administrador se publica al guardarla."""
        panel = self.panel_catalogo_admin
        if panel is None:
            return
        categoria = self.gestion.repo.obtener_categoria(frase['categoria_id'])
        datos = {'titulo': frase['titulo'], 'abreviatura': frase['abreviatura'], 'contenido': frase['contenido'],
                 'categoria': categoria['nombre'], 'color': self._color_categoria(categoria['nombre']) or categoria['color'],
                 'autor': self.gestion.autor_actual, 'creada': frase.get('creada') or None}
        self.mostrar_aviso('Frase guardada. Publicándola para todo el equipo…', 'info')

        def terminado(_resultado, error):
            if error is not None:
                self.mostrar_aviso(f'La frase se guardó, pero no se pudo publicar: {error}. '
                                   'Publíquela desde Catálogo compartido.', 'aviso')
            else:
                self.mostrar_aviso('Frase creada y publicada: todos la verán en unos segundos.', 'ok')

        self.trabajos.ejecutar(lambda: panel.servicio.publicar_frase(datos), terminado)

    def _mostrar_frase_creada(self):
        """Quita filtros, búsqueda o la vista Favoritas si ocultarían la frase recién creada."""
        f = self.seleccion
        consulta = self.busqueda.text().strip()
        if consulta and not buscar_frases([f], consulta):
            self.busqueda.blockSignals(True)
            self.busqueda.clear()
            self.busqueda.blockSignals(False)
        if self.filtro_categoria.currentIndex() > 0 and self.filtro_categoria.currentText() != f.get('categoria'):
            self.filtro_categoria.blockSignals(True)
            self.filtro_categoria.setCurrentIndex(0)
            self.filtro_categoria.blockSignals(False)
        if self.filtro.currentText() != 'Todas':   # una frase nueva queda en revisión: se muestran todas
            self.filtro.blockSignals(True)
            self.filtro.setCurrentText('Todas')
            self.filtro.blockSignals(False)
        if self.favoritas and not f.get('favorita'):
            self.favoritas = False
            self.encabezado.setText('Mis frases')
            self.mostrar_pagina('frases', 'frases')

    def alternar(self):
        if self.seleccion:
            self.operar(lambda: self.gestion.alternar_favorita(self.seleccion['id']))

    def duplicar(self):
        if self.seleccion:
            def dup():
                self.seleccion = self.gestion.repo.obtener_frase(self.gestion.duplicar(self.seleccion['id']))
            self.operar(dup)

    def eliminar_frase(self):
        if not self.seleccion:
            return
        self._txt_eliminar.setText(f'¿Eliminar la frase «{self.seleccion["titulo"]}»? Puede deshacerlo durante esta sesión.')
        self.confirmar_eliminacion.show()

    def _confirmar_eliminar_frase(self):
        if not self.seleccion:
            return
        ident = self.seleccion['id']
        self._ocultar_confirmaciones_editor()
        self.operar(lambda: self.gestion.eliminar(ident))

    def deshacer_frase(self):
        self.operar(self.gestion.deshacer_eliminacion)

    def _iniciar_copia(self, texto, titulo='', origen='frases'):
        if not texto.strip():
            return
        nombres = detectar(texto)
        if nombres:
            self._origen_variables = origen
            self.panel_variables.cargar(texto, titulo)
            self.mostrar_pagina('variables', 'ia' if origen == 'ia' else ('favoritas' if self.favoritas else 'frases'))
            return
        QApplication.clipboard().setText(sustituir(texto, {}))
        self.estado.setText('Respuesta copiada. Revísela antes de pegarla en la conversación.')
        self.mostrar_aviso('Respuesta copiada al portapapeles. Revísela antes de pegarla.', 'ok')

    def copiar(self):
        if self.seleccion and self.seleccion.get('estado_moderacion', 'aprobada') != 'aprobada':
            self.mostrar_aviso('Esta frase está en revisión y no se puede usar todavía.', 'aviso')
            return
        self._iniciar_copia(self.contenido.toPlainText(), self.titulo.text(), origen='frases')

    def _copiar_favorita(self, f):
        if f.get('estado_moderacion', 'aprobada') != 'aprobada':
            self.mostrar_aviso('Esta frase está en revisión y no se puede usar todavía.', 'aviso')
            return
        self._iniciar_copia(f['contenido'], f['titulo'])

    def _quitar_favorita(self, f):
        self.operar(lambda: self.gestion.alternar_favorita(f['id']))

    def _abrir_favorita(self, f):
        self.cambiar_vista(False)
        self.busqueda.clear()
        self.filtro.setCurrentIndex(0)
        self.filtro_categoria.setCurrentIndex(0)
        self.mostrar_id(f['id'])

    def _copiar_resuelto(self, texto):
        """Copia el texto ya completado desde la ficha de una frase compartida."""
        QApplication.clipboard().setText(texto)
        self.estado.setText('Respuesta copiada. Revísela antes de pegarla en la conversación.')
        self.mostrar_aviso('Respuesta copiada al portapapeles. Revísela antes de pegarla.', 'ok')

    def _variables_copiadas(self, _texto):
        self.estado.setText('Respuesta copiada. Revísela antes de pegarla.')
        self.mostrar_aviso('Respuesta copiada al portapapeles. Revísela antes de pegarla.', 'ok')
        self._volver_de_variables()

    def _volver_de_variables(self):
        if self._origen_variables == 'ia' and 'ia_manual' in self._paginas:
            self.mostrar_pagina('ia_manual', 'ia')
        else:
            self.mostrar_pagina('favoritas' if self.favoritas else 'frases')

    def mostrar_id(self, ident):
        for i in range(self.lista.count()):
            if self.lista.item(i).data(Qt.UserRole)['id'] == ident:
                self.lista.setCurrentRow(i)
                return

    def frases_cambiaron(self):
        if self.al_cambiar:
            self.al_cambiar()

    def _actualizar_biblioteca(self):
        self.categorias()
        self.refrescar()
        self.frases_cambiaron()

    def _elegir_desde_ia(self, ident):
        self.cambiar_vista(False)
        self.mostrar_id(ident)
        self.mostrar_aviso('Frase seleccionada en el editor.', 'info')

    def abrir_ia(self):
        if not self.sesion or self.sesion.token == 'offline' or self.panel_ia is None:
            self.mostrar_aviso('Inicie sesión con conexión para usar el Asistente IA.', 'aviso')
            return
        self.ocultar_aviso()
        self.mostrar_pagina('ia')
        self.panel_asistente.activar()

    # ── tutorial de la extensión de WhatsApp Web ─────────────
    def _abreviaturas_compartidas(self):
        """Abreviaturas del catálogo compartido (hilo principal)."""
        return {f['abreviatura'] for f in self.gestion.repo.listar_frases('compartida')}

    def _color_categoria(self, nombre):
        """Color de una categoría compartida para no cambiárselo al publicar en ella."""
        compartidos = {c['id'] for c in self.gestion.repo.listar_catalogos('compartida')}
        for c in self.gestion.repo.listar_categorias():
            if c['catalogo_id'] in compartidos and c['nombre'].casefold() == (nombre or '').casefold():
                return c['color']
        return None

    def _extension_conectada(self):
        return bool(self.extension_conectada and self.extension_conectada() is True)

    def _extension_vista(self):
        """True si la extensión ya se conectó alguna vez en este equipo."""
        return self.gestion.repo.leer_configuracion('extension_vista', '0') == '1'

    def _marcar_extension_vista(self):
        if not self._extension_vista():
            self.gestion.repo.guardar_configuracion('extension_vista', '1')

    def abrir_tutorial_extension(self):
        """Ventana guía no modal; se reutiliza si ya está abierta."""
        if self.panel_asistente is None:
            return
        actual = getattr(self, '_tutorial_extension', None)
        if actual is not None and actual.isVisible():
            actual.raise_()
            actual.activateWindow()
            return
        self._tutorial_extension = DialogoExtension(
            self, conectada=self._extension_conectada, vista_antes=self._extension_vista(),
            al_conectada=self._marcar_extension_vista, al_asistente=self.abrir_ia)
        self._tutorial_extension.show()

    def tutorial_extension_automatico(self):
        """Una sola vez por equipo, y solo si la extensión nunca se ha conectado."""
        if self.panel_asistente is None:
            return
        if self._extension_conectada():
            self._marcar_extension_vista()
            return
        repo = self.gestion.repo
        if self._extension_vista() or repo.leer_configuracion('extension_tutorial_mostrado', '0') == '1':
            return
        if extension_instalada():   # ya la cargó en Chrome o Edge: no hace falta el tutorial
            return
        repo.guardar_configuracion('extension_tutorial_mostrado', '1')
        self.abrir_tutorial_extension()

    def abrir_empresa(self):
        if self.panel_empresa is None:
            self.mostrar_aviso('Solo los administradores conectados pueden editar el perfil de empresa.', 'aviso')
            return
        self.ocultar_aviso()
        self.mostrar_pagina('empresa', 'ia')
        self.panel_empresa.activar()

    def ajustes(self):
        if self.panel_ajustes is None:
            return
        self.ocultar_aviso()
        self.panel_ajustes.cargar()
        self.mostrar_pagina('configuracion')

    def _ajustes_guardados(self, cambios):
        if self.al_configurar:
            self.al_configurar(cambios)
        self.estado.setText('Ajustes guardados y aplicados.')

    def sincronizar(self):
        if self.al_sincronizar:
            self.al_sincronizar()

    def importar_excel(self):
        if not IMPORTACION_EXCEL_HABILITADA or self.panel_importar is None:
            return
        self.ocultar_aviso()
        self.mostrar_pagina('importar')

    def _despues_de_importar(self):
        self.categorias()
        self.refrescar()
        self.frases_cambiaron()

    def ir_a_frase(self, abreviatura):
        """Abre Mis frases con la frase de esa abreviatura seleccionada."""
        self.cambiar_vista(False)
        for i in range(self.lista.count()):
            if self.lista.item(i).data(Qt.UserRole)['abreviatura'].casefold() == abreviatura.casefold():
                self.lista.setCurrentRow(i)
                return

    def catalogo(self):
        """Catálogo compartido: todas las frases con autor y acciones. «Publicar» abre el asistente."""
        if self.panel_catalogo_admin is None:
            return
        self.ocultar_aviso()
        self.mostrar_pagina('catalogo', 'publicar')
        self.panel_catalogo_admin.recargar()

    def moderacion(self):
        if self.panel_moderacion is None:
            return
        self.ocultar_aviso()
        self.mostrar_pagina('moderacion')
        self.panel_moderacion.recargar()

    def interacciones(self):
        if self.panel_interacciones is None:
            return
        self.ocultar_aviso()
        self.mostrar_pagina('interacciones')
        self.panel_interacciones.recargar()

    def cuentas(self):
        if self.panel_cuentas is None:
            return
        self.ocultar_aviso()
        self.mostrar_pagina('cuentas')
        self.panel_cuentas.recargar()

    @staticmethod
    def _poner_insignia(insignia, boton, cantidad):
        if insignia is None:
            return
        insignia.setVisible(cantidad > 0)
        if cantidad > 0:
            insignia.setText(str(cantidad) if cantidad < 100 else '99+')
            insignia.setFixedWidth(22 if cantidad < 100 else 32)
            insignia.move(max(boton.width() - insignia.width() - 14, 0), (boton.height() - insignia.height()) // 2)

    def actualizar_insignia_frases(self):
        """Cantidad de frases propias que necesitan atención del autor."""
        try:
            n = sum(1 for f in self.gestion.repo.listar_frases('propia')
                    if f.get('estado_moderacion', 'aprobada') in ('cambios', 'rechazada'))
        except Exception:
            n = 0
        self._poner_insignia(self._insignia_frases, self.nav_frases, n)
        self._insignia_frases.setToolTip(f'{n} frase(s) con cambios pedidos o rechazadas' if n else '')

    def mostrar_pendientes_moderacion(self, cantidad):
        """Contador junto a «Moderación» en el menú; avisa cuando llega una frase nueva."""
        anterior = getattr(self, '_pendientes_moderacion', None)
        self._pendientes_moderacion = cantidad
        self._poner_insignia(self._insignia_moderacion, self.nav_moderacion, cantidad)
        if anterior is None and cantidad > 0:
            self.mostrar_aviso(f'Hay {cantidad} frase(s) pendiente(s) de revisión en Moderación.', 'info')
        elif anterior is not None and cantidad > anterior:
            self.mostrar_aviso('Hay una frase nueva pendiente de revisión en Moderación.', 'info')

    def mostrar_pendientes_cuentas(self, cantidad):
        """Contador de solicitudes de cuenta junto a «Cuentas»."""
        self._poner_insignia(self._insignia_cuentas, self.nav_cuentas, cantidad)

    def categorias_admin(self):
        if self.panel_categorias is None:
            return
        self.ocultar_aviso()
        self.panel_categorias.recargar()
        self.mostrar_pagina('categorias')

    def publicar(self, eliminar=False):
        if self.panel_catalogo is None or not self.sesion or self.sesion.token == 'offline':
            return
        self.ocultar_aviso()
        self.mostrar_pagina('publicar')
        self.panel_catalogo.abrir(eliminar=eliminar, frase_seleccionada=self.seleccion)

    def _catalogo_publicado(self, version):
        self.estado.setText(f'Publicado: versión {version}')
        self.sincronizar()

    def tiene_operacion_en_curso(self):
        return bool(
            self.trabajos.pendientes
            or (self.panel_ia and self.panel_ia.ocupada)
            or (self.panel_empresa and self.panel_empresa.ocupada)
            or (self.panel_catalogo and self.panel_catalogo.ocupada)
        )

    def cerrar_sesion(self):
        if self.tiene_operacion_en_curso():
            self.mostrar_aviso('Espere a que termine la operación en curso antes de cerrar sesión.', 'aviso')
            return
        self.solicito_cerrar_sesion = True
        self._cerrando = True
        self.close()

    def closeEvent(self, event):
        if self.tiene_operacion_en_curso():
            self.mostrar_aviso('Espere a que termine la operación en curso antes de salir.', 'aviso')
            event.ignore()
            return
        if self._controlador_vivo_demo is not None:
            self._controlador_vivo_demo.detener()
            self._controlador_vivo_demo = None
        if self.al_salir:
            self.al_salir()
        self.trabajos.detener()
        event.accept()
