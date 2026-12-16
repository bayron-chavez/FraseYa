import re
from pathlib import Path

MIGRACIONES = sorted((Path(__file__).resolve().parents[1] / 'supabase' / 'migrations').glob('*.sql'))


def _ultima_definicion(nombre):
    """Texto de la última migración que (re)define la función."""
    patron = re.compile(r'create (?:or replace )?function public\.' + nombre + r'\(')
    for archivo in reversed(MIGRACIONES):
        texto = archivo.read_text(encoding='utf-8')
        for m in patron.finditer(texto):
            return texto[m.start():texto.index('$$;', m.start())]
    raise AssertionError('No se encontró ' + nombre)


def test_bandeja_de_moderacion_no_tiene_columnas_ambiguas():
    """`returns table(id, ...)` en plpgsql crea una variable `id`: sin esta directiva la consulta falla con 42702."""
    definicion = _ultima_definicion('fraseya_propuestas_listar')
    assert '#variable_conflict use_column' in definicion
    assert not re.search(r'where id = ', definicion)
