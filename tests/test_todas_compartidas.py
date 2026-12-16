import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import json
from unittest.mock import Mock

import pytest

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.servicio_sincronizacion import ServicioSincronizacion
from fraseya.infraestructura import RepositorioSQLite


class _Version:
    def __init__(self, version):
        self.version, self.autor, self.fecha, self.cantidad_frases = version, 'a@example.test', '2026-12-16', 1


class Lector:
    identificador = 'supabase:prueba'

    def __init__(self, frases):
        self.frases, self.version = frases, 2

    def leer_version(self):
        return _Version(self.version)

    def leer(self):
        return _Version(self.version), [{'nombre': 'General', 'color': '#2875e8', 'frases': self.frases}]


FRASE = {'titulo': 'Saludo', 'abreviatura': 'hola', 'contenido': 'Buenos días.'}


def test_la_frase_propia_publicada_conserva_su_estrella():
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        ident = g.crear('Saludo', 'hola', 'Buenos días.', g.categorias_propias()[0]['id'])
        g.alternar_favorita(ident)
        assert g.listar_favoritas()[0]['origen'] == 'propia'
        ServicioSincronizacion(repo, crear_lector=lambda: Lector([dict(FRASE)])).sincronizar()
        favoritas = g.listar_favoritas()
        assert [(f['abreviatura'], f['origen']) for f in favoritas] == [('hola', 'compartida')]
        assert repo.listar_frases('propia') == []


def test_una_propuesta_en_revision_con_la_misma_abreviatura_no_bloquea_la_sincronizacion():
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.exigir_aprobacion = True
        g.crear('Mi versión', 'hola', 'Otro texto distinto.', g.categorias_propias()[0]['id'])
        r = ServicioSincronizacion(repo, crear_lector=lambda: Lector([dict(FRASE)])).sincronizar()
        assert r.estado == 'actualizada'
        propias = repo.listar_frases('propia')
        assert [f['abreviatura'] for f in propias] == ['hola_2']          # su abreviatura cambió; no se pierde
        assert propias[0]['moderacion_enviada'] == 0                       # y se reenvía con la nueva
        assert [f['abreviatura'] for f in repo.listar_frases('compartida')] == ['hola']


def test_una_propia_aprobada_en_conflicto_sigue_bloqueando():
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.crear('Mi versión', 'hola', 'Otro texto distinto.', g.categorias_propias()[0]['id'])
        r = ServicioSincronizacion(repo, crear_lector=lambda: Lector([dict(FRASE)])).sincronizar()
        assert r.estado == 'error' and 'hola' in r.detalle
