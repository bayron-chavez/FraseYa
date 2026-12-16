"""Arranque de producción Qt con Auth, sincronización, bandeja y asistente en vivo."""
import json
import queue
import threading
import time
from pathlib import Path
from PySide6.QtCore import QTimer, QEventLoop
from PySide6.QtGui import QIcon, QAction
from PySide6.QtWidgets import QApplication, QDialog, QSystemTrayIcon, QMenu
from fraseya.infraestructura import RepositorioSQLite
from fraseya.infraestructura.lector_chat import LectorChat, PuenteWhatsAppWeb, VentanaChat
from fraseya.aplicacion.interacciones import CapturaInteracciones
from fraseya.infraestructura.sesion_guardada import SesionGuardada
from .qt_bandeja import TarjetaBandeja
from fraseya.infraestructura.supabase import cargar_cliente, AutenticacionSupabase, ErrorSupabase, RepositorioSupabase
from fraseya.infraestructura.teclado_global import activar_ventana
from fraseya.aplicacion.asistente_vivo import ServicioAsistenteVivo
from fraseya.aplicacion.configuracion import Configuracion
from fraseya.aplicacion.estado_sincronizacion import resumen_corto, resumen_estado
from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.recomendaciones_ia import RecomendadorIA
from fraseya.aplicacion.moderacion import ServicioModeracion, describir_cambios
from fraseya.aplicacion.servicio_sincronizacion import ServicioSincronizacion
from fraseya.aplicacion.sesion import registrar_ultimo_perfil, ruta_bd_sesion
from .identidad import recurso
from .qt_anfitrion import VentanaUnica
from .qt_dialogos import AccesoQt, CambiarClaveQt, configurar_conexion
from .qt_temas import hoja_estilo
from .qt_vista import VentanaQt


_VENTANA_EXT_ACTIVA_SEG = 20.0


def _texto_analizando(texto=''):
    lineas = [l for l in str(texto or '').splitlines() if l.strip()]
    if len(lineas) > 1:
        return f'Analizando {len(lineas)} mensajes…'
    return 'Analizando mensaje…'


def _pendiente_del_cliente(origen):
    """Todo lo que el cliente escribió después de la última respuesta (puede ser más de un mensaje)."""
    if 'Cliente:' not in origen:
        return ''
    return origen.rsplit('Cliente:', 1)[-1].split('Agente:')[0].strip()[-300:]


class _SinBarra:
    """Ya no hay barra ni ventanas flotantes: las sugerencias salen solo en el panel de la extensión de WhatsApp Web.
    Esta clase absorbe las llamadas antiguas sin mostrar nada."""

    class _Barra:
        @staticmethod
        def isVisible():
            return False

    barra = _Barra()
    tarjetas = ()

    def __getattr__(self, nombre):
        return lambda *a, **k: False


