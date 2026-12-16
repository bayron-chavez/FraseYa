# Configuración de Supabase

FraseYa usa Supabase Auth para el login por correo y su Data API para el catálogo.
SQLite mantiene las frases propias y la última copia compartida.

## Proyecto nuevo

1. Crear el proyecto alojado en supabase.com. Habilitar Data API y RLS automático;
   deshabilitar la exposición automática de tablas.
2. Ejecutar en SQL Editor, en orden y una sola vez, las migraciones 001 y 002
   de supabase/migrations.
3. Crear las cuentas en Authentication → Users. En fraseya_perfiles habilitar
   activo y asignar rol usuario o administrador. El registro no habilita acceso
   por sí solo: todas las cuentas nuevas nacen inactivas.
4. Desde la raíz del proyecto ejecutar python scripts/configurar_supabase.py.
   Introducir la URL del proyecto *.supabase.co y su clave pública publishable
   o anon heredada. No usar la contraseña PostgreSQL, secret ni service_role.
5. Abrir python main.py e iniciar sesión con la cuenta creada.

## Proyecto existente

Si ya ejecutaste 001 y FraseYa funciona, ejecuta SOLO
supabase/migrations/202610050002_seguridad.sql. Conserva perfiles y catálogo.
Después ejecuta supabase/auditoria_permisos.sql: los controles deben ser true.
La migración no se aplica automáticamente desde la aplicación.

## Dos equipos

Configurar ambos con el mismo proyecto y crear una cuenta habilitada para cada
persona. Publicar desde el administrador, sincronizar desde el usuario y
comprobar las frases. El usuario no puede publicar ni eliminar el catálogo.
Probar también una cuenta inactiva y una publicación con versión obsoleta.

## Cuenta y datos del equipo

Las cuentas se administran en Authentication → Users y los roles en
fraseya_perfiles. Se retiró el CRUD local y la publicación por carpeta de red.
No se migran ni borran automáticamente bases de cuentas anteriores del equipo.
La copia SQLite no está cifrada ni separada por correo; proteger la cuenta de
Windows y no compartir su perfil entre personas que requieran datos aislados.

Para entrar hay que iniciar sesión contra el servidor: no existe modo sin conexión.
Contraseñas y tokens remotos permanecen en memoria.

## Alcance

El ERS original excluía servicios web y autenticación. Actualizar esos apartados
y RNF-06/RNF-10 para reflejar el cambio autorizado; el informe DOCX no se ha
modificado. El plan gratuito tiene límites y puede pausar proyectos con poca
actividad. La app no implementa respaldos del catálogo en la nube.

Fuentes: https://supabase.com/pricing,
https://supabase.com/docs/guides/database/postgres/row-level-security,
https://supabase.com/docs/guides/database/functions.

## Moderación de frases

Desde esta versión, una frase nueva o editada por un usuario queda **en revisión**: no se
puede expandir, copiar ni usar en sugerencias hasta que un administrador la apruebe. Los
administradores no están sujetos a revisión.

Para activarlo en un proyecto existente ejecuta UNA vez, en el SQL Editor,
`supabase/migrations/202610120005_moderacion.sql`. Crea la tabla `fraseya_propuestas` (sin
acceso directo para nadie) y cuatro funciones: `fraseya_proponer`, `fraseya_mis_propuestas`,
`fraseya_propuestas_listar` y `fraseya_propuesta_resolver`. La migración no se aplica
automáticamente desde la aplicación. Sin ella, los usuarios verán sus frases como «En revisión»
y no podrán usarlas hasta que se aplique y un administrador las apruebe.

Después ejecuta `supabase/migrations/202610140007_moderacion_motivo.sql`: reemplaza `fraseya_propuesta_resolver`
para que **toda** decisión (también aprobar) exija un motivo no vacío.

Límites: un administrador no puede revisar sus propias frases, toda decisión exige un
motivo, y cada usuario puede tener como máximo 200 frases pendientes. Lo que no está aprobado
tampoco llega al catálogo compartido al publicar.

## Administración del catálogo compartido

La pantalla **Catálogo compartido** (solo administradores) lista todas las frases que recibe el equipo, con
quién las creó, cuándo, y permite editarlas, moverlas de categoría y retirarlas. Editar, mover y retirar
publican una versión nueva de inmediato. Una frase retirada deja un registro (pestaña **Retiradas**) desde
el que el administrador puede restaurarla.

Para activarlo ejecuta UNA vez, en el SQL Editor, `supabase/migrations/202610130006_catalogo_admin.sql`.
Crea las tablas `fraseya_frases_meta` (autor y fechas por frase) y `fraseya_retiradas`, sin acceso directo para
nadie, y funciones que solo ejecuta un administrador activo. **No modifica el catálogo ni su formato**: los
equipos con versiones anteriores de FraseYa siguen sincronizando con normalidad. Sin la migración la pantalla
funciona, pero editar, mover y retirar publican sin guardar el registro (la aplicación lo avisa), y el autor y
las fechas aparecen como «Sin registro».

