"""Pantalla «Importar Excel»: revisar antes de guardar, plantilla y mensajes claros."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from openpyxl import Workbook
from PySide6.QtWidgets import QApplication

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.importacion_excel import crear_plantilla, importar_excel
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_paneles import PanelImportar

CABECERA = ['categoría', 'título', 'abreviatura', 'contenido']


def planilla(tmp_path, filas, nombre='a.xlsx'):
    libro = Workbook()
    for f in filas:
        libro.active.append(f)
    ruta = tmp_path / nombre
    libro.save(ruta)
    return str(ruta)


def test_revisar_no_guarda_nada_y_luego_importa_solo_lo_valido(tmp_path):
    app = QApplication.instance() or QApplication([])
    ruta = planilla(tmp_path, [CABECERA, ['General', 'Saludo', '!hola', 'Hola'], ['General', 2024, '!anio', 'Feliz año'],
                               ['General', 'Sin abreviatura', None, 'x'], ['General', 'Repetida', '!hola', 'x']])
    with RepositorioSQLite(':memory:') as repo:
        panel = PanelImportar(GestionFrases(repo))
        panel.cargar(f'"{ruta}"')                              # como la copia el Explorador
        assert not repo.listar_frases()
        assert panel.tabla.rowCount() == 4 and panel.btn_importar.text() == 'Importar 2 frases'
        assert panel.resumen.text() == '2 listas · 2 con errores'
        panel.solo_errores.setChecked(True)
        assert [panel.tabla.item(r, 5).text() for r in range(2)] == ['Falta abreviatura.', 'La abreviatura ya está en uso.']
        panel.solo_errores.setChecked(False)
        panel.btn_importar.click()
        assert sorted(f['titulo'] for f in repo.listar_frases()) == ['2024', 'Saludo']
        assert panel.resumen.text() == 'Importadas: 2 · Rechazadas: 2' and not panel.btn_importar.isEnabled()
        assert panel.tabla.item(0, 5).text() == 'Importada'


def test_archivo_vacio_o_inexistente_avisan_sin_romper(tmp_path):
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        panel = PanelImportar(GestionFrases(repo))
        panel.cargar(planilla(tmp_path, []))
        assert 'primera fila' in panel.aviso.text() and not panel.btn_importar.isEnabled()
        panel.cargar(str(tmp_path / 'no.xlsx'))
        assert panel.aviso.text() == 'No se encontró el archivo.'


def test_la_plantilla_descargada_se_puede_importar(tmp_path):
    ruta = tmp_path / 'plantilla.xlsx'
    crear_plantilla(ruta)
    with RepositorioSQLite(':memory:') as repo:
        resultado = importar_excel(ruta, GestionFrases(repo))
        assert (resultado.importadas, resultado.rechazadas) == (2, [])
