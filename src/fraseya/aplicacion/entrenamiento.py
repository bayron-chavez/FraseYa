"""Entrenamiento del asistente: preguntas y respuestas, y reglas de estilo, dentro del perfil de empresa."""
import json
import re

LARGOS = {'corta': 'Corta (1 o 2 frases)', 'media': 'Media', 'detallada': 'Detallada'}
EMOJIS = {'ninguno': 'Sin emojis', 'pocos': 'Pocos (máximo 2)', 'frecuentes': 'Frecuentes'}
TONOS = {'cercano': 'Cercano profesional', 'formal': 'Formal', 'vendedor': 'Vendedor'}
REGLAS_DEFECTO = {'largo': 'corta', 'emojis': 'pocos', 'tono': 'cercano', 'saludo': '', 'despedida': ''}
MAXIMO_SALUDO = 200

_PAR = re.compile(r'^P:[ \t]*(.+?)\nR:[ \t]*(.+?)(?=\n\s*\nP:|\nP:|\Z)', re.MULTILINE | re.DOTALL)


def leer_pares(texto):
    """Devuelve (pares, notas): los bloques «P: … / R: …» y el texto libre que ya hubiera."""
    texto = (texto or '').replace('\r\n', '\n')
    pares = [(m.group(1).strip(), m.group(2).strip()) for m in _PAR.finditer(texto)]
    return pares, _PAR.sub('', texto).strip()


def escribir_pares(pares, notas=''):
    bloques = [notas.strip()] if notas.strip() else []
    for pregunta, respuesta in pares:
        bloques.append(f'P: {" ".join(pregunta.split())}\nR: {respuesta.strip()}')
    return '\n\n'.join(bloques)


def leer_reglas(texto):
    try:
        datos = json.loads(texto or '{}')
    except ValueError:
        datos = {}
    datos = datos if isinstance(datos, dict) else {}
    reglas = dict(REGLAS_DEFECTO)
    for clave, validos in (('largo', LARGOS), ('emojis', EMOJIS), ('tono', TONOS)):
        if datos.get(clave) in validos:
            reglas[clave] = datos[clave]
    for clave in ('saludo', 'despedida'):
        if isinstance(datos.get(clave), str):
            reglas[clave] = datos[clave].strip()[:MAXIMO_SALUDO]
    return reglas


def escribir_reglas(reglas):
    return json.dumps(leer_reglas(json.dumps(reglas)), ensure_ascii=False)
