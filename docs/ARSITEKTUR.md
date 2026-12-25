# Arsitektur

CLI Python dan antarmuka web lokal. Data berupa file biasa, tanpa database.

| File di `src/affiliate/` | Tanggung jawab |
|---|---|
| `layanan.py` | Aksi inti dan aturan perpindahan tahap, dipakai CLI dan web |
| `cli.py` | Perintah terminal |
| `web.py` | Server HTTP lokal (pustaka standar) dan API JSON |
| `ui.html` | Seluruh tampilan web, tanpa proses build |
| `models.py` | Skema JSON, teks pengungkapan, pemeriksaan naskah |
| `store.py` | Lokasi file, status, sidik jari, caption, CSV performa |
| `naskah_ai.py` | Naskah lewat Claude API, maksimal dua percobaan |
| `video.py` | TTS, teks layar, render ffmpeg |

## Data

```text
produk/<slug>/
  produk.json      nama, link_affiliate, fakta[], sumber_media, target
  media/           foto dan video sumber
  naskah.json      adegan[], caption, hashtag[]
  status.json      dikelola CLI, jangan diubah manual
  output/          video.mp4 dan caption.txt
data/performa.csv  tanggal, slug, platform, tayangan, klik, pesanan, komisi
```

`produk/` dan `data/` diabaikan git, jadi perlu dicadangkan sendiri.

## Tahap

```text
baru --render--> video_siap --setujui--> disetujui --diunggah--> diunggah
                     |                      |
                     +-------- tolak -------+--> ditolak --render--> video_siap
```

- Render ulang boleh sebelum `diunggah` dan selalu membatalkan persetujuan sebelumnya.
- `diunggah` boleh dijalankan lagi untuk menambah URL platform lain.
- Tidak ada tahap khusus untuk naskah; `status` tetap `baru` sampai render berhasil.

## Keputusan desain

- **Sidik jari:** `status.json` menyimpan hash video dan caption. Jika salah satunya berubah, `setujui` dan `diunggah` ditolak. Mengubah `produk.json` atau `naskah.json` saja tidak terdeteksi sampai dirender lagi.
- **Persetujuan butuh TTY di CLI, atau klik di web** yang menyertakan sidik jari video yang ditampilkan. Ini pagar terhadap kesalahan agent, bukan batas keamanan yang kuat.
- **Web hanya di 127.0.0.1**, dengan pemeriksaan header `Host` dan token per sesi untuk setiap perubahan. Jangan dibuka ke jaringan: tidak ada login.
- **Satu render dalam satu waktu** per proses. Status render web ada di memori dan hilang jika server dimatikan.
- **Pemeriksaan klaim memakai regex.** Bisa meloloskan klaim buruk atau menolak kalimat wajar, sehingga manusia tetap memeriksa.
- **Naskah bisa dari API atau agent.** Keduanya melewati `periksa_naskah`.
- **Render per adegan** dengan audio PCM, lalu digabung dan baru dikodekan ke AAC agar tidak ada celah suara. Dua adegan diproses bersamaan demi RAM.
- **Klip video** diulang jika lebih pendek dari narasi, dipotong jika lebih panjang; suara aslinya dibuang.
- **Laporan** mengambil catatan terbaru tiap produk dan platform, karena angka yang dimasukkan adalah total berjalan.
