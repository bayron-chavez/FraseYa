-- Reglas de estilo del asistente y más espacio para preguntas y respuestas.
-- Aplicar UNA VEZ en el SQL Editor (después de 009).
begin;
create or replace function public.fraseya_empresa_ia_guardar(p_perfil jsonb) returns void
language plpgsql security definer set search_path = '' as $$
declare v_clave text; v_valor jsonb;
begin
    if not exists (select 1 from public.fraseya_perfiles where id=(select auth.uid()) and activo and rol='administrador') then
        raise insufficient_privilege using message='Solo el administrador puede configurar la empresa.';
    end if;
    if jsonb_typeof(p_perfil) is distinct from 'object' or octet_length(p_perfil::text)>90000
       or not (p_perfil ?& array['nombre','servicios','horarios','procedimientos']) then
        raise invalid_parameter_value using message='Perfil inválido.';
    end if;
    for v_clave,v_valor in select * from jsonb_each(p_perfil) loop
        if v_clave not in ('nombre','servicios','horarios','procedimientos','precios','preguntas','politicas','prohibido','reglas')
           or jsonb_typeof(v_valor) <> 'string' or length(p_perfil->>v_clave) >
            (case v_clave when 'nombre' then 200 when 'horarios' then 1000 when 'prohibido' then 2000
                          when 'reglas' then 1500 when 'preguntas' then 12000 else 4000 end) then
            raise invalid_parameter_value using message='Campo inválido.';
        end if;
    end loop;
    insert into public.fraseya_empresa_ia(id,perfil) values(true,p_perfil)
    on conflict(id) do update set perfil=excluded.perfil,actualizado=now();
end;
$$;
revoke all on function public.fraseya_empresa_ia_guardar(jsonb) from public,anon,authenticated;
grant execute on function public.fraseya_empresa_ia_guardar(jsonb) to authenticated;
commit;
