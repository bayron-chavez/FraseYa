-- Cuentas y solicitudes de cuenta. Aplicar UNA VEZ en el SQL Editor, después de 006 (usa fraseya_es_administrador).
-- Crear usuarios nuevos o cambiar contraseñas NO se hace aquí: lo hace la función fraseya-cuentas, que es la única
-- con permiso sobre Authentication. Estas funciones solo leen y habilitan cuentas, y solo las usa un administrador activo.
begin;

create table if not exists public.fraseya_solicitudes (
    id uuid primary key default gen_random_uuid(),
    correo text not null check (length(correo) between 3 and 254),
    mensaje text not null default '' check (length(mensaje) <= 300),
    estado text not null default 'pendiente' check (estado in ('pendiente', 'aprobada', 'rechazada')),
    motivo text not null default '' check (length(motivo) <= 300),
    creada timestamptz not null default now(),
    resuelta timestamptz,
    resuelta_por text not null default '' check (length(resuelta_por) <= 254)
);
-- Una sola solicitud pendiente por correo: repetirla no llena la bandeja del administrador.
create unique index if not exists fraseya_solicitudes_pendiente on public.fraseya_solicitudes (lower(correo))
    where estado = 'pendiente';
create index if not exists fraseya_solicitudes_fecha on public.fraseya_solicitudes (creada desc);
alter table public.fraseya_solicitudes enable row level security;
revoke all on public.fraseya_solicitudes from public, anon, authenticated;

-- Pedir una cuenta: la usa alguien que todavía no tiene sesión (pantalla de acceso), por eso la puede ejecutar «anon».
-- Responde siempre lo mismo, exista o no el correo, para no revelar qué correos tienen cuenta.
create or replace function public.fraseya_solicitud_crear(p_correo text, p_mensaje text default '')
returns boolean language plpgsql security definer set search_path = '' as $$
declare
    v_correo text := lower(btrim(coalesce(p_correo, '')));
    v_mensaje text := btrim(coalesce(p_mensaje, ''));
begin
    if length(v_correo) > 254 or v_correo !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$' then
        raise exception 'Escribe un correo válido.';
    end if;
    if length(v_mensaje) > 300 then
        raise exception 'El mensaje es demasiado largo.';
    end if;
    if (select count(*) from public.fraseya_solicitudes where estado = 'pendiente') >= 200 then
        raise exception 'Hay demasiadas solicitudes pendientes. Intenta más tarde.';
    end if;
    if exists (select 1 from public.fraseya_perfiles p where lower(p.correo) = v_correo) then
        return true;
    end if;
    insert into public.fraseya_solicitudes(correo, mensaje) values (v_correo, v_mensaje)
    on conflict (lower(correo)) where estado = 'pendiente' do nothing;
    return true;
end;
$$;
revoke all on function public.fraseya_solicitud_crear(text, text) from public;
grant execute on function public.fraseya_solicitud_crear(text, text) to anon, authenticated;

create or replace function public.fraseya_solicitudes_listar()
returns table(id uuid, correo text, mensaje text, estado text, motivo text, creada timestamptz, resuelta timestamptz, resuelta_por text)
language plpgsql stable security definer set search_path = '' as $$
#variable_conflict use_column
begin
    if public.fraseya_es_administrador() is null then
        raise insufficient_privilege using message = 'Solo un administrador puede ver las solicitudes.';
    end if;
    return query
    select s.id, s.correo, s.mensaje, s.estado, s.motivo, s.creada, s.resuelta, s.resuelta_por
    from public.fraseya_solicitudes s
    order by (s.estado = 'pendiente') desc, s.creada desc
    limit 200;
end;
$$;
revoke all on function public.fraseya_solicitudes_listar() from public, anon;
grant execute on function public.fraseya_solicitudes_listar() to authenticated;

-- Aprobar se registra cuando la cuenta ya está creada; rechazar exige un motivo corto.
create or replace function public.fraseya_solicitud_resolver(p_id uuid, p_aprobada boolean, p_motivo text default '')
returns boolean language plpgsql security definer set search_path = '' as $$
declare
    v_correo text := public.fraseya_es_administrador();
begin
    if v_correo is null then
        raise insufficient_privilege using message = 'Solo un administrador puede resolver solicitudes.';
    end if;
    if not p_aprobada and btrim(coalesce(p_motivo, '')) = '' then
        raise exception 'Escribe un motivo para rechazar.';
    end if;
    update public.fraseya_solicitudes set
        estado = case when p_aprobada then 'aprobada' else 'rechazada' end,
        motivo = left(btrim(coalesce(p_motivo, '')), 300),
        resuelta = now(), resuelta_por = v_correo
    where id = p_id and estado = 'pendiente';
    return found;
end;
$$;
revoke all on function public.fraseya_solicitud_resolver(uuid, boolean, text) from public, anon;
grant execute on function public.fraseya_solicitud_resolver(uuid, boolean, text) to authenticated;

create or replace function public.fraseya_cuentas_listar()
returns table(id uuid, correo text, rol text, activo boolean, creada timestamptz, ultimo_ingreso timestamptz, clave_temporal boolean)
language plpgsql stable security definer set search_path = '' as $$
#variable_conflict use_column
begin
    if public.fraseya_es_administrador() is null then
        raise insufficient_privilege using message = 'Solo un administrador puede ver las cuentas.';
    end if;
    return query
    select p.id, p.correo, p.rol, p.activo, u.created_at, u.last_sign_in_at,
           coalesce(u.raw_user_meta_data->>'cambiar_clave', '') = 'true'
    from public.fraseya_perfiles p
    join auth.users u on u.id = p.id
    order by p.correo
    limit 500;
end;
$$;
revoke all on function public.fraseya_cuentas_listar() from public, anon;
grant execute on function public.fraseya_cuentas_listar() to authenticated;

-- Cambia el rol o el acceso de otra persona. Nadie puede cambiar su propia cuenta ni dejar el equipo sin administrador.
create or replace function public.fraseya_cuenta_actualizar(p_id uuid, p_rol text, p_activo boolean)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
    v_objetivo public.fraseya_perfiles;
begin
    if public.fraseya_es_administrador() is null then
        raise insufficient_privilege using message = 'Solo un administrador puede cambiar cuentas.';
    end if;
    if p_rol is null or p_rol not in ('usuario', 'administrador') or p_activo is null then
        raise exception 'Datos de cuenta inválidos.';
    end if;
    if p_id = (select auth.uid()) then
        raise exception 'No puedes cambiar tu propia cuenta.';
    end if;
    select * into v_objetivo from public.fraseya_perfiles where id = p_id for update;
    if not found then
        raise exception 'La cuenta no existe.';
    end if;
    if v_objetivo.rol = 'administrador' and v_objetivo.activo and not (p_rol = 'administrador' and p_activo)
       and not exists (select 1 from public.fraseya_perfiles o where o.id <> p_id and o.rol = 'administrador' and o.activo) then
        raise exception 'Debe quedar al menos un administrador activo.';
    end if;
    update public.fraseya_perfiles set rol = p_rol, activo = p_activo where id = p_id;
    return jsonb_build_object('rol', p_rol, 'activo', p_activo);
end;
$$;
revoke all on function public.fraseya_cuenta_actualizar(uuid, text, boolean) from public, anon;
grant execute on function public.fraseya_cuenta_actualizar(uuid, text, boolean) to authenticated;

commit;
