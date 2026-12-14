import io, os, shutil, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
_tmp = tempfile.mkdtemp(prefix="rs_pytest_"); os.environ["RESUME_DATA_DIR"] = _tmp
import pytest, pillow_heif
pillow_heif.register_heif_opener()
import app as appmod


def _soffice():
    from pdftools import _soffice as s
    return s()


needs_lo = pytest.mark.skipif(not _soffice(), reason="LibreOffice not installed")


@pytest.fixture(scope="session")
def client():
    c = appmod.app.test_client(); return c


H = {"X-Resume-Client": "1"}


@pytest.fixture()
def api(client):
    class A:
        def get(s, u, **k): return client.get(u, **k)
        def post(s, u, j=None, **k): return client.post(u, json=j, headers=H, **k) if j is not None or "data" not in k else client.post(u, headers=H, **k)
        def put(s, u, j): return client.put(u, json=j, headers=H)
        def delete(s, u): return client.delete(u, headers=H)
        def upload(s, u, name, data, **extra): return client.post(u, data={"file": (io.BytesIO(data), name), **extra}, headers=H, content_type="multipart/form-data")
        raw = client
    return A()


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_tmp, ignore_errors=True)
