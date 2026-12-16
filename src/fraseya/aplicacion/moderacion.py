"""Moderación de frases: una frase nueva o editada queda bloqueada hasta que un administrador la aprueba.

El usuario envía sus frases pendientes y consulta el resultado; el administrador revisa la bandeja.
El análisis de riesgo solo orienta al revisor: la decisión es siempre suya.
"""
import re
import sqlite3
import uuid
from dataclasses import dataclass, field

from fraseya.dominio.reglas import MARCADOR_VARIABLE, VARIABLES_OFICIALES

ESTADOS = ('pendiente', 'aprobada', 'rechazada', 'cambios')
ETIQUETA_ESTADO = {'pendiente': 'En revisión', 'aprobada': 'Aprobada',
                   'rechazada': 'Rechazada', 'cambios': 'Cambios solicitados'}
_ORDEN = {'Bajo': 0, 'Medio': 1, 'Alto': 2}

_REGLAS = (
    ('Alto', 'Enlace acortado: oculta el destino real',
     re.compile(r'\b(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|cutt\.ly|is\.gd|rb\.gy|shorturl\.at|ow\.ly)/\S*', re.I)),
    ('Alto', 'Solicita datos sensibles (tarjeta, clave o código)',
     re.compile(r'\b(?:cvv|cvc|pin|n[uú]mero de (?:la )?tarjeta|tarjeta de cr[eé]dito|contrase[nñ]a|'
                r'clave (?:de acceso|secreta)|c[oó]digo de verificaci[oó]n|n[uú]mero de cuenta)\b', re.I)),
    ('Medio', 'Contiene un enlace externo',
     re.compile(r'\b(?:https?://|www\.)\S+', re.I)),
    ('Medio', 'Presión de tiempo típica de estafas',
     re.compile(r'\b(?:solo hoy|[uú]ltima oportunidad|[uú]ltimo aviso|ahora mismo|urgente|act[uú]e ya|'
                r'antes de que termine)\b', re.I)),
    ('Medio', 'Tono amenazante',
     re.compile(r'\b(?:acciones legales|demandar|denunciar|embargo|consecuencias|reportar[eé]mos)\b', re.I)),
    ('Medio', 'Invita a contactar por un número externo',
     re.compile(r'(?<!\w)\+?\d[\d\s().-]{8,}\d')),
)
LARGO_MAXIMO = 1000


@dataclass
class Analisis:
    nivel: str = 'Bajo'
    alertas: list = field(default_factory=list)   # (nivel, descripción)
    fragmentos: list = field(default_factory=list)  # (inicio, fin, nivel) sobre el contenido

    @property
    def limpio(self):
        return not self.alertas


def analizar(titulo, contenido):
    """Alertas automáticas para orientar la revisión."""
    resultado = Analisis()
    texto = contenido or ''
    for nivel, descripcion, patron in _REGLAS:
        encontrados = list(patron.finditer(texto))
        if not encontrados:
            continue
        resultado.alertas.append((nivel, descripcion))
        resultado.fragmentos += [(m.start(), m.end(), nivel) for m in encontrados]
    if len(texto) > LARGO_MAXIMO:
        resultado.alertas.append(('Medio', f'Mensaje muy largo ({len(texto)} caracteres)'))
    desconocidas = sorted({n for n in MARCADOR_VARIABLE.findall(texto)
                           if n.split('_')[0].lower() not in VARIABLES_OFICIALES})
    if desconocidas:
        resultado.alertas.append(('Medio', 'Variables no oficiales: ' + ', '.join('{' + n + '}' for n in desconocidas)))
    if resultado.alertas:
        resultado.nivel = max((a[0] for a in resultado.alertas), key=_ORDEN.__getitem__)
    return resultado