class _AsistenteVivoQt:
    """Coordina el puente con la extensión de WhatsApp Web y el panel lateral que ella muestra."""

    def __init__(self, ventana, cliente, obtener_expansion, captura=None):
        self.ventana = ventana
        self.obtener_expansion = obtener_expansion
        self.eventos = queue.Queue()
        self.detenido = False

        self._frases_lock = threading.Lock()
        self._frases_snapshot = [dict(f) for f in ventana.gestion.utilizables()]
        self._ultimo_hwnd = None
        self._ultimo_rect = None
        self._ultima_ventana = None
        self._ultimo_mensaje_ext_ts = 0.0
        self._modo_demo = False
        self._lectura_en_curso = threading.Event()
        self._lector_chat = LectorChat()
        self.captura = captura
        self._registro_ocupado = False
        self._ciclos_registro = 0
        if captura is not None:
            captura._frases = self._obtener_frases_snapshot
            self._temporizador_registro = QTimer(ventana)
            self._temporizador_registro.timeout.connect(self._sincronizar_registro)
            self._temporizador_registro.start(10_000)
            QTimer.singleShot(2000, self._sincronizar_registro)

        anterior_cambiar = ventana.al_cambiar

        def _al_cambiar_completo():
            if anterior_cambiar:
                anterior_cambiar()
            self.actualizar_snapshot()

        ventana.al_cambiar = _al_cambiar_completo

        self.servicio = ServicioAsistenteVivo(
            RecomendadorIA(cliente),
            self._obtener_frases_snapshot,
            al_resultado=lambda res: self.eventos.put(('resultado', res)),
            al_error=lambda msg: self.eventos.put(('error', msg)),
            al_analizar=lambda txt='': self.eventos.put(('analizando', _texto_analizando(txt))),
            usar_opciones=True,
        )
        # Panel lateral en WhatsApp Web: consulta sola cuando el cliente deja de escribir.
        self._chat_panel = ''
        self._chat_analizado = ''
        self._consultadas = {}
        self._ultima_consultada = ''
        self._espera_cliente = QTimer(ventana)
        self._espera_cliente.setSingleShot(True)
        self._espera_cliente.setInterval(3000)
        self._espera_cliente.timeout.connect(self._consultar_automatico)

        self.puente = None
        self.puente_disponible = False
        try:
            puente = PuenteWhatsAppWeb(al_mensaje=self._al_mensaje_puente, al_registro=self._al_registro_puente,
                                        al_accion=lambda accion, chat: self.eventos.put((accion, chat)))
            puente.iniciar()
            self.puente = puente
            self.puente_disponible = True
        except OSError:
            self.puente = None
            self.puente_disponible = False

        self.controlador = _SinBarra()
        ventana.al_toggle_vivo = self.toggle_vivo
        ventana.extension_conectada = self._panel_abierto
        ventana.al_probar_vivo = self.probar_vivo
        ventana.al_analizar_portapapeles = self.analizar_portapapeles

        # Tutorial de la extensión: una sola vez y tras dar tiempo a que la extensión se conecte sola.
        self._espera_tutorial = QTimer(ventana)
        self._espera_tutorial.setSingleShot(True)
        self._espera_tutorial.timeout.connect(ventana.tutorial_extension_automatico)
        self._espera_tutorial.start(10000)

    def actualizar_snapshot(self):
        copia = [dict(f) for f in self.ventana.gestion.utilizables()]
        with self._frases_lock:
            self._frases_snapshot[:] = copia

    def _obtener_frases_snapshot(self):
        with self._frases_lock:
            return [dict(f) for f in self._frases_snapshot]

    def _al_registro_puente(self, chat, mensajes):
        if self.captura is not None:
            self.captura.recibir(chat, mensajes)

    def _sincronizar_registro(self):
        """Cada pocos segundos: consulta si está activado, avisa al usuario y sube lo pendiente."""
        if self.detenido or self.captura is None or self._registro_ocupado:
            return
        self._ciclos_registro += 1
        consultar = self._ciclos_registro % 6 == 1          # estado: al inicio y cada minuto
        if not consultar and not self.captura.hay_pendientes():
            return
        self._registro_ocupado = True

        def operacion():
            if consultar:
                self.captura.consultar_estado()
            if self.captura.activo:
                self.captura.enviar()
            return self.captura.activo

        def terminado(activo, error):
            self._registro_ocupado = False
            if error is None:
                self.ventana.mostrar_aviso_registro(bool(activo))

        self.ventana.trabajos.ejecutar(operacion, terminado)

    def _al_mensaje_puente(self, texto, meta):
        self._ultimo_mensaje_ext_ts = time.monotonic()
        chat_meta = meta.get('chat', '') if isinstance(meta, dict) else ''
        rol_meta = meta.get('rol') if isinstance(meta, dict) else None
        turnos_meta = meta.get('turnos') if isinstance(meta, dict) else None
        if rol_meta or turnos_meta:
            registrado = self.servicio.registrar_turno(
                texto,
                rol=rol_meta or 'cliente',
                chat=chat_meta,
                turnos=turnos_meta,
            )
        else:
            registrado = self.servicio.registrar_mensaje_entrante(texto, chat=chat_meta)
        if registrado and self._panel_abierto():
            ultimo_rol = (turnos_meta[-1].get('rol') if turnos_meta else rol_meta) or 'cliente'
            self.eventos.put(('turno', (chat_meta, ultimo_rol)))
            return
        if registrado and (rol_meta or 'cliente') == 'cliente':
            self.eventos.put((
                'aviso_suave',
                'Mensaje nuevo en WhatsApp Web',
            ))

    def _panel_abierto(self):
        """True si la extensión está mostrando el panel lateral en WhatsApp Web."""
        return self.puente is not None and self.puente.panel_conectado is True

    def _publicar_panel(self, estado, **datos):
        if self.puente is not None:
            # El resultado pertenece al chat que se analizó, aunque el usuario ya haya cambiado de chat.
            chat = datos.pop('chat', None)
            self.puente.publicar_panel(estado, chat=self._chat_panel if chat is None else chat, **datos)

    def _turno_en_panel(self, chat, rol):
        """Mensaje nuevo con el panel abierto: si es del cliente, esperar a que termine de escribir."""
        if not self.servicio.activo:
            return
        cambio_chat = chat != self._chat_panel
        self._chat_panel = chat
        if rol != 'cliente':
            self._espera_cliente.stop()
            self._publicar_panel('listo')
            return
        if cambio_chat:
            self._publicar_panel('listo')
        self._espera_cliente.start()

    def _consultar_automatico(self, forzar=False):
        mensajes = self.servicio.obtener_ultimos_mensajes(chat=self._chat_panel, limite=8)
        if not self.servicio.activo or not mensajes:
            if forzar:
                self._publicar_panel('error', aviso='Todavía no hay mensajes de este chat.')
            return
        huella = self._chat_panel + '\n' + '\n'.join(mensajes)
        # Cada chat recuerda lo último que se consultó: volver a uno sin mensajes nuevos no repite la consulta.
        if not forzar and self._consultadas.get(self._chat_panel) == huella:
            return
        self._consultadas[self._chat_panel] = huella
        if len(self._consultadas) > 60:
            self._consultadas.pop(next(iter(self._consultadas)))
        self._ultima_consultada = huella
        self._chat_analizado = self._chat_panel
        self._publicar_panel('analizando')
        self.servicio.analizar_mensajes(mensajes)

    def usar_sugerencia(self, _frase, texto):
        if not texto:
            return
        if not self._ultimo_hwnd:
            win_act = self._lector_chat.ventana_whatsapp_activa()
            if win_act is not None:
                self._ultimo_hwnd = win_act.hwnd
                self._ultimo_rect = win_act.rect
                self._ultima_ventana = win_act

        expansion = self.obtener_expansion()
        if expansion is not None and self._ultimo_hwnd:
            hwnd_obj = self._ultimo_hwnd
            self.controlador.ocultar_sugerencias()
            expansion.desarmar_pegado_al_clic()
            QApplication.clipboard().setText(texto)
            try:
                activar_ventana(hwnd_obj)
            except Exception:
                pass

            def _al_terminar_insercion(ok_ins, err_ins):
                if self.detenido:
                    return
                if ok_ins:
                    self.eventos.put((
                        'estado_insercion',
                        'Frase copiada y pegada en WhatsApp. Revísala y envía.',
                    ))
                elif err_ins == 'sin_foco':
                    expansion.armar_pegado_al_clic(
                        texto,
                        hwnd_obj,
                        al_pegar=lambda ok_c, _e: (
                            self.eventos.put((
                                'estado_insercion',
                                'Frase copiada y pegada en WhatsApp. Revísala y envía.'
                                if ok_c else
                                'Copiada al portapapeles. Pégala en el chat con Ctrl+V.',
                            ))
                            if not self.detenido else None
                        ),
                    )
                    self.eventos.put((
                        'estado_insercion',
                        'Copiada al portapapeles · Haz clic en la caja del chat de WhatsApp para pegarla.',
                    ))
                else:
                    self.eventos.put((
                        'estado_insercion',
                        'Copiada al portapapeles (pegado automático bloqueado). Pégala con Ctrl+V.',
                    ))

            ok = expansion.insertar_texto_en_ventana(
                texto,
                hwnd_obj,
                enfocar_destino=lambda h=hwnd_obj: self._lector_chat.enfocar_caja_mensaje(h),
                al_terminar=_al_terminar_insercion,
            )
            aviso = 'Insertando frase en WhatsApp…' if ok else 'Espera a que termine la inserción en curso.'
            self.controlador.mostrar_aviso(aviso)
            if ok:
                self.ventana.estado.setText(aviso)
            return

        QApplication.clipboard().setText(texto)
        self.controlador.mostrar_aviso('Copiada al portapapeles. Pégala y revísala antes de enviar.')
        self.ventana.estado.setText('Sugerencia copiada al portapapeles. Revísala antes de enviarla.')

    def toggle_vivo(self, activo):
        if bool(activo):
            self._modo_demo = False
            self.servicio.activar()
            self._publicar_panel('listo')
            self.controlador.establecer_activo(True)
            self.controlador.limpiar_contexto()
            self.controlador.mostrar_aviso(
                'Escuchando WhatsApp Web · Las sugerencias salen en el panel de la extensión.'
            )
            detalle = (
                'Estado: Activo. Abre WhatsApp Web con la extensión de FraseYa: las sugerencias salen en su panel.'
                if self.puente_disponible else
                'Estado: Activo, pero otra ventana de FraseYa ya usa la extensión (puerto local 47821 ocupado). '
                'Cierra esa ventana para que las sugerencias salgan en WhatsApp Web.'
            )
            if self.ventana.panel_ia is not None:
                self.ventana.panel_ia.establecer_estado_vivo(True, detalle)
        else:
            self.servicio.pausar()
            self._espera_cliente.stop()
            self._publicar_panel('inactivo')
            self.controlador.establecer_activo(False)
            if not self._modo_demo:
                self.controlador.ocultar_todo()
            if self.ventana.panel_ia is not None:
                self.ventana.panel_ia.establecer_estado_vivo(
                    False, 'Estado: Pausado. No se observan chats de WhatsApp.'
                )

    def ocultar_flotante(self):
        self._modo_demo = False
        if self.servicio.activo:
            self.servicio.pausar()
            self.controlador.establecer_activo(False)
            if self.ventana.panel_ia is not None:
                self.ventana.panel_ia.establecer_estado_vivo(
                    False, 'Estado: Pausado al ocultar la barra flotante.'
                )

    def analizar_portapapeles(self):
        texto = QApplication.clipboard().text()
        if not texto.strip():
            if self.controlador.barra.isVisible():
                self.controlador.mostrar_aviso('Portapapeles vacío. Copia un mensaje del cliente primero.')
            if self.ventana.panel_ia is not None:
                self.ventana.panel_ia.estado_vivo.setText('Portapapeles vacío. Copia un mensaje del cliente primero.')
            return
        self._modo_demo = True
        self.controlador.mostrar_barra(self._ultimo_rect)
        self.controlador.establecer_cargando(True)
        self.controlador.mostrar_aviso('Analizando mensaje del portapapeles…')
        if self.ventana.panel_ia is not None:
            self.ventana.panel_ia.estado_vivo.setText('Analizando mensaje del portapapeles…')
        self.servicio.analizar_manual(texto)

    def leer_ultimos_3(self):
        if self.detenido or self._lectura_en_curso.is_set():
            return
        self._lectura_en_curso.set()
        self.controlador.establecer_cargando(True)
        self.controlador.mostrar_aviso('Leyendo últimos 3 mensajes…')
        if self.ventana.panel_ia is not None:
            self.ventana.panel_ia.estado_vivo.setText('Leyendo últimos 3 mensajes de WhatsApp…')
        threading.Thread(target=self._trabajar_lectura, name='fraseya-leer-ultimos-3', daemon=True).start()

    def _resolver_ventana_actual(self):
        win = self._lector_chat.ventana_whatsapp_activa()
        if win is None and self._ultima_ventana is not None:
            win = self._lector_chat.ventana_por_hwnd(self._ultima_ventana.hwnd)
            if win is None:
                rect_vivo = self._lector_chat.rect_ventana(self._ultima_ventana.hwnd)
                if rect_vivo is not None:
                    win = VentanaChat(
                        hwnd=self._ultima_ventana.hwnd,
                        titulo=self._ultima_ventana.titulo,
                        rect=rect_vivo,
                        tipo=self._ultima_ventana.tipo,
                    )
        if win is not None:
            self._ultimo_hwnd = win.hwnd
            self._ultimo_rect = win.rect
            self._ultima_ventana = win
        return win

    def _trabajar_lectura(self):
        try:
            win = self._resolver_ventana_actual()
            extension_reciente = (
                self._ultimo_mensaje_ext_ts > 0.0
                and (time.monotonic() - self._ultimo_mensaje_ext_ts) <= _VENTANA_EXT_ACTIVA_SEG
            )
            mensajes: list[str] = []
            if win is not None:
                if win.tipo == 'web' and extension_reciente:
                    mensajes = self.servicio.obtener_ultimos_mensajes(limite=8)
                    if not mensajes:
                        mensajes = self._lector_chat.leer_ultimos_mensajes(win, limite=8, incluir_salientes=True)
                else:
                    mensajes = self._lector_chat.leer_ultimos_mensajes(win, limite=8, incluir_salientes=True)
                    if not mensajes and win.tipo == 'web':
                        mensajes = self.servicio.obtener_ultimos_mensajes(limite=8)
            else:
                mensajes = self.servicio.obtener_ultimos_mensajes(limite=8)

            if self.detenido:
                return
            if not mensajes:
                self.eventos.put((
                    'error',
                    'No se detectaron mensajes visibles. Abre un chat en WhatsApp o usa «Portapapeles».',
                ))
                return

            n = len(mensajes)
            etiqueta = f'Leídos {n} mensajes · Generando 3 opciones…' if n > 1 else 'Leído 1 mensaje · Generando 3 opciones…'
            self.eventos.put(('analizando', etiqueta))
            self.servicio.analizar_mensajes(mensajes, asincrono=False)
        except Exception as err:
            if not self.detenido:
                self.eventos.put(('error', str(err) or 'No se pudieron leer los mensajes del chat.'))
        finally:
            self._lectura_en_curso.clear()
            if not self.detenido:
                self.eventos.put(('fin_carga', None))

    def probar_vivo(self):
        self._modo_demo = True
        resultado = ServicioAsistenteVivo.crear_resultado_demo(self.ventana.gestion.utilizables())
        self.controlador.mostrar_sugerencias(resultado, self._ultimo_rect)
        if self.ventana.panel_ia is not None:
            self.ventana.panel_ia.estado_vivo.setText(
                'Vista previa abierta: prueba «Usar», «Editar» o descartar cada tarjeta.'
            )

    def procesar_eventos(self):
        while True:
            try:
                tipo, dato = self.eventos.get_nowait()
            except queue.Empty:
                break
            if tipo == 'turno':
                self._turno_en_panel(*dato)
                continue
            if tipo == 'generar':
                self._chat_panel = dato or self._chat_panel
                self._consultar_automatico(forzar=True)
                continue
            if self._panel_abierto() and tipo in ('resultado', 'analizando', 'error'):
                # Con el panel dentro de WhatsApp Web no se abre la ventana flotante.
                if tipo == 'resultado':
                    self._publicar_panel('opciones', chat=self._chat_analizado or self._chat_panel, tema=dato.tema, pregunta=_pendiente_del_cliente(dato.mensaje_origen), opciones=[
                        {'tono': o.etiqueta.split('·', 1)[-1].strip(), 'texto': str(o.frase.get('contenido') or ''), 'fuente': o.motivo}
                        for o in dato.opciones])
                elif tipo == 'error':
                    self._publicar_panel('error', chat=self._chat_analizado or self._chat_panel, aviso=str(dato))
                self.controlador.establecer_cargando(False)
                continue
            if tipo == 'resultado':
                self.controlador.establecer_cargando(False)
                rect = (
                    self._lector_chat.rect_ventana(self._ultimo_hwnd) or self._ultimo_rect
                    if self._ultimo_hwnd else self._ultimo_rect
                )
                self.controlador.mostrar_sugerencias(dato, rect)
                if self.ventana.panel_ia is not None:
                    self.ventana.panel_ia.estado_vivo.setText(
                        f'Sugerencias listas · {dato.tema} ({dato.animo})'
                    )
            elif tipo == 'analizando':
                if self.controlador.barra.isVisible() or self._modo_demo or self.servicio.activo:
                    if not self.controlador.barra.isVisible():
                        self.controlador.mostrar_barra(self._ultimo_rect)
                    self.controlador.mostrar_aviso(str(dato) or 'Analizando mensaje…')
                if self.ventana.panel_ia is not None:
                    self.ventana.panel_ia.estado_vivo.setText(str(dato) or 'Analizando mensaje…')
            elif tipo == 'aviso_suave':
                if self.controlador.barra.isVisible() and not self._lectura_en_curso.is_set():
                    self.controlador.mostrar_aviso(str(dato))
            elif tipo == 'estado_insercion':
                self.controlador.mostrar_aviso(str(dato))
                self.ventana.estado.setText(str(dato))
            elif tipo == 'fin_carga':
                self.controlador.establecer_cargando(False)
            elif tipo == 'error':
                self.controlador.establecer_cargando(False)
                if self.controlador.barra.isVisible() or self._modo_demo or self.servicio.activo:
                    if not self.controlador.barra.isVisible():
                        self.controlador.mostrar_barra(self._ultimo_rect)
                    self.controlador.mostrar_aviso(str(dato))
                if self.ventana.panel_ia is not None:
                    self.ventana.panel_ia.estado_vivo.setText(str(dato))

    def detener(self):
        if self.detenido:
            return
        self.detenido = True
        if self.puente is not None:
            self.puente.detener()
        self.servicio.detener()
        self.controlador.detener()


