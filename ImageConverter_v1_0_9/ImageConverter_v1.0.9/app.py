import io, os, re, socket, subprocess, sys, threading, webbrowser, zipfile
from flask import Flask, request, jsonify, send_file, render_template, abort
from PIL import Image, ImageOps
import pillow_heif

pillow_heif.register_heif_opener()

VERSION = "1.0.9"
START_PORT = 5010
# Ports used by common/predefined services - always skipped
RESTRICTED = {5037, 5060, 5061, 5353, 5355, 5432, 5500, 5800, 5900, 5985, 5986, 6000}
FORMATS = {
    "jpg": ("JPEG", ".jpg"), "jpeg": ("JPEG", ".jpeg"), "png": ("PNG", ".png"),
    "gif": ("GIF", ".gif"), "webp": ("WEBP", ".webp"), "bmp": ("BMP", ".bmp"),
    "tiff": ("TIFF", ".tiff"), "ico": ("ICO", ".ico"), "heic": ("HEIF", ".heic"),
    "pdf": ("PDF", ".pdf"),
}
NO_ALPHA = {"JPEG", "BMP", "PDF"}

app = Flask(__name__)
app.config["VERSION"] = VERSION
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 ** 3


@app.before_request
def guard():
    # Local-only app: block DNS-rebinding and cross-site POSTs from other web pages.
    if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
        abort(403)
    o = request.headers.get("Origin")
    if request.method == "POST" and o and o.split("://", 1)[-1] != request.host:
        abort(403)


def safe_rel(p, fallback):
    parts = [re.sub(r'[<>:"|?*\x00-\x1f]', "_", x).strip()
             for x in (p or fallback or "file").replace("\\", "/").split("/")]
    parts = [x for x in parts if x and x not in (".", "..")]
    return "/".join(parts) or "file"


def convert(data, key, quality):
    fmt = FORMATS[key][0]
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    alpha = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
    if alpha:
        img = img.convert("RGBA")
        if fmt in NO_ALPHA:
            bg = Image.new("RGB", img.size, "white")
            bg.paste(img, mask=img.split()[3])
            img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")
    kw = {}
    if fmt in ("JPEG", "WEBP", "HEIF"): kw["quality"] = quality
    if fmt in ("JPEG", "PNG"): kw["optimize"] = True
    if fmt == "TIFF": kw["compression"] = "tiff_lzw"
    if fmt == "PDF": kw["resolution"] = 100
    if fmt == "ICO": img.thumbnail((256, 256))
    buf = io.BytesIO()
    img.save(buf, fmt, **kw)
    return buf.getvalue()


@app.get("/convert")
def index():
    return render_template("index.html", version=VERSION, formats=list(FORMATS))


@app.post("/api/convert")
def api_convert():
    key = request.form.get("format", "").lower()
    if key not in FORMATS:
        return jsonify(error="Invalid output format"), 400
    try:
        q = max(1, min(100, int(request.form.get("quality", 90))))
    except ValueError:
        q = 90
    files, paths = request.files.getlist("files"), request.form.getlist("paths")
    if not files:
        return jsonify(error="No files received"), 400
    ext, out, errs, used = FORMATS[key][1], [], [], set()
    for i, f in enumerate(files):
        rel = safe_rel(paths[i] if i < len(paths) else None, f.filename)
        last = rel.rsplit("/", 1)[-1]
        stem = rel.rsplit(".", 1)[0] if "." in last else rel
        name, n = stem + ext, 1
        while name.lower() in used:
            n += 1
            name = f"{stem}_{n}{ext}"
        used.add(name.lower())
        try:
            out.append((name, convert(f.read(), key, q)))
        except Exception as e:
            errs.append(f"{rel}: {e}")
    if not out:
        return jsonify(error="Every file failed", details=errs), 400
    if len(out) == 1 and not errs:
        r = send_file(io.BytesIO(out[0][1]), as_attachment=True,
                      download_name=out[0][0].rsplit("/", 1)[-1])
    else:
        zb = io.BytesIO()
        with zipfile.ZipFile(zb, "w", zipfile.ZIP_DEFLATED) as z:
            for n, b in out: z.writestr(n, b)
            if errs: z.writestr("errors.txt", "\n".join(errs))
        zb.seek(0)
        r = send_file(zb, as_attachment=True, download_name=f"converted_{key}.zip")
    r.headers["X-Converted"], r.headers["X-Failed"] = str(len(out)), str(len(errs))
    return r


