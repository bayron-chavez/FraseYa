"""SQLite local. Todas las escrituras públicas son transaccionales.

Los resultados son diccionarios desacoplados del esquema interno.
Las abreviaturas son únicas globalmente (sin distinguir mayúsculas).
"""
import json
import os
from pathlib import Path
import sqlite3

from fraseya.dominio.reglas import COLOR_DEFECTO, COMPARTIDA, ORIGENES_VALIDOS, PROPIA, extraer_marcadores

ESTADOS_MODERACION = ('pendiente', 'aprobada', 'rechazada', 'cambios')
_COLUMNAS_MODERACION = (
    "estado_moderacion TEXT NOT NULL DEFAULT 'aprobada' "
    "CHECK(estado_moderacion IN ('pendiente', 'aprobada', 'rechazada', 'cambios'))",
    "motivo_moderacion TEXT NOT NULL DEFAULT ''",
    'moderacion_enviada INTEGER NOT NULL DEFAULT 0 CHECK(moderacion_enviada IN (0, 1))',
    'clave_remota TEXT',
    "autor TEXT NOT NULL DEFAULT ''",
    'creada TEXT',
)


class RepositorioSQLite:
    def __init__(self, ruta=None):
        if ruta is None:
            ruta = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'FraseYa' / 'fraseya.db'
        if str(ruta) != ':memory:':
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(ruta))
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys = ON')
        self.db.execute('PRAGMA busy_timeout = 5000')
        try:
            version = self.db.execute('PRAGMA user_version').fetchone()[0]
            if version not in (0, 1, 2, 3):
                raise ValueError(f'Versión de esquema no compatible: {version}')
            # No modifica la BD de dos tablas del prototipo anterior.
            existentes = {r[0].upper() for r in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if version == 0 and existentes:
                raise ValueError('La base existente requiere una migración explícita.')
            script = Path(__file__).with_name('schema.sql').read_text(encoding='utf-8')
            self.db.executescript('BEGIN IMMEDIATE;\n' + script + '\nPRAGMA user_version = 3;\nCOMMIT;')
            self._migrar_moderacion()
        except Exception:
            self.db.close()
            raise

    def _migrar_moderacion(self):
        """Bases de la versión 1: agrega las columnas de moderación; las frases existentes quedan aprobadas."""
        existentes = {r[1] for r in self.db.execute('PRAGMA table_info(FRASE)')}
        with self.db:
            for definicion in _COLUMNAS_MODERACION:
                if definicion.split()[0] not in existentes:
                    self.db.execute('ALTER TABLE FRASE ADD COLUMN ' + definicion)
            self.db.execute('UPDATE FRASE SET creada=actualizado WHERE creada IS NULL')

    def cerrar(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cerrar()

    @staticmethod
    def _texto(valor, campo):
        if not isinstance(valor, str) or not valor.strip():
            raise ValueError(f'{campo} no puede estar vacío.')
        return valor.strip()

    @staticmethod
    def _origen(origen):
        if origen not in ORIGENES_VALIDOS:
            raise ValueError('Origen inválido.')
        return origen

    @staticmethod
    def _version(version):
        if type(version) is not int or version < 0:
            raise ValueError('La versión debe ser un entero no negativo.')
        return version

    def _fila(self, sql, args):
        row = self.db.execute(sql, args).fetchone()
        if row is None:
            raise LookupError('Registro no encontrado.')
        return dict(row)

    def _filas(self, sql, args=()):
        return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def crear_catalogo(self, nombre, origen=PROPIA, version=0, autor='', fecha_publicacion=None):
        with self.db:
            return self.db.execute(
                '''INSERT INTO CATALOGO(nombre,origen,version,autor,fecha_publicacion)
                   VALUES(?,?,?,?,?)''',
                (self._texto(nombre, 'Nombre'), self._origen(origen),
                 self._version(version), autor, fecha_publicacion),
            ).lastrowid

    def obtener_catalogo(self, ident):
        return self._fila('SELECT * FROM CATALOGO WHERE id=?', (ident,))

    def listar_catalogos(self, origen=None):
        if origen is None:
            return self._filas('SELECT * FROM CATALOGO ORDER BY id')
        return self._filas('SELECT * FROM CATALOGO WHERE origen=? ORDER BY id', (self._origen(origen),))

    def crear_categoria(self, catalogo_id, nombre, color=COLOR_DEFECTO):
        with self.db:
            return self.db.execute(
                'INSERT INTO CATEGORIA(catalogo_id,nombre,color) VALUES(?,?,?)',
                (catalogo_id, self._texto(nombre, 'Nombre'), color),
            ).lastrowid

    def obtener_categoria(self, ident):
        return self._fila('SELECT * FROM CATEGORIA WHERE id=?', (ident,))

    def listar_categorias(self, catalogo_id=None):
        return self._filas(
            'SELECT * FROM CATEGORIA' + (' WHERE catalogo_id=?' if catalogo_id is not None else '') + ' ORDER BY nombre',
            (catalogo_id,) if catalogo_id is not None else (),
        )

    def actualizar_categoria(self, ident, nombre, color):
        with self.db:
            self.obtener_categoria(ident)
            self.db.execute(
                'UPDATE CATEGORIA SET nombre=?,color=? WHERE id=?',
                (self._texto(nombre, 'Nombre'), color, ident),
            )

    def eliminar_categoria(self, ident):
        # No borra frases por accidente: una categoría ocupada se rechaza por RESTRICT.
        with self.db:
            self.obtener_categoria(ident)
            self.db.execute('DELETE FROM CATEGORIA WHERE id=?', (ident,))

    def _guardar_variables(self, frase_id, contenido):
        self.db.execute('DELETE FROM VARIABLE WHERE frase_id=?', (frase_id,))
        self.db.executemany(
            'INSERT INTO VARIABLE(frase_id,nombre,orden) VALUES(?,?,?)',
            [(frase_id, nombre, orden) for orden, nombre in enumerate(extraer_marcadores(contenido))],
        )

    def _crear_frase(self, categoria_id, titulo, abreviatura, contenido, origen, estado='aprobada', autor=''):
        if estado not in ESTADOS_MODERACION:
            raise ValueError('Estado de moderación inválido.')
        titulo = self._texto(titulo, 'Título')
        abreviatura = self._texto(abreviatura, 'Abreviatura')
        contenido = self._texto(contenido, 'Contenido')
        ident = self.db.execute(
            '''INSERT INTO FRASE(categoria_id,titulo,abreviatura,contenido,origen,estado_moderacion,autor,creada)
               VALUES(?,?,?,?,?,?,?,CURRENT_TIMESTAMP)''',
            (categoria_id, titulo, abreviatura, contenido, self._origen(origen), estado, (autor or '')[:254]),
        ).lastrowid
        self._guardar_variables(ident, contenido)
        return ident

    def crear_frase(self, categoria_id, titulo, abreviatura, contenido, origen=PROPIA, estado='aprobada', autor=''):
        with self.db:
            return self._crear_frase(categoria_id, titulo, abreviatura, contenido, origen, estado, autor)

    def importar_frase_en_categoria(
        self, catalogo_id, nombre_categoria, titulo, abreviatura, contenido,
        *, categoria_id=None, color=COLOR_DEFECTO, estado='aprobada', autor='',
    ):
        """Crea la categoría si no existe y guarda la frase propia en una única transacción."""
        with self.db:
            cat_id = categoria_id
            creada = False
            if cat_id is None:
                cat_id = self.db.execute(
                    'INSERT INTO CATEGORIA(catalogo_id,nombre,color) VALUES(?,?,?)',
                    (catalogo_id, self._texto(nombre_categoria, 'Nombre'), color),
                ).lastrowid
                creada = True
            frase_id = self._crear_frase(cat_id, titulo, abreviatura, contenido, PROPIA, estado, autor)
            return cat_id, frase_id, creada

    def obtener_frase(self, ident):
        frase = self._fila('SELECT * FROM FRASE WHERE id=?', (ident,))
        frase['variables'] = self.listar_variables(ident)
        return frase

    def listar_frases(self, origen=None, categoria_id=None):
        where, args = [], []
        if origen is not None:
            where.append('origen=?')
            args.append(self._origen(origen))
        if categoria_id is not None:
            where.append('categoria_id=?')
            args.append(categoria_id)
        clausula = (' WHERE ' + ' AND '.join(where)) if where else ''
        frases = self._filas(f'SELECT * FROM FRASE{clausula} ORDER BY titulo,id', args)
        if not frases:
            return []
        por_id = {f['id']: f for f in frases}
        for f in frases:
            f['variables'] = []
        marcadores = ','.join('?' * len(por_id))
        for var in self._filas(
            f'SELECT * FROM VARIABLE WHERE frase_id IN ({marcadores}) ORDER BY frase_id, orden',
            tuple(por_id),
        ):
            por_id[var['frase_id']]['variables'].append(var)
        return frases

    def actualizar_frase(self, ident, categoria_id, titulo, abreviatura, contenido, estado=None):
        """Con `estado`, la frase vuelve a ese estado de moderación y debe enviarse de nuevo."""
        if estado is not None and estado not in ESTADOS_MODERACION:
            raise ValueError('Estado de moderación inválido.')
        with self.db:
            self.obtener_frase(ident)
            contenido = self._texto(contenido, 'Contenido')
            self.db.execute(
                '''UPDATE FRASE SET categoria_id=?,titulo=?,abreviatura=?,contenido=?,
                   actualizado=CURRENT_TIMESTAMP WHERE id=?''',
                (categoria_id, self._texto(titulo, 'Título'),
                 self._texto(abreviatura, 'Abreviatura'), contenido, ident),
            )
            self._guardar_variables(ident, contenido)
            if estado is not None:
                self.db.execute(
                    "UPDATE FRASE SET estado_moderacion=?,motivo_moderacion='',moderacion_enviada=0 WHERE id=?",
                    (estado, ident))

    def establecer_moderacion(self, ident, estado, motivo='', *, enviada=None, clave=None):
        if estado not in ESTADOS_MODERACION:
            raise ValueError('Estado de moderación inválido.')
        with self.db:
            self.obtener_frase(ident)
            self.db.execute('UPDATE FRASE SET estado_moderacion=?,motivo_moderacion=? WHERE id=?',
                            (estado, (motivo or '')[:500], ident))
            if enviada is not None:
                self.db.execute('UPDATE FRASE SET moderacion_enviada=? WHERE id=?', (1 if enviada else 0, ident))
            if clave is not None:
                self.db.execute('UPDATE FRASE SET clave_remota=? WHERE id=?', (clave, ident))

    def aprobar_propias(self):
        """Para quien no está sujeto a revisión (administrador): todo lo propio queda aprobado."""
        with self.db:
            self.db.execute("UPDATE FRASE SET estado_moderacion='aprobada',motivo_moderacion='' "
                            "WHERE origen='propia' AND estado_moderacion!='aprobada'")

    def frases_por_enviar(self):
        return self._filas("SELECT * FROM FRASE WHERE origen='propia' AND estado_moderacion='pendiente' "
                           'AND moderacion_enviada=0 ORDER BY id')

    def frases_enviadas(self):
        return self._filas("SELECT * FROM FRASE WHERE origen='propia' AND moderacion_enviada=1 "
                           'AND clave_remota IS NOT NULL ORDER BY id')

    def renombrar_abreviatura_propia(self, ident, abreviatura):
        """Cambia solo la abreviatura de una frase propia; si seguía en revisión, se reenvía con la nueva."""
        with self.db:
            self.db.execute("UPDATE FRASE SET abreviatura=? WHERE id=? AND origen='propia'",
                            (self._texto(abreviatura, 'Abreviatura'), ident))
            self.db.execute("UPDATE FRASE SET moderacion_enviada=0 WHERE id=? AND estado_moderacion='pendiente'", (ident,))

    def _promover_favoritas(self, abreviaturas):
        """La frase propia que pasa a ser compartida (publicada) conserva su estrella y su lugar entre las favoritas."""
        nombres = {a.lower().lstrip('!') for a in abreviaturas}
        if not nombres:
            return
        for configuracion in ('frases_favoritas', 'favoritas_orden'):
            try:
                claves = json.loads(self.leer_configuracion(configuracion, '[]'))
            except ValueError:
                continue
            if not isinstance(claves, list):
                continue
            nuevas, cambio = [], False
            for c in claves:
                try:
                    origen, nombre = json.loads(c)
                except (ValueError, TypeError):
                    nuevas.append(c)
                    continue
                if origen == 'propia' and str(nombre).lstrip('!') in nombres:
                    c, cambio = json.dumps(['compartida', str(nombre).lstrip('!')], ensure_ascii=False), True
                if c not in nuevas:
                    nuevas.append(c)
            if cambio:
                self.db.execute(
                    '''INSERT INTO CONFIGURACION(clave,valor) VALUES(?,?)
                       ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor''',
                    (configuracion, json.dumps(sorted(nuevas) if configuracion == 'frases_favoritas' else nuevas,
                                               ensure_ascii=False)))

    def eliminar_frase(self, ident):
        with self.db:
            frase = self.obtener_frase(ident)
            if frase.get('clave_remota'):
                self._descartar_clave(frase['clave_remota'])
            self.db.execute('DELETE FROM FRASE WHERE id=?', (ident,))

    def _descartar_clave(self, clave):
        """Recuerda las frases que la persona eliminó para no recuperarlas desde el servidor."""
        claves = self.claves_descartadas()
        if clave not in claves:
            claves.append(clave)
            self.db.execute(
                '''INSERT INTO CONFIGURACION(clave,valor) VALUES('propuestas_descartadas',?)
                   ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor''',
                (json.dumps(claves[-500:]),))

    def claves_descartadas(self):
        try:
            valor = json.loads(self.leer_configuracion('propuestas_descartadas', '[]'))
        except ValueError:
            return []
        return [c for c in valor if isinstance(c, str)] if isinstance(valor, list) else []

    def listar_variables(self, frase_id):
        return self._filas('SELECT * FROM VARIABLE WHERE frase_id=? ORDER BY orden', (frase_id,))

    def guardar_configuracion(self, clave, valor):
        if not isinstance(valor, str):
            raise ValueError('La configuración se guarda como texto.')
        with self.db:
            self.db.execute(
                '''INSERT INTO CONFIGURACION(clave,valor) VALUES(?,?)
                   ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor''',
                (self._texto(clave, 'Clave'), valor),
            )

    def guardar_configuraciones(self, valores):
        """Guarda varias claves en una sola transacción: o se guardan todas o ninguna."""
        if not all(isinstance(v, str) for v in valores.values()):
            raise ValueError('La configuración se guarda como texto.')
        with self.db:
            for clave, valor in valores.items():
                self.db.execute(
                    '''INSERT INTO CONFIGURACION(clave,valor) VALUES(?,?)
                       ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor''',
                    (self._texto(clave, 'Clave'), valor),
                )

    def leer_configuracion(self, clave, predeterminado=None):
        row = self.db.execute('SELECT valor FROM CONFIGURACION WHERE clave=?', (clave,)).fetchone()
        return row[0] if row else predeterminado

    def registrar_sincronizacion(self, estado, version_aplicada=None, detalle=''):
        if version_aplicada is not None:
            self._version(version_aplicada)
        with self.db:
            return self.db.execute(
                '''INSERT INTO SINCRONIZACION(estado,version_aplicada,detalle)
                   VALUES(?,?,?)''',
                (estado, version_aplicada, detalle),
            ).lastrowid

    def listar_sincronizaciones(self):
        return self._filas('SELECT * FROM SINCRONIZACION ORDER BY id DESC')

    def reemplazar_compartidas(self, version, autor, fecha_publicacion, categorias, *, origen_sync=None, eliminar_propias=()):
        """Reemplaza el conjunto compartido completo o no cambia nada.

        categorias: lista de {nombre, color, frases: [{titulo, abreviatura, contenido}]}.
        Una abreviatura compartida en conflicto con una propia rechaza toda la
        actualización. Nunca elimina ni modifica frases propias, salvo las de `eliminar_propias`: copias
        propias que acaban de publicarse y ya llegan idénticas en el catálogo compartido.
        """
        self._version(version)
        with self.db:
            promovidas = []
            for ident in eliminar_propias:
                fila = self.db.execute("SELECT abreviatura FROM FRASE WHERE id=? AND origen='propia'", (ident,)).fetchone()
                if fila:
                    promovidas.append(fila[0])
                self.db.execute("DELETE FROM FRASE WHERE id=? AND origen='propia'", (ident,))
            self._promover_favoritas(promovidas)
            self.db.execute('DELETE FROM FRASE WHERE origen=?', (COMPARTIDA,))
            self.db.execute('DELETE FROM CATALOGO WHERE origen=?', (COMPARTIDA,))
            catalogo_id = self.db.execute(
                '''INSERT INTO CATALOGO(nombre,version,fecha_publicacion,autor,origen)
                   VALUES(?,?,?,?,?)''',
                ('Compartido', version, fecha_publicacion, autor, COMPARTIDA),
            ).lastrowid
            for categoria in categorias:
                categoria_id = self.db.execute(
                    '''INSERT INTO CATEGORIA(catalogo_id,nombre,color)
                       VALUES(?,?,?)''',
                    (catalogo_id, self._texto(categoria['nombre'], 'Nombre'),
                     categoria.get('color', COLOR_DEFECTO)),
                ).lastrowid
                for frase in categoria['frases']:
                    self._crear_frase(
                        categoria_id, frase['titulo'], frase['abreviatura'],
                        frase['contenido'], COMPARTIDA,
                    )
            self.db.execute(
                '''INSERT INTO SINCRONIZACION(estado,version_aplicada)
                   VALUES('actualizada',?)''',
                (version,),
            )
            if origen_sync is not None:
                self.db.execute(
                    'INSERT OR REPLACE INTO CONFIGURACION(clave,valor) VALUES(?,?)',
                    ('origen_sincronizado', origen_sync),
                )
            return catalogo_id
