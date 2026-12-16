"""Genera las imágenes BMP del asistente de instalación a partir de assets/logo.png.

Uso: python scripts/crear_imagenes_instalador.py
Salida: instalador/imagenes/*.bmp (Inno Setup solo acepta BMP para estas imágenes).
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / 'instalador' / 'imagenes'
MARINO = (22, 38, 61)  # se reemplaza por el fondo real del logo en main()
AZUL_TENUE = (184, 196, 214)
VERDANA = Path('C:/Windows/Fonts/verdana.ttf')


def fuente(tam: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(str(VERDANA), tam)
    except OSError:
        return ImageFont.load_default()


def icono(logo: Image.Image) -> Image.Image:
    """Recorta solo el globo con el rayo (sin el texto «FraseYa»)."""
    ancho, alto = logo.size
    caja = (int(ancho * 0.27), int(alto * 0.22), int(ancho * 0.73), int(alto * 0.62))
    return logo.crop(caja)


def lateral(logo: Image.Image, ancho: int, alto: int) -> Image.Image:
    """Imagen grande de las pantallas de bienvenida y final (proporción 164x314)."""
    k = ancho / 164
    img = Image.new('RGB', (ancho, alto), MARINO)
    dib = ImageDraw.Draw(img)
    marca = icono(logo)
    lado = int(ancho * 0.72)
    marca = marca.resize((lado, int(lado * marca.height / marca.width)), Image.LANCZOS)
    img.paste(marca, ((ancho - lado) // 2, int(34 * k)))
    y = int(160 * k)
    for linea in ('Las palabras,', 'a su tiempo.'):
        dib.text((int(16 * k), y), linea, font=fuente(int(15 * k)), fill=(248, 250, 252))
        y += int(22 * k)
    y += int(8 * k)
    for linea in ('Respuestas oficiales', 'a un atajo', 'de distancia.'):
        dib.text((int(16 * k), y), linea, font=fuente(int(10 * k)), fill=AZUL_TENUE)
        y += int(16 * k)
    return img


def pequena(logo: Image.Image, lado: int) -> Image.Image:
    """Logo cuadrado de la esquina superior derecha de las demás pantallas."""
    marca = icono(logo)
    marca = marca.resize((lado, int(lado * marca.height / marca.width)), Image.LANCZOS)
    img = Image.new('RGB', (lado, lado), MARINO)
    img.paste(marca, (0, (lado - marca.height) // 2))
    return img


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    global MARINO
    logo = Image.open(RAIZ / 'assets' / 'logo.png').convert('RGB')
    # Mismo azul que rodea al globo, para que no se vea un recuadro.
    MARINO = logo.getpixel((int(logo.width * 0.27), int(logo.height * 0.4)))
    for ancho, alto in ((164, 314), (192, 367), (246, 471)):
        lateral(logo, ancho, alto).save(SALIDA / f'lateral_{ancho}.bmp')
    for lado in (55, 64, 80, 110):
        pequena(logo, lado).save(SALIDA / f'pequena_{lado}.bmp')
    print('Imágenes generadas en', SALIDA)


if __name__ == '__main__':
    main()