class ServicioModeracion:
    """Lado del usuario: envía lo pendiente y trae el resultado de la revisión.

    Se divide en tres pasos para poder hacer la red en un hilo y la base local en el principal:
    `preparar` (lee la base), `transmitir` (solo red) y `aplicar` (escribe en la base).
    """

    def __init__(self, repositorio, cliente):
        self.repo = repositorio
        self.cliente = cliente
        self.ultimos_cambios = []   # (título, estado, motivo) de lo que cambió en la última ronda

    def _llamar(self, funcion, datos):
        return self.cliente.solicitar('POST', '/rest/v1/rpc/' + funcion, datos)

    def preparar(self):
        categorias = {c['id']: c['nombre'] for c in self.repo.listar_categorias()}
        return [{'id': f['id'], 'clave': f['clave_remota'] or str(uuid.uuid4()), 'titulo': f['titulo'],
                 'abreviatura': f['abreviatura'], 'contenido': f['contenido'],
                 'categoria': categorias.get(f['categoria_id'], 'General')}
                for f in self.repo.frases_por_enviar()]

    def transmitir(self, lote):
        """Solo red: devuelve (enviadas, filas_del_servidor)."""
        enviadas = []
        for f in lote:
            self._llamar('fraseya_proponer', {
                'p_clave': f['clave'], 'p_titulo': f['titulo'], 'p_abreviatura': f['abreviatura'],
                'p_contenido': f['contenido'], 'p_categoria': f['categoria']})
            enviadas.append(f)
        filas = self._llamar('fraseya_mis_propuestas', {})
        return enviadas, filas if isinstance(filas, list) else []

    def aplicar(self, enviadas, filas):
        """Devuelve cuántas frases cambiaron de estado."""
        for f in enviadas:
            try:
                actual = self.repo.obtener_frase(f['id'])
            except LookupError:
                continue
            igual = (actual['titulo'], actual['abreviatura'], actual['contenido']) == (
                f['titulo'], f['abreviatura'], f['contenido'])
            if igual and actual['estado_moderacion'] == 'pendiente':
                self.repo.establecer_moderacion(f['id'], 'pendiente', '', enviada=True, clave=f['clave'])
            # Si la editaron mientras se enviaba, queda sin marcar y se reenvía en la próxima ronda.
        por_clave = {r.get('clave'): r for r in filas if isinstance(r, dict)}
        cambios = 0
        self.ultimos_cambios = []
        for frase in self.repo.frases_enviadas():
            remota = por_clave.get(frase['clave_remota'])
            if remota is None or remota.get('estado') not in ESTADOS:
                continue
            motivo = remota.get('motivo') or ''
            if remota['estado'] != frase['estado_moderacion'] or motivo != frase['motivo_moderacion']:
                self.repo.establecer_moderacion(frase['id'], remota['estado'], motivo)
                self.ultimos_cambios.append((frase['titulo'], remota['estado'], motivo))
                cambios += 1
        return cambios + self._recuperar(filas)

    def _recuperar(self, filas):
        """Trae del servidor las frases propias en revisión que este equipo no tiene (otro equipo, reinstalación)."""
        locales = self.repo.listar_frases('propia')
        claves = {f['clave_remota'] for f in locales if f.get('clave_remota')}
        usadas = {f['abreviatura'].casefold() for f in self.repo.listar_frases()}
        descartadas = set(self.repo.claves_descartadas())
        propios = self.repo.listar_catalogos('propia')
        recuperadas = 0
        for r in filas:
            if not isinstance(r, dict) or r.get('estado') not in ('pendiente', 'cambios', 'rechazada'):
                continue
            clave = r.get('clave')
            if not isinstance(clave, str) or clave in claves or clave in descartadas:
                continue
            titulo, abreviatura, contenido = r.get('titulo'), r.get('abreviatura'), r.get('contenido')
            if not all(isinstance(v, str) and v.strip() for v in (titulo, abreviatura, contenido)):
                continue   # servidor sin la migración 014: no trae el contenido
            if abreviatura.casefold() in usadas:
                continue   # ya existe otra frase con esa abreviatura: no se pisa
            try:
                catalogo = propios[0]['id'] if propios else self.repo.crear_catalogo('Propias')
                nombre = (r.get('categoria') or 'General').strip() or 'General'
                existente = next((c for c in self.repo.listar_categorias(catalogo)
                                  if c['nombre'].casefold() == nombre.casefold()), None)
                _cat, ident, _nueva = self.repo.importar_frase_en_categoria(
                    catalogo, nombre, titulo, abreviatura, contenido,
                    categoria_id=existente['id'] if existente else None, estado=r['estado'])
                self.repo.establecer_moderacion(ident, r['estado'], r.get('motivo') or '', enviada=True, clave=clave)
            except (ValueError, LookupError, sqlite3.Error):
                continue
            usadas.add(abreviatura.casefold())
            propios = propios or self.repo.listar_catalogos('propia')
            self.ultimos_cambios.append((titulo, r['estado'], r.get('motivo') or ''))
            recuperadas += 1
        return recuperadas

    def sincronizar(self):
        """Los tres pasos seguidos (para pruebas y uso sin interfaz)."""
        return self.aplicar(*self.transmitir(self.preparar()))


