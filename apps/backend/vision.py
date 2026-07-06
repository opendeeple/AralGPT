import base64
import io
from PIL import Image


def image_to_data_url(img: Image.Image, fmt: str = "JPEG") -> str:
    buf = io.BytesIO()
    if img.mode in ("RGBA", "P", "LA"):
        img = img.convert("RGB")
    img.save(buf, format=fmt, quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode()
    mime = "image/jpeg" if fmt == "JPEG" else "image/png"
    return f"data:{mime};base64,{b64}"


def process_image(file_bytes: bytes, filename: str) -> dict:
    img = Image.open(io.BytesIO(file_bytes))
    max_dim = 1280
    if max(img.size) > max_dim:
        img.thumbnail((max_dim, max_dim), Image.LANCZOS)
    w, h = img.size
    return {
        "type": "image",
        "filename": filename,
        "data_url": image_to_data_url(img),
        "width": w,
        "height": h,
    }
