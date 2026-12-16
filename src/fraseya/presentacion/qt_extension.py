"""Ventana guía para conectar la extensión de WhatsApp Web (se detecta sola cuando funciona)."""
import json
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget,
)

from .qt_paneles import QLabel, boton

CONECTADA, SIN_CONEXION, NO_INSTALADA = 'conectada', 'sin_conexion', 'no_instalada'
WHATSAPP_WEB = 'https://web.whatsapp.com'
DIRECCIONES = {'Chrome': 'chrome://extensions', 'Edge': 'edge://extensions'}

# Cada estado: (texto de la etiqueta, colores de la etiqueta, título, explicación).
TEXTOS = {
    NO_INSTALADA: (
        'No detectada', ('#fef3c7', '#92400e'), 'Falta la extensión',
        'Sin ella, FraseYa no lee WhatsApp Web. Solo se hace una vez por navegador y esta ventana avisa cuando funcione.'),
    SIN_CONEXION: (
        'Instalada, sin conexión', ('#fef3c7', '#92400e'), 'Recarga la extensión',
        'La extensión está instalada, pero WhatsApp Web aún no responde. Abre WhatsApp Web. Si ya está abierto, '
        'o acabas de actualizar FraseYa, pulsa «Recargar» en la tarjeta de la extensión y recarga la pestaña.'),
    CONECTADA: (
        'Conectada', ('#dcfce7', '#166534'), 'Todo listo',
        'La extensión responde. Activa el Asistente IA en esta aplicación.'),
}


def estado_extension(conectada, vista_antes):
    """Conectada ahora; o ya se conectó alguna vez (instalada); o nunca se ha visto."""
    if conectada:
        return CONECTADA
    return SIN_CONEXION if vista_antes else NO_INSTALADA


