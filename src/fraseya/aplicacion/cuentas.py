"""Cuentas y solicitudes de cuenta (solo administradores; el servidor lo comprueba en cada llamada).

Crear cuentas y restablecer contraseñas lo hace la función de Supabase «fraseya-cuentas»: la app nunca tiene
la clave de servicio. La contraseña temporal se muestra una sola vez y no se guarda en ninguna parte.
"""
import re
from dataclasses import dataclass

from fraseya.infraestructura.supabase import ErrorSupabase

ROLES = ('usuario', 'administrador')
_CORREO = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
_MOTIVOS = {
    'correo_existente': 'Ese correo ya tiene una cuenta.',
    'sin_permiso': 'Solo un administrador puede hacerlo.',
    'sesion': 'Tu sesión venció. Inicia sesión de nuevo.',
    'habilitar': 'La cuenta se creó, pero no se pudo habilitar. Habilítala desde la lista.',
    'no_existe': 'La cuenta ya no existe.',
    'propia': 'Cambia tu propia contraseña desde tu cuenta.',
    'sin_configurar': 'Falta desplegar la función «fraseya-cuentas» en Supabase.',
    'tiempo_agotado': 'Supabase tardó demasiado. Revisa tu conexión e inténtalo de nuevo.',
}


@dataclass(frozen=True)
class Cuenta:
    id: str
    correo: str
    rol: str
    activo: bool
    creada: str
    ultimo_ingreso: str
    clave_temporal: bool


@dataclass(frozen=True)
class Solicitud:
    id: str
    correo: str
    mensaje: str
    estado: str
    motivo: str
    creada: str
    resuelta: str
    resuelta_por: str


def correo_valido(correo):
    correo = (correo or '').strip()
    return len(correo) <= 254 and bool(_CORREO.match(correo))


def pedir_cuenta(cliente, correo, mensaje=''):
    """Desde la pantalla de acceso, sin sesión. El servidor responde igual exista o no el correo."""
    if not correo_valido(correo):
        raise ValueError('Escribe un correo válido.')
    mensaje = (mensaje or '').strip()
    if len(mensaje) > 300:
        raise ValueError('El mensaje no puede pasar de 300 caracteres.')
    cliente.solicitar('POST', '/rest/v1/rpc/fraseya_solicitud_crear',
                      {'p_correo': correo.strip(), 'p_mensaje': mensaje}, autenticado=False)


class ServicioCuentas:
    def __init__(self, cliente):
        self.cliente = cliente

    def _rpc(self, funcion, datos=None):
        return self.cliente.solicitar('POST', f'/rest/v1/rpc/{funcion}', datos or {})

    def _funcion(self, datos):
        try:
            r = self.cliente.solicitar('POST', '/functions/v1/fraseya-cuentas', datos)
        except ErrorSupabase as error:
            texto = _MOTIVOS.get(getattr(error, 'motivo', ''))
            if texto:
                raise ErrorSupabase(texto, error.estado) from None
            raise
        if not isinstance(r, dict) or not isinstance(r.get('clave'), str):
            raise ErrorSupabase('Respuesta inesperada del servidor.')
        return r

    def cuentas(self):
        filas = self._rpc('fraseya_cuentas_listar') or []
        return [Cuenta(str(f.get('id') or ''), str(f.get('correo') or ''), str(f.get('rol') or 'usuario'),
                       f.get('activo') is True, str(f.get('creada') or ''), str(f.get('ultimo_ingreso') or ''),
                       f.get('clave_temporal') is True) for f in filas if isinstance(f, dict)]

    def solicitudes(self):
        filas = self._rpc('fraseya_solicitudes_listar') or []
        return [Solicitud(*(str(f.get(c) or '') for c in ('id', 'correo', 'mensaje', 'estado', 'motivo', 'creada', 'resuelta', 'resuelta_por')))
                for f in filas if isinstance(f, dict)]

    def crear(self, correo, rol, solicitud_id=None):
        """Crea y habilita la cuenta. Devuelve {'correo', 'rol', 'clave'}; si venía de una solicitud la marca aprobada."""
        correo = (correo or '').strip().lower()
        if not correo_valido(correo):
            raise ValueError('Escribe un correo válido.')
        if rol not in ROLES:
            raise ValueError('Elige un rol.')
        r = self._funcion({'accion': 'crear', 'correo': correo, 'rol': rol})
        if solicitud_id:
            try:
                self._rpc('fraseya_solicitud_resolver', {'p_id': solicitud_id, 'p_aprobada': True, 'p_motivo': ''})
            except ErrorSupabase:
                pass    # la cuenta ya existe; la solicitud se puede cerrar a mano
        return r

    def restablecer(self, cuenta_id):
        return self._funcion({'accion': 'restablecer', 'id': cuenta_id})

    def cambiar(self, cuenta_id, rol, activo):
        if rol not in ROLES:
            raise ValueError('Elige un rol.')
        self._rpc('fraseya_cuenta_actualizar', {'p_id': cuenta_id, 'p_rol': rol, 'p_activo': bool(activo)})

    def rechazar(self, solicitud_id, motivo):
        motivo = (motivo or '').strip()
        if not motivo:
            raise ValueError('Escribe un motivo para rechazar.')
        self._rpc('fraseya_solicitud_resolver', {'p_id': solicitud_id, 'p_aprobada': False, 'p_motivo': motivo[:300]})
