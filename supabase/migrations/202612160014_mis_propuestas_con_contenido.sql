-- La persona ve sus propias frases en revisión aunque cambie de equipo, reinstale la aplicación o pierda su base local:
-- fraseya_mis_propuestas ahora devuelve también el contenido, y la aplicación recupera lo que no tenga.
-- Aplicar UNA VEZ en el SQL Editor. Solo reemplaza esa función; los datos no cambian. Las versiones anteriores de la
-- aplicación siguen funcionando: ignoran las columnas nuevas.
begin;

drop function if exists public.fraseya_mis_propuestas();
create function public.fraseya_mis_propuestas()
returns table(clave text, estado text, motivo text, titulo text, abreviatura text, contenido text, categoria text)
language sql stable security definer set search_path = '' as $$
    select p.clave, p.estado, p.motivo, p.titulo, p.abreviatura, p.contenido, p.categoria
    from public.fraseya_propuestas p
    where p.autor = (select auth.uid())
      and exists (select 1 from public.fraseya_perfiles f where f.id = (select auth.uid()) and f.activo);
$$;
revoke all on function public.fraseya_mis_propuestas() from public, anon;
grant execute on function public.fraseya_mis_propuestas() to authenticated;

commit;