El autor y las fechas se registran desde esta versión: las frases publicadas antes muestran «Sin registro» hasta
que se editen o se vuelvan a publicar. Un administrador puede cambiar el texto de cualquier frase del catálogo;
la abreviatura no se puede cambiar desde esta pantalla.

## Interacciones de WhatsApp Web

La pantalla **Interacciones** (solo administradores) muestra las conversaciones recientes entre los usuarios
y los clientes. Para activarla:

1. Informe a su equipo y a sus clientes y confirme que la ley de protección de datos de su país lo permite.
2. Ejecute UNA vez en el SQL Editor `supabase/migrations/202610150008_interacciones.sql`.
3. Ejecute `supabase/migrations/202610180011_registro_permanente.sql`: el registro queda siempre activo.
4. Cada usuario necesita la extensión `extension_wsp` actualizada en WhatsApp Web (recárguela en
   `chrome://extensions`).

Se guardan solo mensajes de texto cargados en WhatsApp Web mientras FraseYa está abierta: no es un historial
completo y no incluye imágenes ni audios. Teléfonos, números de tarjeta y claves se ocultan antes de salir del
equipo. Los mensajes se borran a los 90 días. El usuario ve un aviso permanente mientras el registro está activo.
También se registran las conversaciones de los administradores: no use un WhatsApp personal con la app abierta.

## Asistente dentro de WhatsApp Web

Con el asistente activo, la extensión muestra un panel lateral en WhatsApp Web con hasta 3 respuestas cuando
el cliente deja de escribir (3 segundos). La IA usa solo el perfil de empresa y las frases; si no tiene el dato,
lo dice y no propone nada. El usuario revisa y envía.

1. Ejecute `supabase/migrations/202610160009_conocimiento_ia.sql` (precios, preguntas frecuentes, políticas y
   temas vetados en **Perfil de empresa**).
2. Vuelva a desplegar la función: `supabase functions deploy fraseya-ia`. Sin esto, la app usa el modo anterior.
3. Recargue la extensión en `chrome://extensions` (versión 1.1.0) y luego la pestaña de WhatsApp Web.

Límite actual: 5 consultas por minuto y 50 al día por usuario. Cada consulta envía a Gemini los mensajes
recientes del chat (con teléfonos, tarjetas y claves ocultos) y el perfil de empresa.

## Cuentas y solicitudes de cuenta

La pantalla **Cuentas** (solo administradores) lista a las personas del equipo, permite cambiar su rol, suspender
o reactivar su acceso, y atiende las solicitudes que llegan desde «Pedir una cuenta» en el inicio de sesión.

1. Ejecute UNA vez en el SQL Editor `supabase/migrations/202610190012_cuentas.sql`.
2. Despliegue la función: `npx supabase functions deploy fraseya-cuentas --project-ref TU_PROJECT_REF`.
   Es la única pieza que usa la clave de servicio (`SUPABASE_SERVICE_ROLE_KEY`, que Supabase inyecta sola). La app nunca la ve.
3. Pruebe: cree una cuenta de prueba desde **Cuentas → Nueva cuenta** y entre con ella.

Cómo funciona: al crear una cuenta o restablecerla, la función genera una contraseña temporal que se muestra una sola
vez al administrador. La cuenta queda marcada para cambiarla; al entrar, la persona debe crear la suya antes de usar la app.

Seguridad:
- Pedir una cuenta es la única función que puede ejecutar alguien sin sesión (`anon`). Responde igual exista o no el correo,
  acepta una sola solicitud pendiente por correo y se detiene en 200 pendientes. Revise y rechace lo que no reconozca.
- Nadie puede cambiar su propia cuenta desde esta pantalla ni dejar el equipo sin administrador activo.
- La contraseña temporal no se guarda en ninguna tabla; si se pierde, se restablece.

## Corrección de la bandeja de Moderación

Si la bandeja de Moderación sale vacía y abajo dice «Solicitud rechazada; revisa tus datos o la versión del catálogo», ejecute UNA vez en el SQL Editor `supabase/migrations/202612160013_corregir_listar_propuestas.sql`. La función `fraseya_propuestas_listar` fallaba siempre con «column reference "id" is ambiguous» (42702); la migración solo reemplaza esa función y no toca datos ni cuentas.

## Recuperar las frases propias en otro equipo

Ejecute UNA vez en el SQL Editor `supabase/migrations/202612160014_mis_propuestas_con_contenido.sql`. `fraseya_mis_propuestas` pasa a devolver también el título, la abreviatura, el contenido y la categoría, y la aplicación recupera las frases en revisión, con cambios pedidos o rechazadas que el equipo no tenga (otro equipo, reinstalación). No recupera lo aprobado ni lo que la persona eliminó. Las versiones anteriores de la aplicación siguen funcionando.
