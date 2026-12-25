# Cocea

Cocea membantu affiliate marketer Indonesia membuat video promosi pendek dari data produk dan foto,
tanpa harus punya produk, stok, atau kemampuan mengedit video.

## Tujuan

Membuat konten affiliate secara rutin itu memakan waktu: menulis naskah, mengisi suara, mengedit, lalu mencatat hasilnya.
Cocea mengotomatiskan bagian yang berulang, sementara keputusan akhir tetap di tangan manusia.

- **Untuk siapa:** kreator affiliate perorangan yang bekerja dari komputernya sendiri.
- **Masukan:** nama produk, link affiliate, fakta produk, dan foto atau klip.
- **Hasil:** video vertikal 1080x1920 dengan suara Indonesia dan teks layar, plus caption siap unggah untuk
  Instagram Reels, Facebook, dan YouTube Shorts.
- **Fokus awal:** perlengkapan rumah dan dapur lewat Shopee Affiliate.

## Prinsip

- **Jujur:** hanya memakai fakta yang diberikan. Testimoni, klaim mutlak, dan harga disaring otomatis, walau penyaringnya tidak sempurna.
- **Transparan:** keterangan link affiliate dan suara AI selalu ada di video dan caption.
- **Manusia yang memutuskan:** setiap video harus ditonton dan disetujui sebelum dicatat sebagai diunggah.
- **Data lokal:** produk, media, dan catatan komisi disimpan di komputer sendiri. Lihat [data yang keluar dari komputer](#data-yang-keluar-dari-komputer).

## Status

Sudah ada: data produk, naskah, render video, persetujuan, pencatatan performa, dan antarmuka web lokal.
Belum ada: posting otomatis, riset produk, dan integrasi marketplace. Rencananya ada di [docs/ROADMAP.md](docs/ROADMAP.md).

Alur: `baru -> naskah -> render -> setujui -> unggah manual -> diunggah -> catat -> laporan`

Agent AI: baca [AGENTS.md](AGENTS.md) dulu.

## Persiapan

Butuh `uv`, `ffmpeg`, `fontconfig`, dan font Montserrat (jika tidak ada, sistem memilih font pengganti).

```bash
git clone https://github.com/IrfanUlala/cocea.git
cd cocea
uv sync
uv run affiliate --help
```

## Antarmuka web (cara termudah)

```bash
uv run affiliate ui
```

Browser terbuka di `http://127.0.0.1:8765`. Biarkan terminalnya terbuka; tekan Ctrl+C untuk berhenti.
Semua langkah di bawah bisa dilakukan dari sana, dan datanya sama dengan perintah terminal.
Hanya komputer ini yang bisa membukanya. Port lain: `--port 8766`.

## Membuat satu video lewat terminal

**1. Daftarkan produk.** Tulis hanya fakta yang benar-benar ada di halaman produk.

```bash
uv run affiliate baru rak-bumbu-putar \
  --nama "Rak Bumbu Putar" \
  --link "https://s.shopee.co.id/xxxx" \
  --fakta "dua tingkat" --fakta "bisa diputar" \
  --sumber-media "rekaman sendiri"
```

**2. Masukkan foto atau video** ke `produk/rak-bumbu-putar/media/`.
Beri nama yang menjelaskan isinya, misalnya `tampak-depan.jpg`, karena naskah memilih media dari nama file.
Format: jpg, jpeg, png, webp, mp4, mov, webm, mkv. Pakai media milik sendiri atau yang sudah diizinkan.

**3. Buat naskah**, pilih salah satu:

- **Lewat agent (tanpa API key).** Minta agent: "buatkan naskah untuk rak-bumbu-putar". Agent menulis `naskah.json`, lalu menjalankan `uv run affiliate cek rak-bumbu-putar`.
- **Lewat Claude API (berbayar sesuai pemakaian).**
  `uv run affiliate naskah rak-bumbu-putar`
  Login: `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`

**4. Render, tonton, putuskan.**

```bash
uv run affiliate render rak-bumbu-putar
uv run affiliate setujui rak-bumbu-putar
uv run affiliate tolak rak-bumbu-putar --alasan "teks kurang jelas"
```

`setujui` harus dijalankan di terminal biasa, atau lewat tombol di antarmuka web. Hasil ada di `produk/<slug>/output/`: `video.mp4` dan `caption.txt`.

**5. Unggah manual**, lalu catat. Aktifkan label konten AI/komersial di platform jika diminta.

```bash
uv run affiliate diunggah rak-bumbu-putar --url "https://..."
uv run affiliate catat rak-bumbu-putar --platform youtube \
  --tayangan 1200 --klik 30 --pesanan 2 --komisi 8000
uv run affiliate laporan
uv run affiliate status
```

Angka `catat` adalah **total berjalan**, bukan tambahan. Platform: `instagram`, `facebook`, `youtube`.

## Pengaturan (environment variable)

| Nama | Bawaan | Fungsi |
|---|---|---|
| `AFFILIATE_TTS` | `edge` | `edge` (natural, butuh internet) atau `espeak` (offline, kaku, butuh `espeak-ng`) |
| `AFFILIATE_SUARA` | `id-ID-GadisNeural` | Suara edge; pilihan lain: `id-ID-ArdiNeural` |
| `AFFILIATE_MODEL` | `claude-opus-5-6` | Model untuk perintah `naskah` |
| `AFFILIATE_ROOT` | folder proyek | Lokasi `produk/` dan `data/`, berguna untuk uji coba |

## Data yang keluar dari komputer

- Suara `edge`: teks narasi dikirim ke layanan suara Microsoft. `edge-tts` adalah klien tidak resmi, jadi bisa berhenti bekerja, dan izin pemakaian komersialnya belum dipastikan.
- Perintah `naskah`: nama, target, fakta produk, dan nama file media dikirim ke Claude API. Isi media dan link affiliate tidak dikirim.