def describir_cambios(cambios, maximo=2):
    """Texto para el usuario con lo que decidió el administrador; incluye el motivo."""
    frases = []
    for titulo, estado, motivo in cambios[:maximo]:
        extra = f': {motivo}' if motivo else ''
        if estado == 'aprobada':
            frases.append(f'«{titulo}» fue aprobada')
        elif estado == 'cambios':
            frases.append(f'piden cambios en «{titulo}»{extra}')
        elif estado == 'rechazada':
            frases.append(f'«{titulo}» fue rechazada{extra}')
        else:
            frases.append(f'«{titulo}»: {ETIQUETA_ESTADO.get(estado, estado)}')
    resto = len(cambios) - maximo
    texto = '; '.join(frases) + (f' y {resto} más' if resto > 0 else '')
    return (texto[:1].upper() + texto[1:] + '.') if texto else ''


@dataclass
class Propuesta:
    id: str
    autor: str
    titulo: str
    abreviatura: str
    contenido: str
    categoria: str
    estado: str
    motivo: str
    creada: str
    analisis: Analisis
    revisada: str = ''


class BandejaModeracion:
    """Lado del administrador: ve las propuestas y decide."""

    def __init__(self, cliente):
        self.cliente = cliente

    def listar_todas(self):
        """Todas las propuestas (de cualquier estado) en una sola consulta."""
        return self.listar(None)

    def listar(self, estado='pendiente'):
        filas = self.cliente.solicitar('POST', '/rest/v1/rpc/fraseya_propuestas_listar', {'p_estado': estado})
        if not isinstance(filas, list):
            return []
        propuestas = []
        for f in filas:
            if not isinstance(f, dict) or not isinstance(f.get('id'), str):
                continue
            titulo, contenido = str(f.get('titulo', '')), str(f.get('contenido', ''))
            propuestas.append(Propuesta(
                f['id'], str(f.get('autor_correo', '')), titulo, str(f.get('abreviatura', '')), contenido,
                str(f.get('categoria', '')), str(f.get('estado', '')), str(f.get('motivo') or ''),
                str(f.get('creada', '')), analizar(titulo, contenido), str(f.get('revisada') or '')))
        return propuestas

    def resolver(self, ident, estado, motivo=''):
        if estado not in ('aprobada', 'rechazada', 'cambios'):
            raise ValueError('Estado inválido.')
        if not (motivo or '').strip():
            raise ValueError('Escriba el motivo de la decisión: el autor lo verá.')
        return self.cliente.solicitar('POST', '/rest/v1/rpc/fraseya_propuesta_resolver',
                                      {'p_id': ident, 'p_estado': estado, 'p_motivo': (motivo or '').strip()[:500]})
