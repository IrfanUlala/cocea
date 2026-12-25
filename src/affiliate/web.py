"""Antarmuka web lokal. Hanya mendengarkan di 127.0.0.1, tanpa dependensi tambahan."""

import datetime as dt
import json
import mimetypes
import re
import secrets
import shutil
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from PIL import Image
from pydantic import ValidationError

from . import layanan, store
from .models import Naskah, periksa_naskah
from .store import GAMBAR, VIDEO, Folder, Galat

HALAMAN = Path(__file__).with_name("ui.html")
MAKS_JSON = 1_000_000
MAKS_MEDIA = 500_000_000


def pesan_validasi(e: ValidationError) -> str:
    return "Data belum benar:\n" + "\n".join(
        f"- {'.'.join(str(x) for x in g['loc'])}: {g['msg']}" for g in e.errors())


def rincian(slug: str) -> dict:
    f = Folder(slug)
    d = {"slug": slug, "produk": f.produk().model_dump(), "media": f.media(),
         "status": f.status().model_dump(), "naskah": None, "masalah": [],
         "video": f.video.exists() and f.caption.exists(), "caption": "", "usang": False}
    if f.naskah_json.exists():
        try:
            n = f.naskah()
            d["naskah"], d["masalah"] = n.model_dump(), periksa_naskah(n, f.media())
        except ValidationError as e:
            d["masalah"] = [pesan_validasi(e)]
    if d["video"]:
        d["caption"] = f.caption.read_text(encoding="utf-8")
        waktu = f.video.stat().st_mtime
        d["usang"] = any(p.exists() and p.stat().st_mtime > waktu for p in (f.naskah_json, f.produk_json))
    return d


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int):
        super().__init__(("127.0.0.1", port), Penangan)
        self.token = secrets.token_urlsafe(24)
        self.kunci = threading.Lock()
        self.tugas: dict[str, dict] = {}

    def mulai_render(self, f: Folder) -> None:
        with self.kunci:
            if any(t["jalan"] for t in self.tugas.values()):
                raise Galat("Masih ada video yang sedang dibuat. Tunggu sampai selesai.")
            layanan.naskah_lolos(f)
            self.tugas[f.slug] = {"jalan": True, "galat": ""}

        def kerja():
            galat = ""
            try:
                layanan.render(f)
            except ValidationError as e:
                galat = pesan_validasi(e)
            except Exception as e:  # harus sampai ke layar, bukan hilang di thread
                galat = str(e) or type(e).__name__
            self.tugas[f.slug] = {"jalan": False, "galat": galat}

        threading.Thread(target=kerja, daemon=True).start()


