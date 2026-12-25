import http.client
import io
import json
import threading
import time

import pytest
from PIL import Image

from affiliate import video, web
from affiliate.models import Tahap
from affiliate.store import Folder

from test_alur import SLUG, folder, isi_naskah, siap  # noqa: F401  (fixture bersama)


@pytest.fixture
def minta(folder):  # noqa: F811
    s = web.Server(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def kirim(jalur, isi=None, **header):
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        if isi is not None:
            header = {"X-Token": s.token} | header
            isi = isi if isinstance(isi, bytes) else json.dumps(isi).encode()
        c.request("GET" if isi is None else "POST", jalur, isi, header)
        r = c.getresponse()
        return r.status, r.read()
    yield kirim
    s.shutdown()
    s.server_close()


def test_token_dan_host_wajib(minta):
    assert minta(f"/api/{SLUG}/render", {}, **{"X-Token": "salah"})[0] == 403
    assert minta("/api/data", Host="jahat.example")[0] == 403
    assert minta("/api/data")[0] == 200


def test_unggah_media(minta, folder):  # noqa: F811
    b = io.BytesIO()
    Image.new("RGB", (9, 9)).save(b, "PNG")
    assert minta(f"/media/{SLUG}?nama=baru.png", b.getvalue())[0] == 200
    assert folder.media() == ["a.png", "baru.png"]
    for nama in ("baru.png", "..%2Fx.png", "x.html", ".x.png"):
        assert minta(f"/media/{SLUG}?nama={nama}", b.getvalue())[0] == 400
    assert minta(f"/media/{SLUG}?nama=palsu.png", b"bukan gambar")[0] == 400
    assert sorted(p.name for p in folder.media_dir.iterdir()) == ["a.png", "baru.png"]


def test_file_di_luar_media_tidak_terbuka(minta):
    assert minta(f"/file/{SLUG}/media/..%2Fproduk.json")[0] == 404


def test_video_mendukung_range(siap, minta):  # noqa: F811
    assert minta(f"/file/{SLUG}/video", Range="bytes=1-3") == (206, b"ide")
    assert minta(f"/file/{SLUG}/video") == (200, b"video")


def test_render_galat_sampai_ke_layar(minta, monkeypatch):
    def gagal(*_):
        raise RuntimeError("ffmpeg rusak")
    monkeypatch.setattr(video, "render", gagal)
    assert minta(f"/api/{SLUG}/render", {})[0] == 200
    for _ in range(50):
        t = json.loads(minta("/api/tugas")[1])[SLUG]
        if not t["jalan"]:
            break
        time.sleep(0.02)
    assert t == {"jalan": False, "galat": "ffmpeg rusak"}


def test_setujui_hanya_versi_yang_dilihat(siap, minta):  # noqa: F811
    assert minta(f"/api/{SLUG}/setujui", {"sidik": "versi-lama"})[0] == 400
    assert minta(f"/api/{SLUG}/setujui", {"sidik": siap.status().sidik})[0] == 200
    assert Folder(SLUG).status().tahap == Tahap.DISETUJUI
    assert minta(f"/api/{SLUG}/diunggah", {"url": "javascript:x"})[0] == 400
    assert minta(f"/api/{SLUG}/diunggah", {"url": "https://x.id/1"})[0] == 200


def test_naskah_bermasalah_tersimpan_tapi_tidak_dirender(minta):
    assert minta(f"/api/{SLUG}/naskah", isi_naskah(caption="Rak terbaik"))[0] == 200
    d = json.loads(minta("/api/data")[1])["produk"][0]
    assert "terbaik" in d["masalah"][0]
    assert minta(f"/api/{SLUG}/render", {})[0] == 400
