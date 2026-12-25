"""Naskah -> video 1080x1920. Suara dari TTS, gambar disusun Pillow dan ffmpeg."""

import math
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .models import Adegan, Naskah
from .store import GAMBAR, Galat

L, T, FPS = 1080, 1920, 30
JEDA = 0.35
LABEL = "Link affiliate | Suara AI"


def jalankan(*cmd: object) -> str:
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=600)
    except FileNotFoundError as e:
        raise Galat(f"Program {cmd[0]!r} belum terpasang.") from e
    except subprocess.TimeoutExpired as e:
        raise Galat(f"{cmd[0]} tidak selesai dalam 10 menit.") from e
    if r.returncode:
        raise Galat(f"{cmd[0]} gagal:\n{r.stderr[-1500:]}")
    return r.stdout


def durasi(path: Path) -> float:
    return float(jalankan("ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", path))


def suara(teks: str, dasar: Path) -> Path:
    mesin = os.environ.get("AFFILIATE_TTS", "edge")
    if mesin == "edge":
        import edge_tts

        keluar = dasar.with_suffix(".mp3")
        nama = os.environ.get("AFFILIATE_SUARA", "id-ID-GadisNeural")
        try:
            edge_tts.Communicate(teks, nama).save_sync(str(keluar))
        except Exception as e:  # pustaka ini melempar banyak jenis galat jaringan
            raise Galat(f"edge-tts gagal: {e}\nCoba lagi, atau pakai suara offline: "
                        "AFFILIATE_TTS=espeak") from e
    elif mesin == "espeak":
        keluar = dasar.with_suffix(".wav")
        jalankan("espeak-ng", "-v", "id", "-s", "155", "-w", keluar, "--", teks)
    else:
        raise Galat(f"AFFILIATE_TTS={mesin!r} tidak dikenal. Pilihan: edge, espeak")
    return keluar


def font(ukuran: int) -> ImageFont.FreeTypeFont:
    path = jalankan("fc-match", "-f", "%{file}", "Montserrat:bold").strip()
    return ImageFont.truetype(path, ukuran)


def bungkus(d: ImageDraw.ImageDraw, teks: str, f: ImageFont.FreeTypeFont, lebar: int) -> list[str]:
    baris = [""]
    for kata in teks.split():
        coba = f"{baris[-1]} {kata}".strip()
        if baris[-1] and d.textlength(coba, font=f) > lebar:
            baris.append(kata)
        else:
            baris[-1] = coba
    return baris


def lapisan_teks(teks: str, keluar: Path) -> None:
    im = Image.new("RGBA", (L, T))
    d = ImageDraw.Draw(im)
    for ukuran in range(76, 31, -4):
        f = font(ukuran)
        baris = bungkus(d, teks, f, 820)
        if len(baris) <= 3 and max(d.textlength(b, font=f) for b in baris) <= 820:
            break
    tinggi = int(ukuran * 1.25)
    y = 250
    d.rounded_rectangle((90, y, L - 90, y + tinggi * len(baris) + 60), 32, fill=(15, 23, 32, 225))
    for i, b in enumerate(baris):
        d.text((L / 2, y + 30 + tinggi * (i + 0.5)), b, font=f, fill="white", anchor="mm")
    kecil = font(28)
    d.rounded_rectangle((90, 180, 110 + d.textlength(LABEL, font=kecil) + 20, 232), 16,
                        fill=(15, 23, 32, 190))
    d.text((110, 206), LABEL, font=kecil, fill="white", anchor="lm")
    im.save(keluar)


def bingkai_gambar(sumber: Path, keluar: Path) -> None:
    """Gambar utuh di atas latar buram, ukuran 2x agar gerakan zoom halus."""
    with Image.open(sumber) as asli:
        im = ImageOps.exif_transpose(asli).convert("RGBA")
    putih = Image.new("RGBA", im.size, "white")
    im = Image.alpha_composite(putih, im).convert("RGB")
    latar = ImageOps.fit(im, (L // 4, T // 4)).filter(ImageFilter.GaussianBlur(14))
    latar = latar.point(lambda v: int(v * 0.6)).resize((L * 2, T * 2))
    depan = ImageOps.contain(im, (1880, 2300))
    latar.paste(depan, ((L * 2 - depan.width) // 2, 1100 + (2300 - depan.height) // 2))
    latar.save(keluar)


def render_adegan(a: Adegan, media: Path, kerja: Path, i: int) -> Path:
    audio = suara(a.narasi, kerja / f"suara{i}")
    n = math.ceil((durasi(audio) + JEDA) * FPS)
    teks, keluar = kerja / f"teks{i}.png", kerja / f"adegan{i}.mkv"
    lapisan_teks(a.teks_layar, teks)
    if media.suffix.lower() in GAMBAR:
        bingkai = kerja / f"bingkai{i}.png"
        bingkai_gambar(media, bingkai)
        masukan = ["-i", bingkai]
        filter_ = (f"[0:v]zoompan=z='1+0.06*on/{n}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2'"
                   f":d={n}:s={L}x{T}:fps={FPS}[v]")
    else:
        masukan = ["-stream_loop", "-1", "-i", media]
        filter_ = (f"[0:v]fps={FPS},split[a][b];"
                   f"[a]scale={L}:{T}:force_original_aspect_ratio=increase,crop={L}:{T},"
                   f"gblur=sigma=40,eq=brightness=-0.2[bg];"
                   f"[b]scale={L}:{T}:force_original_aspect_ratio=decrease[fg];"
                   f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v]")
    jalankan("ffmpeg", "-y", "-v", "error", *masukan, "-i", teks, "-i", audio,
             "-filter_complex",
             f"{filter_};[v][1:v]overlay,setsar=1,format=yuv420p[vo];"
             f"[2:a]aresample=48000,aformat=channel_layouts=stereo,apad[ao]",
             "-map", "[vo]", "-map", "[ao]", "-frames:v", n, "-t", f"{n / FPS:.6f}",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", FPS,
             "-c:a", "pcm_s16le", keluar)
    return keluar


def render(naskah: Naskah, media_dir: Path, keluar: Path) -> float:
    keluar.parent.mkdir(parents=True, exist_ok=True)
    sementara = keluar.with_name("video.tmp.mp4")
    try:
        with tempfile.TemporaryDirectory(prefix="affiliate-") as d:
            kerja = Path(d)
            # Dibatasi 2: ffmpeg sudah memakai banyak inti CPU, dan RAM laptop terbatas.
            with ThreadPoolExecutor(2) as kolam:
                bagian = list(kolam.map(
                    lambda x: render_adegan(x[1], media_dir / x[1].media, kerja, x[0]),
                    enumerate(naskah.adegan)))
            daftar = kerja / "daftar.txt"
            daftar.write_text("".join(f"file '{p.name}'\n" for p in bagian))
            jalankan("ffmpeg", "-y", "-v", "error", "-f", "concat", "-i", daftar,
                     "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                     "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                     "-movflags", "+faststart", sementara)
        hasil = durasi(sementara)
        sementara.replace(keluar)
        return hasil
    finally:
        sementara.unlink(missing_ok=True)
