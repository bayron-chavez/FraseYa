# FraseYa

Asistente de escritorio para Windows que ayuda a un equipo de atención a responder rápido y de forma consistente. Sirve para escribir textos frecuentes con una abreviatura y para recibir respuestas sugeridas por IA dentro de WhatsApp Web.

**FraseYa nunca envía mensajes por sí sola.** La persona revisa y envía.

## Qué hace

| Función | Descripción |
|---|---|
| Expandir abreviaturas | Escribes la abreviatura, pulsas Tab y aparece el texto completo en cualquier programa. |
| Buscador rápido | `Ctrl+Alt+Espacio` abre el buscador de frases. |
| Variables | Frases con campos como `{nombre}`, `{monto}` o `{fecha}`, con vista previa antes de insertar. |
| Catálogo compartido | Todo el equipo recibe las mismas frases aprobadas. |
| Frases propias | Se guardan en el equipo, con categorías y favoritas. Se pueden importar desde Excel. |
| Asistente IA en WhatsApp Web | Cuando el cliente escribe, un panel lateral propone hasta 3 respuestas editables. |

## Roles

**Usuario**
- Crea frases, que quedan en revisión hasta que un administrador las apruebe.
- Usa el catálogo compartido y el asistente IA.

**Administrador**, además:
- Aprueba, rechaza o pide cambios, siempre con un motivo.
- Administra el catálogo compartido y las categorías.
- Entrena el asistente: preguntas y respuestas, datos de la empresa y reglas de estilo.
- Revisa las conversaciones en **Interacciones**.
- Crea cuentas, aprueba solicitudes y restablece contraseñas en **Cuentas**.

## Requisitos

- Windows 10 u 11 de 64 bits.
- Python 3.12 o posterior.
- Git.
- Google Chrome o Microsoft Edge, para WhatsApp Web.
- Un proyecto de Supabase.
- Una clave de API de Gemini, solo para el asistente IA.

## Instalación en un equipo

1. Descarga el proyecto:

```powershell
git clone -b desarrollo-diego https://github.com/bayron-chavez/fraseya.git
```

2. Entra en la carpeta:

```powershell
cd fraseya
```

3. Crea el entorno:

```powershell
python -m venv .venv
```

4. Instala las dependencias:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

5. Configura la conexión. Pide la URL del proyecto y la clave pública a tu administrador:

```powershell
.\.venv\Scripts\python.exe scripts/configurar_supabase.py
```

6. Abre la aplicación e inicia sesión con tu cuenta:

```powershell
.\.venv\Scripts\python.exe main.py
```

Nunca uses la contraseña de la base de datos ni una clave `secret` o `service_role`.

## Extensión de WhatsApp Web

1. Abre `chrome://extensions` (en Edge, `edge://extensions`).
2. Activa **Modo de desarrollador**.
3. Pulsa **Cargar descomprimida** y elige la carpeta `extension_wsp`.
4. Recarga [WhatsApp Web](https://web.whatsapp.com).
5. En FraseYa, abre **Asistente IA** y activa el interruptor **Asistente activado**. Hay que activarlo cada vez que se abre la aplicación.

Después de cada actualización, recarga la extensión y la pestaña de WhatsApp.

## Configurar Supabase (una sola vez)

1. Crea el proyecto en [supabase.com](https://supabase.com).
2. En **SQL Editor**, ejecuta en orden las migraciones de `supabase/migrations`, de la `001` a la `011`. En un proyecto existente, ejecuta solo las que falten.
3. Crea las cuentas en **Authentication → Users**.
4. En la tabla `fraseya_perfiles`, marca cada cuenta como `activo` y asigna el rol `usuario` o `administrador`.
5. En **Edge Functions → Secrets**, agrega `GEMINI_API_KEY`. Nunca la subas al repositorio.
6. Publica la función de IA, cambiando `TU_PROJECT_REF`:

```powershell
npx supabase login
```

```powershell
npx supabase functions deploy fraseya-ia --project-ref TU_PROJECT_REF
```

El detalle está en [SUPABASE.md](docs/SUPABASE.md) y [PASOS_ACTUALIZACION.md](docs/PASOS_ACTUALIZACION.md).

## Privacidad

- **Las conversaciones se registran siempre.** Mientras FraseYa está abierta, los mensajes de texto visibles en WhatsApp Web se guardan en Supabase, incluidos los de administradores. Se borran a los 90 días.
- Teléfonos, tarjetas y claves se ocultan antes de salir del equipo.
- No uses un WhatsApp personal con la aplicación abierta.
- Informa a tu equipo y a tus clientes, y confirma que la ley de protección de datos lo permite.
- Con el asistente activo, los mensajes recientes del chat y el perfil de empresa se envían a Gemini.

## Límites

- Asistente IA: 5 consultas por minuto y 50 al día por usuario.
- El asistente responde solo con la información entrenada. Si no tiene el dato, no lo inventa.
- Solo lee texto: no procesa imágenes ni audios.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Estructura

| Carpeta | Contenido |
|---|---|
| `src/fraseya` | Código de la aplicación |
| `extension_wsp` | Extensión para WhatsApp Web |
| `supabase` | Migraciones y función de IA |
| `entrenamiento_telsur` | Contenido de entrenamiento de ejemplo |
| `scripts` | Configuración, empaquetado e instalador |
| `tests` | Pruebas |
| `docs` | Manuales |

## Más documentación

[Manual de usuario](docs/MANUAL_USUARIO.md) · [Guía del administrador](docs/GUIA_ADMINISTRADOR.md) · [Instalador de Windows](docs/INSTALACION.md) · [Seguridad](docs/SEGURIDAD.md)