class Penangan(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def kirim(self, kode: int, isi: bytes, jenis: str) -> None:
        self.send_response(kode)
        self.send_header("Content-Type", jenis)
        self.send_header("Content-Length", str(len(isi)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(isi)

    def json(self, data, kode: int = 200) -> None:
        self.kirim(kode, json.dumps(data).encode(), "application/json")

    def tangani(self, fungsi) -> None:
        # Pemeriksaan Host mencegah situs lain menjangkau server ini lewat DNS rebinding.
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self.close_connection = True
            return self.json({"galat": "Host ditolak"}, 403)
        try:
            fungsi()
        except ValidationError as e:
            self.close_connection = True
            self.json({"galat": pesan_validasi(e)}, 400)
        except (Galat, ValueError, KeyError, TypeError, AttributeError) as e:
            self.close_connection = True
            self.json({"galat": str(e) if isinstance(e, Galat) else f"Permintaan tidak valid: {e}"}, 400)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def do_GET(self):
        self.tangani(self.ambil)

    def do_POST(self):
        self.tangani(self.ubah)

    def ambil(self) -> None:
        jalur = [unquote(x) for x in urlsplit(self.path).path.strip("/").split("/")]
        match jalur:
            case [""]:
                html = HALAMAN.read_text(encoding="utf-8").replace("__TOKEN__", self.server.token)
                self.kirim(200, html.encode(), "text/html; charset=utf-8")
            case ["api", "data"]:
                produk, rusak = [], []
                for slug in layanan.daftar_slug():
                    try:
                        produk.append(rincian(slug))
                    except (Galat, ValidationError) as e:
                        rusak.append(f"{slug}: {e}")
                self.json({"produk": produk, "rusak": rusak, "laporan": layanan.laporan(),
                           "tugas": self.server.tugas})
            case ["api", "tugas"]:
                self.json(self.server.tugas)
            case ["file", slug, "video"]:
                self.berkas(Folder(slug).video)
            case ["file", slug, "media", nama]:
                f = Folder(slug)
                if nama not in f.media():
                    return self.json({"galat": "Media tidak ditemukan"}, 404)
                self.berkas(f.media_dir / nama)
            case _:
                self.json({"galat": "Tidak ditemukan"}, 404)

    def berkas(self, path: Path) -> None:
        if not path.is_file():
            return self.json({"galat": "File tidak ditemukan"}, 404)
        with path.open("rb") as fh:
            ukuran = path.stat().st_size
            awal, akhir = 0, ukuran - 1
            # Range dibutuhkan browser agar video bisa digeser.
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if m and int(m[1]) < ukuran:
                awal, akhir = int(m[1]), min(int(m[2] or akhir), akhir)
            else:
                m = None
            self.send_response(206 if m else 200)
            if m:
                self.send_header("Content-Range", f"bytes {awal}-{akhir}/{ukuran}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(max(0, akhir - awal + 1)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.end_headers()
            fh.seek(awal)
            sisa = akhir - awal + 1
            while sisa > 0 and (potong := fh.read(min(sisa, 1 << 18))):
                self.wfile.write(potong)
                sisa -= len(potong)

    def ubah(self) -> None:
        if not secrets.compare_digest(self.headers.get("X-Token", ""), self.server.token):
            self.close_connection = True
            return self.json({"galat": "Sesi sudah berganti. Muat ulang halaman ini."}, 403)
        url = urlsplit(self.path)
        jalur = [unquote(x) for x in url.path.strip("/").split("/")]
        panjang = int(self.headers.get("Content-Length", 0))
        if jalur[0] == "media" and len(jalur) == 2:
            return self.unggah_media(Folder(jalur[1]), parse_qs(url.query)["nama"][0], panjang)
        if not 0 <= panjang <= MAKS_JSON:
            raise Galat("Data terlalu besar.")
        isi = json.loads(self.rfile.read(panjang) or b"{}")
        match jalur:
            case ["api", "baru"]:
                layanan.buat_produk(isi.pop("slug"), isi)
            case ["api", slug, "naskah"]:
                layanan.simpan_naskah(Folder(slug), Naskah(**isi))
            case ["api", slug, "naskah-ai"]:
                from . import naskah_ai

                f = Folder(slug)
                layanan.simpan_naskah(f, naskah_ai.buat(f.produk(), f.media()))
            case ["api", slug, "render"]:
                self.server.mulai_render(Folder(slug))
            case ["api", slug, "setujui"]:
                layanan.setujui(Folder(slug), isi["sidik"])
            case ["api", slug, "tolak"]:
                layanan.tolak(Folder(slug), isi["alasan"])
            case ["api", slug, "diunggah"]:
                layanan.diunggah(Folder(slug), isi["url"])
            case ["api", slug, "catat"]:
                Folder(slug)
                angka = {k: int(isi[k]) for k in store.ANGKA}
                if min(angka.values()) < 0 or isi["platform"] not in store.PLATFORM:
                    raise Galat("Platform atau angka performa tidak valid.")
                with self.server.kunci:
                    store.catat({"tanggal": dt.date.today().isoformat(), "slug": slug,
                                 "platform": isi["platform"], **angka})
            case _:
                return self.json({"galat": "Tidak ditemukan"}, 404)
        self.json({"ok": True})

    def unggah_media(self, f: Folder, nama: str, panjang: int) -> None:
        akhiran = Path(nama).suffix.lower()
        if not re.fullmatch(r"\w[\w .()-]*", nama) or akhiran not in GAMBAR | VIDEO:
            raise Galat(f"File {nama!r} tidak didukung. Pakai jpg, png, webp, mp4, mov, webm, atau mkv, "
                        "dengan nama berisi huruf, angka, spasi, dan tanda hubung.")
        if not 0 < panjang <= MAKS_MEDIA:
            raise Galat("Ukuran file harus di bawah 500 MB dan tidak kosong.")
        if (f.media_dir / nama).exists():
            raise Galat(f"File {nama!r} sudah ada. Ganti namanya dulu.")
        if shutil.disk_usage(f.dir).free < panjang * 2:
            raise Galat("Ruang disk tidak cukup.")
        f.media_dir.mkdir(exist_ok=True)
        sementara = f.media_dir / f".{secrets.token_hex(6)}.tmp"
        try:
            with sementara.open("wb") as fh:
                while panjang > 0 and (potong := self.rfile.read(min(panjang, 1 << 18))):
                    fh.write(potong)
                    panjang -= len(potong)
            if panjang:
                raise Galat("Unggahan terputus. Coba lagi.")
            if akhiran in GAMBAR:
                try:
                    with Image.open(sementara) as im:
                        im.verify()
                except Exception as e:
                    raise Galat(f"{nama!r} bukan gambar yang valid.") from e
            sementara.rename(f.media_dir / nama)
        finally:
            sementara.unlink(missing_ok=True)
        self.json({"ok": True})


def jalankan(port: int, buka: bool = True) -> None:
    store.akar()
    try:
        server = Server(port)
    except OSError as e:
        raise Galat(f"Port {port} tidak bisa dipakai ({e.strerror}). Mungkin antarmuka sudah terbuka; "
                    f"cek http://127.0.0.1:{port} atau pakai --port {port + 1}") from e
    alamat = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"Antarmuka: {alamat}\nBiarkan terminal ini terbuka. Tekan Ctrl+C untuk berhenti.", flush=True)
    if buka:
        webbrowser.open(alamat)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBerhenti.")
    finally:
        server.server_close()
