import assert from 'node:assert/strict';
import { test } from 'node:test';
import { crearHandler, generarClave, validarPedido } from '../functions/fraseya-cuentas/logica.mjs';

const token = 'Bearer ' + 'x'.repeat(30);
const ID = '11111111-1111-4111-8111-111111111111';
const json = (v, status = 200) => new Response(JSON.stringify(v), { status });
const env = n => ({ SUPABASE_URL: 'https://p.supabase.co', SUPABASE_ANON_KEY: 'publica', SUPABASE_SERVICE_ROLE_KEY: 'servicio-secreto' }[n]);
const pedido = (datos, auth = token) => new Request('https://p.supabase.co/functions/v1/fraseya-cuentas', {
  method: 'POST', headers: { Authorization: auth, 'Content-Type': 'application/json' }, body: JSON.stringify(datos),
});
function transporte(o = {}) {
  const llamadas = [];
  const f = async (url, init) => {
    llamadas.push({ url, init });
    if (url.endsWith('/auth/v1/user')) return o.sinSesion ? new Response('', { status: 401 }) : json({ id: 'admin-1' });
    if (url.endsWith('/fraseya_perfil')) return json(o.rol === null ? [] : [{ id: 'admin-1', rol: o.rol || 'administrador' }]);
    if (url.endsWith('/auth/v1/admin/users')) return o.alta ? o.alta() : json({ id: ID });
    if (url.includes('/auth/v1/admin/users/')) return o.cambio ? o.cambio() : json({ id: ID });
    if (url.endsWith('/fraseya_cuenta_actualizar')) return o.habilitar ? o.habilitar() : json({ rol: 'usuario', activo: true });
    throw new Error('Llamada inesperada ' + url);
  };
  return { f, llamadas };
}

test('Crear cuenta: usa la clave de servicio solo en Authentication y habilita con la sesión del admin', async () => {
  const { f, llamadas } = transporte();
  const r = await crearHandler(env, f)(pedido({ accion: 'crear', correo: ' Pedro@Example.test ', rol: 'usuario' }));
  const cuerpo = await r.json();
  assert.equal(r.status, 200);
  assert.equal(cuerpo.correo, 'pedro@example.test');
  assert.match(cuerpo.clave, /^[A-Za-z2-9]{4}-[A-Za-z2-9]{4}-[A-Za-z2-9]{4}$/);
  const alta = llamadas.find(l => l.url.endsWith('/auth/v1/admin/users'));
  assert.equal(alta.init.headers.Authorization, 'Bearer servicio-secreto');
  assert.equal(JSON.parse(alta.init.body).user_metadata.cambiar_clave, true);
  const habilitar = llamadas.find(l => l.url.endsWith('/fraseya_cuenta_actualizar'));
  assert.equal(habilitar.init.headers.Authorization, token);          // nunca la clave de servicio
  assert.deepEqual(JSON.parse(habilitar.init.body), { p_id: ID, p_rol: 'usuario', p_activo: true });
});

test('Un usuario común o sin sesión no puede crear cuentas', async () => {
  for (const [opciones, estado] of [[{ rol: 'usuario' }, 403], [{ rol: null }, 403], [{ sinSesion: true }, 401]]) {
    const { f, llamadas } = transporte(opciones);
    const r = await crearHandler(env, f)(pedido({ accion: 'crear', correo: 'a@b.cl', rol: 'usuario' }));
    assert.equal(r.status, estado);
    assert(!llamadas.some(l => l.url.includes('/admin/users')), 'no debe tocar Authentication');
  }
});

test('Correo repetido, datos inválidos y falta de configuración', async () => {
  let r = await crearHandler(env, transporte({ alta: () => json({}, 422) }).f)(pedido({ accion: 'crear', correo: 'a@b.cl', rol: 'usuario' }));
  assert.equal(r.status, 409); assert.equal((await r.json()).motivo, 'correo_existente');
  for (const malo of [{ accion: 'crear', correo: 'sin-arroba', rol: 'usuario' }, { accion: 'crear', correo: 'a@b.cl', rol: 'dios' },
    { accion: 'restablecer', id: 'no-uuid' }, { accion: 'borrar' }, [], null]) {
    r = await crearHandler(env, transporte().f)(pedido(malo));
    assert.equal(r.status, 400);
  }
  r = await crearHandler(n => (n === 'SUPABASE_SERVICE_ROLE_KEY' ? '' : env(n)), transporte().f)(pedido({ accion: 'restablecer', id: ID }));
  assert.equal(r.status, 503);
});

test('Si no se puede habilitar, avisa sin ocultar que la cuenta existe', async () => {
  const r = await crearHandler(env, transporte({ habilitar: () => json({}, 400) }).f)(pedido({ accion: 'crear', correo: 'a@b.cl', rol: 'usuario' }));
  assert.equal(r.status, 502); assert.equal((await r.json()).motivo, 'habilitar');
});

test('Restablecer: nueva clave temporal, no para la propia cuenta ni una inexistente', async () => {
  const { f, llamadas } = transporte();
  let r = await crearHandler(env, f)(pedido({ accion: 'restablecer', id: ID }));
  assert.equal(r.status, 200); assert.match((await r.json()).clave, /-/);
  assert.equal(llamadas.at(-1).init.method, 'PUT');
  r = await crearHandler(env, transporte({ cambio: () => json({}, 404) }).f)(pedido({ accion: 'restablecer', id: ID }));
  assert.equal(r.status, 404);
  r = await crearHandler(env, transporte().f)(pedido({ accion: 'restablecer', id: 'admin-1'.padEnd(36, '0') }));
  assert.equal(r.status, 400);
});

test('Las contraseñas temporales son distintas y sin caracteres confusos', () => {
  const claves = new Set(Array.from({ length: 50 }, () => generarClave()));
  assert.equal(claves.size, 50);
  for (const c of claves) assert.doesNotMatch(c.replaceAll('-', ''), /[01OlIo]/);
  assert.throws(() => validarPedido({ accion: 'crear', correo: 'x'.repeat(260) + '@b.cl', rol: 'usuario' }));
});
