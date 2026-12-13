"""Etiquetas de estado (insignias). Sus colores salen de la hoja de estilos central, no de aquí."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSizePolicy

TONOS = ('ok', 'aviso', 'error', 'info', 'neutro')


def establecer_tono(etiqueta, tono):
    etiqueta.setProperty('tono', tono if tono in TONOS else 'neutro')
    etiqueta.style().unpolish(etiqueta)
    etiqueta.style().polish(etiqueta)


def insignia(texto='', tono='neutro'):
    """ok = correcto/publicado, aviso = pendiente/atención, error = riesgo/retiro, info = informativo."""
    e = QLabel()
    e.setObjectName('insignia')
    e.setTextFormat(Qt.PlainText)
    e.setText(texto)
    e.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    establecer_tono(e, tono)
    return e
