-- El registro de interacciones queda siempre activo (decisión de la empresa). Aplicar UNA VEZ, después de 008.
-- Obliga a informar a todo el equipo y a los clientes; la app muestra un aviso permanente a quien la usa.
begin;
update public.fraseya_interacciones_config set activo = true where id;
alter table public.fraseya_interacciones_config alter column activo set default true;

-- Se puede cambiar el plazo de borrado, pero no apagar el registro.
create or replace function public.fraseya_interacciones_configurar(p_activo boolean, p_dias integer default 90)
returns jsonb language plpgsql security definer set search_path = '' as $$
begin
    if not exists (select 1 from public.fraseya_perfiles
                   where id = (select auth.uid()) and activo and rol = 'administrador') then
        raise insufficient_privilege using message = 'Solo un administrador puede configurar el registro.';
    end if;
    update public.fraseya_interacciones_config set activo = true, dias_retencion = p_dias where id;
    delete from public.fraseya_mensajes where creado < now() - make_interval(days => p_dias);
    return jsonb_build_object('activo', true, 'dias', p_dias);
end;
$$;
revoke all on function public.fraseya_interacciones_configurar(boolean, integer) from public, anon;
grant execute on function public.fraseya_interacciones_configurar(boolean, integer) to authenticated;
commit;
