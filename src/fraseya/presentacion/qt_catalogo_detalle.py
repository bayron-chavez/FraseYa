"""Detalle de una frase del catálogo compartido: mensaje, vista previa, datos, registro y calidad."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel as _EtiquetaQt, QLineEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from fraseya.aplicacion.resolver_variables import detectar
from .qt_ficha import BurbujaChat, TextoResaltado, VALORES_EJEMPLO, tarjeta, texto_en_html
from .qt_insignias import insignia
from .qt_moderacion import _avatar
from .qt_paneles import QLabel, boton
from .qt_pestanas import Pestana
from .qt_temas import _DETALLES, _PALETAS

_TONO_ALERTA = {'Alto': 'error', 'Medio': 'aviso'}
_PESTANAS = (('resumen', 'Resumen', 'frases'), ('registro', 'Registro', 'sincronizar'), ('calidad', 'Calidad', 'moderacion'))


def _c():
    return {**_PALETAS['claro'], **_DETALLES['claro']}


def _texto(valor, css=''):
    e = QLabel(valor)
    e.setStyleSheet('background:transparent; border:0;' + css)
    return e


def _punto(color, tam=9):
    e = _EtiquetaQt(textFormat=Qt.PlainText)
    e.setFixedSize(tam, tam)
    e.setStyleSheet(f'background:{color}; border-radius:{tam // 2}px; border:0;')
    return e


def _dato(clave, valor):
    columna = QVBoxLayout()
    columna.setSpacing(1)
    columna.addWidget(_texto(clave, 'font-size:11px; color:#64748b;'))
    v = _texto(valor, 'font-size:13px; font-weight:700; color:#0f172a;')
    v.setWordWrap(True)
    columna.addWidget(v)
    return columna


def _fecha(valor):
    from .qt_catalogo_admin import fecha_corta
    return fecha_corta(valor)


class DetalleFrase(QWidget):
    """Barra superior (volver, migas, estado, anterior/siguiente), cabecera con acciones y pestañas."""

    def __init__(self, *, al_volver, al_mover, al_editar, al_retirar, al_duplicar, al_abrir_propia, al_abrir_otra, al_publicar=None):
        super().__init__()
        self._al_volver, self._al_mover = al_volver, al_mover
        self._al_editar, self._al_retirar, self._al_duplicar = al_editar, al_retirar, al_duplicar
        self._al_abrir_propia, self._al_abrir_otra, self._al_publicar = al_abrir_propia, al_abrir_otra, al_publicar
        self._fila = None

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(12)

        # Barra superior
        barra = QHBoxLayout()
        barra.setSpacing(10)
        self.btn_volver = QPushButton('‹')
        self.btn_volver.setObjectName('volver_redondo')
        self.btn_volver.setFixedSize(38, 38)
        self.btn_volver.setCursor(Qt.PointingHandCursor)
        self.btn_volver.setToolTip('Volver al catálogo')
        self.btn_volver.clicked.connect(lambda *_: self._al_volver())
        barra.addWidget(self.btn_volver)
        for texto in ('Catálogo compartido', 'Frases'):
            miga = QPushButton(texto)
            miga.setObjectName('miga')
            miga.setCursor(Qt.PointingHandCursor)
            miga.clicked.connect(lambda *_: self._al_volver())
            barra.addWidget(miga)
            separador = QLabel('›')
            separador.setObjectName('miga_sep')
            barra.addWidget(separador)
        self.miga_actual = QLabel('')
        self.miga_actual.setObjectName('miga_actual')
        barra.addWidget(self.miga_actual)
        barra.addStretch(1)
        self.punto_estado = _punto('#16a34a')
        barra.addWidget(self.punto_estado)
        self.texto_estado = _texto('', 'font-size:13px; font-weight:700;')
        barra.addWidget(self.texto_estado)
        barra.addSpacing(12)
        self.posicion = _texto('', 'font-size:12px; color:#64748b;')
        barra.addWidget(self.posicion)
        self.btn_anterior = QPushButton('‹')
        self.btn_siguiente = QPushButton('›')
        for b, delta, ayuda in ((self.btn_anterior, -1, 'Frase anterior'), (self.btn_siguiente, 1, 'Frase siguiente')):
            b.setObjectName('nav_frase')
            b.setFixedSize(30, 30)
            b.setToolTip(ayuda)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda *_, d=delta: self._al_mover(d))
            barra.addWidget(b)
        raiz.addLayout(barra)

        # Cabecera
        cab = QHBoxLayout()
        cab.setSpacing(12)
        self._caja_avatar = QVBoxLayout()
        cab.addLayout(self._caja_avatar)
        titulos = QVBoxLayout()
        titulos.setSpacing(2)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.titulo = _texto('', 'font-size:28px; font-weight:800; color:#0f172a;')
        fila.addWidget(self.titulo)
        self.abreviatura = _texto('', 'font-size:12px; font-family:Consolas; color:#334155; background:#eef2f7; border-radius:6px; padding:2px 10px;')
        fila.addWidget(self.abreviatura)
        fila.addStretch()
        titulos.addLayout(fila)
        self.meta = _texto('', 'font-size:13px; color:#64748b;')
        titulos.addWidget(self.meta)
        cab.addLayout(titulos, 1)
        self.btn_duplicar = boton('Duplicar como propia', lambda *_: self._al_duplicar(self._fila), estilo='ghost')
        self.btn_editar = boton('Editar', lambda *_: self._al_editar(self._fila), True)
        self.btn_retirar = boton('Retirar', self._pedir_retiro, estilo='danger')
        self.btn_propia = boton('Abrir en Mis frases', lambda *_: self._al_abrir_propia(self._fila), estilo='ghost')
        self.btn_publicar = boton('Publicar', self._pedir_publicacion, True)
        for b in (self.btn_duplicar, self.btn_propia, self.btn_editar, self.btn_publicar, self.btn_retirar):
            cab.addWidget(b, 0, Qt.AlignVCenter)
        raiz.addLayout(cab)

        # Confirmación de retiro (en línea)
        self.barra_retiro = QFrame()
        self.barra_retiro.setObjectName('inline_confirm')
        bh = QHBoxLayout(self.barra_retiro)
        bh.setContentsMargins(12, 8, 12, 8)
        self.texto_retiro = QLabel('')
        self.texto_retiro.setWordWrap(True)
        bh.addWidget(self.texto_retiro, 1)
        self.motivo = QLineEdit()
        self.motivo.setPlaceholderText('Motivo (opcional)')
        self.motivo.setMaxLength(500)
        self.motivo.setMinimumWidth(220)
        bh.addWidget(self.motivo)
        bh.addWidget(boton('Confirmar retiro', self._confirmar_retiro, estilo='danger'))
        bh.addWidget(boton('Cancelar', lambda *_: self.barra_retiro.hide(), estilo='ghost'))
        self.barra_retiro.hide()
        raiz.addWidget(self.barra_retiro)

        # Confirmación de publicación (en línea)
        self.barra_publicar = QFrame()
        self.barra_publicar.setObjectName('inline_confirm')
        ph = QHBoxLayout(self.barra_publicar)
        ph.setContentsMargins(12, 8, 12, 8)
        self.texto_publicar = QLabel('')
        self.texto_publicar.setWordWrap(True)
        ph.addWidget(self.texto_publicar, 1)
        ph.addWidget(boton('Confirmar publicación', self._confirmar_publicacion, True))
        ph.addWidget(boton('Cancelar', lambda *_: self.barra_publicar.hide(), estilo='ghost'))
        self.barra_publicar.hide()
        raiz.addWidget(self.barra_publicar)

        # Pestañas
        pestanas = QHBoxLayout()
        pestanas.setSpacing(8)
        self._botones = {}
        for clave, nombre, icono in _PESTANAS:
            b = Pestana(clave, nombre, icono, self._ir_pestana)
            self._botones[clave] = b
            pestanas.addWidget(b)
        pestanas.addStretch()
        raiz.addLayout(pestanas)

        self._paginas = QStackedWidget()
        self._paginas.addWidget(self._crear_resumen())
        self._paginas.addWidget(self._crear_lista('registro'))
        self._paginas.addWidget(self._crear_lista('calidad'))
        raiz.addWidget(self._paginas, 1)
        self._ir_pestana('resumen')

    # ── construcción ─────────────────────────────────────────────
    def _crear_resumen(self):
        pagina = QWidget()
        capa = QVBoxLayout(pagina)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(12)
        mensaje, ml = tarjeta('Mensaje')
        marco = QFrame()
        marco.setObjectName('mensaje_detalle')
        marco.setStyleSheet('QFrame#mensaje_detalle{background:#f8fafc; border:1px solid #e2e8f0; border-left:3px solid #2875e8; border-radius:10px;}')
        mf = QVBoxLayout(marco)
        mf.setContentsMargins(20, 18, 20, 18)
        self.mensaje = TextoResaltado('font-size:18px; color:#1e293b;')
        mf.addWidget(self.mensaje)
        ml.addWidget(marco)
        capa.addWidget(mensaje)
        fila = QHBoxLayout()
        fila.setSpacing(14)
        previa, pl = tarjeta('Vista previa')
        self.vista_previa = BurbujaChat()
        pl.addWidget(self.vista_previa)
        pl.addStretch(1)
        fila.addWidget(previa, 3)
        datos, self._datos = tarjeta('Datos')
        fila.addWidget(datos, 2)
        capa.addLayout(fila)
        capa.addStretch(1)
        return pagina

    def _crear_lista(self, clave):
        marco = QFrame()
        marco.setObjectName('panel')
        capa = QVBoxLayout(marco)
        capa.setContentsMargins(0, 0, 0, 0)
        setattr(self, f'_lista_{clave}', capa)
        return marco

    # ── navegación ───────────────────────────────────────────────
    def _ir_pestana(self, clave):
        for c, b in self._botones.items():
            b.setChecked(c == clave)
        self._paginas.setCurrentIndex([c for c, _, _ in _PESTANAS].index(clave))

    def _pedir_retiro(self, *_):
        if self._fila is None:
            return
        self.texto_retiro.setText(f'¿Retirar «{self._fila.titulo}»? Su equipo dejará de verla y quedará en Retiradas.')
        self.motivo.clear()
        self.barra_publicar.hide()
        self.barra_retiro.show()

    def _pedir_publicacion(self, *_):
        if self._fila is None:
            return
        self.texto_publicar.setText(f'¿Publicar «{self._fila.titulo}»? Su equipo la recibirá en la próxima sincronización.')
        self.barra_retiro.hide()
        self.barra_publicar.show()

    def _confirmar_publicacion(self, *_):
        fila = self._fila
        self.barra_publicar.hide()
        if fila is not None and self._al_publicar:
            self._al_publicar(fila)

    def _confirmar_retiro(self, *_):
        fila, motivo = self._fila, self.motivo.text().strip()
        self.barra_retiro.hide()
        if fila is not None:
            self._al_retirar(fila, motivo)

    # ── contenido ────────────────────────────────────────────────
    @staticmethod
    def _vaciar(capa):
        while capa.count():
            item = capa.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                DetalleFrase._vaciar(item.layout())

    def mostrar(self, fila, posicion, total, version, alertas):
        self._fila = fila
        self.barra_retiro.hide()
        self.barra_publicar.hide()
        publicada = fila.estado == 'publicada'
        c = _c()
        self.miga_actual.setText(fila.titulo)
        self.punto_estado.setStyleSheet(f'background:{"#16a34a" if publicada else "#f59e0b"}; border-radius:4px; border:0;')
        self.texto_estado.setText(f'Publicada en la versión {version}' if publicada and version else 'Publicada' if publicada else 'Sin publicar')
        self.texto_estado.setStyleSheet(f'background:transparent; border:0; font-size:13px; font-weight:700; '
                                        f'color:{c["insignia_ok_texto"] if publicada else c["insignia_aviso_texto"]};')
        self.posicion.setText(f'{posicion} de {total}')
        self.btn_anterior.setEnabled(posicion > 1)
        self.btn_siguiente.setEnabled(posicion < total)
        self._vaciar(self._caja_avatar)
        self._caja_avatar.addWidget(_avatar(fila.autor or '?', 46), 0, Qt.AlignTop)
        self.titulo.setText(fila.titulo)
        self.abreviatura.setText(fila.abreviatura)
        partes = [fila.categoria]
        if fila.autor:
            partes.append(f'creada por {fila.autor.split("@")[0]}' + (f' el {_fecha(fila.creada)}' if fila.creada else ''))
        else:
            partes.append('autor sin registro')
        if fila.editada and _fecha(fila.editada) != _fecha(fila.creada):
            partes.append(f'editada el {_fecha(fila.editada)}')
        self.meta.setText(' · '.join(p for p in partes if p))
        self.btn_duplicar.setVisible(publicada)
        self.btn_retirar.setVisible(publicada)
        self.btn_editar.setVisible(True)
        self.btn_publicar.setVisible(not publicada)
        self.btn_propia.setVisible(not publicada)

        self.mensaje.setText(texto_en_html(fila.contenido, {}))
        self.vista_previa.setContenido(fila.contenido, VALORES_EJEMPLO)
        self._vaciar(self._datos)
        self._datos.addWidget(_texto('DATOS', 'font-size:11px; font-weight:700; color:#64748b; letter-spacing:1px;'))
        self._datos.addLayout(_dato('Autor', fila.autor or 'Sin registro'))
        self._datos.addLayout(_dato('Creada', _fecha(fila.creada) or 'Sin registro'))
        self._datos.addLayout(_dato('Última edición', (_fecha(fila.editada) + (f' por {fila.editada_por.split("@")[0]}' if fila.editada_por else ''))
                                    if fila.editada else 'Sin ediciones registradas'))
        self._datos.addLayout(_dato('Categoría', fila.categoria))
        variables = detectar(fila.contenido)
        self._datos.addLayout(_dato('Variables', ', '.join('{' + n + '}' for n in variables) if variables else 'Ninguna'))
        self._datos.addLayout(_dato('Longitud', f'{len(fila.contenido)} caracteres'))
        self._datos.addStretch(1)

        self._llenar_registro(fila)
        self._llenar_calidad(alertas)
        self._botones['calidad'].establecer(len(alertas))
        self._ir_pestana('resumen')

    def _filas(self, capa, filas):
        self._vaciar(capa)
        for f in filas:
            capa.addWidget(f)
        capa.addStretch(1)

    @staticmethod
    def _fila_base():
        f = QFrame()
        f.setObjectName('fila_lista')
        f.setStyleSheet('QFrame#fila_lista{background:white; border-bottom:1px solid #eef1f6;}')
        h = QHBoxLayout(f)
        h.setContentsMargins(18, 12, 18, 12)
        h.setSpacing(12)
        return f, h

    def _llenar_registro(self, fila):
        eventos = []
        if fila.creada or fila.autor:
            eventos.append(('#16a34a', f'Creada por {fila.autor or "autor sin registro"}', _fecha(fila.creada)))
        if fila.editada and _fecha(fila.editada) != _fecha(fila.creada):
            eventos.append(('#f59e0b', f'Última edición por {fila.editada_por or fila.autor or "autor sin registro"}', _fecha(fila.editada)))
        filas = []
        for color, texto, fecha in eventos:
            f, h = self._fila_base()
            h.addWidget(_punto(color))
            h.addWidget(_texto(texto, 'font-size:13px; font-weight:700; color:#0f172a;'), 1)
            h.addWidget(_texto(fecha, 'font-size:12px; color:#64748b;'))
            filas.append(f)
        f, h = self._fila_base()
        nota = 'Solo se guarda la creación y la última edición de cada frase.' if eventos else \
            'Esta frase se publicó antes de que se guardara su registro. Aparecerá aquí cuando se edite o se vuelva a publicar.'
        h.addWidget(_texto(nota, 'font-size:12px; color:#64748b;'), 1)
        filas.append(f)
        self._filas(self._lista_registro, filas)

    def _llenar_calidad(self, alertas):
        filas = []
        for a in alertas:
            f, h = self._fila_base()
            h.addWidget(insignia(a.nivel, _TONO_ALERTA.get(a.nivel, 'aviso')))
            columna = QVBoxLayout()
            columna.setSpacing(0)
            columna.addWidget(_texto(a.titulo, 'font-size:13px; font-weight:700; color:#0f172a;'))
            detalle = _texto(a.detalle, 'font-size:12px; color:#64748b;')
            detalle.setWordWrap(True)
            columna.addWidget(detalle)
            h.addLayout(columna, 1)
            if a.tipo == 'parecidas':
                otras = [x for x in a.abreviaturas if x.casefold() != self._fila.abreviatura.casefold()]
                if otras:
                    h.addWidget(boton(f'Ver {otras[0]}', lambda *_, ab=otras[0]: self._al_abrir_otra(ab), estilo='ghost'))
            filas.append(f)
        if not filas:
            f, h = self._fila_base()
            h.addWidget(_texto('No se detectaron problemas en esta frase.', 'font-size:13px; color:#047857;'))
            filas.append(f)
        self._filas(self._lista_calidad, filas)
