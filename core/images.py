"""Есептің суреті: тексеру, бұру, кішірейту және JPEG-ке қайта сақтау.

Қайта сақтау файлдағы артық деректерді (EXIF, оның ішінде телефонның GPS орнын) өшіреді,
ал 1600 пикселге дейін кішірейту ЖИ-ге жіберуді және оқушы телефонында ашылуды жылдамдатады.
"""

import uuid
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_SIDE = 1600
JPEG_QUALITY = 85
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "BMP"}
# Тым үлкен (бүлінген немесе әдейі жасалған) суреттен қорғаныс: 40 мегапиксельден үлкені қабылданбайды
MAX_PIXELS = 40_000_000


class ImageError(ValueError):
    """Мұғалімге көрсетілетін түсінікті қате."""


def max_bytes():
    return settings.CARD_IMAGE_MAX_MB * 1024 * 1024


def prepare(uploaded):
    """Жүктелген файлды тексеріп, дайын JPEG қайтарады (ContentFile, аты кездейсоқ)."""
    if uploaded.size > max_bytes():
        raise ImageError(f"Сурет тым үлкен: ең көбі {settings.CARD_IMAGE_MAX_MB} МБ.")
    try:
        uploaded.seek(0)
        image = Image.open(uploaded)
        if image.format not in ALLOWED_FORMATS:
            raise ImageError("Тек JPG, PNG немесе WEBP суретін жүктеңіз.")
        if image.width * image.height > MAX_PIXELS:
            raise ImageError("Суреттің өлшемі тым үлкен. Кішірек сурет жүктеңіз.")
        image.load()
    except ImageError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageError("Файл сурет емес немесе бүлінген. Басқа сурет таңдаңыз.") from exc

    image = ImageOps.exif_transpose(image)  # телефонмен түсірілген сурет дұрыс бағытта тұрсын
    if image.mode in ("RGBA", "LA", "P"):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        image = background
    elif image.mode != "RGB":
        image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)

    buffer = BytesIO()
    image.save(buffer, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return ContentFile(buffer.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def read_bytes(field_file):
    """Карточкадағы суреттің байттары (ЖИ-ге жіберу үшін); файл жоқ болса — None."""
    if not field_file:
        return None
    try:
        with field_file.open("rb") as f:
            return f.read()
    except OSError:
        return None


def delete_if_unused(name, model):
    """Файлды басқа карточка қолданбаса ғана өшіреді."""
    if name and not model.objects.filter(image=name).exists():
        model._meta.get_field("image").storage.delete(name)
