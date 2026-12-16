-- Corrige la bandeja de moderación: fraseya_propuestas_listar fallaba siempre con
-- «column reference "id" is ambiguous» (42702), porque `returns table(id, ...)` crea una variable `id`
-- que chocaba con la columna `id` de fraseya_perfiles. La API lo devolvía como HTTP 400 y la bandeja salía vacía.
-- Aplicar UNA VEZ en el SQL Editor. Solo reemplaza la función; no toca datos, cuentas ni permisos.
begin;

create or replace function public.fraseya_propuestas_listar(p_estado text default 'pendiente')
returns table(id uuid, autor_correo text, titulo text, abreviatura text, contenido text,
              categoria text, estado text, motivo text, creada timestamptz, revisada timestamptz)
language plpgsql stable security definer set search_path = '' as $$
#variable_conflict use_column
begin
    if not exists (select 1 from public.fraseya_perfiles a
                   where a.id = (select auth.uid()) and a.activo and a.rol = 'administrador') then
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

commit;
