import base64
import io
import json
import os
import subprocess
import tempfile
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


def extract_video_frames(
    video_bytes: bytes,
    filename: str,
    max_frames: int = 8,
    interval_seconds: int = 5,
) -> dict:
    with tempfile.TemporaryDirectory() as tmpdir:
        video_path = os.path.join(tmpdir, filename)
        with open(video_path, "wb") as f:
            f.write(video_bytes)

        probe = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", video_path],
            capture_output=True,
            text=True,
        )
        duration = None
        try:
            info = json.loads(probe.stdout)
            duration = float(info["format"].get("duration", 0))
        except Exception:
            pass

        frames_dir = os.path.join(tmpdir, "frames")
        os.makedirs(frames_dir)
        subprocess.run(
            [
                "ffmpeg", "-i", video_path,
                "-vf", f"fps=1/{interval_seconds}",
                "-vframes", str(max_frames),
                "-q:v", "2",
                os.path.join(frames_dir, "frame_%03d.jpg"),
            ],
            capture_output=True,
        )

        frames = []
        for fname in sorted(os.listdir(frames_dir)):
            fpath = os.path.join(frames_dir, fname)
            img = Image.open(fpath)
            img.thumbnail((640, 640), Image.LANCZOS)
            frames.append(image_to_data_url(img))

        return {
            "type": "video",
            "filename": filename,
            "frames": frames,
            "frame_count": len(frames),
            "duration_seconds": duration,
        }
