"""
GG Custom Bot - Telegram Bot
Deploy: Render.com
"""

import os
import logging
import asyncio
from telegram import Update, Document
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ConversationHandler, ContextTypes, filters
)
from utils.apk_builder import ApkBuilder
from utils.session import Session

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")

# ── Conversation states ──
(
    WAIT_APK,
    WAIT_APP_NAME,
    WAIT_PKG_NAME,
    WAIT_ICON,
    WAIT_SPLASH,
    WAIT_CONFIRM,
) = range(6)

TEMP_DIR = "/tmp/gg_sessions"
os.makedirs(TEMP_DIR, exist_ok=True)


# ════════════════════════════════════════
# /start
# ════════════════════════════════════════
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👾 *GG Custom Panel Bot*\n\n"
        "Bot ini bisa custom APK lo:\n"
        "• Ganti nama aplikasi\n"
        "• Ganti package name\n"
        "• Ganti icon & splash screen\n"
        "• Auto sign APK\n\n"
        "Ketik /custom buat mulai\n"
        "Ketik /help buat bantuan",
        parse_mode="Markdown",
    )


# ════════════════════════════════════════
# /help
# ════════════════════════════════════════
async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 *Cara Pake:*\n\n"
        "1. /custom — mulai proses custom APK\n"
        "2. Kirim file APK\n"
        "3. Isi nama app, package name\n"
        "4. Kirim icon (opsional)\n"
        "5. Kirim splash screen (opsional)\n"
        "6. Konfirmasi → bot proses → kirim APK hasil\n\n"
        "⚠️ *Limit file:* APK max 50MB\n"
        "⚠️ *Format icon:* PNG/JPG 512×512\n\n"
        "/cancel — batalin proses",
        parse_mode="Markdown",
    )


