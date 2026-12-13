"""Administración del catálogo compartido: ver todas las frases, editarlas, moverlas y retirarlas.

Editar, mover o retirar publica una versión nueva de inmediato (el equipo la recibe al sincronizar).
Una frase retirada deja un registro que solo ven los administradores y puede restaurarse.
El autor y las fechas se guardan aparte del catálogo, así que los equipos con versiones anteriores
de FraseYa siguen funcionando.
"""
import difflib
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from fraseya.aplicacion.moderacion import analizar
from fraseya.dominio.reglas import COLOR_DEFECTO

ESTADOS = ('publicada', 'nueva')
_LIMITE_COMPARACION = 400


@dataclass
class FilaCatalogo:
    titulo: str
    abreviatura: str
    contenido: str
    categoria: str
    color: str
    estado: str                 # 'publicada' | 'nueva' (propia aprobada, sin publicar)
    autor: str = ''
    creada: str = ''
    editada: str = ''
    editada_por: str = ''


@dataclass
class ResultadoOperacion:
    version: int
    avisos: list


@dataclass
class Alerta:
    tipo: str                   # 'parecidas' | 'riesgo'
    nivel: str                  # 'Medio' | 'Alto'
    titulo: str
    detalle: str
    abreviaturas: tuple


def _normalizar(texto):
    return re.sub(r'\W+', ' ', texto.casefold()).strip()


def calidad(filas):
    """Alertas de calidad: frases casi iguales y señales de riesgo en el texto."""
    alertas = []
    publicables = [f for f in filas]
    textos = [(f, _normalizar(f.contenido)) for f in publicables]
    vistos = {}
    for f, t in textos:
        vistos.setdefault(t, []).append(f)
    for t, grupo in vistos.items():
        if len(grupo) > 1:
            alertas.append(Alerta('parecidas', 'Medio', 'Frases idénticas',
                                  ', '.join(g.abreviatura for g in grupo) + ' dicen exactamente lo mismo',
                                  tuple(g.abreviatura for g in grupo)))
    if len(textos) <= _LIMITE_COMPARACION:
        unicos = [(grupo[0], t) for t, grupo in vistos.items()]
        for i, (a, ta) in enumerate(unicos):
            for b, tb in unicos[i + 1:]:
                coincidencia = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
                if coincidencia.real_quick_ratio() >= 0.88 and coincidencia.quick_ratio() >= 0.88 and coincidencia.ratio() >= 0.88:
                    alertas.append(Alerta('parecidas', 'Medio', 'Frases muy parecidas',
                                          f'{a.abreviatura} y {b.abreviatura} dicen casi lo mismo',
                                          (a.abreviatura, b.abreviatura)))
    for f in filas:
        analisis = analizar(f.titulo, f.contenido)
        for nivel, descripcion in analisis.alertas:
            alertas.append(Alerta('riesgo', nivel, descripcion, f'{f.titulo} ({f.abreviatura})', (f.abreviatura,)))
    orden = {'Alto': 0, 'Medio': 1}
    return sorted(alertas, key=lambda a: (orden.get(a.nivel, 2), a.titulo))


def _ahora():
    return datetime.now(timezone.utc).isoformat()


