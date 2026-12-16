"""Interfaz de moderación: estado «En revisión» del usuario y bandeja del administrador."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from unittest.mock import Mock

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fraseya.aplicacion.gestion_frases import GestionFrases
from fraseya.aplicacion.sesion import Sesion
from fraseya.infraestructura import RepositorioSQLite
from fraseya.presentacion.qt_moderacion import resaltar
from fraseya.presentacion.qt_vista import VentanaQt


def cliente_con_propuestas(propuestas):
    cliente = Mock()

    def solicitar(metodo, ruta, datos=None, **_):
        funcion = ruta.rsplit('/', 1)[-1]
        if funcion == 'fraseya_propuestas_listar':
            return [p for p in propuestas if datos['p_estado'] is None or p['estado'] == datos['p_estado']]
        if funcion == 'fraseya_propuesta_resolver':
            for p in propuestas:
                if p['id'] == datos['p_id']:
                    p['estado'], p['motivo'] = datos['p_estado'], datos['p_motivo']
            return {'id': datos['p_id']}
        return {}
    cliente.solicitar.side_effect = solicitar
    return cliente


def propuesta(ident, titulo, contenido, estado='pendiente'):
    return {'id': ident, 'autor_correo': 'ana.perez@example.test', 'titulo': titulo, 'abreviatura': '!' + ident,
            'contenido': contenido, 'categoria': 'Ventas', 'estado': estado, 'motivo': '', 'creada': '2026-10-12T10:00'}


def esperar(condicion, ms=3000):
    for _ in range(ms // 50):
        QApplication.processEvents()
        if condicion():
            return True
        QTest.qWait(50)
    return False


def ventana_admin(propuestas):
    repo_cm = RepositorioSQLite(':memory:')
    repo = repo_cm.__enter__()
    g = GestionFrases(repo)
    g.categorias_propias()
    auth = Mock()
    auth.cliente = cliente_con_propuestas(propuestas)
    v = VentanaQt(g, demostracion=False, autenticacion=auth, sesion=Sesion('admin@example.test', 'administrador', 'tok'))
    v.resize(1500, 900)
    v.show()
    QApplication.processEvents()
    return v, repo_cm


def test_el_menu_moderacion_solo_existe_para_administradores():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.categorias_propias()
        usuario = VentanaQt(g, demostracion=False, autenticacion=Mock(),
                            sesion=Sesion('ana@example.test', 'usuario', 'tok'))
        assert usuario.nav_moderacion is None and usuario.panel_moderacion is None
        usuario.close()
    v, cm = ventana_admin([])
    assert v.nav_moderacion is not None and v.panel_moderacion is not None
    v.close()
    cm.__exit__(None, None, None)


def test_la_bandeja_lista_selecciona_la_primera_resalta_y_exige_motivo_para_aprobar():
    app = QApplication.instance() or QApplication([])
    datos = [propuesta('promo', 'Promo', 'Entre a bit.ly/oferta solo hoy'),
             propuesta('hola', 'Saludo', 'Hola {nombre}')]
    v, cm = ventana_admin(datos)
    v.moderacion()
    panel = v.panel_moderacion
    panel._publicador = Mock()   # estas pruebas no publican en el catálogo (eso lo cubre test_aprobar_publica)
    assert esperar(lambda: len(panel._propuestas) == 2)
    assert v.paginas.currentWidget() is panel
    assert panel._actual is not None and panel._actual.titulo == 'Promo'        # la más urgente queda elegida
    assert 'background' in panel._mensaje.text() and 'bit.ly/oferta' in panel._mensaje.text()
    # sin motivo no se puede aprobar
    panel.btn_aprobar.click()
    assert datos[0]['estado'] == 'pendiente' and 'motivo' in panel._aviso.text().lower()
    panel.motivo.setText('Cumple las normas')
    panel.btn_aprobar.click()
    assert esperar(lambda: datos[0]['estado'] == 'aprobada')
    assert datos[0]['motivo'] == 'Cumple las normas'
    assert esperar(lambda: len(panel._propuestas) == 1)
    v.close()
    cm.__exit__(None, None, None)


def test_rechazar_y_pedir_cambios_tambien_exigen_motivo_y_lo_guardan():
    app = QApplication.instance() or QApplication([])
    datos = [propuesta('promo', 'Promo', 'bit.ly/x'), propuesta('cobro', 'Cobro', 'Si no paga habra acciones legales')]
    v, cm = ventana_admin(datos)
    v.moderacion()
    panel = v.panel_moderacion
    panel._publicador = Mock()   # estas pruebas no publican en el catálogo (eso lo cubre test_aprobar_publica)
    assert esperar(lambda: len(panel._propuestas) == 2)
    panel.btn_rechazar.click()
    panel.btn_cambios.click()
    assert [d['estado'] for d in datos] == ['pendiente', 'pendiente']
    panel.motivo.setText('Enlace acortado')
    panel.btn_rechazar.click()
    assert esperar(lambda: datos[0]['estado'] == 'rechazada')
    assert datos[0]['motivo'] == 'Enlace acortado'
    assert esperar(lambda: panel._actual is not None and panel._actual.titulo == 'Cobro')
    panel.motivo.setText('Suavice el tono')
    panel.btn_cambios.click()
    assert esperar(lambda: datos[1]['estado'] == 'cambios')
    v.close()
    cm.__exit__(None, None, None)


def test_los_motivos_frecuentes_completan_el_campo():
    app = QApplication.instance() or QApplication([])
    v, cm = ventana_admin([propuesta('a', 'A', 'x')])
    v.moderacion()
    panel = v.panel_moderacion
    panel._publicador = Mock()   # estas pruebas no publican en el catálogo (eso lo cubre test_aprobar_publica)
    assert esperar(lambda: panel._actual is not None)
    panel._chips[1].click()
    assert panel.motivo.text() == 'Enlace acortado'
    v.close()
    cm.__exit__(None, None, None)


def test_pestanas_con_contadores_busqueda_filtro_y_orden():
    app = QApplication.instance() or QApplication([])
    datos = [propuesta('a', 'Alfa', 'Hola {nombre}'), propuesta('b', 'Beta', 'bit.ly/x'),
             propuesta('c', 'Gamma', 'Texto', 'aprobada'), propuesta('d', 'Delta', 'Texto', 'rechazada')]
    datos[0]['creada'] = '2026-10-12T08:00'
    datos[1]['creada'] = '2026-10-12T09:00'
    v, cm = ventana_admin(datos)
    v.moderacion()
    panel = v.panel_moderacion
    panel._publicador = Mock()   # estas pruebas no publican en el catálogo (eso lo cubre test_aprobar_publica)
    assert esperar(lambda: len(panel._todas) == 4)
    assert panel._botones['pendiente'].text().endswith('2') and panel._botones['aprobada'].text().endswith('1')
    assert [p.titulo for p in panel._visibles()] == ['Beta', 'Alfa']          # más urgentes: riesgo alto primero
    panel.busqueda.setText('alfa')
    assert [p.titulo for p in panel._visibles()] == ['Alfa']
    panel.busqueda.clear()
    panel.filtro_riesgo.setCurrentIndex(1)
    assert [p.titulo for p in panel._visibles()] == ['Beta']
    panel.filtro_riesgo.setCurrentIndex(0)
    panel.orden.setCurrentIndex(2)                                             # más antiguas
    assert [p.titulo for p in panel._visibles()] == ['Alfa', 'Beta']
    panel.filtrar('aprobada')
    assert panel._actual.titulo == 'Gamma' and not panel._decision.isVisibleTo(panel)
    v.close()
    cm.__exit__(None, None, None)


def test_contexto_del_autor_y_parecidas_del_catalogo():
    app = QApplication.instance() or QApplication([])
    datos = [propuesta('a', 'Nueva', 'Atendemos de lunes a viernes de 9 a 18 horas.'),
             propuesta('b', 'Vieja', 'Texto', 'aprobada'), propuesta('c', 'Mala', 'Texto', 'rechazada')]
    v, cm = ventana_admin(datos)
    repo = v.gestion.repo
    catalogo = repo.crear_catalogo('Central', 'compartida')
    categoria = repo.crear_categoria(catalogo, 'General')
    repo.crear_frase(categoria, 'Horario', '!horario', 'Atendemos de lunes a viernes de 8 a 19 horas.', 'compartida')
    repo.crear_frase(categoria, 'Otra', '!a', 'Algo completamente distinto sobre garantías.', 'compartida')
    v.moderacion()
    panel = v.panel_moderacion
    panel._publicador = Mock()   # estas pruebas no publican en el catálogo (eso lo cubre test_aprobar_publica)
    assert esperar(lambda: panel._actual is not None)
    textos = ' '.join(w.text() for w in panel._tarjeta_autor.findChildren(type(panel._titulo)))
    assert 'Propuestas' in textos and '50 % de aprobación' in textos
    parecidas_ = ' '.join(w.text() for w in panel._tarjeta_parecidas.findChildren(type(panel._titulo)))
    assert 'Horario' in parecidas_ and 'Otra' not in parecidas_
    # la abreviatura propuesta ya existe en el catálogo -> aviso en la revisión automática
    assert any('ya existe' in w.text() for w in panel._contenido.findChildren(type(panel._titulo)))
    v.close()
    cm.__exit__(None, None, None)


def test_hace_y_parecidas_son_funciones_puras():
    from datetime import datetime, timezone
    from fraseya.presentacion.qt_moderacion import hace, parecidas
    ahora = datetime(2026, 10, 12, 12, 0, tzinfo=timezone.utc)
    assert hace('2026-10-12T11:48:00+00:00', ahora) == 'hace 12 min'
    assert hace('2026-10-12T09:00:00+00:00', ahora) == 'hace 3 h'
    assert hace('2026-10-10T12:00:00+00:00', ahora) == 'hace 2 días'
    assert hace('2026-10-12T11:59:50+00:00', ahora) == 'hace un momento' and hace('no es fecha', ahora) == ''
    assert parecidas('Hola mundo', [{'titulo': 'T', 'abreviatura': '!t', 'contenido': 'Hola mundo!'}])[0][2] >= 90
    assert parecidas('abc', [{'titulo': 'T', 'abreviatura': '!t', 'contenido': 'zzzzzz'}]) == []


def test_el_contador_del_menu_refleja_los_pendientes():
    app = QApplication.instance() or QApplication([])
    v, cm = ventana_admin([propuesta('a', 'A', 'x'), propuesta('b', 'B', 'y'), propuesta('c', 'C', 'z')])
    v.panel_moderacion.contar_pendientes()
    assert esperar(lambda: v._insignia_moderacion.isVisibleTo(v) and v._insignia_moderacion.text() == '3')
    v.close()
    cm.__exit__(None, None, None)


def test_el_html_de_la_bandeja_escapa_el_contenido():
    html = resaltar('<script>alert(1)</script> bit.ly/x', [(26, 34, 'Alto')])
    assert '<script>' not in html and '&lt;script&gt;' in html


def test_usuario_ve_su_frase_en_revision_y_no_puede_copiarla():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.exigir_aprobacion = True
        cat = g.categorias_propias()[0]['id']
        ident = g.crear('Saludo', '!hola', 'Hola {nombre}', cat)
        v = VentanaQt(g, demostracion=False, autenticacion=Mock(), sesion=Sesion('ana@example.test', 'usuario', 'tok'))
        v.resize(1500, 900)
        v.show()
        QApplication.processEvents()
        v.mostrar_id(ident)
        assert v.aviso_moderacion.isVisibleTo(v) and 'en revisión' in v.texto_moderacion.text().lower()
        assert v.origen.tipo == 'pendiente' and not v.btn_copiar.isEnabled()
        v.copiar()
        assert 'en revisión' in v.banner.findChild(type(v.texto_moderacion)).text().lower() or v.banner.isVisibleTo(v)
        repo.establecer_moderacion(ident, 'rechazada', 'No permitido')
        v.refrescar()
        v.mostrar_id(ident)
        assert 'No permitido' in v.texto_moderacion.text() and v.origen.tipo == 'rechazada'
        repo.establecer_moderacion(ident, 'aprobada')
        v.refrescar()
        v.mostrar_id(ident)
        assert not v.aviso_moderacion.isVisibleTo(v) and v.btn_copiar.isEnabled()
        v.close()


def test_guardar_como_usuario_avisa_que_se_envio_a_revision():
    app = QApplication.instance() or QApplication([])
    with RepositorioSQLite(':memory:') as repo:
        g = GestionFrases(repo)
        g.exigir_aprobacion = True
        g.categorias_propias()
        v = VentanaQt(g, demostracion=False, autenticacion=Mock(), sesion=Sesion('ana@example.test', 'usuario', 'tok'))
        v.resize(1500, 900)
        v.show()
        v.nueva()
        v.titulo.setText('Saludo')
        v.abreviatura.setText('!hola')
        v.contenido.setPlainText('Hola')
        v.guardar_frase()
        assert v.banner.isVisibleTo(v) and 'revisión' in v._banner_texto.text().lower()
        v.close()