# ════════════════════════════════════════
# /custom — Start conversation
# ════════════════════════════════════════
async def cmd_custom(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    Session.clear(uid)
    await update.message.reply_text(
        "🚀 *Mulai Custom APK!*\n\n"
        "📦 Langkah 1/5 — Kirim file APK yang mau dicustom:",
        parse_mode="Markdown",
    )
    return WAIT_APK


# ════════════════════════════════════════
# Step 1: Receive APK
# ════════════════════════════════════════
async def receive_apk(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    doc  = update.message.document

    if not doc or not doc.file_name.lower().endswith(".apk"):
        await update.message.reply_text("❌ Harus kirim file *.apk* bro!", parse_mode="Markdown")
        return WAIT_APK

    if doc.file_size > 50 * 1024 * 1024:
        await update.message.reply_text("❌ APK terlalu besar! Max 50MB.")
        return WAIT_APK

    msg = await update.message.reply_text("⏳ Downloading APK...")
    file = await ctx.bot.get_file(doc.file_id)
    apk_path = Session.path(uid, "source.apk")
    await file.download_to_drive(apk_path)
    Session.set(uid, "apk_path", apk_path)
    Session.set(uid, "apk_name", doc.file_name)

    await msg.edit_text(
        f"✅ APK diterima: `{doc.file_name}` ({doc.file_size//1024} KB)\n\n"
        "✏️ Langkah 2/5 — Ketik *nama aplikasi* yang lo mau\n"
        "_(contoh: MyHack Tools)_",
        parse_mode="Markdown",
    )
    return WAIT_APP_NAME


# ════════════════════════════════════════
# Step 2: App Name
# ════════════════════════════════════════
async def receive_app_name(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    name = update.message.text.strip()

    if len(name) < 1 or len(name) > 30:
        await update.message.reply_text("❌ Nama app 1–30 karakter ya!")
        return WAIT_APP_NAME

    Session.set(uid, "app_name", name)
    await update.message.reply_text(
        f"✅ Nama app: *{name}*\n\n"
        "📦 Langkah 3/5 — Ketik *package name*\n"
        "_(contoh: com.bro.myhack)_\n\n"
        "Atau ketik /skip buat pakai package name original",
        parse_mode="Markdown",
    )
    return WAIT_PKG_NAME


# ════════════════════════════════════════
# Step 3: Package Name
# ════════════════════════════════════════
async def receive_pkg_name(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    pkg  = update.message.text.strip()

    if not validate_package(pkg):
        await update.message.reply_text(
            "❌ Package name tidak valid!\n"
            "Format: `com.nama.app` (min 2 titik, huruf/angka/underscore)",
            parse_mode="Markdown",
        )
        return WAIT_PKG_NAME

    Session.set(uid, "pkg_name", pkg)
    await update.message.reply_text(
        f"✅ Package: `{pkg}`\n\n"
        "🎨 Langkah 4/5 — Kirim *icon* app (PNG/JPG, 512×512)\n"
        "Atau /skip buat pakai icon original",
        parse_mode="Markdown",
    )
    return WAIT_ICON


async def skip_pkg_name(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    Session.set(uid, "pkg_name", None)
    await update.message.reply_text(
        "⏭️ Package name diskip, pakai original.\n\n"
        "🎨 Langkah 4/5 — Kirim *icon* app (PNG/JPG, 512×512)\n"
        "Atau /skip buat pakai icon original",
        parse_mode="Markdown",
    )
    return WAIT_ICON


# ════════════════════════════════════════
# Step 4: Icon
# ════════════════════════════════════════
async def receive_icon(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    photo = update.message.photo
    doc   = update.message.document

    file_id = None
    if photo:
        file_id = photo[-1].file_id  # Ambil resolusi tertinggi
    elif doc and doc.mime_type in ("image/png", "image/jpeg", "image/webp"):
        file_id = doc.file_id
    else:
        await update.message.reply_text(
            "❌ Kirim gambar PNG/JPG ya, atau /skip"
        )
        return WAIT_ICON

    msg = await update.message.reply_text("⏳ Downloading icon...")
    file = await ctx.bot.get_file(file_id)
    icon_path = Session.path(uid, "icon.png")
    await file.download_to_drive(icon_path)
    Session.set(uid, "icon_path", icon_path)

    await msg.edit_text(
        "✅ Icon diterima!\n\n"
        "🖼️ Langkah 5/5 — Kirim *splash screen* (PNG portrait)\n"
        "Atau /skip buat pakai splash original",
        parse_mode="Markdown",
    )
    return WAIT_SPLASH


async def skip_icon(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    Session.set(uid, "icon_path", None)
    await update.message.reply_text(
        "⏭️ Icon diskip.\n\n"
        "🖼️ Langkah 5/5 — Kirim *splash screen* (PNG portrait)\n"
        "Atau /skip buat pakai splash original",
        parse_mode="Markdown",
    )
    return WAIT_SPLASH


# ════════════════════════════════════════
# Step 5: Splash
# ════════════════════════════════════════
async def receive_splash(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid   = update.effective_user.id
    photo = update.message.photo
    doc   = update.message.document

    file_id = None
    if photo:
        file_id = photo[-1].file_id
    elif doc and doc.mime_type in ("image/png", "image/jpeg", "image/webp"):
        file_id = doc.file_id
    else:
        await update.message.reply_text("❌ Kirim gambar PNG/JPG ya, atau /skip")
        return WAIT_SPLASH

    msg = await update.message.reply_text("⏳ Downloading splash...")
    file = await ctx.bot.get_file(file_id)
    splash_path = Session.path(uid, "splash.png")
    await file.download_to_drive(splash_path)
    Session.set(uid, "splash_path", splash_path)

    await msg.edit_text("✅ Splash diterima!")
    await show_confirm(update, ctx, uid)
    return WAIT_CONFIRM


async def skip_splash(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    Session.set(uid, "splash_path", None)
    await show_confirm(update, ctx, uid)
    return WAIT_CONFIRM


async def show_confirm(update, ctx, uid):
    s = Session.get_all(uid)
    await update.message.reply_text(
        "📋 *Ringkasan Konfigurasi:*\n\n"
        f"📱 Nama App : `{s.get('app_name', '-')}`\n"
        f"📦 Package  : `{s.get('pkg_name') or 'Original'}`\n"
        f"🎨 Icon     : {'✅ Custom' if s.get('icon_path') else '⏭️ Original'}\n"
        f"🖼️ Splash   : {'✅ Custom' if s.get('splash_path') else '⏭️ Original'}\n\n"
        "Ketik *yes* buat mulai build, atau /cancel buat batal",
        parse_mode="Markdown",
    )


# ════════════════════════════════════════
# Step 6: Confirm → Build
# ════════════════════════════════════════
async def confirm_build(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    text = update.message.text.strip().lower()

    if text not in ("yes", "y", "ya", "iya", "yep", "yoi", "gas"):
        await update.message.reply_text('Ketik "yes" buat konfirmasi atau /cancel buat batal.')
        return WAIT_CONFIRM

    s = Session.get_all(uid)
    msg = await update.message.reply_text(
        "⚙️ *Build dimulai!*\n\n"
        "```\n[00%] Initializing...\n```",
        parse_mode="Markdown",
    )

    config = {
        "app_name":     s["app_name"],
        "package_name": s.get("pkg_name"),
        "version_name": "1.0.0",
        "version_code": "1",
        "f_icon":    bool(s.get("icon_path")),
        "f_splash":  bool(s.get("splash_path")),
        "f_pkg":     bool(s.get("pkg_name")),
        "f_label":   True,
        "f_sign":    True,
        "f_zip":     True,
        "f_debug":   False,
        "f_wm":      False,
    }

    output_dir = Session.path(uid, "output")
    os.makedirs(output_dir, exist_ok=True)

    log_lines = []

    async def progress_cb(pct, text, log_type="info"):
        icon = "✅" if log_type == "success" else ("❌" if log_type == "error" else "⏳")
        log_lines.append(f"{icon} {text}")
        # Update message setiap ada progress
        preview = "\n".join(log_lines[-6:])  # Tampilkan 6 baris terakhir
        try:
            await msg.edit_text(
                f"⚙️ *Building... {pct}%*\n\n"
                f"```\n{preview}\n```",
                parse_mode="Markdown",
            )
        except Exception:
            pass  # Ignore edit rate limit

    try:
        builder = ApkBuilder(
            job_id=str(uid),
            job_dir=Session.dir(uid),
            apk_path=s["apk_path"],
            icon_path=s.get("icon_path"),
            splash_path=s.get("splash_path"),
            config=config,
            output_dir=output_dir,
            progress_cb=progress_cb,
        )

        # Run di thread biar gak block event loop
        loop = asyncio.get_event_loop()
        output_apk = await loop.run_in_executor(None, builder.run_sync)

        await msg.edit_text(
            "✅ *Build Selesai!*\n\n"
            f"📱 App: `{config['app_name']}`\n"
            f"📦 Package: `{config.get('package_name') or 'Original'}`\n\n"
            "⬇️ Mengirim APK...",
            parse_mode="Markdown",
        )

        # Send APK file
        safe_name = config["app_name"].replace(" ", "_")
        with open(output_apk, "rb") as f:
            await update.message.reply_document(
                document=f,
                filename=f"{safe_name}_custom.apk",
                caption=(
                    f"🎉 *{config['app_name']}* siap!\n"
                    f"📦 `{config.get('package_name') or 'original package'}`\n"
                    "✅ Signed & zipaligned"
                ),
                parse_mode="Markdown",
            )

        await msg.edit_text("✅ *Done! APK udah dikirim di atas* 👆", parse_mode="Markdown")

    except Exception as e:
        log.error(f"Build error uid={uid}: {e}", exc_info=True)
        await msg.edit_text(
            f"❌ *Build gagal!*\n\n`{str(e)[:300]}`\n\nCoba lagi dengan /custom",
            parse_mode="Markdown",
        )

    finally:
        Session.clear(uid)

    return ConversationHandler.END


# ════════════════════════════════════════
# /cancel
# ════════════════════════════════════════
async def cmd_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    Session.clear(uid)
    await update.message.reply_text(
        "❌ Proses dibatalkan.\n\nKetik /custom buat mulai lagi."
    )
    return ConversationHandler.END


# ════════════════════════════════════════
# Helpers
# ════════════════════════════════════════
def validate_package(pkg: str) -> bool:
    import re
    return bool(re.match(r'^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*){1,}$', pkg))


# ════════════════════════════════════════
# Main
# ════════════════════════════════════════
def main():
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN environment variable tidak di-set!")

    app_bot = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("custom", cmd_custom)],
        states={
            WAIT_APK:      [MessageHandler(filters.Document.ALL, receive_apk)],
            WAIT_APP_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_app_name)],
            WAIT_PKG_NAME: [
                CommandHandler("skip", skip_pkg_name),
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_pkg_name),
            ],
            WAIT_ICON: [
                CommandHandler("skip", skip_icon),
                MessageHandler(filters.PHOTO | filters.Document.IMAGE, receive_icon),
            ],
            WAIT_SPLASH: [
                CommandHandler("skip", skip_splash),
                MessageHandler(filters.PHOTO | filters.Document.IMAGE, receive_splash),
            ],
            WAIT_CONFIRM: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_build),
            ],
        },
        fallbacks=[CommandHandler("cancel", cmd_cancel)],
        allow_reentry=True,
    )

    app_bot.add_handler(CommandHandler("start", cmd_start))
    app_bot.add_handler(CommandHandler("help", cmd_help))
    app_bot.add_handler(conv)

    log.info("Bot started polling...")
    app_bot.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
