"""Bentuk data dan aturan isi. Semua file JSON divalidasi lewat modul ini."""

import re
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

PENGUNGKAPAN = "Link affiliate: saya bisa menerima komisi dari pembelian. Suara dibuat dengan AI."

# Aturan kasar untuk menangkap klaim berisiko. Tidak menggantikan pemeriksaan manusia.
POLA_TERLARANG = {
    "testimoni (tidak ada pengalaman pakai yang nyata)": (
        r"\b(saya|aku|gue|gw|kami) (sudah|udah|pernah|telah) (coba|mencoba|pakai|pake|memakai|beli|membeli)\b"
        r"|\b(sejak|setelah) (saya|aku|gue|kami) (pakai|pake|memakai)\b"
    ),
    "klaim mutlak": r"\b(nomor (1|satu)|no\.? ?1|paling murah|termurah|terbaik|dijamin|100 ?%|pasti awet)(?!\w)",
    "harga atau diskon (cepat berubah)": r"\brp\.? ?\d|\b\d+ ?(ribu|rb|juta|jt)\b|\bdiskon \d",
}


class Ketat(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Teks = Annotated[str, Field(min_length=1)]


class Produk(Ketat):
    nama: Teks
    link_affiliate: Teks
    fakta: Annotated[list[Teks], Field(min_length=1)]
    sumber_media: Teks
    target: str = "orang yang mengurus rumah dan dapur"

    @field_validator("link_affiliate")
    @classmethod
    def _https(cls, v: str) -> str:
        if not re.fullmatch(r"https://[^\s/]+\.[^\s/]+(/\S*)?", v):
            raise ValueError("harus berupa link https:// yang lengkap")
        return v


class Adegan(Ketat):
    narasi: Teks
    teks_layar: Teks
    media: Teks


class Naskah(Ketat):
    adegan: list[Adegan]
    caption: Teks
    hashtag: list[Teks]


class Tahap(StrEnum):
    BARU = "baru"
    VIDEO_SIAP = "video_siap"
    DISETUJUI = "disetujui"
    DITOLAK = "ditolak"
    DIUNGGAH = "diunggah"


class Status(Ketat):
    tahap: Tahap = Tahap.BARU
    sidik: str = ""
    alasan: str = ""
    url: list[str] = []


def periksa_naskah(naskah: Naskah, media: list[str]) -> list[str]:
    """Kembalikan daftar masalah; kosong berarti naskah boleh dirender."""
    masalah = []
    if not 3 <= len(naskah.adegan) <= 7:
        masalah.append(f"jumlah adegan {len(naskah.adegan)}, harus 3-7")
    kata = sum(len(a.narasi.split()) for a in naskah.adegan)
    if not 25 <= kata <= 110:
        masalah.append(f"narasi {kata} kata, harus 25-110")
    if not 3 <= len(naskah.hashtag) <= 8:
        masalah.append(f"jumlah hashtag {len(naskah.hashtag)}, harus 3-8")
    for h in naskah.hashtag:
        if not re.fullmatch(r"#\w+", h):
            masalah.append(f"hashtag tidak valid: {h!r}")
    for i, a in enumerate(naskah.adegan, 1):
        if a.media not in media:
            masalah.append(f"adegan {i}: media {a.media!r} tidak ada di folder media/")
        if len(a.teks_layar) > 60:
            masalah.append(f"adegan {i}: teks_layar lebih dari 60 karakter")
    bagian = {"caption": naskah.caption}
    for i, a in enumerate(naskah.adegan, 1):
        bagian[f"adegan {i}"] = f"{a.narasi}\n{a.teks_layar}"
    for lokasi, teks in bagian.items():
        for jenis, pola in POLA_TERLARANG.items():
            if m := re.search(pola, teks, re.IGNORECASE):
                masalah.append(f"{lokasi}: {jenis}: {m.group(0)!r}")
    return masalah
