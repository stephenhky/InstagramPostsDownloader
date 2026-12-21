import os
import re
import json
import urllib.parse
import requests
import logging

from PIL import Image, ImageOps, UnidentifiedImageError

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:  # HEIC/HEIF support is optional at runtime
    pillow_heif = None

logger = logging.getLogger(__name__)

JPEG_EXT = ".jpeg"
JPEG_QUALITY = 95
VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".webm")


def convert_image_to_jpeg(filepath: str) -> str:
    """Ensures a downloaded image is stored as a real JPEG with a .jpeg extension.

    Detection is based on file content (not the extension), so WebP/PNG/HEIC/AVIF
    files are re-encoded to JPEG, while files that are already JPEG are only renamed
    (no re-encoding, no quality loss). Videos and files Pillow cannot identify are
    left untouched. Returns the final file path.
    """
    base, ext = os.path.splitext(filepath)
    if ext.lower() in VIDEO_EXTS:
        return filepath

    target = f"{base}{JPEG_EXT}"
    tmp = f"{target}.part"
    try:
        with Image.open(filepath) as img:
            fmt = (img.format or "").upper()
            if fmt == "JPEG":
                if filepath != target:
                    os.replace(filepath, target)
                return target

            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                rgb = Image.new("RGB", rgba.size, (255, 255, 255))
                rgb.paste(rgba, mask=rgba.getchannel("A"))
            else:
                rgb = img.convert("RGB")

            save_kwargs = {"quality": JPEG_QUALITY}
            icc = img.info.get("icc_profile")
            if icc:
                save_kwargs["icc_profile"] = icc
            rgb.save(tmp, "JPEG", **save_kwargs)
    except (UnidentifiedImageError, OSError) as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        logger.warning(f"Not converting {filepath} to JPEG: {e}")
        return filepath

    os.replace(tmp, target)
    if filepath != target and os.path.exists(filepath):
        os.remove(filepath)
    logger.info(f"Converted {fmt or 'image'} to JPEG: {target}")
    return target


def download_file(
    url: str,
    filepath: str,
    referer: str = 'https://www.instagram.com/',
    convert_to_jpeg: bool = True,
) -> str:
    """Downloads a media file from a CDN URL using requests.

    When ``convert_to_jpeg`` is True, images are normalised to JPEG (see
    ``convert_image_to_jpeg()``); otherwise the original bytes are kept as-is.
    Returns the final path on disk, which may differ from ``filepath`` if the
    extension changed.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": referer
    }
    logger.info(f"Downloading file from: {url[:80]}...")
    logger.debug(f"Saving to: {filepath}")
    r = requests.get(url, headers=headers, stream=True, timeout=30)
    r.raise_for_status()
    with open(filepath, "wb") as f:
        for chunk in r.iter_content(chunk_size=8192):
            f.write(chunk)
    logger.info(f"Saved file: {filepath}")
    if not convert_to_jpeg:
        return filepath
    return convert_image_to_jpeg(filepath)

def extract_url_digits(url: str) -> str:
    """Extracts the numerical digits segment of the filename from a CDN URL."""
    try:
        parsed = urllib.parse.urlparse(url)
        filename = os.path.basename(parsed.path)
        base, _ = os.path.splitext(filename)
        digits = re.findall(r'\d+', base)
        if digits:
            return "_".join(digits)
    except Exception:
        pass
    return ""

def is_cdn_media_url(url: str) -> bool:
    """Returns True if the URL points to a Meta CDN media asset."""
    if not url:
        return False
    if "static.cdninstagram.com" in url or "/rsrc.php" in url:
        return False
    return any(d in url for d in (
        "scontent", "cdninstagram", "fbcdn.net", "fbsbx.com",
    ))

def deduplicate_by_cdn_path(urls: list[str]) -> list[str]:
    """Deduplicate URLs by their CDN path."""
    seen_paths: set[str] = set()
    deduped: list[str] = []
    for url in urls:
        path = urllib.parse.urlparse(url).path
        if path not in seen_paths:
            seen_paths.add(path)
            deduped.append(url)
        else:
            logger.info(f"Deduplicated: {url[:80]}...")
    return deduped

def build_filename(
    url: str,
    post_id: str,
    index: int,
    suffix: str = None,
    is_video: bool = False,
    convert_to_jpeg: bool = True,
) -> str:
    """Builds a deterministic filename for the downloaded asset."""
    parsed = urllib.parse.urlparse(url)
    original_name = os.path.basename(parsed.path)
    base, ext = os.path.splitext(original_name)
    
    if not ext:
        if ".mp4" in url.lower() or is_video:
            ext = ".mp4"
        else:
            ext = JPEG_EXT if convert_to_jpeg else ".jpg"
    elif convert_to_jpeg and ext.lower() not in VIDEO_EXTS and not is_video:
        ext = JPEG_EXT

    digits = re.findall(r'\d+', base)
    base = "_".join(digits) if digits else f"{post_id}_{index}"

    if suffix:
        clean_suffix = re.sub(r'[\\/*?:"<>|]', "", suffix)
        base = f"{base}{clean_suffix}"

    return f"{base}{ext}"

def write_metadata(download_dir: str, metadata: dict) -> str:
    """Writes metadata dictionary to a JSON file."""
    metadata_file = os.path.join(download_dir, "metadata.json")
    with open(metadata_file, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=4, ensure_ascii=False)
    return metadata_file
