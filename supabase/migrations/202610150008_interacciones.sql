-- Interacciones: conversaciones de WhatsApp Web entre usuarios y clientes, visibles solo para administradores.
-- Aplicar UNA VEZ en el SQL Editor. Nace DESACTIVADO: no se guarda nada hasta que un administrador lo active.
-- Antes de activarlo, informa a tu equipo y a tus clientes y revisa la ley de protección de datos aplicable.
begin;

create table if not exists public.fraseya_interacciones_config (
    id boolean primary key default true check (id),
    activo boolean not null default false,
    dias_retencion integer not null default 90 check (dias_retencion between 1 and 365)
);
insert into public.fraseya_interacciones_config (id) values (true) on conflict do nothing;

create table if not exists public.fraseya_mensajes (
    id bigint generated always as identity primary key,
    autor uuid not null references public.fraseya_perfiles(id) on delete cascade,
    chat_clave text not null check (chat_clave ~ '^[0-9a-f]{32}$'),
    cliente text not null check (length(btrim(cliente)) between 1 and 80),
    mensaje_clave text not null check (length(mensaje_clave) between 1 and 200),
    rol text not null check (rol in ('cliente', 'agente')),
    texto text not null check (length(btrim(texto)) between 1 and 4000),
    frase text check (frase is null or length(frase) <= 60),
    enviado timestamptz not null default now(),
    creado timestamptz not null default now(),
    unique (autor, mensaje_clave)
);
create index if not exists fraseya_mensajes_chat on public.fraseya_mensajes (autor, chat_clave, enviado, id);
create index if not exists fraseya_mensajes_creado on public.fraseya_mensajes (creado);

alter table public.fraseya_interacciones_config enable row level security;
alter table public.fraseya_mensajes enable row level security;
-- Nadie accede a las tablas directamente: solo por las funciones de abajo.
revoke all on public.fraseya_interacciones_config from public, anon, authenticated;
revoke all on public.fraseya_mensajes from public, anon, authenticated;

create or replace function public.fraseya_interacciones_estado()
returns jsonb language plpgsql stable security definer set search_path = '' as $$
begin
    if not exists (select 1 from public.fraseya_perfiles where id = (select auth.uid()) and activo) then
        raise insufficient_privilege using message = 'Cuenta no habilitada.';
    end if;
    return (select jsonb_build_object('activo', c.activo, 'dias', c.dias_retencion)
            from public.fraseya_interacciones_config c);
end;
$$;
revoke all on function public.fraseya_interacciones_estado() from public, anon;
grant execute on function public.fraseya_interacciones_estado() to authenticated;

create or replace function public.fraseya_interacciones_configurar(p_activo boolean, p_dias integer default 90)
returns jsonb language plpgsql security definer set search_path = '' as $$
begin
    if not exists (select 1 from public.fraseya_perfiles
                   where id = (select auth.uid()) and activo and rol = 'administrador') then
        raise insufficient_privilege using message = 'Solo un administrador puede configurar el registro.';
    end if;
    update public.fraseya_interacciones_config set activo = p_activo, dias_retencion = p_dias where id;
    delete from public.fraseya_mensajes where creado < now() - make_interval(days => p_dias);
    return jsonb_build_object('activo', p_activo, 'dias', p_dias);
end;
$$;
revoke all on function public.fraseya_interacciones_configurar(boolean, integer) from public, anon;
grant execute on function public.fraseya_interacciones_configurar(boolean, integer) to authenticated;

-- El equipo de cada usuario envía los mensajes. Solo se guardan si el registro está activado.
create or replace function public.fraseya_interacciones_registrar(p_mensajes jsonb)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
    v_usuario uuid := (select auth.uid());
    v_config public.fraseya_interacciones_config;
    v_nuevos integer := 0;