class ServicioCatalogoAdmin:
    """Las consultas a SQLite van en el hilo principal (`instantanea`); el resto solo usa la red."""

    def __init__(self, repositorio, autenticacion, sesion, *, crear_publicacion=None):
        self.repo = repositorio
        self.auth = autenticacion
        self.sesion = sesion
        self._crear = crear_publicacion or self._publicacion_real

    def _publicacion_real(self):
        from fraseya.aplicacion.publicacion_supabase import PublicacionSupabase
        return PublicacionSupabase(self.repo, self.auth, self.sesion)

    @property
    def _cliente(self):
        return self.auth.cliente

    # ── lectura ──────────────────────────────────────────────────
    def instantanea(self):
        """(filas, categorias, version) desde la base local. Hilo principal."""
        categorias = {c['id']: c for c in self.repo.listar_categorias()}
        compartidas = self.repo.listar_frases('compartida')
        filas = []
        usadas = set()
        for f in compartidas:
            c = categorias.get(f['categoria_id'], {})
            usadas.add(f['abreviatura'].casefold())
            filas.append(FilaCatalogo(f['titulo'], f['abreviatura'], f['contenido'], c.get('nombre', ''),
                                      c.get('color', COLOR_DEFECTO), 'publicada'))
        for f in self.repo.listar_frases('propia'):
            if f.get('estado_moderacion', 'aprobada') != 'aprobada' or f['abreviatura'].casefold() in usadas:
                continue
            c = categorias.get(f['categoria_id'], {})
            filas.append(FilaCatalogo(f['titulo'], f['abreviatura'], f['contenido'], c.get('nombre', ''),
                                      c.get('color', COLOR_DEFECTO), 'nueva', f.get('autor') or self.sesion.usuario,
                                      f.get('creada') or '', f.get('actualizado') or ''))
        filas.sort(key=lambda f: f.titulo.casefold())
        compartidos = {c['id'] for c in self.repo.listar_catalogos('compartida')}
        nombres = {}
        for c in categorias.values():
            if c['catalogo_id'] in compartidos:
                nombres[c['nombre']] = c['color']
        for f in filas:
            nombres.setdefault(f.categoria, f.color)
        conteo = {n: sum(1 for f in filas if f.categoria == n and f.estado == 'publicada') for n in nombres}
        version = max((c['version'] for c in self.repo.listar_catalogos('compartida')), default=0)
        return filas, [{'nombre': n, 'color': nombres[n], 'frases': conteo[n]} for n in sorted(nombres, key=str.casefold)], version

    def metadatos(self):
        """Autor y fechas por frase, desde el servidor. Solo red."""
        filas = self._cliente.solicitar('POST', '/rest/v1/rpc/fraseya_meta_listar', {})
        if not isinstance(filas, list):
            return {}
        return {str(m.get('abreviatura', '')).casefold(): m for m in filas if isinstance(m, dict)}

    @staticmethod
    def combinar(filas, metadatos):
        for f in filas:
            if f.estado != 'publicada':
                continue
            m = metadatos.get(f.abreviatura.casefold())
            if m:
                f.autor = str(m.get('autor') or '')
                f.creada = str(m.get('creada') or '')
                f.editada = str(m.get('editada') or '')
                f.editada_por = str(m.get('editada_por') or '')
        return filas

    def retiradas(self):
        filas = self._cliente.solicitar('POST', '/rest/v1/rpc/fraseya_retiradas_listar', {})
        return [r for r in filas if isinstance(r, dict)] if isinstance(filas, list) else []

    # ── escritura (solo red) ─────────────────────────────────────
    def _publicar(self, categorias=(), eliminar=()):
        publicacion = self._crear()
        vista = publicacion.preparar(list(categorias), eliminar=tuple(eliminar), operaciones_categorias=())
        return publicacion.publicar(vista, confirmar_vacio=vista.cantidad_frases == 0).version

    def _registrar(self, avisos, funcion, datos):
        """El registro de autor/retiradas es secundario: si falla, la publicación ya se hizo."""
        try:
            self._cliente.solicitar('POST', '/rest/v1/rpc/' + funcion, datos)
        except ValueError as error:
            avisos.append(f'La publicación se hizo, pero no se pudo guardar el registro: {error}')

    @staticmethod
    def _aporte(categoria, color, frases):
        return [{'nombre': categoria, 'color': color or COLOR_DEFECTO, 'frases': [
            {'titulo': f['titulo'], 'abreviatura': f['abreviatura'], 'contenido': f['contenido']} for f in frases]}]

    def editar(self, abreviatura, titulo, contenido, categoria, color):
        """Cambia título, texto o categoría. La abreviatura no cambia."""
        for nombre, valor in (('El título', titulo), ('El contenido', contenido), ('La categoría', categoria)):
            if not (valor or '').strip():
                raise ValueError(f'{nombre} no puede estar vacío.')
        version = self._publicar(self._aporte(categoria.strip(), color, [
            {'titulo': titulo.strip(), 'abreviatura': abreviatura, 'contenido': contenido.strip()}]))
        avisos = []
        self._registrar(avisos, 'fraseya_meta_registrar', {
            'p_frases': [{'abreviatura': abreviatura, 'editada': _ahora()}], 'p_editor': self.sesion.usuario})
        return ResultadoOperacion(version, avisos)

    def publicar_frase(self, frase):
        """Publica una sola frase propia (la deja en el catálogo compartido) sin tocar las demás."""
        for nombre, valor in (('El título', frase.get('titulo')), ('El contenido', frase.get('contenido')),
                              ('La categoría', frase.get('categoria'))):
            if not (valor or '').strip():
                raise ValueError(f'{nombre} no puede estar vacío.')
        version = self._publicar(self._aporte(frase['categoria'].strip(), frase.get('color'), [frase]))
        avisos = []
        self._registrar(avisos, 'fraseya_meta_registrar', {
            'p_frases': [{'abreviatura': frase['abreviatura'], 'autor': frase.get('autor') or self.sesion.usuario,
                          'creada': frase.get('creada') or None}], 'p_editor': ''})
        return ResultadoOperacion(version, avisos)

    def mover(self, frases, categoria, color):
        """Pasa varias frases a otra categoría con una sola versión nueva."""
        if not frases:
            raise ValueError('Seleccione al menos una frase.')
        if not (categoria or '').strip():
            raise ValueError('Elija la categoría de destino.')
        version = self._publicar(self._aporte(categoria.strip(), color, frases))
        avisos = []
        self._registrar(avisos, 'fraseya_meta_registrar', {
            'p_frases': [{'abreviatura': f['abreviatura'], 'editada': _ahora()} for f in frases],
            'p_editor': self.sesion.usuario})
        return ResultadoOperacion(version, avisos)

    def retirar(self, filas, motivo=''):
        """Quita una o varias frases del equipo con una sola versión y deja constancia para los administradores."""
        filas = [filas] if isinstance(filas, dict) else list(filas)
        if not filas:
            raise ValueError('Seleccione al menos una frase.')
        version = self._publicar(eliminar=tuple(f['abreviatura'] for f in filas))
        avisos = []
        for fila in filas:
            self._registrar(avisos, 'fraseya_retirada_registrar', {
                'p_abreviatura': fila['abreviatura'], 'p_titulo': fila['titulo'], 'p_contenido': fila['contenido'],
                'p_categoria': fila['categoria'], 'p_autor': fila.get('autor') or '',
                'p_creada': fila.get('creada') or None, 'p_motivo': (motivo or '').strip()[:500]})
        return ResultadoOperacion(version, avisos[:1])

    def restaurar(self, registro, color=COLOR_DEFECTO):
        """Vuelve a publicar una frase retirada y borra su registro."""
        version = self._publicar(self._aporte(registro['categoria'], color, [registro]))
        avisos = []
        self._registrar(avisos, 'fraseya_retirada_eliminar', {'p_id': registro['id']})
        self._registrar(avisos, 'fraseya_meta_registrar', {
            'p_frases': [{'abreviatura': registro['abreviatura'], 'autor': registro.get('autor') or '',
                          'creada': registro.get('creada') or None}], 'p_editor': ''})
        return ResultadoOperacion(version, avisos)
