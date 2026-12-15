// Crea cuentas y restablece contraseñas. Es la única pieza con la clave de servicio de Supabase.
// Solo la usa un administrador activo. Nunca registrar contraseñas, JWTs ni claves.
const MAX_BYTES = 2000;
const texto = (v, max) => typeof v === 'string' && v.trim().length > 0 && v.length <= max;
const objeto = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const CORREO = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
// Sin 0/O, 1/l/I: la contraseña temporal se dicta o se copia a mano.
const ALFABETO = 'ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789';
const responder = (status, cuerpo) => new Response(JSON.stringify(cuerpo), {
  status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' },
});
const fallo = (status, error, motivo) => responder(status, { error, motivo });

export function generarClave(aleatorio = crypto.getRandomValues.bind(crypto)) {
  const bytes = aleatorio(new Uint8Array(12));
  const letras = [...bytes].map(b => ALFABETO[b % ALFABETO.length]);
  return `${letras.slice(0, 4).join('')}-${letras.slice(4, 8).join('')}-${letras.slice(8).join('')}`;
}

export function validarPedido(datos) {
  if (!objeto(datos)) throw new Error('Pedido');
  if (datos.accion === 'crear') {
    const correo = typeof datos.correo === 'string' ? datos.correo.trim().toLowerCase() : '';
    if (!texto(correo, 254) || !CORREO.test(correo)) throw new Error('Correo');
    if (!['usuario', 'administrador'].includes(datos.rol)) throw new Error('Rol');
    return { accion: 'crear', correo, rol: datos.rol };
  }
  if (datos.accion === 'restablecer') {
    if (typeof datos.id !== 'string' || !UUID.test(datos.id)) throw new Error('Id');
    return { accion: 'restablecer', id: datos.id.toLowerCase() };
  }
  throw new Error('Acción');
}

async function leerLimitado(respuesta, maximo) {
  const texto = await respuesta.text();
  if (texto.length > maximo) throw new Error('Respuesta demasiado grande');
  return texto ? JSON.parse(texto) : null;
}

export function crearHandler(env, transporte = fetch, aleatorio) {
  return async function handler(req) {
    if (req.method !== 'POST') return fallo(405, 'Usa POST.', 'metodo');
    const autorizacion = req.headers.get('Authorization') || '';
    if (!/^Bearer [A-Za-z0-9._-]{20,8192}$/.test(autorizacion)) return fallo(401, 'Inicia sesión.', 'sin_sesion');
    if (!(req.headers.get('Content-Type') || '').startsWith('application/json')) return fallo(400, 'Formato inválido.', 'formato');
    let pedido;
    try {
      const cuerpo = await req.text();
      if (cuerpo.length > MAX_BYTES) throw new Error('Grande');
      pedido = validarPedido(JSON.parse(cuerpo));
    } catch { return fallo(400, 'Datos inválidos.', 'datos'); }
    const url = env('SUPABASE_URL'), publica = env('SUPABASE_ANON_KEY'), servicio = env('SUPABASE_SERVICE_ROLE_KEY');
    if (!url || !publica || !servicio) return fallo(503, 'Servicio no configurado.', 'sin_configurar');
    const comoAdmin = { apikey: publica, Authorization: autorizacion, 'Content-Type': 'application/json' };
    const comoServicio = { apikey: servicio, Authorization: 'Bearer ' + servicio, 'Content-Type': 'application/json' };
    const llamar = (ruta, headers, opciones = {}) => transporte(url + ruta, {
      ...opciones, headers, redirect: 'error', signal: AbortSignal.timeout(8000),
    });
    try {
      const usuario = await llamar('/auth/v1/user', comoAdmin);
      if (!usuario.ok) return fallo(401, 'Sesión inválida.', 'sesion');
      const identidad = await leerLimitado(usuario, 50000);
      if (!texto(identidad?.id, 100)) return fallo(401, 'Sesión inválida.', 'sesion');
      const perfil = await llamar('/rest/v1/rpc/fraseya_perfil', comoAdmin, { method: 'POST', body: '{}' });
      if (!perfil.ok) return fallo(403, 'Cuenta no habilitada.', 'sin_permiso');
      const perfiles = await leerLimitado(perfil, 10000);
      if (!Array.isArray(perfiles) || perfiles.length !== 1 || perfiles[0].id !== identidad.id
          || perfiles[0].rol !== 'administrador') return fallo(403, 'Solo un administrador puede hacerlo.', 'sin_permiso');

      const clave = generarClave(aleatorio);
      if (pedido.accion === 'crear') {
        const alta = await llamar('/auth/v1/admin/users', comoServicio, { method: 'POST', body: JSON.stringify({
          email: pedido.correo, password: clave, email_confirm: true, user_metadata: { cambiar_clave: true },
        }) });
        if (alta.status === 422 || alta.status === 409) return fallo(409, 'Ese correo ya tiene cuenta.', 'correo_existente');
        if (!alta.ok) return fallo(502, 'No se pudo crear la cuenta.', 'auth');
        const nueva = await leerLimitado(alta, 50000);
        if (!texto(nueva?.id, 100)) return fallo(502, 'No se pudo crear la cuenta.', 'auth');
        const habilitar = await llamar('/rest/v1/rpc/fraseya_cuenta_actualizar', comoAdmin, {
          method: 'POST', body: JSON.stringify({ p_id: nueva.id, p_rol: pedido.rol, p_activo: true }),
        });
        if (!habilitar.ok) return fallo(502, 'La cuenta se creó pero no se pudo habilitar. Habilítala desde la lista.', 'habilitar');
        return responder(200, { id: nueva.id, correo: pedido.correo, rol: pedido.rol, clave });
      }
      if (pedido.id === identidad.id) return fallo(400, 'Cambia tu propia contraseña desde tu cuenta.', 'propia');
      const cambio = await llamar('/auth/v1/admin/users/' + pedido.id, comoServicio, { method: 'PUT', body: JSON.stringify({
        password: clave, user_metadata: { cambiar_clave: true },
      }) });
      if (cambio.status === 404) return fallo(404, 'La cuenta no existe.', 'no_existe');
      if (!cambio.ok) return fallo(502, 'No se pudo restablecer la contraseña.', 'auth');
      return responder(200, { id: pedido.id, clave });
    } catch (e) {
      return fallo(502, 'No se pudo completar la operación.', e?.name === 'TimeoutError' ? 'tiempo_agotado' : 'error');
    }
  };
}
