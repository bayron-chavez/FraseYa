"""Arma «telsur.json» (entrenamiento completo) a partir de lo publicado en telsur.cl el 13-12-2026.

Uso: python entrenamiento_telsur/armar.py
"""
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / 'src'))
from fraseya.aplicacion.empresa_ia import CAMPOS  # noqa: E402
from fraseya.aplicacion.entrenamiento import escribir_pares, leer_pares  # noqa: E402

nombre = 'Telsur'

servicios = '''Telsur (grupo Gtd), casa matriz en Valdivia. Servicios para el hogar:
- Internet fibra óptica: 600, 800 y 940 Mbps con Wi-Fi 6; Fibra Pro 800, 940 y 2000 con Wi-Fi 7 (router eero).
- Televisión: Gtd TV Nacional (88 canales) y Full Max (149 canales con HBO), Box Gtd TV 4K, canales premium, planes temáticos y apps de streaming.
- Paquetes de internet con Gtd TV, HBO Max, TNT Sports, Microsoft 365 con Copilot o cámara de seguridad.
- Telefonía móvil 5G (voz y datos, solo datos o solo voz), roaming y portabilidad.
- Telefonía fija.
Todos los servicios de hogar son de uso residencial y sujetos a factibilidad técnica en la dirección.
Fibra Pro 2000: factibilidad en Los Ángeles, Concepción, San Pedro, Temuco, Valdivia, Osorno, Puerto Montt, Puerto Varas, Castro y Coyhaique.
Regiones con servicio: O'Higgins, Maule, Ñuble, Biobío, La Araucanía, Los Ríos, Los Lagos y Aysén.
Equipos de fibra en comodato: ONT con Wi-Fi (hasta 64 dispositivos); en Fibra Pro, ONT más router eero 7 (hasta 120 dispositivos, hasta 190 m²).'''

precios = '''Valores mensuales con IVA. «A / B» = precio los primeros 12 meses / precio después.
INTERNET WI-FI 6: Fibra 600 $13.990/$23.990 · 800 $17.990/$25.990 · 940 $18.990/$29.990 · 940+Cámara $23.990/$32.990.
INTERNET PRO WI-FI 7: Pro 800 $22.990/$30.990 · Pro 940 $23.990/$34.990 · Pro 2000 $34.990/$44.990.
INTERNET+TV NACIONAL: 600 $23.480/$30.980 · 800 $27.480/$32.980 · 940 $28.480/$36.980.
INTERNET+TV FULL MAX: 600 $36.490/$43.990 · 800 $40.490/$45.990 · 940 $41.490/$49.990.
INTERNET+HBO MAX (meses 1-6 / 7-12 / desde 13): 600 $21.580/$23.580/$33.580 · 800 $25.580/$27.580/$35.580 · 940 $26.580/$28.580/$39.580.
INTERNET+TNT SPORTS (meses 1-6 / 7-12 / desde 13): 600 $20.980/$28.480/$38.480 · 800 $24.980/$32.480/$40.480 · 940 $25.980/$33.480/$44.480.
INTERNET+COPILOT (M365 Personal): 600 $21.980/$32.480 · 800 $25.980/$34.480 · 940 $26.980/$38.480.
GTD TV SOLA (confirmar vigencia): Nacional $4.990/$6.990 · Full Max $19.990/$21.990.
BOX GTD TV 4K: $59.990 con Webpay, o 6 cuotas de $9.990 en la boleta.
PREMIUM al mes: TNT Sports $6.990 por 6 meses, luego $14.490 · HBO Pack $7.590 por 6 meses, luego $9.590 · ESPN $11.490 · El Trece $2.490 · NHK $9.490 · Globo $7.648.
TEMÁTICOS (TV tradicional): HD $4.000 · Variedades $6.990 · Noticias $1.990 · Niños $1.990 · Diversión $6.990 · Cine $5.990 · Deporte $6.990.
MÓVIL voz y datos: 70 GB $6.990 · 200 GB $11.990 · 300 GB $14.990. Solo datos: 70 GB $4.990 · 200 GB $9.990 · 300 GB $12.990. Solo voz: $4.000.
Bolsas 7 días: 100 GB $4.290 · 1.000 minutos $3.290. Roaming 100 GB: 1 día $11.490 · 3 días $34.470.
TELEFONÍA FIJA: Libre Ilimitado $11.990 (confirmar vigencia) · Libre 100 números $19.000.
Cambio de titular: $1.803 por única vez.
Instalación: el valor se confirma al contratar.'''

