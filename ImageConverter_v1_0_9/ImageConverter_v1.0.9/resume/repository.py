"""SQLite persistence: resumes, versions, assets, score reports, templates, jobs, export history. All writes are transactional."""
import hashlib, json, os, re, shutil, sqlite3, time, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from . import schemas

DB_VERSION = 1
ID_RE = re.compile(r"^[0-9a-f]{32}$")


def data_dir():
    d = Path(os.environ.get("RESUME_DATA_DIR") or Path(__file__).resolve().parent.parent / "data")
    for s in ("resumes", "resume_uploads", "resume_exports"): (d / s).mkdir(parents=True, exist_ok=True)
    return d


def uploads_dir(): return data_dir() / "resume_uploads"
def exports_dir(): return data_dir() / "resume_exports"
def now(): return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
def new_id(): return uuid.uuid4().hex
def valid_id(x): return bool(x) and bool(ID_RE.match(str(x)))


@contextmanager
def conn():
    c = sqlite3.connect(data_dir() / "resumes" / "resume_studio.db", timeout=15)
    c.row_factory = sqlite3.Row; c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c; c.commit()
    except Exception:
        c.rollback(); raise
    finally: c.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS resumes(id TEXT PRIMARY KEY, title TEXT NOT NULL, candidate_name TEXT DEFAULT '', target_role TEXT DEFAULT '', template_id TEXT DEFAULT 'ats_classic',
  active_version_id INTEGER, last_pages INTEGER, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS resume_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, resume_id TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE, version_number INTEGER NOT NULL,
  content_json TEXT NOT NULL, change_note TEXT DEFAULT '', frozen INTEGER DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS resume_assets(id TEXT PRIMARY KEY, resume_id TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE, asset_type TEXT NOT NULL, original_name TEXT, stored_name TEXT NOT NULL,
  mime_type TEXT, size INTEGER, checksum TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS resume_score_reports(id INTEGER PRIMARY KEY AUTOINCREMENT, resume_id TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE, version_id INTEGER, kind TEXT NOT NULL,
  jd_hash TEXT, model_version TEXT, score REAL, label TEXT, report_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS resume_templates(id TEXT PRIMARY KEY, name TEXT, family TEXT, ats_risk TEXT, enabled INTEGER DEFAULT 1, meta_json TEXT);
CREATE TABLE IF NOT EXISTS resume_jobs(id INTEGER PRIMARY KEY AUTOINCREMENT, resume_id TEXT REFERENCES resumes(id) ON DELETE CASCADE, title TEXT, company TEXT, location TEXT, source_url TEXT, description TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS resume_export_history(id TEXT PRIMARY KEY, resume_id TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE, version_id INTEGER, fmt TEXT NOT NULL, template_id TEXT, page_size TEXT,
  filename TEXT NOT NULL, stored_name TEXT NOT NULL, size INTEGER, pages INTEGER, validation_json TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_ver ON resume_versions(resume_id, version_number);
CREATE INDEX IF NOT EXISTS ix_score ON resume_score_reports(resume_id, kind, id);
"""


def init(templates=()):
    with conn() as c:
        c.executescript(SCHEMA)
        v = c.execute("PRAGMA user_version").fetchone()[0]
        if v < DB_VERSION: c.execute(f"PRAGMA user_version={DB_VERSION}")   # future migrations: add ALTERs keyed on v
        for t in templates:
            c.execute("INSERT OR REPLACE INTO resume_templates(id,name,family,ats_risk,enabled,meta_json) VALUES(?,?,?,?,1,?)", (t["id"], t["name"], t["family"], t["ats"], json.dumps({k: t[k] for k in ("layout", "desc", "use")})))


def _row_meta(content):
    p = content.get("profile", {}); return (p.get("full_name") or "")[:120], (p.get("target_role") or p.get("headline") or "")[:120], content.get("preferences", {}).get("template_id", "ats_classic")


def create_resume(title, content, note="Created"):
    rid = new_id(); name, role, tpl = _row_meta(content); t = now()
    with conn() as c:
        c.execute("INSERT INTO resumes(id,title,candidate_name,target_role,template_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?)", (rid, title[:120], name, role, tpl, t, t))
        vid = c.execute("INSERT INTO resume_versions(resume_id,version_number,content_json,change_note,frozen,created_at) VALUES(?,?,?,?,0,?)", (rid, 1, json.dumps(content), note, t)).lastrowid
        c.execute("UPDATE resumes SET active_version_id=? WHERE id=?", (vid, rid))
    return rid


def get_resume(rid):
    if not valid_id(rid): return None
    with conn() as c:
        r = c.execute("SELECT r.*, v.content_json, v.version_number FROM resumes r JOIN resume_versions v ON v.id=r.active_version_id WHERE r.id=?", (rid,)).fetchone()
    if not r: return None
    d = dict(r); d["content"] = json.loads(d.pop("content_json")); return d


def list_resumes(q="", sort="updated", template=""):
    order = {"updated": "r.updated_at DESC", "name": "LOWER(r.title) ASC", "created": "r.created_at DESC", "template": "r.template_id ASC"}.get(sort, "r.updated_at DESC")
    sql = """SELECT r.id,r.title,r.candidate_name,r.target_role,r.template_id,r.last_pages,r.created_at,r.updated_at,v.version_number,
      (SELECT COUNT(*) FROM resume_versions x WHERE x.resume_id=r.id) AS versions,
      (SELECT score||'|'||COALESCE(label,'') FROM resume_score_reports s WHERE s.resume_id=r.id AND s.kind='readability' ORDER BY s.id DESC LIMIT 1) AS readability,
      (SELECT score||'|'||COALESCE(label,'') FROM resume_score_reports s WHERE s.resume_id=r.id AND s.kind='job_match' ORDER BY s.id DESC LIMIT 1) AS job_match
      FROM resumes r JOIN resume_versions v ON v.id=r.active_version_id WHERE 1=1"""
    args = []
    if q: sql += " AND (LOWER(r.title) LIKE ? OR LOWER(r.candidate_name) LIKE ? OR LOWER(r.target_role) LIKE ?)"; args += [f"%{q.lower()}%"] * 3
    if template: sql += " AND r.template_id=?"; args.append(template)
    with conn() as c: rows = [dict(x) for x in c.execute(sql + " ORDER BY " + order, args)]
    for r in rows:
        for k in ("readability", "job_match"):
            s = r[k]; r[k] = {"score": float(s.split("|")[0]), "label": s.split("|", 1)[1]} if s else None
    return rows


def _new_head(c, rid, content_json, note, t):
    n = c.execute("SELECT COALESCE(MAX(version_number),0)+1 FROM resume_versions WHERE resume_id=?", (rid,)).fetchone()[0]
    vid = c.execute("INSERT INTO resume_versions(resume_id,version_number,content_json,change_note,frozen,created_at) VALUES(?,?,?,?,0,?)", (rid, n, content_json, note, t)).lastrowid
    c.execute("UPDATE resumes SET active_version_id=?,updated_at=? WHERE id=?", (vid, t, rid)); return n


def save_content(rid, content, snapshot=False, note=""):
    name, role, tpl = _row_meta(content); t = now()
    with conn() as c:
        row = c.execute("SELECT active_version_id FROM resumes WHERE id=?", (rid,)).fetchone()
        if not row: return None
        if snapshot:   # freeze the working draft as a named version, then continue editing a fresh draft copy
            c.execute("UPDATE resume_versions SET content_json=?, change_note=?, frozen=1 WHERE id=?", (json.dumps(content), note or "Saved version", row[0]))
            _new_head(c, rid, json.dumps(content), "Working draft", t)
        else:
            c.execute("UPDATE resume_versions SET content_json=? WHERE id=? AND frozen=0", (json.dumps(content), row[0]))
        c.execute("UPDATE resumes SET candidate_name=?,target_role=?,template_id=?,updated_at=? WHERE id=?", (name, role, tpl, t, rid))
    return t


def rename(rid, title):
    with conn() as c: return c.execute("UPDATE resumes SET title=?,updated_at=? WHERE id=?", (title[:120], now(), rid)).rowcount > 0


def set_pages(rid, pages):
    with conn() as c: c.execute("UPDATE resumes SET last_pages=? WHERE id=?", (pages, rid))


def versions(rid):
    with conn() as c:
        head = c.execute("SELECT active_version_id FROM resumes WHERE id=?", (rid,)).fetchone()
        return [dict(r, is_head=(r["id"] == (head[0] if head else None))) for r in c.execute("SELECT id,version_number,change_note,frozen,created_at FROM resume_versions WHERE resume_id=? ORDER BY version_number DESC", (rid,))]


def restore(rid, vid):
    with conn() as c:
        r = c.execute("SELECT content_json,version_number FROM resume_versions WHERE id=? AND resume_id=?", (vid, rid)).fetchone()
        if not r: return None
        h = c.execute("SELECT active_version_id FROM resumes WHERE id=?", (rid,)).fetchone()[0]
        c.execute("UPDATE resume_versions SET frozen=1, change_note=CASE WHEN change_note IN ('','Working draft') THEN 'Auto-saved before restore' ELSE change_note END WHERE id=?", (h,))
        n = _new_head(c, rid, r[0], f"Restored from v{r[1]}", now())
    return n


# ---- assets
def add_asset(rid, kind, original, stored, mime, size, checksum):
    aid = new_id()
    with conn() as c: c.execute("INSERT INTO resume_assets VALUES(?,?,?,?,?,?,?,?,?)", (aid, rid, kind, original[:120], stored, mime, size, checksum, now()))
    return aid


def get_asset(rid, aid):
    with conn() as c: r = c.execute("SELECT * FROM resume_assets WHERE id=? AND resume_id=?", (aid, rid)).fetchone()
    return dict(r) if r else None


def asset_ids_for(rid):
    with conn() as c: return {r[0] for r in c.execute("SELECT id FROM resume_assets WHERE resume_id=?", (rid,))}


def asset_path(rid, stored): return uploads_dir() / rid / stored


def delete_asset(rid, aid):
    a = get_asset(rid, aid)
    if not a: return False
    with conn() as c: c.execute("DELETE FROM resume_assets WHERE id=?", (aid,))
    try: asset_path(rid, a["stored_name"]).unlink()
    except OSError: pass
    return True


def delete_resume(rid):
    with conn() as c:
        ex = [r[0] for r in c.execute("SELECT stored_name FROM resume_export_history WHERE resume_id=?", (rid,))]
        n = c.execute("DELETE FROM resumes WHERE id=?", (rid,)).rowcount
    shutil.rmtree(uploads_dir() / rid, ignore_errors=True)
    for s in ex:
        try: (exports_dir() / s).unlink()
        except OSError: pass
    return n > 0


def duplicate(rid, new_title=None):
    src = get_resume(rid)
    if not src: return None
    nid = new_id(); mapping = {}; t = now()
    with conn() as c:
        c.execute("INSERT INTO resumes(id,title,candidate_name,target_role,template_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?)", (nid, (new_title or src["title"] + " (copy)")[:120], src["candidate_name"], src["target_role"], src["template_id"], t, t))
        for a in c.execute("SELECT * FROM resume_assets WHERE resume_id=?", (rid,)).fetchall():
            na = new_id(); mapping[a["id"]] = na; ns = uuid.uuid4().hex + os.path.splitext(a["stored_name"])[1]
            c.execute("INSERT INTO resume_assets VALUES(?,?,?,?,?,?,?,?,?)", (na, nid, a["asset_type"], a["original_name"], ns, a["mime_type"], a["size"], a["checksum"], t))
            (uploads_dir() / nid).mkdir(parents=True, exist_ok=True)
            try: shutil.copy2(asset_path(rid, a["stored_name"]), uploads_dir() / nid / ns)
            except OSError: pass
        content = schemas.remap_assets(src["content"], mapping)
        vid = c.execute("INSERT INTO resume_versions(resume_id,version_number,content_json,change_note,frozen,created_at) VALUES(?,?,?,?,0,?)", (nid, 1, json.dumps(content), f"Duplicated from {src['title']}", t)).lastrowid
        c.execute("UPDATE resumes SET active_version_id=? WHERE id=?", (vid, nid))
    return nid


# ---- scores / jobs / exports
def add_score(rid, version_id, kind, jd_hash, model_version, score, label, report):
    with conn() as c:
        return c.execute("INSERT INTO resume_score_reports(resume_id,version_id,kind,jd_hash,model_version,score,label,report_json,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                         (rid, version_id, kind, jd_hash, model_version, score, label, json.dumps(report), now())).lastrowid


def latest_score(rid, kind):
    with conn() as c: r = c.execute("SELECT * FROM resume_score_reports WHERE resume_id=? AND kind=? ORDER BY id DESC LIMIT 1", (rid, kind)).fetchone()
    if not r: return None
    d = dict(r); d["report"] = json.loads(d.pop("report_json")); return d


def score_history(rid, kind, limit=20):
    with conn() as c: return [dict(r) for r in c.execute("SELECT id,score,label,model_version,jd_hash,created_at FROM resume_score_reports WHERE resume_id=? AND kind=? ORDER BY id DESC LIMIT ?", (rid, kind, limit))]


def add_job(rid, title, company, location, url, desc):
    with conn() as c: return c.execute("INSERT INTO resume_jobs(resume_id,title,company,location,source_url,description,created_at) VALUES(?,?,?,?,?,?,?)", (rid, title[:120], company[:120], location[:120], url[:500], desc[:20000], now())).lastrowid


def add_export(rid, version_id, fmt, template_id, page_size, filename, stored, size, pages, validation):
    eid = new_id()
    with conn() as c: c.execute("INSERT INTO resume_export_history VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (eid, rid, version_id, fmt, template_id, page_size, filename[:200], stored, size, pages, json.dumps(validation), now()))
    return eid


def get_export(eid):
    if not valid_id(eid): return None
    with conn() as c: r = c.execute("SELECT * FROM resume_export_history WHERE id=?", (eid,)).fetchone()
    return dict(r) if r else None


def export_history(rid, limit=20):
    with conn() as c: return [dict(r) for r in c.execute("SELECT id,fmt,template_id,page_size,filename,size,pages,created_at FROM resume_export_history WHERE resume_id=? ORDER BY created_at DESC LIMIT ?", (rid, limit))]


def active_version_id(rid):
    with conn() as c: r = c.execute("SELECT active_version_id FROM resumes WHERE id=?", (rid,)).fetchone()
    return r[0] if r else None


def purge_all():
    with conn() as c:
        for t in ("resume_export_history", "resume_score_reports", "resume_jobs", "resume_assets", "resume_versions", "resumes"): c.execute(f"DELETE FROM {t}")
    for sub in (uploads_dir(), exports_dir()):
        for p in sub.iterdir(): shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


def integrity():
    with conn() as c: return c.execute("PRAGMA integrity_check").fetchone()[0]
