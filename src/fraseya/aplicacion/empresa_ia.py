"""Perfil compartido de empresa: permisos comprobados también en Supabase."""
CAMPOS = {'nombre': 200, 'servicios': 4000, 'horarios': 1000, 'procedimientos': 4000,
          'precios': 4000, 'preguntas': 12000, 'politicas': 4000, 'prohibido': 2000,
          'reglas': 1500}
BASICOS = ('nombre', 'servicios', 'horarios', 'procedimientos')
ETIQUETAS = {'nombre': 'Nombre', 'servicios': 'Servicios', 'horarios': 'Horarios', 'procedimientos': 'Procedimientos',
             'precios': 'Precios', 'preguntas': 'Preguntas frecuentes', 'politicas': 'Políticas (envíos, cambios, garantías)',
             'prohibido': 'Temas que la IA no debe responder', 'reglas': 'Reglas de estilo'}


def validar(perfil):
    if (not isinstance(perfil, dict) or not set(BASICOS) <= set(perfil) <= set(CAMPOS)
            or any(not isinstance(v, str) or len(v) > CAMPOS[k] for k, v in perfil.items())):
        raise ValueError('Revisa los campos y sus límites en el perfil de empresa.')
    return {k: v.strip() for k, v in perfil.items()}


class EmpresaIA:
    def __init__(self, cliente):
        self.cliente = cliente

    def leer(self):
        return validar(self.cliente.solicitar('POST', '/rest/v1/rpc/fraseya_empresa_ia_leer', {}))

    def guardar(self, perfil):
        perfil = validar(perfil)
        # Sin datos ampliados se envían solo los campos básicos (servidores sin la migración 009).
        if not any(v for k, v in perfil.items() if k not in BASICOS):
            perfil = {k: perfil[k] for k in BASICOS}
        self.cliente.solicitar('POST', '/rest/v1/rpc/fraseya_empresa_ia_guardar', {'p_perfil': perfil})
