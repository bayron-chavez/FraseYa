"""Registro de conversaciones de WhatsApp Web y su consulta por el administrador.

Antes de salir del equipo se ocultan números largos (teléfonos, tarjetas) y claves. El registro está
siempre activo (lo confirma el servidor) y quien usa la app ve un aviso permanente.
"""
import hashlib
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone

LOTE_MAXIMO = 100
PENDIENTES_MAXIMOS = 1000

_TARJETA = re.compile(r'\b(?:\d[ -]?){12,18}\d\b')
_SECRETO = re.compile(r'(?i)\b(contraseña|clave|password|pin|cvv|cvc|c[oó]digo de verificaci[oó]n)\b(\s*(?:es|:|=)\s*|\s+)(\S*\d\S*)')
_TELEFONO = re.compile(r'(?<![\w#])\+?\d(?:[\s\-().]?\d){7,}')
_HORA = re.compile(r'(\d{1,2}):(\d{2})\s*([ap])?\.?\s*(?:m\.)?[^,\d]*,\s*(\d{1,2})/(\d{1,2})/(\d{2,4})', re.IGNORECASE)


def censurar(texto):
    """Oculta tarjetas, claves y teléfonos dentro de un mensaje."""
    texto = _TARJETA.sub('[número oculto]', texto)
    texto = _SECRETO.sub(lambda m: f'{m.group(1)}{m.group(2)}[oculto]', texto)
    return _TELEFONO.sub(lambda m: '··· ' + re.sub(r'\D', '', m.group(0))[-4:], texto)


def nombre_cliente(chat):
    """Nombre del chat sin exponer el teléfono: «+57 300 123 4821» -> «Cliente ··· 4821»."""
    chat = (chat or '').strip()
    digitos = re.sub(r'\D', '', chat)
    if len(digitos) >= 7 and not re.search(r'[^\W\d_]', chat):
        return f'Cliente ··· {digitos[-4:]}'
    return censurar(chat)[:80] or 'Cliente'


def clave_chat(chat):
    return hashlib.sha256((chat or '').strip().casefold().encode('utf-8')).hexdigest()[:32]


def momento(hora_wsp, ahora=None):
    """Convierte «14:02, 12/12/2026» (día/mes/año de WhatsApp) a ISO; si no se entiende, usa ahora."""
    ahora = ahora or datetime.now(timezone.utc)
    m = _HORA.search(hora_wsp or '')
    if m:
        hora, minuto, ampm, dia, mes, anio = m.groups()
        hora = int(hora)
        if ampm:
            hora = hora % 12 + (12 if ampm.lower() == 'p' else 0)
        anio = int(anio) + (2000 if len(anio) == 2 else 0)
        try:
            local = datetime(anio, int(mes), int(dia), hora, int(minuto)).astimezone()
        except ValueError:
            return ahora.isoformat()
        return min(local.astimezone(timezone.utc), ahora).isoformat()
    return ahora.isoformat()


def frase_usada(texto, frases):
    """Abreviatura de la frase cuyo contenido (con variables) coincide con el mensaje enviado."""
    mensaje = ' '.join(texto.split()).casefold()
    for f in frases:
        partes = re.split(r'\{[^{}]+\}', ' '.join(str(f['contenido']).split()).casefold())
        if sum(len(p) for p in partes) < 15:
            continue
        if re.fullmatch('.+?'.join(re.escape(p) for p in partes), mensaje):
            return str(f['abreviatura'])[:60]
    return None


class CapturaInteracciones:
    """Acumula lo que envía la extensión (hilo HTTP) y lo sube por lotes."""

    def __init__(self, cliente, frases=lambda: []):
        self.cliente = cliente
        self._frases = frases
        self._activo = True          # se registra desde el arranque; el servidor tiene la última palabra
        self._pendientes = []
        self._vistas = set()
        self._lock = threading.Lock()

    @property
    def activo(self):
        return self._activo

    def consultar_estado(self):
        """Red: pregunta al servidor si el registro está activado."""
        r = self.cliente.solicitar('POST', '/rest/v1/rpc/fraseya_interacciones_estado', {})
        self._activo = bool(isinstance(r, dict) and r.get('activo') is True)
        if not self._activo:
            with self._lock:
                self._pendientes.clear()
                self._vistas.clear()
        return self._activo

    def recibir(self, chat, mensajes):
        if not self._activo or not (chat or '').strip():
            return 0
        frases = self._frases()
        clave, cliente = clave_chat(chat), nombre_cliente(chat)
        nuevos = 0
        with self._lock:
            for m in mensajes:
                texto = censurar(m['texto'].strip())[:4000]
                if not texto:
                    continue
                marca = m.get('id') or f'{clave}|{m["rol"]}|{m.get("hora", "")}|{texto}'
                mensaje_clave = hashlib.sha256(marca.encode('utf-8')).hexdigest()
                if mensaje_clave in self._vistas or len(self._pendientes) >= PENDIENTES_MAXIMOS:
                    continue
                self._vistas.add(mensaje_clave)
                self._pendientes.append({
                    'chat_clave': clave, 'cliente': cliente, 'mensaje_clave': mensaje_clave, 'rol': m['rol'],
                    'texto': texto, 'frase': frase_usada(m['texto'], frases) if m['rol'] == 'agente' else None,
                    'enviado': momento(m.get('hora', ''))})
                nuevos += 1
        return nuevos

    def hay_pendientes(self):
        with self._lock:
            return bool(self._pendientes)

    def enviar(self):
        """Red: sube un lote. Si falla, los mensajes vuelven a la cola."""
        with self._lock:
            lote, self._pendientes = self._pendientes[:LOTE_MAXIMO], self._pendientes[LOTE_MAXIMO:]
        if not lote:
            return 0
        try:
            r = self.cliente.solicitar('POST', '/rest/v1/rpc/fraseya_interacciones_registrar', {'p_mensajes': lote})
        except Exception:
            with self._lock:
                self._pendientes = lote + self._pendientes
            raise
        if isinstance(r, dict) and r.get('activo') is False:
            self._activo = False
        return len(lote)


@dataclass
class Conversacion:
    autor: str
    autor_correo: str
    chat_clave: str
    cliente: str
    ultimo: str
    ultimo_rol: str
    inicio: str
    fin: str
    mensajes: int
    frases: int


class ConsultaInteracciones:
    """Solo para administradores (el servidor lo comprueba)."""

    def __init__(self, cliente):
        self.cliente = cliente

    def _rpc(self, funcion, datos):
        return self.cliente.solicitar('POST', f'/rest/v1/rpc/{funcion}', datos)

    def estado(self):
        r = self._rpc('fraseya_interacciones_estado', {})
        r = r if isinstance(r, dict) else {}
        return bool(r.get('activo') is True), int(r.get('dias') or 90)

    def configurar(self, activo, dias=90):
        self._rpc('fraseya_interacciones_configurar', {'p_activo': bool(activo), 'p_dias': int(dias)})

    def conversaciones(self, desde=None):
        filas = self._rpc('fraseya_interacciones_conversaciones', {'p_desde': desde}) or []
        return [Conversacion(*(str(f.get(c) or '') for c in ('autor', 'autor_correo', 'chat_clave', 'cliente', 'ultimo', 'ultimo_rol', 'inicio', 'fin')),
                             int(f.get('mensajes') or 0), int(f.get('frases') or 0)) for f in filas]

    def mensajes(self, autor, chat_clave):
        return list(self._rpc('fraseya_interacciones_mensajes', {'p_autor': autor, 'p_chat': chat_clave}) or [])
