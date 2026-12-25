"""Akses file per produk. Satu produk = satu folder di produk/<slug>/."""

import csv
import hashlib
import os
import re
from pathlib import Path

from .models import PENGUNGKAPAN, Naskah, Produk, Status, Tahap

GAMBAR = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO = {".mp4", ".mov", ".webm", ".mkv"}
PLATFORM = ["instagram", "facebook", "youtube"]
ANGKA = ["tayangan", "klik", "pesanan", "komisi"]
KOLOM = ["tanggal", "slug", "platform", *ANGKA]


class Galat(Exception):
    """Kesalahan yang pesannya ditampilkan apa adanya ke pengguna."""


def akar() -> Path:
    if env := os.environ.get("AFFILIATE_ROOT"):
        return Path(env)
    for p in [Path.cwd(), *Path.cwd().parents]:
        if (p / "pyproject.toml").exists() and (p / "produk").is_dir():
            return p
    raise Galat("Jalankan perintah ini dari dalam folder proyek ecomerce-automation.")


def tulis(path: Path, isi: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sementara = path.with_name(path.name + ".tmp")
    sementara.write_text(isi, encoding="utf-8")
    sementara.replace(path)


class Folder:
    def __init__(self, slug: str, harus_ada: bool = True):
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
            raise Galat(f"Slug {slug!r} tidak valid. Contoh yang benar: rak-bumbu-putar")
        self.slug = slug
        self.dir = akar() / "produk" / slug
        self.media_dir = self.dir / "media"
        self.produk_json = self.dir / "produk.json"
        self.naskah_json = self.dir / "naskah.json"
        self.status_json = self.dir / "status.json"
        self.video = self.dir / "output" / "video.mp4"
        self.caption = self.dir / "output" / "caption.txt"
        if harus_ada and not self.produk_json.exists():
            raise Galat(f"Produk {slug!r} belum ada. Buat dengan: affiliate baru {slug} ...")

    def media(self) -> list[str]:
        if not self.media_dir.is_dir():
            return []
        return sorted(
            p.name for p in self.media_dir.iterdir()
            if p.is_file() and p.suffix.lower() in GAMBAR | VIDEO
        )

    def produk(self) -> Produk:
        return Produk.model_validate_json(self.produk_json.read_text(encoding="utf-8"))

    def naskah(self) -> Naskah:
        if not self.naskah_json.exists():
            raise Galat(f"Naskah belum ada: {self.naskah_json}")
        return Naskah.model_validate_json(self.naskah_json.read_text(encoding="utf-8"))

    def status(self) -> Status:
        if not self.status_json.exists():
            return Status()
        return Status.model_validate_json(self.status_json.read_text(encoding="utf-8"))

    def simpan_status(self, status: Status) -> None:
        tulis(self.status_json, status.model_dump_json(indent=2) + "\n")

    def sidik(self) -> str:
        """Sidik jari isi yang akan tayang. Berubah jika video atau caption berubah."""
        h = hashlib.sha256()
        for p in (self.video, self.caption):
            if not p.exists():
                raise Galat(f"Hasil render belum lengkap: {p}")
            h.update(hashlib.sha256(p.read_bytes()).digest())
        return h.hexdigest()

    def pastikan(self, *tahap: Tahap) -> Status:
        status = self.status()
        if status.tahap not in tahap:
            raise Galat(f"Tahap {self.slug} sekarang {status.tahap.value!r}, "
                        f"harus {' atau '.join(t.value for t in tahap)}.")
        if status.sidik != self.sidik():
            raise Galat("Video atau caption berubah sejak dirender/disetujui. Jalankan render lagi.")
        return status


def teks_caption(produk: Produk, naskah: Naskah) -> str:
    return "\n\n".join([
        naskah.caption, f"Link produk: {produk.link_affiliate}",
        PENGUNGKAPAN, " ".join(naskah.hashtag),
    ]) + "\n"


def catat(baris: dict) -> Path:
    path = akar() / "data" / "performa.csv"
    path.parent.mkdir(exist_ok=True)
    baru = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, KOLOM)
        if baru:
            w.writeheader()
        w.writerow(baris)
    return path


def baca_performa() -> list[dict]:
    path = akar() / "data" / "performa.csv"
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