def _crear_bandeja(ventana, sincronizar, obtener_estado):
    tray = QSystemTrayIcon(QIcon(str(recurso('fraseya.ico'))), ventana)
    menu = QMenu(ventana)

    def mostrar():
        marco = ventana.window()
        marco.showMaximized()
        marco.raise_()
        marco.activateWindow()

    for texto, accion in [
        ('Abrir FraseYa', mostrar),
        ('Sincronizar', sincronizar),
        ('Ocultar ventana', lambda: ventana.window().hide()),
        ('Salir', ventana.close),
    ]:
        a = QAction(texto, menu)
        a.triggered.connect(accion)
        menu.addAction(a)
    tray.setContextMenu(menu)
    tarjeta = TarjetaBandeja(obtener_estado, mostrar, sincronizar, ventana.close)
    tray.tarjeta = tarjeta

    def al_pulsar(motivo):
        if motivo == QSystemTrayIcon.DoubleClick:
            tarjeta.hide()
            mostrar()
        elif motivo == QSystemTrayIcon.Trigger:
            tarjeta.mostrar_junto_al_reloj()

    tray.activated.connect(al_pulsar)
    tray.setToolTip('FraseYa')
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray.show()
    return tray


def _ejecutar_sesion(app, auth, sesion, ruta_usuario, con_teclado, anfitrion):
    with RepositorioSQLite(ruta_usuario) as repo:
        # Quien no es administrador verificado necesita aprobación para usar sus frases nuevas.
        es_admin = sesion.token != 'offline' and sesion.rol == 'administrador'
        gestion = GestionFrases(repo)
        gestion.exigir_aprobacion = not es_admin
        gestion.autor_actual = sesion.usuario if sesion.token != 'offline' else ''
        if es_admin:
            repo.aprobar_propias()
        ventana = VentanaQt(gestion, autenticacion=auth, sesion=sesion)
        expansion = None
        eventos = queue.Queue()
        detenido = False

        servicio = ServicioSincronizacion(
            repo,
            crear_lector=lambda: RepositorioSupabase(auth.cliente),
            al_resultado=eventos.put,
        )
        Configuracion(repo).migrar_intervalo()
        servicio.configurar(Configuracion(repo).leer().intervalo_sincronizacion_min)

        if con_teclado:
            try:
                from .qt_expansion import ExpansionQt
                expansion = ExpansionQt(ventana, repo)
            except (ImportError, OSError, RuntimeError) as e:
                ventana.estado.setText('Expansión de teclado no disponible: ' + str(e))

        moderacion = (ServicioModeracion(repo, auth.cliente)
                      if sesion.token != 'offline' and not es_admin else None)
        moderacion_en_curso = False
        rondas_vacias = 0

        def sincronizar_moderacion():
            """Usuario: envía lo pendiente y trae las decisiones. Administrador: actualiza el contador."""
            nonlocal moderacion_en_curso, rondas_vacias
            if es_admin:
                if ventana.panel_moderacion is not None:
                    if ventana._pagina_actual == 'moderacion':
                        ventana.panel_moderacion.recargar(silencioso=True)   # la bandeja abierta se actualiza sola
                    else:
                        ventana.panel_moderacion.contar_pendientes()
                if ventana.panel_cuentas is not None:
                    ventana.panel_cuentas.recargar(silencioso=True)
                if ventana._pagina_actual == 'interacciones' and ventana.panel_interacciones is not None:
                    ventana.panel_interacciones.recargar(silencioso=True)
                return
            if moderacion is None or moderacion_en_curso:
                return
            lote = moderacion.preparar()
            if not lote and not repo.frases_enviadas():
                # Sin nada enviado se consulta solo cada 4.ª ronda (1 min): basta para recuperar frases del servidor.
                rondas_vacias += 1
                if (rondas_vacias - 1) % 4:
                    return
            moderacion_en_curso = True

            def terminado(resultado, error):
                nonlocal moderacion_en_curso
                moderacion_en_curso = False
                if error is not None:
                    # Se reintenta en la próxima ronda; si había frases nuevas, se avisa para que no parezca perdida.
                    if lote:
                        ventana.mostrar_aviso(
                            'No se pudo enviar su frase a revisión (' + str(error)[:120] + '). Se reintentará sola.', 'aviso')
                    return
                if lote:
                    ventana.mostrar_aviso(
                        'Su frase se envió a revisión. Un administrador la verá en su bandeja.', 'info')
                if moderacion.aplicar(*resultado):
                    ventana.refrescar()
                    ventana.frases_cambiaron()
                    necesita_atencion = any(e != 'aprobada' for _t, e, _m in moderacion.ultimos_cambios)
                    ventana.mostrar_aviso(
                        describir_cambios(moderacion.ultimos_cambios)
                        or 'Un administrador revisó sus frases. Compruebe su estado en Mis frases.',
                        'aviso' if necesita_atencion else 'ok')

            ventana.trabajos.ejecutar(lambda: moderacion.transmitir(lote), terminado)

        anterior_al_cambiar = ventana.al_cambiar

        def al_cambiar_con_moderacion():
            if anterior_al_cambiar:
                anterior_al_cambiar()
            sincronizar_moderacion()

        ventana.al_cambiar = al_cambiar_con_moderacion
        temporizador_moderacion = QTimer(ventana)
        temporizador_moderacion.timeout.connect(sincronizar_moderacion)
        if sesion.token != 'offline':
            # Cada 15 s: el administrador ve pronto las frases nuevas y el usuario, las decisiones.
            temporizador_moderacion.start(15_000)
            QTimer.singleShot(1500, sincronizar_moderacion)
            if es_admin and ventana.panel_cuentas is not None:
                QTimer.singleShot(2500, ventana.panel_cuentas.recargar)

        def configurar_ajustes(a):
            servicio.configurar(a.intervalo_sincronizacion_min)
            if expansion:
                expansion.aplicar(a)

        def sincronizar():
            if sesion.token == 'offline':
                ventana.sincronizacion.mostrar('offline', *resumen_corto(repo, 'offline'))
                return
            ventana.sincronizacion.mostrar('comprobando', *resumen_corto(repo, 'comprobando'))
            servicio.solicitar()
            sincronizar_moderacion()

        ventana.al_configurar = configurar_ajustes
        ventana.al_sincronizar = sincronizar

        asistente_vivo = (
            _AsistenteVivoQt(ventana, auth.cliente, lambda: expansion,
                             captura=CapturaInteracciones(auth.cliente))
            if sesion.token != 'offline'
            else None
        )
        ultimo_estado = {'valor': 'offline' if sesion.token == 'offline' else 'pendiente'}

        def estado_bandeja():
            captura = asistente_vivo.captura if asistente_vivo is not None else None
            return {'sincronizacion': resumen_corto(repo, ultimo_estado['valor']),
                    'asistente': asistente_vivo.servicio.activo if asistente_vivo is not None else None,
                    'conectado': asistente_vivo._panel_abierto() if asistente_vivo is not None else False,
                    'registro': captura.activo if captura is not None else False}

        tray = _crear_bandeja(ventana, sincronizar, estado_bandeja)
        timer = QTimer(ventana)

        def atender():
            while True:
                try:
                    r = eventos.get_nowait()
                except queue.Empty:
                    break
                estado, texto = resumen_estado(repo, r, sin_conexion=sesion.token == 'offline')
                ventana.sincronizacion.mostrar(estado, *resumen_corto(repo, estado), texto)
                ultimo_estado['valor'] = estado
                corto = resumen_corto(repo, estado)[0]
                tray.setToolTip('FraseYa\n' + corto + (' · Registrando' if estado_bandeja()['registro'] else ''))
                if r.estado == 'actualizada':
                    ventana.categorias()
                    ventana.refrescar()
                    ventana.frases_cambiaron()
            if asistente_vivo is not None:
                asistente_vivo.procesar_eventos()

        timer.timeout.connect(atender)
        timer.start(100)

        estado, texto = resumen_estado(repo, sin_conexion=sesion.token == 'offline')
        ventana.sincronizacion.mostrar(estado, *resumen_corto(repo, estado), texto)

        def detener():
            nonlocal detenido
            if detenido:
                return
            detenido = True
            anfitrion.al_ocultar = None
            timer.stop()
            tray.tarjeta.hide()
            tray.hide()
            servicio.detener()
            if asistente_vivo is not None:
                asistente_vivo.detener()
            if expansion is not None:
                expansion.detener()
            bucle.quit()

        bucle = QEventLoop()
        ventana.al_salir = detener
        anfitrion.mostrar(ventana)
        if sesion.token != 'offline' and QSystemTrayIcon.isSystemTrayAvailable():
            anfitrion.al_ocultar = lambda: tray.showMessage(
                'FraseYa sigue activa',
                'Sigue funcionando y registrando junto al reloj. Para cerrarla: clic derecho en el icono y «Salir».')
        if sesion.token != 'offline':
            servicio.iniciar()
        try:
            bucle.exec()
        finally:
            relanzar = bool(getattr(ventana, 'solicito_cerrar_sesion', False))
            detener()
            if relanzar:
                # Queda a la vista, inactiva, hasta que el acceso la reemplace.
                ventana.setEnabled(False)
                ventana.show()
            else:
                anfitrion.quitar(ventana)
            app.processEvents()
        return relanzar