horarios = '''Call center 600 800 4000 y reclamos 105: las 24 horas. WhatsApp de venta y soporte: +56 9 6761 7901.
Oficinas lunes a viernes 9:00 a 13:00: Talca, Chillán, Concepción, Villarrica, Temuco, Valdivia, Osorno, Puerto Varas y Puerto Montt.
Castro, Ancud, Quellón, Coyhaique y Puerto Aysén: lunes a viernes 9:00 a 14:00 y 15:30 a 18:00; sábado 10:30 a 12:00.
Instalación de internet: hasta 48 horas hábiles desde la confirmación, según factibilidad y cupos por comuna.'''

politicas = '''VELOCIDAD: la máxima no está garantizada; la promedio garantizada es 60 Mbps y se mide por cable directo a la ONT con la app VMG (vmgchile.cl). IP dinámica.
INTERRUPCIONES: si el corte supera 6 horas en un día o 12 horas al mes, se descuenta un día de tarifa por cada 24 horas o fracción superior a 6 horas. Si supera 48 horas en un mes sin fuerza mayor, se indemniza con el triple de la tarifa diaria.
PRECIOS: con IVA, reajustables por IPC. Ofertas de internet para nuevas contrataciones hasta el 31 de diciembre de 2026.
CÁMARA (plan 940+Cámara): EZVIZ interior o exterior, del cliente desde el inicio, en 12 cuotas con 100% de descuento mientras mantenga el plan; si cambia o da de baja, paga las cuotas restantes sin descuento.
MICROSOFT 365: licencia de 12 meses con renovación automática; si cancela antes, paga las cuotas restantes.
BOX GTD TV: garantía legal de 6 meses por fallas (no cubre mal uso); requiere ser cliente Gtd.
GTD TV: solo dentro de Chile; hasta 5 dispositivos y 3 a la vez; repetición de hasta 4 días.
CANALES PREMIUM: para no renovar, pedir la baja a más tardar el último día hábil del mes.
MÓVIL: al agotar la cuota de datos la velocidad baja a máximo 64 kbps.
ROAMING: más de 80 países. Argentina y Brasil con precio local (uso razonable: menos de 90 días seguidos o 120 discontinuos al año).
PORTABILIDAD: ser dueño del número, sin deudas y sin otra portabilidad en 60 días.
PAGO AUTOMÁTICO (PAC o PAT): sin costo; evita intereses, reposición y suspensión por atraso.'''

procedimientos = '''CONTRATAR: elegir plan, dar dirección y datos, verificar factibilidad, agendar instalación; llega un correo con la activación.
BAJA, CAMBIO DE DOMICILIO, CAMBIO DE PLAN, CORTE Y REPOSICIÓN: derivar al 600 800 4000 o WhatsApp +56 9 6761 7901; no explicar plazos ni costos.
CAMBIO DE TITULAR: solo lo pide el titular (si falleció, cónyuge o hijo con certificados). Formulario de traspaso firmado y cédulas de ambos por ambos lados. Se envía por WhatsApp con el texto «Traspaso-Titular» o en oficina.
INTERNET LENTO: 1) revisar equipos y aplicaciones conectados; 2) probar por cable al puerto 1 y medir en velocidad.telsur.cl; 3) sin cable, acercarse al módem; 4) apagar routers propios y probar directo; 5) si sigue, llamar al 107 (fijo) o 600 800 4000 (celular).
SIN INTERNET: revisar luces y cables, reiniciar ONT y router; si sigue, reclamo técnico en Sucursal Virtual o 105.
WI-FI (eero): el nombre y la clave se cambian en la app eero, Configuración. Equipo que solo usa 2,4 GHz: Configuración, Resolución de problemas. Tras un corte de luz reconecta solo.
TV PIXELADA: ver si es en uno o en todos los decodificadores; revisar el cable de red en ambos extremos.
GTD TV: llega un correo con las claves; descargar la app Gtd TV o usar gtdtv.gtd.cl. Tras contratar un premium, esperar 30 minutos o volver a iniciar sesión.
HBO MAX: en la app o web de HBO Max, elegir «Telsur» e ingresar con la Sucursal Virtual.
NO PUEDO LLAMAR: revisar el número (código de área más 2); si no hay minutos, contratar bolsa o recargar; si sigue, 600 950 5000.
ROBO O PÉRDIDA DEL CELULAR: bloquear llamando al 800 100 170.
FIJO: desvío de llamadas *72 activa y *73 desactiva; correo de voz *101.
PAC/PAT: en su banco, «pagos automáticos», empresa Gtd y número de cliente.
BOLETA Y RECLAMOS: sucursalvirtual.telsur.cl; reclamos en el 105 o telsur.cl/reclamos-telsur.'''

