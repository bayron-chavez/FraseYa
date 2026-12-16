# Pasos para usar esta versión

## Una sola vez en el proyecto de Supabase (quien tenga acceso)

1. En **SQL Editor**, ejecute en orden las migraciones de `supabase/migrations` que aún no se hayan aplicado:
   - `202610120005_moderacion.sql`
   - `202610130006_catalogo_admin.sql`
   - `202610140007_moderacion_motivo.sql`
   - `202610150008_interacciones.sql` (antes de activar el registro, lea «Interacciones» en `SUPABASE.md`)
   - `202610160009_conocimiento_ia.sql`
   - `202610170010_reglas_ia.sql` (reglas de estilo del asistente)
   - `202610180011_registro_permanente.sql` (el registro de interacciones queda siempre activo)
   - `202610190012_cuentas.sql` (solicitudes de cuenta y administración de cuentas)
2. En **Edge Functions → Secrets** debe existir `GEMINI_API_KEY`. Nunca la suba al repositorio.
3. Despliegue la función de IA (cambie `TU_PROJECT_REF`):

```powershell
npx supabase login
```

```powershell
npx supabase functions deploy fraseya-ia --project-ref TU_PROJECT_REF
```

4. Despliegue también la función de cuentas. Usa la clave de servicio que Supabase ya pone a sus funciones: no hay que pegarla en ningún lado.

```powershell
npx supabase functions deploy fraseya-cuentas --project-ref TU_PROJECT_REF
```

## En cada equipo

1. Descargar la rama:

```powershell
git clone -b desarrollo-diego https://github.com/bayron-chavez/fraseya.git
```

2. Dentro de la carpeta del proyecto, preparar el entorno:

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

3. Configurar la conexión (pida la URL y la clave pública por privado):

```powershell
.\.venv\Scripts\python.exe scripts/configurar_supabase.py
```

4. Abrir la aplicación:

```powershell
.\.venv\Scripts\python.exe main.py
```

5. En `chrome://extensions`, active **Modo de desarrollador**, pulse **Cargar descomprimida** y elija la
   carpeta `extension_wsp` (o recárguela si ya estaba). Después recargue WhatsApp Web.

## Para el asistente de IA

1. Un administrador completa el **Perfil de empresa**. Sin esos datos la IA no propone respuestas.
2. El usuario abre **Asistente IA**, activa el asistente y atiende en WhatsApp Web: las sugerencias salen en el panel de la extensión.
