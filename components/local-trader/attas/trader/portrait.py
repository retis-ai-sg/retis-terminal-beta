"""Owner-generated passive portrait pixels for the confined drawing surface. It needs only Pillow, so Local Trader
ships it too."""
import base64,hashlib,io
from io import BytesIO
import warnings

from PIL import Image, ImageOps


def portrait_content(encoded):
    try:
        raw = base64.b64decode(encoded, validate=True)
        if not raw or len(raw) > 2 * 1024 * 1024:
            raise ValueError('Choose an image smaller than 2 MB.')
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as image:
                if image.format not in ('PNG', 'JPEG', 'WEBP') or image.width * image.height > 16_000_000:
                    raise ValueError('Choose a PNG, JPEG or WebP portrait up to 16 megapixels.')
                image = ImageOps.exif_transpose(image).convert('RGB')
                image.thumbnail((1024, 1024))
                output = BytesIO()
                image.save(output, format='PNG')
                return output.getvalue()
    except (ValueError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError('Choose a valid PNG, JPEG or WebP portrait smaller than 2 MB.') from exc


def svg(content):
    with Image.open(io.BytesIO(content)) as image:
        image=image.convert('RGB');image.thumbnail((64,64));width,height=image.size
        colors={}
        for y in range(height):
            for x in range(width):
                color='#'+''.join(f'{v:02x}' for v in image.getpixel((x,y)))
                colors.setdefault(color,[]).append(f'M{x} {y}h1v1h-1z')
    return f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Trader portrait">'+''.join(
        f'<path fill="{color}" d="{"".join(paths)}"/>' for color,paths in colors.items())+'</svg>'


def preview(value):
    content=portrait_content(value)
    return {'svg':svg(content),'sha256':hashlib.sha256(content).hexdigest()}