PICK = ("import tkinter as tk\nfrom tkinter import filedialog\n"
        "r=tk.Tk();r.withdraw();r.attributes('-topmost',True)\n"
        "print(filedialog.askdirectory(title='Choose output folder') or '',end='')")


@app.post("/api/pick-folder")
def pick_folder():
    try:
        p = subprocess.run([sys.executable, "-c", PICK], capture_output=True, text=True,
                           encoding="utf-8", timeout=300,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if p.returncode != 0:
            raise RuntimeError(p.stderr.strip()[-200:])
        out = p.stdout.strip()
        return jsonify(path=os.path.normpath(out) if out else "")
    except Exception as e:
        return jsonify(error="Folder dialog unavailable. Type the folder path instead. (%s)" % e), 500


@app.post("/api/open-folder")
def open_folder():
    path = (request.get_json(silent=True) or {}).get("path", "")
    if os.path.isdir(path) and hasattr(os, "startfile"):
        os.startfile(path)
        return jsonify(ok=True)
    return jsonify(ok=False)


@app.post("/api/convert-save")
def api_convert_save():
    key = request.form.get("format", "").lower()
    if key not in FORMATS:
        return jsonify(error="Invalid output format"), 400
    try:
        q = max(1, min(100, int(request.form.get("quality", 90))))
    except ValueError:
        q = 90
    dest = (request.form.get("dest") or "").strip().strip('"')
    if not dest or not os.path.isabs(dest):
        return jsonify(error="Output folder must be a full path, e.g. C:\\Users\\you\\Pictures\\Converted"), 400
    try:
        os.makedirs(dest, exist_ok=True)
    except OSError as e:
        return jsonify(error="Cannot use that folder: %s" % e), 400
    root = os.path.realpath(dest)
    keep = request.form.get("keep", "1") == "1"
    files, paths = request.files.getlist("files"), request.form.getlist("paths")
    ext, saved, failed = FORMATS[key][1], [], []
    for i, f in enumerate(files):
        rel = safe_rel(paths[i] if i < len(paths) else None, f.filename)
        if not keep:
            rel = rel.rsplit("/", 1)[-1]
        last = rel.rsplit("/", 1)[-1]
        stem = rel.rsplit(".", 1)[0] if "." in last else rel
        try:
            data = convert(f.read(), key, q)
            target = os.path.realpath(os.path.join(root, *(stem + ext).split("/")))
            if not target.startswith(root + os.sep):
                raise ValueError("path escapes output folder")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            base, e2, n = os.path.splitext(target)[0], ext, 1
            while os.path.exists(target):          # never overwrite
                n += 1
                target = f"{base}_{n}{e2}"
            with open(target, "wb") as fh:
                fh.write(data)
            saved.append(target)
        except Exception as e:
            failed.append(f"{rel}: {e}")
    return jsonify(saved=saved, failed=failed, dest=root)


from pdftools import bp as pdf_bp  # noqa: E402
import moretools  # noqa: E402,F401  (registers image/word/slides/extra PDF tools)
from docs import bp as ed_bp  # noqa: E402
app.register_blueprint(ed_bp)
from officedocs import bp as off_bp  # noqa: E402
app.register_blueprint(off_bp)
from resume_studio import bp as resume_bp  # noqa: E402
app.register_blueprint(resume_bp)
app.register_blueprint(pdf_bp)


def free_port():
    for p in range(START_PORT, START_PORT + 200):
        if p in RESTRICTED: continue
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p)); return p
        except OSError:
            continue
        finally:
            s.close()
    raise RuntimeError("No free port found")


if __name__ == "__main__":
    port = free_port()
    print(f"Image Converter v{VERSION} -> http://127.0.0.1:{port}")
    threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, debug=False)
