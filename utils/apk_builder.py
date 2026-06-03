"""
utils/apk_builder.py
Core APK modification pipeline — sync version for use with run_in_executor.
"""

import os
import re
import shutil
import subprocess
import asyncio
import xml.etree.ElementTree as ET
from PIL import Image

APKTOOL   = "apktool"
ZIPALIGN  = "zipalign"
APKSIGNER = "apksigner"
KEYSTORE  = os.path.join(os.path.dirname(__file__), "debug.keystore")

ICON_DENSITIES = {
    "mipmap-mdpi":    48,
    "mipmap-hdpi":    72,
    "mipmap-xhdpi":   96,
    "mipmap-xxhdpi":  144,
    "mipmap-xxxhdpi": 192,
}
ICON_NAMES = ["ic_launcher.png", "ic_launcher_round.png", "icon.png"]


class ApkBuilder:
    def __init__(self, job_id, job_dir, apk_path,
                 icon_path, splash_path, config,
                 output_dir, progress_cb):
        self.job_id      = job_id
        self.job_dir     = job_dir
        self.apk_path    = apk_path
        self.icon_path   = icon_path
        self.splash_path = splash_path
        self.config      = config
        self.output_dir  = output_dir
        self._cb         = progress_cb   # async or sync coroutine
        self.decompiled  = os.path.join(job_dir, "decompiled")

        # Event loop reference (set in run_sync)
        self._loop = None

    # ── Sync entry point (called via run_in_executor) ──────────────
    def run_sync(self) -> str:
        self._loop = asyncio.new_event_loop()
        try:
            return self._loop.run_until_complete(self._run())
        finally:
            self._loop.close()

    # ── Async pipeline ──────────────────────────────────────────────
    async def _run(self) -> str:
        await self._prog(10, "Decompiling APK...")
        self._decompile()

        await self._prog(25, "Decompile selesai ✓", "success")
        await self._prog(30, "Patching AndroidManifest...")
        self._patch_manifest()

        await self._prog(38, "Patching strings.xml...")
        self._patch_strings()

        if self.config.get("f_icon") and self.icon_path:
            await self._prog(45, "Mengganti icons...")
            self._replace_icons()
            await self._prog(55, "Icons replaced ✓", "success")

        if self.config.get("f_splash") and self.splash_path:
            await self._prog(58, "Mengganti splash screen...")
            self._replace_splash()
            await self._prog(63, "Splash replaced ✓", "success")

        if self.config.get("f_wm"):
            await self._prog(65, "Menghapus watermark...")
            self._remove_watermark()

        await self._prog(70, "Recompiling APK...")
        apk_unsigned = self._recompile()

        await self._prog(83, "Recompile selesai ✓", "success")

        if self.config.get("f_zip", True):
            await self._prog(86, "Zipalign...")
            apk_unsigned = self._zipalign(apk_unsigned)

        if self.config.get("f_sign", True):
            await self._prog(91, "Signing APK...")
            apk_signed = self._sign(apk_unsigned)
        else:
            apk_signed = apk_unsigned

        await self._prog(99, "APK signed & verified ✓", "success")
        return apk_signed

    # ── Progress helper ─────────────────────────────────────────────
    async def _prog(self, pct, msg, log_type="info"):
        import inspect
        if inspect.iscoroutinefunction(self._cb):
            await self._cb(pct, msg, log_type)
        else:
            self._cb(pct, msg, log_type)

    # ── Decompile ───────────────────────────────────────────────────
    def _decompile(self):
        self._run_cmd([APKTOOL, "d", self.apk_path,
                       "-o", self.decompiled, "--force"])

    # ── Patch Manifest ──────────────────────────────────────────────
    def _patch_manifest(self):
        manifest = os.path.join(self.decompiled, "AndroidManifest.xml")
        if not os.path.exists(manifest):
            return
        with open(manifest, "r", encoding="utf-8") as f:
            content = f.read()

        if self.config.get("f_pkg") and self.config.get("package_name"):
            old_pkg = self._get_current_package(content)
            if old_pkg:
                content = content.replace(old_pkg, self.config["package_name"])

        content = re.sub(r'android:versionName="[^"]*"',
                         f'android:versionName="{self.config.get("version_name","1.0.0")}"',
                         content)
        content = re.sub(r'android:versionCode="[^"]*"',
                         f'android:versionCode="{self.config.get("version_code","1")}"',
                         content)
        with open(manifest, "w", encoding="utf-8") as f:
            f.write(content)

    # ── Patch Strings ───────────────────────────────────────────────
    def _patch_strings(self):
        if not self.config.get("f_label"):
            return
        for path in self._find_strings_xml():
            self._patch_app_name_in_strings(path)

    def _find_strings_xml(self):
        results = []
        res_dir = os.path.join(self.decompiled, "res")
        if not os.path.exists(res_dir):
            return results
        for root, _, files in os.walk(res_dir):
            for fname in files:
                if fname == "strings.xml":
                    results.append(os.path.join(root, fname))
        return results

    def _patch_app_name_in_strings(self, path):
        try:
            tree = ET.parse(path)
            root = tree.getroot()
            changed = False
            for elem in root.findall("string"):
                if elem.get("name", "") in ("app_name", "application_name", "app_title"):
                    elem.text = self.config["app_name"]
                    changed = True
            if changed:
                tree.write(path, encoding="utf-8", xml_declaration=True)
        except Exception:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            content = re.sub(
                r'(<string name="app_name">)[^<]*(</string>)',
                rf'\g<1>{self.config["app_name"]}\g<2>',
                content,
            )
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)

    # ── Replace Icons ───────────────────────────────────────────────
    def _replace_icons(self):
        res_dir = os.path.join(self.decompiled, "res")
        if not os.path.exists(res_dir):
            return
        icon_img = Image.open(self.icon_path).convert("RGBA")
        for density_folder, size in ICON_DENSITIES.items():
            folder_path = os.path.join(res_dir, density_folder)
            if not os.path.exists(folder_path):
                continue
            for icon_name in ICON_NAMES:
                dest = os.path.join(folder_path, icon_name)
                if os.path.exists(dest):
                    icon_img.resize((size, size), Image.LANCZOS).save(dest, "PNG")

    # ── Replace Splash ──────────────────────────────────────────────
    def _replace_splash(self):
        res_dir = os.path.join(self.decompiled, "res")
        if not os.path.exists(res_dir):
            return
        splash_names = {"splash.png", "splash_screen.png",
                        "bg_splash.png", "launch_screen.png"}
        splash_img = Image.open(self.splash_path).convert("RGBA")
        for root, _, files in os.walk(res_dir):
            for fname in files:
                if fname.lower() in splash_names:
                    splash_img.save(os.path.join(root, fname), "PNG")

    # ── Remove Watermark ────────────────────────────────────────────
    def _remove_watermark(self):
        wm_keywords = ["gameguardian", "game guardian"]
        for path in self._find_strings_xml():
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
                for kw in wm_keywords:
                    content = re.sub(
                        rf'(<string[^>]*>)[^<]*{re.escape(kw)}[^<]*(</string>)',
                        rf'\g<1>{self.config["app_name"]}\g<2>',
                        content, flags=re.IGNORECASE,
                    )
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
            except Exception:
                pass

    # ── Recompile ───────────────────────────────────────────────────
    def _recompile(self):
        safe = re.sub(r"[^\w\-]", "_", self.config["app_name"])
        out  = os.path.join(self.output_dir, f"{safe}_unsigned.apk")
        self._run_cmd([APKTOOL, "b", self.decompiled, "-o", out, "--force-all"])
        return out

    # ── Zipalign ────────────────────────────────────────────────────
    def _zipalign(self, apk_path):
        aligned = apk_path.replace("_unsigned.apk", "_aligned.apk")
        self._run_cmd([ZIPALIGN, "-v", "-p", "4", apk_path, aligned])
        os.remove(apk_path)
        return aligned

    # ── Sign ────────────────────────────────────────────────────────
    def _sign(self, apk_path):
        signed = apk_path.replace("_aligned.apk", "_signed.apk") \
                          .replace("_unsigned.apk", "_signed.apk")
        if not os.path.exists(KEYSTORE):
            self._generate_keystore()
        self._run_cmd([
            APKSIGNER, "sign",
            "--ks", KEYSTORE,
            "--ks-pass", "pass:android",
            "--key-pass", "pass:android",
            "--out", signed,
            apk_path,
        ])
        os.remove(apk_path)
        return signed

    def _generate_keystore(self):
        self._run_cmd([
            "keytool", "-genkeypair",
            "-v", "-keystore", KEYSTORE,
            "-alias", "androiddebugkey",
            "-keyalg", "RSA", "-keysize", "2048",
            "-validity", "10000",
            "-storepass", "android", "-keypass", "android",
            "-dname", "CN=Android Debug,O=Android,C=US",
        ], check=False)

    # ── Shell runner ────────────────────────────────────────────────
    def _run_cmd(self, cmd, check=True):
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if check and result.returncode != 0:
            raise RuntimeError(
                f"Command failed: {' '.join(cmd)}\n{result.stderr[-400:]}"
            )
        return result

    def _get_current_package(self, content):
        m = re.search(r'package="([^"]+)"', content)
        return m.group(1) if m else None