def _guardar_token(almacen, url):
    def guardar(token):
        try:
            almacen.guardar(url, token)
        except OSError:
            almacen.borrar()  # sin cifrado no se recuerda; se pedirá la contraseña
    return guardar


def _restaurar_sesion(auth, almacen):
    """Entra con la sesión recordada. Devuelve (sesion, aviso)."""
    token = almacen.leer(auth.cliente.url)
    if not token:
        return None, ''
    try:
        return auth.restaurar(token, _guardar_token(almacen, auth.cliente.url)), ''
    except ErrorSupabase as error:
        if error.estado in (400, 401, 403):
            almacen.borrar()
            return None, 'La sesión guardada venció. Inicia sesión nuevamente.'
        return None, str(error)


def _leer_credenciales(almacen, url):
    try:
        correo, clave = json.loads(almacen.leer(url) or '')
        return str(correo), str(clave)
    except (ValueError, TypeError):
        return None


def abrir(ruta, con_teclado=True, configurar=False):
    app = QApplication.instance() or QApplication([])
    app.setApplicationName('FraseYa')
    app.setStyleSheet(hoja_estilo())
    app.setWindowIcon(QIcon(str(recurso('fraseya.ico'))))
    app.setQuitOnLastWindowClosed(False)

    archivo = Path(ruta).parent / 'supabase.json'
    if not archivo.exists() or configurar:
        if not configurar_conexion(archivo):
            return

    auth = AutenticacionSupabase(cargar_cliente(archivo))
    almacen = SesionGuardada(archivo.parent / 'sesion.dat')
    # Correo y contraseña para rellenar el acceso; se conservan al cerrar sesión.
    datos_acceso = SesionGuardada(archivo.parent / 'acceso.dat')
    recordada = False
    anfitrion = VentanaUnica()
    acceso = None
    try:
        sesion, aviso = _restaurar_sesion(auth, almacen)
        recordada = sesion is not None
        while True:
            if sesion is None:
                acceso = AccesoQt(auth)
                guardadas = _leer_credenciales(datos_acceso, auth.cliente.url)
                if guardadas:
                    acceso.precargar(*guardadas)
                if aviso:
                    acceso.aviso.setText(aviso)
                    aviso = ''
                if anfitrion.pedir_acceso(acceso) != QDialog.Accepted or acceso.sesion is None:
                    break
                sesion = acceso.sesion
                recordada = sesion.token != 'offline' and getattr(acceso, 'recordar', False) is True
                if recordada:
                    auth.recordar(_guardar_token(almacen, auth.cliente.url))
                    credenciales = getattr(acceso, 'credenciales', None)
                    if isinstance(credenciales, tuple):
                        _guardar_token(datos_acceso, auth.cliente.url)(json.dumps(credenciales))
                elif sesion.token != 'offline':
                    almacen.borrar()
                    datos_acceso.borrar()
            if sesion.token != 'offline' and auth.cliente.requiere_cambio_clave() is True:
                # Contraseña temporal que puso un administrador: se cambia antes de usar la aplicación.
                cambio = CambiarClaveQt(auth.cliente)
                if anfitrion.pedir_acceso(cambio) != QDialog.Accepted:
                    almacen.borrar()
                    datos_acceso.borrar()
                    auth.salir(sesion)
                    recordada = False
                    sesion = None
                    continue
                datos_acceso.borrar()     # ahí quedaba la contraseña temporal
                acceso = cambio
            auth.validar(sesion)
            registrar_ultimo_perfil(ruta, sesion)
            ruta_usuario = ruta_bd_sesion(ruta, sesion)
            relanzar = False
            try:
                # El formulario sigue a la vista hasta que la aplicación ocupa su lugar.
                if isinstance(acceso, QDialog):
                    acceso.show()
                relanzar = _ejecutar_sesion(app, auth, sesion, ruta_usuario, con_teclado, anfitrion)
            finally:
                # Cerrar la ventana conserva la sesión recordada; «Cerrar sesión» la revoca.
                if relanzar:
                    almacen.borrar()
                    recordada = False
                if auth._sesion and not recordada:
                    auth.salir(auth._sesion)
            if not relanzar:
                break
            sesion = None
    finally:
        anfitrion.hide()
        anfitrion.deleteLater()
        if auth._sesion and not recordada:
            auth.salir(auth._sesion)
        auth.cerrar()