prohibido = '''No pedir ni aceptar contraseñas, claves bancarias ni datos de tarjetas.
No prometer fechas de instalación o de solución, descuentos, devoluciones ni compensaciones para un caso concreto.
No informar deudas ni datos de una cuenta; derivar a la Sucursal Virtual o al 600 800 4000.
No opinar sobre otras compañías.
No dar precios ni condiciones que no estén en esta información.'''

# Preguntas: las ya preparadas más las de productos que faltaban.
pares = []
for archivo in ('preguntas.txt', 'planes_moviles.txt'):
    pares += leer_pares((AQUI / archivo).read_text(encoding='utf-8'))[0]
pares += [
    ('¿Qué incluye el plan Gtd TV Full Max?', '149 canales, 8 señales HBO y la app HBO Max (5 perfiles, 2 pantallas). Permite 5 dispositivos y 3 a la vez.'),
    ('¿Qué incluye el plan Gtd TV Nacional?', '88 canales, en hasta 5 dispositivos y 3 a la vez, con pausa en vivo y repetición de hasta 4 días.'),
    ('¿Tienen internet con HBO Max?', 'Sí. Fibra 600 con HBO Max: $21.580 los primeros 6 meses, $23.580 del mes 7 al 12 y luego $33.580.'),
    ('¿Tienen internet con TNT Sports para ver fútbol?', 'Sí. Fibra 600 con TNT Sports: $20.980 los primeros 6 meses, $28.480 del mes 7 al 12 y luego $38.480.'),
    ('¿Tienen internet con Microsoft 365 o Copilot?', 'Sí. Fibra 600 con Microsoft 365 Personal y Copilot: $21.980 al mes por 12 meses, luego $32.480.'),
    ('¿Qué es el Box Gtd TV?', 'Un reproductor Android TV 4K para convertir su televisor en Smart TV. Cuesta $59.990 o 6 cuotas de $9.990 en la boleta.'),
    ('¿Cuánto cuesta el roaming?', 'Bolsa de 100 GB: 1 día $11.490 o 3 días $34.470. Se contrata al 600 800 4000 o marcando 103. En Argentina y Brasil rige precio local.'),
    ('Me robaron el celular, ¿cómo lo bloqueo?', 'Llame de inmediato al 800 100 170 para bloquearlo.'),
    ('Se cortó el servicio muchas horas, ¿me descuentan?', 'Si el corte supera 6 horas en un día o 12 en el mes, corresponde descuento. Ingrese su reclamo al 105 para revisar su caso.'),
    ('¿Hay plazo mínimo, multa o cómo doy de baja?', 'Para darle la información exacta de su contrato, comuníquese al 600 800 4000 o al WhatsApp +56 9 6761 7901.'),
    ('Me cambio de casa, ¿qué hago?', 'Escríbanos al WhatsApp +56 9 6761 7901 o llame al 600 800 4000 con su nueva dirección para revisar factibilidad.'),
]
unicos = {p.casefold(): (p, r) for p, r in pares}

perfil = {'nombre': nombre, 'servicios': servicios, 'precios': precios, 'horarios': horarios, 'politicas': politicas,
          'procedimientos': procedimientos, 'prohibido': prohibido, 'preguntas': escribir_pares(list(unicos.values()))}

if __name__ == '__main__':
    excedidos = {k: (len(v), CAMPOS[k]) for k, v in perfil.items() if len(v) > CAMPOS[k]}
    print({k: f'{len(v)}/{CAMPOS[k]}' for k, v in perfil.items()}, 'preguntas:', len(unicos))
    if excedidos:
        raise SystemExit(f'Superan el máximo: {excedidos}')
    (AQUI / 'telsur.json').write_text(json.dumps(perfil, ensure_ascii=False, indent=1), encoding='utf-8')
