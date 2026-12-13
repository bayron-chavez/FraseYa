-- Moderación de frases: una frase nueva de un usuario queda bloqueada hasta que un administrador la apruebe.
-- Aplicar UNA VEZ en el SQL Editor sobre el proyecto existente. No modifica cuentas ni el catálogo.
begin;

create table if not exists public.fraseya_propuestas (
    id uuid primary key default gen_random_uuid(),
    autor uuid not null references public.fraseya_perfiles(id) on delete cascade,
    clave text not null check (clave ~ '^[0-9a-f-]{36}$'),
    titulo text not null check (length(btrim(titulo)) between 1 and 200),
    abreviatura text not null check (length(btrim(abreviatura)) between 1 and 60 and abreviatura !~ '[[:space:]]'),
    contenido text not null check (length(btrim(contenido)) between 1 and 5000),
    categoria text not null default 'General' check (length(btrim(categoria)) between 1 and 200),
    estado text not null default 'pendiente' check (estado in ('pendiente', 'aprobada', 'rechazada', 'cambios')),
    motivo text not null default '' check (length(motivo) <= 500),
    creada timestamptz not null default now(),
    actualizada timestamptz not null default now(),
    revisada_por uuid references public.fraseya_perfiles(id) on delete set null,
    revisada timestamptz,
    unique (autor, clave)
);
create index if not exists fraseya_propuestas_estado on public.fraseya_propuestas (estado, creada);
alter table public.fraseya_propuestas enable row level security;
-- Nadie accede a la tabla directamente: solo por las funciones de abajo.
revoke all on public.fraseya_propuestas from public, anon, authenticated;

-- El usuario envía (o reenvía, si editó) una frase. Reenviar la devuelve a «pendiente».
create or replace function public.fraseya_proponer(
    p_clave text, p_titulo text, p_abreviatura text, p_contenido text, p_categoria text
) returns jsonb language plpgsql security definer set search_path = '' as $$
declare
    v_usuario uuid := (select auth.uid());
    v_fila public.fraseya_propuestas;
begin
    if v_usuario is null or not exists (
        select 1 from public.fraseya_perfiles where id = v_usuario and activo
    ) then
        raise insufficient_privilege using message = 'Cuenta no habilitada.';
    end if;
    -- Limita el volumen por usuario para que nadie inunde la bandeja.
    if (select count(*) from public.fraseya_propuestas
        where autor = v_usuario and estado = 'pendiente') >= 200 then
        raise exception 'Hay demasiadas frases pendientes de revisión.';
    end if;
    insert into public.fraseya_propuestas(autor, clave, titulo, abreviatura, contenido, categoria)
    values (v_usuario, p_clave, btrim(p_titulo), btrim(p_abreviatura), btrim(p_contenido), coalesce(nullif(btrim(p_categoria), ''), 'General'))
    on conflict (autor, clave) do update set
        titulo = excluded.titulo, abreviatura = excluded.abreviatura, contenido = excluded.contenido,
        categoria = excluded.categoria, estado = 'pendiente', motivo = '',
        actualizada = now(), revisada_por = null, revisada = null
    returning * into v_fila;
    return jsonb_build_object('clave', v_fila.clave, 'estado', v_fila.estado);
end;
$$;
revoke all on function public.fraseya_proponer(text, text, text, text, text) from public, anon;
grant execute on function public.fraseya_proponer(text, text, text, text, text) to authenticated;

-- El usuario consulta el estado de sus propias frases.
create or replace function public.fraseya_mis_propuestas()
returns table(clave text, estado text, motivo text)
language sql stable security definer set search_path = '' as $$
    select p.clave, p.estado, p.motivo from public.fraseya_propuestas p
    where p.autor = (select auth.uid())
      and exists (select 1 from public.fraseya_perfiles f where f.id = (select auth.uid()) and f.activo);
$$;
revoke all on function public.fraseya_mis_propuestas() from public, anon;
grant execute on function public.fraseya_mis_propuestas() to authenticated;

-- El administrador ve la bandeja (por estado) con el correo del autor.
create or replace function public.fraseya_propuestas_listar(p_estado text default 'pendiente')
returns table(id uuid, autor_correo text, titulo text, abreviatura text, contenido text,
              categoria text, estado text, motivo text, creada timestamptz, revisada timestamptz)
language plpgsql stable security definer set search_path = '' as $$
begin
    if not exists (select 1 from public.fraseya_perfiles
                   where id = (select auth.uid()) and activo and rol = 'administrador') then
        raise insufficient_privilege using message = 'Solo el administrador puede moderar.';
    end if;
    return query
        select p.id, f.correo, p.titulo, p.abreviatura, p.contenido, p.categoria,
               p.estado, p.motivo, p.creada, p.revisada
        from public.fraseya_propuestas p join public.fraseya_perfiles f on f.id = p.autor
        where p_estado is null or p.estado = p_estado
        order by p.creada desc limit 500;
end;
$$;
revoke all on function public.fraseya_propuestas_listar(text) from public, anon;
grant execute on function public.fraseya_propuestas_listar(text) to authenticated;

-- El administrador decide. Nadie puede aprobar sus propias frases.
create or replace function public.fraseya_propuesta_resolver(p_id uuid, p_estado text, p_motivo text default '')
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
    v_admin uuid := (select auth.uid());
    v_autor uuid;
begin
    if p_estado not in ('aprobada', 'rechazada', 'cambios') then
        raise exception 'Estado inválido.';
    end if;
    if not exists (select 1 from public.fraseya_perfiles
                   where id = v_admin and activo and rol = 'administrador') then
        raise insufficient_privilege using message = 'Solo el administrador puede moderar.';
    end if;
    select autor into v_autor from public.fraseya_propuestas where id = p_id for update;
    if v_autor is null then raise exception 'Propuesta no encontrada.'; end if;
    if v_autor = v_admin then
        raise insufficient_privilege using message = 'No puede revisar sus propias frases.';
    end if;
    if p_estado <> 'aprobada' and coalesce(btrim(p_motivo), '') = '' then
        raise exception 'Indique un motivo.';
    end if;
    update public.fraseya_propuestas
       set estado = p_estado, motivo = left(coalesce(p_motivo, ''), 500),
           revisada_por = v_admin, revisada = now()
     where id = p_id;
    return jsonb_build_object('id', p_id, 'estado', p_estado);
end;
$$;
revoke all on function public.fraseya_propuesta_resolver(uuid, text, text) from public, anon;
grant execute on function public.fraseya_propuesta_resolver(uuid, text, text) to authenticated;

commit;
