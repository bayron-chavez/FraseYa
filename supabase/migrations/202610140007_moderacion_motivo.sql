-- Moderación: toda decisión (aprobar, rechazar o pedir cambios) debe llevar un motivo.
-- Aplicar UNA VEZ en el SQL Editor, después de 202610120005_moderacion.sql. Reemplaza solo esa función.
begin;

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
    if coalesce(btrim(p_motivo), '') = '' then
        raise exception 'Indique el motivo de la decisión.';
    end if;
    update public.fraseya_propuestas
       set estado = p_estado, motivo = left(btrim(p_motivo), 500),
           revisada_por = v_admin, revisada = now()
     where id = p_id;
    return jsonb_build_object('id', p_id, 'estado', p_estado);
end;
$$;
revoke all on function public.fraseya_propuesta_resolver(uuid, text, text) from public, anon;
grant execute on function public.fraseya_propuesta_resolver(uuid, text, text) to authenticated;

commit;
