"""Antarmuka perintah. Jalankan: uv run affiliate --help"""

import argparse
import datetime as dt
import sys

from pydantic import ValidationError

from . import layanan, store
from .models import Tahap
from .store import Folder, Galat


def baru(a) -> None:
    isi = {"nama": a.nama, "link_affiliate": a.link, "fakta": a.fakta, "sumber_media": a.sumber_media}
    if a.target:
        isi["target"] = a.target
    f = layanan.buat_produk(a.slug, isi)
    print(f"Dibuat: {f.dir}\nBerikutnya: masukkan foto/video ke {f.media_dir}")


def naskah(a) -> None:
    from . import naskah_ai

    f = Folder(a.slug)
    if f.naskah_json.exists() and not a.timpa:
        raise Galat("naskah.json sudah ada. Tambahkan --timpa untuk menggantinya.")
    layanan.simpan_naskah(f, naskah_ai.buat(f.produk(), f.media()))
    print(f"Naskah: {f.naskah_json}\nBerikutnya: affiliate render {a.slug}")


def cek(a) -> None:
    f = Folder(a.slug)
    f.produk()
    layanan.naskah_lolos(f)
    print("Naskah lolos pemeriksaan otomatis. Kebenaran faktanya tetap perlu dicek manusia.")


def render(a) -> None:
    f = Folder(a.slug)
    detik = layanan.render(f)
    print(f"Video ({detik:.1f} detik): {f.video}\nCaption: {f.caption}\n"
          f"Berikutnya: tonton, lalu affiliate setujui {a.slug} atau affiliate tolak {a.slug}")


def setujui(a) -> None:
    f = Folder(a.slug)
    s = f.pastikan(Tahap.VIDEO_SIAP)
    if not sys.stdin.isatty():
        raise Galat("Persetujuan harus diketik manusia di terminal interaktif, bukan oleh agent.")
    print(f"Video: {f.video}\n\n{f.caption.read_text(encoding='utf-8')}\n"
          f"Sumber media: {f.produk().sumber_media}\n\n"
          "Pastikan: video sudah ditonton, fakta sesuai produk, media boleh dipakai, link benar.")
    if input(f"Ketik {a.slug} untuk menyetujui: ").strip() != a.slug:
        raise Galat("Tidak cocok. Belum disetujui.")
    layanan.setujui(f, s.sidik)
    print("Disetujui. Unggah video dan caption secara manual.")


def tolak(a) -> None:
    layanan.tolak(Folder(a.slug), a.alasan)
    print("Ditolak. Perbaiki naskah.json, lalu render lagi.")


def diunggah(a) -> None:
    layanan.diunggah(Folder(a.slug), a.url)
    print("Tercatat sebagai diunggah.")


def status(a) -> None:
    ada = layanan.daftar_slug()
    if not ada:
        print("Belum ada produk.")
    for slug in ada:
        s = Folder(slug).status()
        print(f"{slug:32} {s.tahap.value:12} {s.alasan or ' '.join(s.url)}")


def catat(a) -> None:
    Folder(a.slug)
    path = store.catat({"tanggal": a.tanggal, "slug": a.slug, "platform": a.platform,
                        **{k: getattr(a, k) for k in store.ANGKA}})
    print(f"Tercatat di {path}")


def laporan(a) -> None:
    baris = layanan.laporan()
    if not baris:
        print("Belum ada data performa.")
        return
    print(f"{'produk':32} {'tayangan':>10} {'klik':>8} {'pesanan':>8} {'komisi Rp':>12}")
    for t in baris:
        print(f"{t['slug']:32} {t['tayangan']:>10} {t['klik']:>8} {t['pesanan']:>8} {t['komisi']:>12}")


def ui(a) -> None:
    from . import web

    web.jalankan(a.port, buka=not a.tanpa_browser)


def bulat(v: str) -> int:
    n = int(v)
    if n < 0:
        raise argparse.ArgumentTypeError("tidak boleh negatif")
    return n


def tanggal(v: str) -> str:
    try:
        return dt.date.fromisoformat(v).isoformat()
    except ValueError as e:
        raise argparse.ArgumentTypeError("pakai format YYYY-MM-DD") from e


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="affiliate", description="Pembuat konten video affiliate")
    sub = p.add_subparsers(dest="perintah", required=True)

    def tambah(fungsi, bantuan, slug=True):
        s = sub.add_parser(fungsi.__name__, help=bantuan)
        s.set_defaults(fungsi=fungsi)
        if slug:
            s.add_argument("slug")
        return s

    s = tambah(baru, "daftarkan produk")
    s.add_argument("--nama", required=True)
    s.add_argument("--link", required=True, help="link affiliate https://")
    s.add_argument("--fakta", required=True, action="append", help="ulangi untuk tiap fakta")
    s.add_argument("--sumber-media", required=True, help="asal dan izin media, mis. 'rekaman sendiri'")
    s.add_argument("--target")
    s = tambah(naskah, "buat naskah dengan Claude API")
    s.add_argument("--timpa", action="store_true")
    tambah(cek, "periksa naskah.json")
    tambah(render, "buat video dan caption")
    tambah(setujui, "setujui video (hanya manusia)")
    s = tambah(tolak, "tolak video")
    s.add_argument("--alasan", required=True)
    s = tambah(diunggah, "catat URL setelah unggah manual")
    s.add_argument("--url", required=True)
    tambah(status, "daftar semua produk", slug=False)
    s = tambah(catat, "catat performa (total berjalan)")
    s.add_argument("--platform", required=True, choices=store.PLATFORM)
    for k in store.ANGKA:
        s.add_argument(f"--{k}", type=bulat, required=True)
    s.add_argument("--tanggal", type=tanggal, default=dt.date.today().isoformat())
    tambah(laporan, "ringkasan performa per produk", slug=False)
    s = tambah(ui, "buka antarmuka web lokal", slug=False)
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--tanpa-browser", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    try:
        a.fungsi(a)
    except (Galat, ValidationError) as e:
        print(f"GAGAL: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
