import re
from pathlib import Path

from fraseya.aplicacion.estado_sincronizacion import resumen_corto
from fraseya.infraestructura.repositorio_sqlite import RepositorioSQLite
from fraseya.version import VERSION

RAIZ = Path(__file__).resolve().parent.parent


def test_el_instalador_usa_la_misma_version_que_la_app():
    iss = (RAIZ / 'instalador' / 'FraseYa.iss').read_text(encoding='utf-8-sig')
    assert re.search(r'#define AppVersion "%s"' % re.escape(VERSION), iss)


def test_el_panel_lateral_muestra_la_version_de_la_app_y_no_la_del_catalogo():
    with RepositorioSQLite(':memory:') as repo:
        repo.listar_sincronizaciones = lambda: [{'fecha': '2026-12-16T12:00:00'}]
        repo.listar_catalogos = lambda origen: [{'version': 38}]
        titulo, detalle = resumen_corto(repo, 'ok')
    assert titulo == 'Al día'
    assert detalle.startswith(f'Versión {VERSION} ·') and '38' not in detalle
