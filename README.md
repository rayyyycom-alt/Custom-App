# 🤖 GG Custom Bot — Deploy Guide

Bot Telegram buat custom APK: ganti nama, icon, package, splash, lalu auto sign & kirim balik.

---

## 📁 Struktur File

```
gg-bot/
├── bot.py                ← Entry point bot
├── requirements.txt
├── Dockerfile            ← Render pakai ini
├── render.yaml
└── utils/
    ├── __init__.py
    ├── session.py        ← Manajemen session per user
    └── apk_builder.py   ← Core logic APK modification
```

---

## 🔑 Step 1 — Dapetin Bot Token

1. Buka Telegram → cari **@BotFather**
2. Ketik `/newbot`
3. Kasih nama bot: misal `GG Custom Panel`
4. Kasih username: misal `ggcustom_bot`
5. BotFather kasih token kayak gini:
   ```
   1234567890:ABCdefGHIjklMNOpqrSTUvwxYZ
   ```
6. **Simpan token ini!**

---

## 🚀 Step 2 — Deploy ke Render

### A. Push ke GitHub
```bash
cd gg-bot/
git init
git add .
git commit -m "init gg-bot"
# Buat repo baru di github.com dulu, lalu:
git remote add origin https://github.com/USERNAME/gg-bot.git
git push -u origin main
```

### B. Buat Service di Render
1. Buka [render.com](https://render.com) → **New → Background Worker**
   > ⚠️ Pilih **Background Worker** bukan Web Service!
   > Bot Telegram pakai polling, gak butuh HTTP port.
2. Connect repo GitHub lo
3. **Runtime**: Docker
4. Klik **Advanced** → **Add Environment Variable**:
   - Key: `BOT_TOKEN`
   - Value: token dari BotFather
5. Klik **Create Background Worker**
6. Tunggu build ~5-10 menit

### C. Cek Log
Di dashboard Render, buka tab **Logs** — harusnya keliatan:
```
INFO - Bot started polling...
```

---

## 💬 Cara Pake Bot

```
/start   → Sambutan + info
/help    → Panduan lengkap
/custom  → Mulai proses custom APK
/cancel  → Batalin proses
```

### Flow /custom:
```
1. Kirim file APK (max 50MB)
2. Ketik nama aplikasi baru
3. Ketik package name baru (atau /skip)
4. Kirim icon PNG (atau /skip)
5. Kirim splash screen PNG (atau /skip)
6. Ketik "yes" buat konfirmasi
7. Bot proses + kirim APK hasil ✅
```

---

## ⚙️ Fitur yang Dijalankan

| Fitur | Status |
|-------|--------|
| Ganti nama app (strings.xml) | ✅ Otomatis |
| Ganti package name (Manifest) | ✅ Kalau diisi |
| Ganti icon semua densitas | ✅ Kalau upload icon |
| Ganti splash screen | ✅ Kalau upload splash |
| Auto sign APK | ✅ Pakai debug keystore |
| Zipalign | ✅ Otomatis |
| Remove watermark strings | ✅ Otomatis |

---

## 🔧 Troubleshooting

| Problem | Solusi |
|---------|--------|
| Bot tidak reply | Cek log Render, pastiin BOT_TOKEN bener |
| `apktool: not found` | Pastiin pakai Dockerfile, bukan buildCommand |
| Build gagal / timeout | APK mungkin terlalu besar atau korup |
| `keytool: not found` | `default-jdk` harus terinstall di Docker |
| Render free "sleep" | Pakai Background Worker (tidak sleep seperti Web Service) |

---

## 📝 Catatan

- **Render free tier Background Worker** tidak sleep! Cocok buat bot polling.
- File temp otomatis dihapus setelah build selesai.
- Max APK yang bisa diproses: ~50MB (limit Telegram file upload).
- Untuk APK lebih besar, perlu upgrade atau pakai URL download.
