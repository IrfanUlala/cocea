# Roadmap

Terakhir diperbarui: 2026-12-26

## Tahap 1: pembuat konten (selesai dibuat)
- [x] Data produk, pemeriksaan naskah, render video, persetujuan, catatan performa
- [x] Antarmuka web lokal (`affiliate ui`), diuji di Chrome dari awal sampai laporan
- [x] Suara Indonesia edge-tts sudah dicoba pada produk contoh
- [ ] Panggilan nyata ke Claude API (belum diuji karena belum ada kredensial; baru diuji dengan klien tiruan)
- [ ] Video pertama dengan produk dan media asli

## Tahap 2: posting otomatis (belum dibuat)
Target: Instagram, YouTube, dan Facebook, dengan link dari Shopee Affiliate.
Syarat berikut **belum dicocokkan dengan dokumentasi resmi**. Periksa sebelum menulis kode:
- Instagram: akun Business/Creator dan aplikasi Meta for Developers
- Facebook: Halaman, bukan profil pribadi
- YouTube: upload dari project API yang belum diaudit kemungkinan dikunci privat
- Shopee Affiliate: akses Open API perlu disetujui

Urutan: Facebook dan Instagram, lalu YouTube. Hanya konten berstatus `disetujui` yang boleh diposting.

## Tahap 3: riset produk (belum dibuat)
Memberi skor produk dari API resmi atau file ekspor. Tidak dengan scraping.

## Tahap 4: marketplace (belum dibuat)
Dimulai setelah beberapa produk konsisten menghasilkan penjualan.

## Pertanyaan terbuka
- Niche rumah dan dapur dipakai sebagai awal; evaluasi setelah ada data performa.
- Budget bulanan untuk AI belum ditentukan.
- Izin komersial suara edge-tts belum dipastikan; pertimbangkan TTS resmi berbayar sebelum skala besar.