def carpeta_extension():
    """Carpeta con los archivos de la extensión: junto al programa instalado o en el proyecto."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent / 'extension_wsp'
    return Path(__file__).resolve().parents[3] / 'extension_wsp'


def _es_nuestra(ajustes):
    """¿Esta entrada de extensiones de Chrome/Edge es la extensión de FraseYa?"""
    if not isinstance(ajustes, dict):
        return False
    manifiesto = ajustes.get('manifest') if isinstance(ajustes.get('manifest'), dict) else {}
    nombre = str(manifiesto.get('name', ''))
    ruta = str(ajustes.get('path', '')).replace('\\', '/').rstrip('/').lower()
    return ('fraseya' in nombre.lower() and 'whatsapp' in nombre.lower()) or ruta.endswith('/extension_wsp')


def extension_instalada(raices=None):
    """True si Chrome o Edge tienen cargada la extensión de FraseYa (aunque WhatsApp Web esté cerrado).

    Solo lee, en este equipo, la lista de extensiones de los perfiles del navegador; no envía nada.
    """
    if raices is None:
        local = os.environ.get('LOCALAPPDATA')
        if not local:
            return False
        raices = [Path(local) / 'Google' / 'Chrome' / 'User Data', Path(local) / 'Microsoft' / 'Edge' / 'User Data']
    for raiz in raices:
        try:
            perfiles = [p for p in Path(raiz).iterdir() if p.is_dir() and (p.name == 'Default' or p.name.startswith('Profile '))]
        except OSError:
            continue
        for perfil in perfiles:
            for archivo in ('Secure Preferences', 'Preferences'):
                try:
                    datos = json.loads((perfil / archivo).read_text(encoding='utf-8'))
                    ajustes = datos.get('extensions', {}).get('settings', {})
                except (OSError, ValueError, AttributeError):
                    continue
                if isinstance(ajustes, dict) and any(_es_nuestra(a) for a in ajustes.values()):
                    return True
    return False


def _texto(valor, css='', ajustar=False):
    e = QLabel(valor)
    e.setStyleSheet('background:transparent; border:0;' + css)
    e.setWordWrap(ajustar)
    return e


class DialogoExtension(QDialog):
    """Pasos para cargar la extensión y estado en vivo. No bloquea: se puede dejar abierta mientras se hace."""

    def __init__(self, parent, *, conectada, vista_antes=False, al_conectada=None, al_asistente=None,
                 carpeta=None, instalada=extension_instalada):
        super().__init__(parent)
        self._conectada = conectada
        self._vista_antes = bool(vista_antes)
        self._instalada = instalada
        self._instalada_en = 0.0
        self._instalada_valor = False
        self._al_conectada = al_conectada
        self._al_asistente = al_asistente
        self._carpeta = Path(carpeta) if carpeta is not None else carpeta_extension()
        self._navegador = 'Chrome'
        self.setWindowTitle('Conectar WhatsApp Web')
        self.setModal(False)
        self.setMinimumWidth(600)
        app = QApplication.instance()
        if app is not None:
            self.setStyleSheet(app.styleSheet())

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(26, 22, 26, 18)
        raiz.setSpacing(12)
        cab = QHBoxLayout()
        self.titulo = _texto('', 'font-size:18px; font-weight:800; color:#0f172a;')
        self.etiqueta = _texto('', '')
        self.etiqueta.setAlignment(Qt.AlignCenter)
        cab.addWidget(self.titulo, 1)
        cab.addWidget(self.etiqueta, 0, Qt.AlignVCenter)
        raiz.addLayout(cab)
        self.explicacion = _texto('', 'font-size:12px; color:#475569;', True)
        raiz.addWidget(self.explicacion)

        self.pasos = QWidget()
        pl = QVBoxLayout(self.pasos)
        pl.setContentsMargins(0, 6, 0, 0)
        pl.setSpacing(10)
        self._fila_navegador(pl)
        self._fila(pl, '2', 'Activa «Modo de desarrollador» (interruptor arriba a la derecha).')
        self.btn_carpeta = boton('Abrir carpeta', self.abrir_carpeta)
        self._fila(pl, '3', 'Pulsa «Cargar descomprimida» y elige la carpeta de la extensión.', self.btn_carpeta)
        self.btn_whatsapp = boton('Abrir WhatsApp Web', self.abrir_whatsapp)
        self._fila(pl, '4', 'Abre WhatsApp Web y recarga la pestaña.', self.btn_whatsapp)
        self.nota_carpeta = _texto('', 'font-size:11px; color:#b45309;', True)
        self.nota_carpeta.hide()
        pl.addWidget(self.nota_carpeta)
        raiz.addWidget(self.pasos)

        linea = QFrame()
        linea.setFrameShape(QFrame.HLine)
        linea.setStyleSheet('color:#e2e8f0;')
        raiz.addWidget(linea)
        pie = QHBoxLayout()
        self.pie_texto = _texto('¿Ya la tienes? Se detecta sola.', 'font-size:11px; color:#64748b;')
        pie.addWidget(self.pie_texto, 1)
        self.btn_asistente = boton('Ir al Asistente IA', self._ir_asistente, principal=True)
        self.btn_mas_tarde = boton('Más tarde', self.close)
        self.btn_listo = boton('Ya la cargué', self.close, principal=True)
        pie.addWidget(self.btn_asistente)
        pie.addWidget(self.btn_mas_tarde)
        pie.addWidget(self.btn_listo)
        raiz.addLayout(pie)

        self._reloj = QTimer(self)
        self._reloj.timeout.connect(self.actualizar)
        self._reloj.start(2000)
        self.actualizar()

    # ── construcción ─────────────────────────────────────────
    @staticmethod
    def _numero(n):
        e = _texto(n, 'background:#16263d; color:#ffffff; border-radius:11px; font-size:12px; font-weight:700;')
        e.setFixedSize(22, 22)
        e.setAlignment(Qt.AlignCenter)
        return e

    def _fila(self, capa, n, texto, accion=None):
        fila = QHBoxLayout()
        fila.setSpacing(10)
        fila.addWidget(self._numero(n), 0, Qt.AlignTop)
        fila.addWidget(_texto(texto, 'font-size:12px; color:#1f2937;', True), 1)
        if accion is not None:
            fila.addWidget(accion, 0, Qt.AlignVCenter)
        capa.addLayout(fila)
        return fila

    def _fila_navegador(self, capa):
        fila = QHBoxLayout()
        fila.setSpacing(10)
        fila.addWidget(self._numero('1'), 0, Qt.AlignTop)
        fila.addWidget(_texto('Copia la dirección, abre una pestaña nueva y pégala con Ctrl+V.',
                              'font-size:12px; color:#1f2937;', True), 1)
        capa.addLayout(fila)
        botones = QHBoxLayout()
        botones.setSpacing(8)
        botones.setContentsMargins(32, 0, 0, 0)
        self.selector = {}
        for nombre in DIRECCIONES:
            b = QPushButton(nombre)
            b.setCheckable(True)
            b.setChecked(nombre == self._navegador)
            b.setStyleSheet('QPushButton{padding:4px 10px; border-radius:6px; border:1px solid #cbd5e1;'
                            ' background:#ffffff; color:#334155;}'
                            'QPushButton:checked{border:1px solid #2875e8; background:#eaf2fe; color:#1d4fb0;}')
            b.clicked.connect(lambda _=False, n=nombre: self.elegir_navegador(n))
            self.selector[nombre] = b
            botones.addWidget(b)
        self.btn_copiar = boton('', self.copiar_direccion)
        botones.addWidget(self.btn_copiar)
        botones.addStretch(1)
        capa.addLayout(botones)
        self._texto_copiar()

    def _texto_copiar(self):
        self.btn_copiar.setText(f'Copiar {DIRECCIONES[self._navegador]}')

    # ── acciones ─────────────────────────────────────────────
    def elegir_navegador(self, nombre):
        self._navegador = nombre
        for n, b in self.selector.items():
            b.setChecked(n == nombre)
        self._texto_copiar()

    def direccion(self):
        return DIRECCIONES[self._navegador]

    def copiar_direccion(self):
        QApplication.clipboard().setText(self.direccion())
        self.btn_copiar.setText('Copiado ✓')
        QTimer.singleShot(1800, self._texto_copiar)

    def abrir_carpeta(self):
        if not self._carpeta.is_dir():
            self.nota_carpeta.setText(f'No se encontró la carpeta de la extensión ({self._carpeta}). '
                                      'Reinstala FraseYa o usa la carpeta extension_wsp del proyecto.')
            self.nota_carpeta.show()
            return
        self.nota_carpeta.hide()
        try:
            os.startfile(str(self._carpeta))  # solo existe en Windows
        except (AttributeError, OSError):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._carpeta)))

    def abrir_whatsapp(self):
        QDesktopServices.openUrl(QUrl(WHATSAPP_WEB))

    def _ir_asistente(self):
        self.close()
        if self._al_asistente:
            self._al_asistente()

    # ── estado en vivo ───────────────────────────────────────
    def _esta_instalada(self):
        """Lee los perfiles del navegador como mucho cada 10 s."""
        ahora = time.monotonic()
        if ahora - self._instalada_en > 10:
            self._instalada_en = ahora
            try:
                self._instalada_valor = bool(self._instalada())
            except Exception:
                self._instalada_valor = False
        return self._instalada_valor

    def estado(self):
        return estado_extension(bool(self._conectada()), self._vista_antes or self._esta_instalada())

    def actualizar(self):
        conectada = bool(self._conectada())
        if conectada and not self._vista_antes:
            self._vista_antes = True
            if self._al_conectada:
                self._al_conectada()
        estado = estado_extension(conectada, self._vista_antes or self._esta_instalada())
        rotulo, (fondo, color), titulo, explicacion = TEXTOS[estado]
        self.etiqueta.setText(rotulo)
        self.etiqueta.setStyleSheet(f'background:{fondo}; color:{color}; border-radius:10px; padding:3px 12px;'
                                    ' font-size:11px; font-weight:700;')
        self.titulo.setText(titulo)
        self.explicacion.setText(explicacion)
        listo = estado == CONECTADA
        self.pasos.setVisible(not listo)
        self.pie_texto.setVisible(not listo)
        self.btn_asistente.setVisible(listo and self._al_asistente is not None)
        self.btn_mas_tarde.setText('Cerrar' if listo else 'Más tarde')
        self.btn_listo.setVisible(not listo)
        self.adjustSize()

    def closeEvent(self, evento):
        self._reloj.stop()
        super().closeEvent(evento)
