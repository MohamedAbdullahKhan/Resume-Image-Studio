"""Upload validation, safe paths, URL validation, ZIP safety, cleanup."""
import os, re, time, zipfile, io
from pathlib import Path
from urllib.parse import urlparse


class UploadError(ValueError):
    pass


EXT_KIND = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp", ".heic": "heic", ".heif": "heic", ".pdf": "pdf", ".docx": "docx", ".txt": "txt"}
IMG_KINDS = {"jpeg", "png", "webp", "heic"}
MAX_IMG, MAX_DOC = 8 * 1024 * 1024, 10 * 1024 * 1024


def sniff(data):
    h = data[:16]
    if h.startswith(b"\xff\xd8\xff"): return "jpeg"
    if h.startswith(b"\x89PNG\r\n\x1a\n"): return "png"
    if h[:4] == b"RIFF" and data[8:12] == b"WEBP": return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heim", b"heis", b"hevc", b"hevx"): return "heic"
    if h.startswith(b"%PDF"): return "pdf"
    if h.startswith(b"PK\x03\x04"): return "zip"
    return None


def zip_check(data, need="word/document.xml"):
    """Reject zip bombs / traversal names before any parser sees the file."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data)); infos = z.infolist()
    except zipfile.BadZipFile:
        raise UploadError("Corrupt or unreadable document")
    if len(infos) > 3000: raise UploadError("Document has too many parts")
    total = 0
    for i in infos:
        n = i.filename
        if n.startswith(("/", "\\")) or ".." in n.replace("\\", "/").split("/") or ":" in n.split("/")[0]: raise UploadError("Unsafe document structure")
        total += i.file_size
        if i.file_size > 1_000_000 and i.compress_size and i.file_size / i.compress_size > 200: raise UploadError("Suspicious compression ratio")
    if total > 150 * 1024 * 1024: raise UploadError("Document expands to an unsafe size")
    if need and need not in z.namelist(): raise UploadError("Not a valid Word document")


def check_upload(filename, data, allowed):
    kind = EXT_KIND.get(os.path.splitext(filename or "")[1].lower())
    if kind is None or kind not in allowed: raise UploadError("This file type is not allowed here")
    if not data: raise UploadError("The file is empty")
    limit = MAX_IMG if kind in IMG_KINDS else MAX_DOC
    if len(data) > limit: raise UploadError(f"File too large (maximum {limit // 1048576} MB)")
    sig = sniff(data)
    if kind == "docx":
        if sig != "zip": raise UploadError("File content does not match its extension")
        zip_check(data)
    elif kind == "txt":
        if b"\x00" in data[:8192]: raise UploadError("File content does not match its extension")
    elif sig != kind:
        raise UploadError("File content does not match its extension")
    return kind


def valid_url(u, maxlen=2000):
    u = (u or "").strip()
    if not u or len(u) > maxlen or re.search(r"[\s<>\"'`\x00-\x1f]", u): return ""
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.netloc or "." not in p.netloc.split("@")[-1].split(":")[0]: return ""
    return u


def norm_url(u, maxlen=2000):
    """Accept what people really type ('github.com/me', 'www.site.com') by adding https://; still rejects javascript:, mailto:, spaces, bad hosts."""
    u = (u or "").strip()
    if not u: return ""
    if u.startswith("//"): u = "https:" + u
    elif not re.match(r"^[a-z][a-z0-9+.\-]*:", u, re.I): u = "https://" + u
    return valid_url(u, maxlen)


def safe_join(base, *parts):
    b = Path(base).resolve(); p = (b / Path(*parts)).resolve()
    if b != p and b not in p.parents: raise UploadError("Unsafe path")
    return p


def display_name(name):
    return re.sub(r"[^\w .()\-]", "_", os.path.basename(name or "file"))[:120] or "file"


def cleanup_old(folder, max_age_s):
    n = 0
    f = Path(folder)
    if not f.exists(): return 0
    for p in f.iterdir():
        try:
            if time.time() - p.stat().st_mtime > max_age_s:
                if p.is_dir():
                    import shutil; shutil.rmtree(p, ignore_errors=True)
                else: p.unlink()
                n += 1
        except OSError: pass
    return n
