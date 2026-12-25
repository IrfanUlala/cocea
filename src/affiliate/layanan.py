"""Aksi inti yang dipakai bersama oleh CLI dan antarmuka web."""

import threading
from collections import defaultdict

from . import store
from .models import Naskah, Produk, Status, Tahap, periksa_naskah
from .store import Folder, Galat

_kunci_render = threading.Lock()


def buat_produk(slug: str, isi: dict) -> Folder:
    f = Folder(slug, harus_ada=False)
    if f.produk_json.exists():
        raise Galat(f"Produk {slug!r} sudah ada. Ubah langsung di {f.produk_json}")
    p = Produk(**isi)
    f.media_dir.mkdir(parents=True, exist_ok=True)
    store.tulis(f.produk_json, p.model_dump_json(indent=2) + "\n")
    f.simpan_status(Status())
    return f


def simpan_naskah(f: Folder, n: Naskah) -> None:
    store.tulis(f.naskah_json, n.model_dump_json(indent=2) + "\n")


def naskah_lolos(f: Folder) -> Naskah:
    n = f.naskah()
    if masalah := periksa_naskah(n, f.media()):
        raise Galat("Naskah belum lolos pemeriksaan:\n- " + "\n- ".join(masalah))
    return n


def render(f: Folder) -> float:
    from . import video

    if not _kunci_render.acquire(blocking=False):
        raise Galat("Masih ada video lain yang sedang dibuat. Tunggu sampai selesai.")
    try:
        p, n = f.produk(), naskah_lolos(f)
        if f.status().tahap == Tahap.DIUNGGAH:
            raise Galat("Video ini sudah diunggah. Untuk versi baru, buat produk dengan slug lain.")
        detik = video.render(n, f.media_dir, f.video)
        store.tulis(f.caption, store.teks_caption(p, n))
        f.simpan_status(Status(tahap=Tahap.VIDEO_SIAP, sidik=f.sidik()))
        return detik
    finally:
        _kunci_render.release()


def setujui(f: Folder, sidik: str) -> None:
    """`sidik` adalah versi yang dilihat manusia; versi lain tidak ikut disetujui."""
    s = f.pastikan(Tahap.VIDEO_SIAP)
    if s.sidik != sidik:
        raise Galat("Video sudah berganti sejak ditampilkan. Tonton versi terbaru dulu.")
    f.simpan_status(s.model_copy(update={"tahap": Tahap.DISETUJUI}))


def tolak(f: Folder, alasan: str) -> None:
    if not alasan.strip():
        raise Galat("Alasan penolakan harus diisi.")
    s = f.pastikan(Tahap.VIDEO_SIAP, Tahap.DISETUJUI)
    f.simpan_status(s.model_copy(update={"tahap": Tahap.DITOLAK, "alasan": alasan.strip()}))


def diunggah(f: Folder, url: str) -> None:
    if not url.startswith("https://"):
        raise Galat("URL postingan harus diawali https://")
    s = f.pastikan(Tahap.DISETUJUI, Tahap.DIUNGGAH)
    f.simpan_status(s.model_copy(update={"tahap": Tahap.DIUNGGAH, "url": [*s.url, url]}))


def daftar_slug() -> list[str]:
    return sorted(p.parent.name for p in (store.akar() / "produk").glob("*/produk.json"))


def laporan() -> list[dict]:
    """Angka yang dicatat adalah total berjalan, jadi hanya catatan terbaru yang dihitung."""
    akhir = {}
    for b in sorted(store.baca_performa(), key=lambda b: b["tanggal"]):
        akhir[b["slug"], b["platform"]] = b
    total = defaultdict(lambda: dict.fromkeys(store.ANGKA, 0))
    for (slug, _), b in akhir.items():
        for k in store.ANGKA:
            total[slug][k] += int(b[k])
    return sorted(({"slug": s, **t} for s, t in total.items()), key=lambda t: -t["komisi"])
