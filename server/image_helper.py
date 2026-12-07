import base64
import io
import os
import threading
import uuid
from PIL import Image, ImageOps

_cutout_lock = threading.Lock()
_cutout_session = None
_CUTOUT_MODEL = os.getenv("CUTOUT_MODEL", "u2net")
_CUTOUT_MAX_SIZE = int(os.getenv("CUTOUT_MAX_PIXELS", "1500"))


def process_and_save_image(file_storage, upload_dir, max_size=(1024, 1024), quality=85):
    """
    Normalizes orientation, resizes, saves to disk as JPEG, and returns the saved filename.
    """
    os.makedirs(upload_dir, exist_ok=True)

    img = Image.open(file_storage.stream)
    # Fix phone orientation tags (EXIF)
    img = ImageOps.exif_transpose(img)

    # Convert RGBA/P (screenshots/PNGs) to RGB for clean JPEG saving
    if img.mode in ("RGBA", "P", "LA"):
        background = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        background.paste(img, mask=img.split()[-1])
        img = background
    elif img.mode != "RGB":
        img = img.convert("RGB")

    # Shrink proportionally if larger than max_size
    img.thumbnail(max_size, Image.Resampling.LANCZOS)

    filename = f"{uuid.uuid4().hex}.jpg"
    save_path = os.path.join(upload_dir, filename)
    img.save(save_path, format="JPEG", quality=quality, optimize=True)

    return filename, save_path


def image_to_base64_url(file_storage, max_size=(1024, 1024), quality=82):
    """
    Prepares an uploaded shopping screenshot in memory and returns a data:image/jpeg;base64 URL
    for the ILMU Vision API without cluttering disk storage.
    """
    img = Image.open(file_storage.stream)
    img = ImageOps.exif_transpose(img)

    if img.mode != "RGB":
        img = img.convert("RGB")

    img.thumbnail(max_size, Image.Resampling.LANCZOS)

    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=quality, optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return f"data:image/jpeg;base64,{encoded}"


def trim_to_content(image, padding_ratio=0.03):
    """Crop a transparent image to the bounding box of its visible pixels."""
    alpha = image.getchannel("A")
    bbox = alpha.getbbox()
    if not bbox:
        return image
    left, upper, right, lower = bbox
    padding_x = max(1, round((right - left) * padding_ratio))
    padding_y = max(1, round((lower - upper) * padding_ratio))
    return image.crop((
        max(0, left - padding_x),
        max(0, upper - padding_y),
        min(image.width, right + padding_x),
        min(image.height, lower + padding_y),
    ))


def create_background_cutout(source_path, output_path):
    """Create a cached, transparent foreground cutout using a local ONNX model."""
    global _cutout_session

    try:
        from rembg import new_session, remove
    except ImportError as error:
        raise RuntimeError(
            "Local image cutouts require the rembg[cpu] dependency. Install server requirements and restart."
        ) from error

    model_cache = os.path.join(os.path.dirname(os.path.dirname(output_path)), "cutout-models")
    os.environ.setdefault("U2NET_HOME", model_cache)
    use_matting = os.getenv("CUTOUT_ALPHA_MATTING", "false").lower() == "true"

    with _cutout_lock:
        if _cutout_session is None:
            _cutout_session = new_session(_CUTOUT_MODEL)
        with open(source_path, "rb") as source_file:
            cutout_bytes = remove(
                source_file.read(),
                session=_cutout_session,
                alpha_matting=use_matting,
                alpha_matting_foreground_threshold=240,
                alpha_matting_background_threshold=15,
                alpha_matting_erode_size=8,
            )

        with Image.open(io.BytesIO(cutout_bytes)) as cutout:
            cutout = cutout.convert("RGBA")
            cutout.thumbnail((_CUTOUT_MAX_SIZE, _CUTOUT_MAX_SIZE), Image.Resampling.LANCZOS)
            cutout = trim_to_content(cutout)
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            cutout.save(output_path, format="PNG", optimize=True)

    return output_path