begin
    if v_usuario is null or not exists (
        select 1 from public.fraseya_perfiles where id = v_usuario and activo
    ) then
        raise insufficient_privilege using message = 'Cuenta no habilitada.';
    end if;
    select * into v_config from public.fraseya_interacciones_config;
    if not v_config.activo then
        return jsonb_build_object('activo', false, 'guardados', 0);
    end if;
    if jsonb_typeof(p_mensajes) <> 'array' or jsonb_array_length(p_mensajes) > 100 then
        raise exception 'Lote de mensajes inválido.';
    end if;
    delete from public.fraseya_mensajes where creado < now() - make_interval(days => v_config.dias_retencion);
    insert into public.fraseya_mensajes(autor, chat_clave, cliente, mensaje_clave, rol, texto, frase, enviado)
    select v_usuario, m->>'chat_clave', btrim(m->>'cliente'), m->>'mensaje_clave', m->>'rol',
           btrim(m->>'texto'), nullif(m->>'frase', ''), least(coalesce((m->>'enviado')::timestamptz, now()), now())
    from jsonb_array_elements(p_mensajes) as m
    on conflict (autor, mensaje_clave) do nothing;
    get diagnostics v_nuevos = row_count;
    return jsonb_build_object('activo', true, 'guardados', v_nuevos);
end;
$$;
revoke all on function public.fraseya_interacciones_registrar(jsonb) from public, anon;
grant execute on function public.fraseya_interacciones_registrar(jsonb) to authenticated;

-- Conversaciones más recientes (una fila por usuario y chat).
create or replace function public.fraseya_interacciones_conversaciones(p_desde timestamptz default null)
returns table(autor uuid, autor_correo text, chat_clave text, cliente text, ultimo text, ultimo_rol text,
              inicio timestamptz, fin timestamptz, mensajes bigint, frases bigint)
language plpgsql stable security definer set search_path = '' as $$
#variable_conflict use_column
begin
    if not exists (select 1 from public.fraseya_perfiles p
                   where p.id = (select auth.uid()) and p.activo and p.rol = 'administrador') then
        raise insufficient_privilege using message = 'Solo un administrador puede ver las interacciones.';
    end if;
    return query
    select m.autor, u.correo::text, m.chat_clave,
           (array_agg(m.cliente order by m.enviado desc, m.id desc))[1],
           (array_agg(m.texto order by m.enviado desc, m.id desc))[1],
           (array_agg(m.rol order by m.enviado desc, m.id desc))[1],
           min(m.enviado), max(m.enviado), count(*), count(m.frase)
    from public.fraseya_mensajes m
    join public.fraseya_perfiles u on u.id = m.autor
    cross join public.fraseya_interacciones_config c
    where m.creado >= now() - make_interval(days => c.dias_retencion)
      and (p_desde is null or m.enviado >= p_desde)
    group by m.autor, u.correo, m.chat_clave
    order by max(m.enviado) desc
    limit 200;
end;
$$;
revoke all on function public.fraseya_interacciones_conversaciones(timestamptz) from public, anon;
grant execute on function public.fraseya_interacciones_conversaciones(timestamptz) to authenticated;

create or replace function public.fraseya_interacciones_mensajes(p_autor uuid, p_chat text)
returns table(rol text, texto text, frase text, enviado timestamptz)
language plpgsql stable security definer set search_path = '' as $$
#variable_conflict use_column
begin
    if not exists (select 1 from public.fraseya_perfiles p
                   where p.id = (select auth.uid()) and p.activo and p.rol = 'administrador') then
        raise insufficient_privilege using message = 'Solo un administrador puede ver las interacciones.';
    end if;
    return query
    select t.rol, t.texto, t.frase, t.enviado from (
        select m.rol, m.texto, m.frase, m.enviado, m.id
        from public.fraseya_mensajes m
        cross join public.fraseya_interacciones_config c
        where m.autor = p_autor and m.chat_clave = p_chat
          and m.creado >= now() - make_interval(days => c.dias_retencion)
        order by m.enviado desc, m.id desc
        limit 500
    ) t order by t.enviado, t.id;
end;
$$;
revoke all on function public.fraseya_interacciones_mensajes(uuid, text) from public, anon;
grant execute on function public.fraseya_interacciones_mensajes(uuid, text) to authenticated;

commit;
