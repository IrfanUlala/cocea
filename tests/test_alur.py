import json
import shutil
from types import SimpleNamespace

import pytest
from PIL import Image

from affiliate import cli, naskah_ai, video
from affiliate.models import Naskah, Tahap, periksa_naskah
from affiliate.store import Folder, Galat

SLUG = "rak-bumbu"


def isi_naskah(**ubah):
    n = {
        "adegan": [
            {"narasi": "Botol bumbu di dapur sering berantakan dan susah dicari waktu masak?",
             "teks_layar": "Bumbu berantakan?", "media": "a.png"},
            {"narasi": "Rak putar ini punya dua tingkat, jadi botol bisa disusun rapi.",
             "teks_layar": "Dua tingkat", "media": "a.png"},
            {"narasi": "Kalau cocok dengan dapurmu, cek detailnya di link ya.",
             "teks_layar": "Cek link", "media": "a.png"},
        ],
        "caption": "Rapikan bumbu dapur.", "hashtag": ["#dapur", "#rumah", "#rakbumbu"],
    }
    return n | ubah


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("AFFILIATE_ROOT", str(tmp_path))
    assert cli.main(["baru", SLUG, "--nama", "Rak", "--link", "https://s.shopee.co.id/abc",
                     "--fakta", "dua tingkat", "--sumber-media", "rekaman sendiri"]) == 0
    f = Folder(SLUG)
    Image.new("RGB", (400, 300), "orange").save(f.media_dir / "a.png")
    f.naskah_json.write_text(json.dumps(isi_naskah()))
    return f


@pytest.fixture
def siap(folder, monkeypatch):
    def palsu(naskah, media_dir, keluar):
        keluar.parent.mkdir(exist_ok=True)
        keluar.write_bytes(b"video")
        return 1.0
    monkeypatch.setattr(video, "render", palsu)
    assert cli.main(["render", SLUG]) == 0
    return folder


def jawab(monkeypatch, teks):
    monkeypatch.setattr("sys.stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda _: teks)


@pytest.mark.parametrize("teks", [
    "Saya sudah coba dan suka", "Ini rak terbaik", "Awet 100% lho", "Cuma Rp25.000", "Hanya 25 ribu"])
def test_klaim_berisiko_ditolak(teks):
    assert periksa_naskah(Naskah(**isi_naskah(caption=teks)), ["a.png"])


def test_naskah_wajar_lolos_dan_media_hilang_ditolak():
    n = Naskah(**isi_naskah())
    assert periksa_naskah(n, ["a.png"]) == []
    assert len(periksa_naskah(n, [])) == 3


def test_slug_tidak_bisa_keluar_folder(folder):
    with pytest.raises(Galat):
        Folder("../x")


def test_agent_tidak_bisa_menyetujui(siap, monkeypatch):
    monkeypatch.setattr("sys.stdin", SimpleNamespace(isatty=lambda: False))
    assert cli.main(["setujui", SLUG]) == 1
    assert siap.status().tahap == Tahap.VIDEO_SIAP


def test_alur_lengkap(siap, monkeypatch):
    assert cli.main(["diunggah", SLUG, "--url", "https://x.id/1"]) == 1
    jawab(monkeypatch, "salah")
    assert cli.main(["setujui", SLUG]) == 1
    jawab(monkeypatch, SLUG)
    assert cli.main(["setujui", SLUG]) == 0
    assert cli.main(["diunggah", SLUG, "--url", "https://x.id/1"]) == 0
    assert siap.status().tahap == Tahap.DIUNGGAH
    assert cli.main(["render", SLUG]) == 1


def test_perubahan_setelah_disetujui_membatalkan(siap, monkeypatch):
    jawab(monkeypatch, SLUG)
    assert cli.main(["setujui", SLUG]) == 0
    siap.caption.write_text("diganti")
    assert cli.main(["diunggah", SLUG, "--url", "https://x.id/1"]) == 1


def test_caption_memuat_link_dan_pengungkapan(siap):
    c = siap.caption.read_text()
    assert "https://s.shopee.co.id/abc" in c and "komisi" in c and "AI" in c


def test_laporan_memakai_total_terbaru(folder, capsys):
    for tgl, tayang in (("2026-01-02", "300"), ("2026-01-01", "100")):
        assert cli.main(["catat", SLUG, "--platform", "youtube", "--tayangan", tayang, "--klik", "2",
                         "--pesanan", "1", "--komisi", "500", "--tanggal", tgl]) == 0
    capsys.readouterr()
    cli.main(["laporan"])
    assert capsys.readouterr().out.splitlines()[1].split() == [SLUG, "300", "2", "1", "500"]


def test_naskah_ai_mengulang_sekali_jika_melanggar(folder, monkeypatch):
    jawaban = [isi_naskah(caption="Rak terbaik"), isi_naskah()]
    panggilan = []

    def parse(**kw):
        panggilan.append(kw)
        return SimpleNamespace(stop_reason="end_turn", parsed_output=Naskah(**jawaban.pop(0)))
    klien = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    monkeypatch.setattr(naskah_ai.anthropic, "Anthropic", lambda: klien)
    assert naskah_ai.buat(folder.produk(), folder.media()).caption == "Rapikan bumbu dapur."
    assert "terbaik" in panggilan[1]["messages"][0]["content"]


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("espeak-ng")), reason="butuh ffmpeg, espeak-ng")
def test_render_nyata_offline(folder, monkeypatch):
    monkeypatch.setenv("AFFILIATE_TTS", "espeak")
    # Satu adegan memakai klip video supaya kedua jalur media teruji.
    video.jalankan("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=1:r=25",
                   folder.media_dir / "b.mp4")
    n = isi_naskah()
    n["adegan"][1]["media"] = "b.mp4"
    folder.naskah_json.write_text(json.dumps(n))
    assert cli.main(["render", SLUG]) == 0
    info = json.loads(video.jalankan("ffprobe", "-v", "error", "-show_streams", "-of", "json", folder.video))
    v, a = (next(s for s in info["streams"] if s["codec_type"] == t) for t in ("video", "audio"))
    assert (v["width"], v["height"], v["pix_fmt"], v["r_frame_rate"]) == (1080, 1920, "yuv420p", "30/1")
    assert abs(float(v["duration"]) - float(a["duration"])) < 0.15
