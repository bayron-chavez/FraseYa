-- Administración del catálogo compartido: autor y fechas por frase, y registro de frases retiradas.
-- Aplicar UNA VEZ en el SQL Editor. No modifica el catálogo publicado ni su formato: los equipos con
-- versiones anteriores de FraseYa siguen funcionando. Solo los administradores acceden a estos datos.
begin;

create table if not exists public.fraseya_frases_meta (
    abreviatura text primary key check (abreviatura = lower(abreviatura) and length(abreviatura) between 1 and 100),
    autor text not null default '' check (length(autor) <= 254),
    creada timestamptz,
    editada timestamptz,
    editada_por text not null default '' check (length(editada_por) <= 254)
);
alter table public.fraseya_frases_meta enable row level security;
revoke all on public.fraseya_frases_meta from public, anon, authenticated;

create table if not exists public.fraseya_retiradas (
    id uuid primary key default gen_random_uuid(),
    abreviatura text not null check (length(abreviatura) between 1 and 100),
    titulo text not null check (length(titulo) between 1 and 500),
    contenido text not null check (length(contenido) between 1 and 100000),
    categoria text not null check (length(categoria) between 1 and 200),
    autor text not null default '' check (length(autor) <= 254),
    creada timestamptz,
    retirada_por text not null check (length(retirada_por) <= 254),
    retirada timestamptz not null default now(),
    motivo text not null default '' check (length(motivo) <= 500)
);
create index if not exists fraseya_retiradas_fecha on public.fraseya_retiradas (retirada desc);
alter table public.fraseya_retiradas enable row level security;
revoke all on public.fraseya_retiradas from public, anon, authenticated;

-- Comprobación común: solo administradores activos.
create or replace function public.fraseya_es_administrador() returns text
language sql stable security definer set search_path = '' as $$
    select p.correo from public.fraseya_perfiles p
    where p.id = (select auth.uid()) and p.activo and p.rol = 'administrador';
$$;
revoke all on function public.fraseya_es_administrador() from public, anon, authenticated;

-- Registra autor y fechas de las frases recién publicadas. El autor original se conserva.
-- p_frases: [{abreviatura, autor, creada, editada}]
create or replace function public.fraseya_meta_registrar(p_frases jsonb, p_editor text default '')
returns integer language plpgsql security definer set search_path = '' as $$
declare
    v_correo text := public.fraseya_es_administrador();
    v_item jsonb;
    v_cantidad integer := 0;
begin
    if v_correo is null then
        raise insufficient_privilege using message = 'Solo el administrador puede registrar datos del catálogo.';
    end if;
    if jsonb_typeof(p_frases) is distinct from 'array' or jsonb_array_length(p_frases) > 10000 then
        raise exception 'Lista de frases inválida.';
    end if;
    for v_item in select value from jsonb_array_elements(p_frases) loop
        if jsonb_typeof(v_item) is distinct from 'object' or coalesce(v_item->>'abreviatura', '') = '' then
            continue;
        end if;
        insert into public.fraseya_frases_meta(abreviatura, autor, creada, editada, editada_por)
        values (lower(left(v_item->>'abreviatura', 100)), left(coalesce(v_item->>'autor', ''), 254),
                nullif(v_item->>'creada', '')::timestamptz, nullif(v_item->>'editada', '')::timestamptz,
                left(coalesce(nullif(p_editor, ''), v_correo), 254))
        on conflict (abreviatura) do update set
            autor = case when public.fraseya_frases_meta.autor = '' then excluded.autor else public.fraseya_frases_meta.autor end,
            creada = coalesce(public.fraseya_frases_meta.creada, excluded.creada),
            editada = coalesce(excluded.editada, public.fraseya_frases_meta.editada),
            editada_por = case when excluded.editada is null then public.fraseya_frases_meta.editada_por else excluded.editada_por end;
        v_cantidad := v_cantidad + 1;
    end loop;
    return v_cantidad;
end;
$$;
revoke all on function public.fraseya_meta_registrar(jsonb, text) from public, anon;
grant execute on function public.fraseya_meta_registrar(jsonb, text) to authenticated;

create or replace function public.fraseya_meta_listar()
returns table(abreviatura text, autor text, creada timestamptz, editada timestamptz, editada_por text)
language plpgsql stable security definer set search_path = '' as $$
begin
    if public.fraseya_es_administrador() is null then
        raise insufficient_privilege using message = 'Solo el administrador puede ver estos datos.';
    end if;
    return query select m.abreviatura, m.autor, m.creada, m.editada, m.editada_por from public.fraseya_frases_meta m;
end;
$$;
revoke all on function public.fraseya_meta_listar() from public, anon;
grant execute on function public.fraseya_meta_listar() to authenticated;

-- Deja constancia de una frase retirada (y quita su ficha de autor: vuelve a crearse si se restaura).
create or replace function public.fraseya_retirada_registrar(
    p_abreviatura text, p_titulo text, p_contenido text, p_categoria text,
    p_autor text default '', p_creada timestamptz default null, p_motivo text default ''
) returns uuid language plpgsql security definer set search_path = '' as $$
declare
    v_correo text := public.fraseya_es_administrador();
    v_id uuid;
begin
    if v_correo is null then
        raise insufficient_privilege using message = 'Solo el administrador puede retirar frases.';
    end if;
    insert into public.fraseya_retiradas(abreviatura, titulo, contenido, categoria, autor, creada, retirada_por, motivo)
    values (left(p_abreviatura, 100), left(p_titulo, 500), p_contenido, left(p_categoria, 200),
            left(coalesce(p_autor, ''), 254), p_creada, v_correo, left(coalesce(p_motivo, ''), 500))
    returning id into v_id;
    delete from public.fraseya_frases_meta where abreviatura = lower(p_abreviatura);
    return v_id;
end;
$$;
revoke all on function public.fraseya_retirada_registrar(text, text, text, text, text, timestamptz, text) from public, anon;
grant execute on function public.fraseya_retirada_registrar(text, text, text, text, text, timestamptz, text) to authenticated;

create or replace function public.fraseya_retiradas_listar()
returns table(id uuid, abreviatura text, titulo text, contenido text, categoria text,
              autor text, creada timestamptz, retirada_por text, retirada timestamptz, motivo text)
language plpgsql stable security definer set search_path = '' as $$
begin
    if public.fraseya_es_administrador() is null then
        raise insufficient_privilege using message = 'Solo el administrador puede ver las frases retiradas.';
    end if;
    return query select r.id, r.abreviatura, r.titulo, r.contenido, r.categoria, r.autor, r.creada,
                        r.retirada_por, r.retirada, r.motivo
                 from public.fraseya_retiradas r order by r.retirada desc limit 1000;
end;
$$;
revoke all on function public.fraseya_retiradas_listar() from public, anon;
grant execute on function public.fraseya_retiradas_listar() to authenticated;

-- Al restaurar una frase se borra su registro de retirada.
create or replace function public.fraseya_retirada_eliminar(p_id uuid)
returns boolean language plpgsql security definer set search_path = '' as $$
begin
    if public.fraseya_es_administrador() is null then
        raise insufficient_privilege using message = 'Solo el administrador puede restaurar frases.';
    end if;
    delete from public.fraseya_retiradas where id = p_id;
    return found;
end;
$$;
revoke all on function public.fraseya_retirada_eliminar(uuid) from public, anon;
grant execute on function public.fraseya_retirada_eliminar(uuid) to authenticated;

commit;
