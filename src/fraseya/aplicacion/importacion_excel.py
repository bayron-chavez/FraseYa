"""RF-12: importación acotada, sin fórmulas, con rechazo por fila."""
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import defusedxml  # noqa: F401 - Exige el parser protegido que openpyxl detecta al importar.
from openpyxl import Workbook, load_workbook

from fraseya.dominio.reglas import (
    COLOR_DEFECTO,
    normalizar_texto,
    validar_datos_frase,
    validar_nombre_categoria,
)


@dataclass
class ResultadoImportacion:
    importadas: int = 0
    rechazadas: list = field(default_factory=list)


@dataclass
class Fila:
    """Una fila de la planilla ya revisada; «error» vacío significa que se puede importar."""
    numero: int
    categoria: str = ''
    titulo: str = ''
    abreviatura: str = ''
    contenido: str = ''
    error: str = ''
    categoria_nueva: bool = False


COLUMNAS = ('categoría', 'título', 'abreviatura', 'contenido')
SIN_PERMISO_CATEGORIA = 'La categoría no existe; solo el administrador puede crearla.'


def limpiar_ruta(ruta):
    """Acepta la ruta tal como la copia el Explorador de Windows (entre comillas)."""
    return str(ruta).strip().strip('"\'').strip()


def _texto_celda(celda, nombre):
    if celda is None or celda.value is None or (isinstance(celda.value, str) and not celda.value.strip()):
        raise ValueError(f'Falta {nombre}.')
    if celda.data_type == 'f':
        raise ValueError(f'No se admiten fórmulas ({nombre}).')
    valor = celda.value
    if isinstance(valor, bool) or not isinstance(valor, (str, int, float)):
        raise ValueError(f'Escriba {nombre} como texto.')
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return str(valor).strip()


def leer_excel(ruta):
    """Abre la planilla con límites de tamaño y devuelve [(número de fila, celdas)]."""
    ruta = Path(limpiar_ruta(ruta))
    if ruta.suffix.lower() != '.xlsx':
        raise ValueError('Selecciona un archivo .xlsx.')
    try:
        with ruta.open('rb') as archivo:
            datos = archivo.read(10 * 1024 * 1024 + 1)
    except FileNotFoundError as error:
        raise ValueError('No se encontró el archivo.') from error
    except PermissionError as error:
        raise ValueError('No se pudo abrir el archivo. Ciérrelo en Excel e inténtelo de nuevo.') from error
    if len(datos) > 10 * 1024 * 1024:
        raise ValueError('El archivo supera 10 MB.')
    try:
        with ZipFile(BytesIO(datos)) as zip_excel:
            archivos = zip_excel.infolist()
            if (len(archivos) > 1000 or sum(a.file_size for a in archivos) > 50 * 1024 * 1024
                    or any(a.flag_bits & 1 or 'vbaproject' in a.filename.lower() for a in archivos)):
                raise ValueError('El archivo contiene elementos no permitidos o es demasiado grande.')
        libro = load_workbook(BytesIO(datos), read_only=True, data_only=False, keep_links=False)
    except (BadZipFile, KeyError) as error:
        raise ValueError('El archivo Excel no es válido.') from error

    try:
        hoja = libro.active
        if hoja.max_row and hoja.max_row > 10001:
            raise ValueError('El archivo supera el límite de 10000 filas de datos.')
        filas = hoja.iter_rows(max_row=10002, max_col=4)
        cabecera = next(filas, None)
        if cabecera is None or all(c.value is None for c in cabecera):
            raise ValueError('La primera fila debe tener las columnas: ' + ', '.join(COLUMNAS) + '.')
        if [normalizar_texto(str(c.value or '')).strip() for c in cabecera] != ['categoria', 'titulo', 'abreviatura', 'contenido']:
            raise ValueError('Las columnas deben ser: categoría, título, abreviatura, contenido, en ese orden.')
        leidas = []
        for numero, fila in enumerate(filas, start=2):
            if all(c.value is None for c in fila):
                continue
            if numero > 10001:
                raise ValueError('El archivo supera el límite de filas.')
            leidas.append((numero, tuple(fila)))
        return leidas
    finally:
        libro.close()


def analizar_excel(ruta, gestion, puede_crear_categorias=False):
    """Revisa la planilla sin guardar nada."""
    categorias = {c['nombre'].casefold() for c in gestion.categorias_propias()}
    abreviaturas = {f['abreviatura'].casefold() for f in gestion.repo.listar_frases()}
    revisadas = []
    for numero, celdas in leer_excel(ruta):
        celdas = list(celdas) + [None] * (4 - len(celdas))
        fila = Fila(numero, *(str(c.value).strip() if c is not None and c.value is not None else '' for c in celdas))
        try:
            fila.categoria, fila.titulo, fila.abreviatura, fila.contenido = (
                _texto_celda(c, n) for c, n in zip(celdas, COLUMNAS))
            fila.categoria = validar_nombre_categoria(fila.categoria)
            errores = validar_datos_frase(fila.titulo, fila.abreviatura, fila.contenido)
            if errores:
                raise ValueError(errores[0])
            if fila.abreviatura.casefold() in abreviaturas:
                raise ValueError('La abreviatura ya está en uso.')
            fila.categoria_nueva = fila.categoria.casefold() not in categorias
            if fila.categoria_nueva and not puede_crear_categorias:
                raise ValueError(SIN_PERMISO_CATEGORIA)
            abreviaturas.add(fila.abreviatura.casefold())
        except ValueError as error:
            fila.error = str(error)
        revisadas.append(fila)
    return revisadas


def importar_excel(ruta, gestion, autenticacion=None, sesion=None):
    filas = analizar_excel(ruta, gestion, autenticacion is not None and sesion is not None)
    resultado = ResultadoImportacion()
    categorias = {c['nombre'].casefold(): c for c in gestion.categorias_propias()}
    catalogo_propio_id = gestion._catalogo_propio()
    admin_verificado = False
    for fila in filas:
        if fila.error:
            resultado.rechazadas.append((fila.numero, fila.error))
            continue
        try:
            cat = categorias.get(fila.categoria.casefold())
            if cat is None and not admin_verificado:
                autenticacion.validar(sesion, administrador=True)
                admin_verificado = True
            cat_id, _frase_id, _creada = gestion.repo.importar_frase_en_categoria(
                catalogo_propio_id,
                fila.categoria,
                fila.titulo,
                fila.abreviatura,
                fila.contenido,
                categoria_id=cat['id'] if cat is not None else None,
                color=COLOR_DEFECTO,
                estado=gestion.estado_inicial(),
                autor=gestion.autor_actual,
            )
            if cat is None:
                categorias[fila.categoria.casefold()] = {'id': cat_id, 'nombre': fila.categoria}
            resultado.importadas += 1
        except (ValueError, PermissionError) as error:
            resultado.rechazadas.append((fila.numero, str(error)))
    return resultado


def crear_plantilla(ruta):
    """Planilla de ejemplo con las columnas correctas."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = 'Frases'
    hoja.append(list(COLUMNAS))
    hoja.append(['General', 'Saludo inicial', '!saludo', 'Hola {nombre}, gracias por escribirnos. ¿En qué puedo ayudarle?'])
    hoja.append(['General', 'Despedida', '!adios', 'Gracias por su preferencia. ¡Que tenga un excelente día!'])
    for columna, ancho in zip('ABCD', (18, 28, 16, 70)):
        hoja.column_dimensions[columna].width = ancho
    libro.save(ruta)
