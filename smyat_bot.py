import os
import json
import io
import math
import random
import re
import urllib.request
import urllib.parse
import subprocess
import tempfile
from datetime import datetime, timedelta
from collections import Counter
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
from telegram.helpers import escape_markdown
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps, ImageEnhance, ExifTags
import qrcode

# ====================== الإعدادات ======================
TOKEN = "8507733711:AAEitwZiTIgfOF-pkkm49lkR-6yzhoYePTQ"          # ← توكن البوت
ADMIN_ID = 6917006941   # ← ID الأدمن الأول
ADMIN_ID_2 = 6454166895 # ← ID الأدمن الثاني
ADMINS = [ADMIN_ID, ADMIN_ID_2]
DATA_FILE = "users.json"
FEEDBACK_FILE = "feedback.json"

maintenance_mode = False
update_mode = False

# ====================== الكيبورد الرئيسي ======================
MAIN_KEYBOARD = ReplyKeyboardMarkup([
    [KeyboardButton("🔳 QR Code"), KeyboardButton("📄 صور لـ PDF")],
    [KeyboardButton("💧 علامة مائية"), KeyboardButton("🎨 فلاتر الصور")],
    [KeyboardButton("📐 تصغير ذكي"), KeyboardButton("⚫ أبيض وأسود")],
    [KeyboardButton("✨ تحسين تلقائي"), KeyboardButton("⭕ قص دائري")],
    [KeyboardButton("📸 بيانات الصورة"), KeyboardButton("🪞 مرآة")],
    [KeyboardButton("📡 معلومات مستخدم"), KeyboardButton("🆔 معرفي")],
    [KeyboardButton("🔗 اختصار رابط"), KeyboardButton("🧠 تلخيص نص")],
    [KeyboardButton("📥 تحميل فيديو"), KeyboardButton("📄 نص لـ PDF")],
    [KeyboardButton("💬 ملاحظة"), KeyboardButton("👤 حسابي")],
    [KeyboardButton("🎁 هدية يومية"), KeyboardButton("💎 VIP")],
    [KeyboardButton("🏆 المتصدرين"), KeyboardButton("📋 المساعدة")]
], resize_keyboard=True)

def get_admin_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 الإحصائيات", callback_data="admin_stats"),
         InlineKeyboardButton("💎 لائحة VIP", callback_data="admin_listvip")],
        [InlineKeyboardButton("🚫 حظر مستخدم", callback_data="admin_ban"),
         InlineKeyboardButton("✅ فك حظر", callback_data="admin_unban")],
        [InlineKeyboardButton("👥 المحظورين", callback_data="admin_banlist"),
         InlineKeyboardButton("📢 رسالة جماعية", callback_data="admin_broadcast")],
        [InlineKeyboardButton("➕ إضافة VIP", callback_data="admin_addvip"),
         InlineKeyboardButton("➖ حذف VIP", callback_data="admin_removevip")],
        [InlineKeyboardButton("🔍 بحث عن مستخدم", callback_data="admin_search"),
         InlineKeyboardButton("📨 رسالة لمستخدم", callback_data="admin_msguser")],
        [InlineKeyboardButton("📋 قائمة المستخدمين", callback_data="admin_userslist"),
         InlineKeyboardButton("🎁 هدية جماعية", callback_data="admin_massgift")],
        [InlineKeyboardButton("🧹 تنظيف البيانات", callback_data="admin_prune"),
         InlineKeyboardButton("🛠️ وضع الصيانة", callback_data="admin_maintenance")],
        [InlineKeyboardButton("🔄 تفعيل التحديث", callback_data="admin_toggleupdate"),
         InlineKeyboardButton("📢 إشعار بالتحديث", callback_data="admin_update_notify")],
        [InlineKeyboardButton("💬 عرض الملاحظات", callback_data="admin_feedbacks"),
         InlineKeyboardButton("🗑️ مسح الملاحظات", callback_data="admin_clearfeedback")],
        [InlineKeyboardButton("🔙 إغلاق", callback_data="admin_back")]
    ])

# ====================== دوال الملفات ======================
def load_data():
    default = {"users": [], "log": [], "vip": {}, "banned": [], "update_text": ""}
    if not os.path.exists(DATA_FILE):
        return default
    try:
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        for key in default:
            if key not in data:
                data[key] = default[key]
        return data
    except Exception as e:
        print(f"Error loading data: {e}")
        return default

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def load_feedback():
    if not os.path.exists(FEEDBACK_FILE):
        return []
    try:
        with open(FEEDBACK_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return []

def save_feedback(fb_list):
    with open(FEEDBACK_FILE, 'w', encoding='utf-8') as f:
        json.dump(fb_list, f, ensure_ascii=False, indent=4)

def get_update_text():
    return load_data().get("update_text", "")

def set_update_text(text):
    data = load_data()
    data["update_text"] = text
    save_data(data)

def is_banned(user_id):
    return user_id in load_data().get("banned", [])

def is_vip(user_id):
    data = load_data()
    uid = str(user_id)
    if uid not in data.get("vip", {}):
        return False
    try:
        return datetime.strptime(data["vip"][uid], "%Y-%m-%d") > datetime.now()
    except:
        return False

def cancel_modes(context):
    keys = ["pdf_mode", "pdf_files", "filter_type", "watermark_mode",
            "resize_mode", "bw_mode", "admin_action", "admin_waiting",
            "auto_enhance_mode", "circle_crop_mode", "exif_mode",
            "mirror_mode", "wave_mode", "pixelate_mode", "chroma_key_mode", "chroma_color"]
    for key in keys:
        context.user_data.pop(key, None)

def get_user_log(data, user_id):
    return next((u for u in data["log"] if u.get("id") == user_id), {"coins": 0, "total": 0})

def update_user_log(data, user_id, updated):
    for i, u in enumerate(data["log"]):
        if u.get("id") == user_id:
            data["log"][i] = updated
            return
    data["log"].append(updated)

# ====================== دوال المعالجة (محسّنة) ======================
def apply_bw(img):
    bw = img.convert("L")
    bw = ImageOps.autocontrast(bw, cutoff=1)
    bw = ImageEnhance.Contrast(bw).enhance(1.4)
    bw = bw.filter(ImageFilter.UnsharpMask(radius=1.5, percent=120, threshold=3))
    return bw

def apply_smartresize(img, max_size=1080):
    w, h = img.size
    if max(w, h) <= max_size:
        return img
    ratio = max_size / max(w, h)
    new_w = int(w * ratio)
    new_h = int(h * ratio)
    resized = img.resize((new_w, new_h), Image.LANCZOS)
    return resized.filter(ImageFilter.UnsharpMask(radius=0.5, percent=80, threshold=2))

def apply_watermark(img, text):
    img = img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font_size = max(int(min(img.width, img.height) / 6), 40)
    try:
        font = ImageFont.truetype("arial.ttf", font_size)
    except:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = img.width - w - 30
    y = img.height - h - 30
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))
    return Image.alpha_composite(img, overlay).convert("RGB")

def apply_4k_upscale(img):
    w, h = img.size
    if w >= 3840 and h >= 2160:
        return img.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=3))
    ratio = min(3840 / w, 2160 / h)
    upscaled = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
    upscaled = upscaled.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=3))
    return ImageEnhance.Contrast(upscaled).enhance(1.2)

def apply_sketch(img):
    gray = img.convert("L")
    inverted = ImageOps.invert(gray)
    blurred = inverted.filter(ImageFilter.GaussianBlur(15))
    sketch = Image.blend(gray, blurred, alpha=0.5)
    return ImageEnhance.Contrast(sketch).enhance(2.0).convert("RGB")

def apply_oldfilm(img):
    gray = img.convert("L")
    sepia = ImageOps.colorize(gray, black=(0, 0, 0), white=(255, 240, 192))
    pixels = sepia.load()
    for i in range(sepia.width):
        for j in range(sepia.height):
            noise = random.randint(-30, 30)
            r, g, b = pixels[i, j]
            pixels[i, j] = (max(0, min(255, r + noise)),
                            max(0, min(255, g + noise)),
                            max(0, min(255, b + noise)))
    return sepia

def apply_auto_enhance(img):
    img = ImageOps.autocontrast(img, cutoff=2)
    img = ImageEnhance.Color(img).enhance(1.2)
    img = ImageEnhance.Sharpness(img).enhance(1.5)
    img = ImageEnhance.Brightness(img).enhance(1.1)
    return img

def circle_crop(img):
    size = min(img.size)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    left = (img.width - size) // 2
    top = (img.height - size) // 2
    img = img.crop((left, top, left + size, top + size))
    result = Image.new("RGBA", (size, size))
    result.paste(img, (0, 0), mask)
    return result

def apply_mirror(img):
    w, h = img.size
    left = img.crop((0, 0, w // 2, h))
    right = left.transpose(Image.FLIP_LEFT_RIGHT)
    mirrored = Image.new("RGB", (w, h))
    mirrored.paste(left, (0, 0))
    mirrored.paste(right, (w // 2, 0))
    return mirrored

def apply_wave(img, amplitude=10, frequency=2):
    w, h = img.size
    result = Image.new("RGB", (w, h))
    for x in range(w):
        dy = int(amplitude * math.sin(2 * math.pi * frequency * x / w))
        column = img.crop((x, 0, x + 1, h))
        result.paste(column, (x, dy))
    return result

def apply_pixelate(img, block_size=20):
    w, h = img.size
    small = img.resize((w // block_size, h // block_size), Image.NEAREST)
    return small.resize((w, h), Image.NEAREST)

def chroma_key_remove(img, color=(0, 255, 0), tolerance=60):
    img = img.convert("RGBA")
    data = img.getdata()
    new_data = []
    for item in data:
        r, g, b, a = item
        if (abs(r - color[0]) < tolerance and
            abs(g - color[1]) < tolerance and
            abs(b - color[2]) < tolerance):
            new_data.append((0, 0, 0, 0))
        else:
            new_data.append(item)
    img.putdata(new_data)
    return img

def apply_charcoal(img):
    """فلتر فحم احترافي: حواف بارزة + تباين عالي + نسيج ورقي"""
    gray = img.convert("L")
    gray = ImageOps.autocontrast(gray, cutoff=2)
    edges = gray.filter(ImageFilter.CONTOUR)
    edges = ImageEnhance.Contrast(edges).enhance(2.5)
    charcoal = Image.blend(gray, edges, alpha=0.6)
    charcoal = ImageEnhance.Contrast(charcoal).enhance(2.0)
    pixels = charcoal.load()
    for i in range(charcoal.width):
        for j in range(charcoal.height):
            noise = random.randint(-20, 20)
            val = pixels[i, j] + noise
            pixels[i, j] = max(0, min(255, val))
    return charcoal.convert("RGB")

def apply_cartoon(img):
    """فلتر كرتوني احترافي: ألوان مسطحة + حواف سوداء نظيفة"""
    smooth = img.filter(ImageFilter.MedianFilter(5))
    edges = smooth.filter(ImageFilter.CONTOUR)
    edges = ImageEnhance.Contrast(edges).enhance(3.0)
    edges = edges.convert("L")
    quantized = smooth.quantize(colors=12).convert("RGB")
    edge_mask = edges.point(lambda x: 255 - x)
    edge_mask = edge_mask.convert("L")
    cartoon = Image.composite(
        Image.new("RGB", img.size, (0, 0, 0)),
        quantized,
        edge_mask
    )
    cartoon = ImageEnhance.Color(cartoon).enhance(1.3)
    cartoon = ImageEnhance.Contrast(cartoon).enhance(1.1)
    return cartoon

def extract_exif(img_bytes):
    try:
        img = Image.open(img_bytes)
        exif = img._getexif()
        if not exif:
            return "❌ لا توجد بيانات."
        info = []
        for tag, val in exif.items():
            name = ExifTags.TAGS.get(tag, tag)
            if name in ["Make","Model","DateTime","ExposureTime","FNumber","ISOSpeedRatings","FocalLength","GPSInfo"]:
                if isinstance(val, bytes): val = val.decode()
                info.append(f"• {name}: {val}")
        return "\n".join(info) if info else "❌ بيانات محدودة."
    except Exception as e:
        return f"❌ خطأ: {e}"

# --- تحميل الفيديو (yt-dlp) ---
async def download_video_command(update, context):
    if not context.args:
        await update.message.reply_text(
            "📌 **الاستعمال:**\n`/download <رابط الفيديو>`\n\n"
            "يدعم: يوتيوب، انستغرام، فيسبوك، تيك توك، تويتر...",
            parse_mode="Markdown"
        )
        return
    url = context.args[0]
    msg = await update.message.reply_text("⏳ جاري تحميل الفيديو...")
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "%(title)s.%(ext)s")
            result = subprocess.run(
                ["yt-dlp", "-f", "best[filesize<50M]", "-o", output_path, url],
                capture_output=True, text=True, timeout=180
            )
            if result.returncode != 0 or not any(f.endswith('.mp4') for f in os.listdir(tmpdir)):
                result = subprocess.run(
                    ["yt-dlp", "-f", "worst", "-o", output_path, url],
                    capture_output=True, text=True, timeout=180
                )
            files = os.listdir(tmpdir)
            video_files = [f for f in files if f.endswith('.mp4')]
            if not video_files:
                video_files = [f for f in files if os.path.splitext(f)[1] in ('.mp4', '.webm', '.mkv')]
            if not video_files:
                await msg.edit_text("❌ فشل التحميل. تأكد من الرابط أو صلاحية الفيديو.")
                return
            video_path = os.path.join(tmpdir, video_files[0])
            file_size = os.path.getsize(video_path)
            if file_size > 50 * 1024 * 1024:
                await msg.edit_text("⚠️ الفيديو كبير جداً (أكثر من 50 ميغا). جرب رابطاً آخر.")
                return
            with open(video_path, 'rb') as f:
                await update.message.reply_video(
                    video=f,
                    caption="✅ تم التحميل",
                    supports_streaming=True
                )
            await msg.delete()
    except FileNotFoundError:
        await msg.edit_text(
            "❌ مكتبة `yt-dlp` غير مثبتة.\n"
            "اكتب في الطرفية: `pip install yt-dlp`",
            parse_mode="Markdown"
        )
    except Exception as e:
        await msg.edit_text(f"❌ خطأ: {str(e)[:200]}")

# --- ميزات النصوص ---
async def myid_command(update, context):
    user = update.effective_user
    await update.message.reply_text(
        f"🆔 **معرفك:**\n"
        f"• **ID:** `{user.id}`\n"
        f"• **الاسم:** {user.full_name}\n"
        f"• **المعرف:** @{user.username if user.username else 'لا يوجد'}",
        parse_mode="Markdown"
    )

async def userinfo_command(update, context):
    if not context.args:
        await update.message.reply_text("📌 **الاستعمال:**\n`/userinfo @username` أو `/userinfo 123456789`", parse_mode="Markdown")
        return
    target = context.args[0]
    try:
        if target.isdigit():
            target = int(target)
        user = await context.bot.get_chat(target)
        info = f"🆔 **ID:** `{user.id}`\n"
        info += f"👤 **الاسم:** {user.full_name}\n"
        info += f"📛 **المعرف:** @{user.username if user.username else 'لا يوجد'}\n"
        info += f"📝 **النبذة:** {user.bio if user.bio else 'لا يوجد'}"
        photos = await user.get_profile_photos(limit=1)
        if photos.total_count > 0:
            await update.message.reply_photo(photo=photos.photos[0][-1].file_id, caption=info, parse_mode="Markdown")
        else:
            await update.message.reply_text(info, parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ لم يتم العثور على المستخدم. تأكد من المعرف.\nخطأ: {e}")

async def shorten_command(update, context):
    if not context.args:
        await update.message.reply_text("📌 **الاستعمال:**\n`/shorten https://example.com`", parse_mode="Markdown")
        return
    url = context.args[0]
    try:
        api_url = "http://tinyurl.com/api-create.php?url=" + urllib.parse.quote(url)
        with urllib.request.urlopen(api_url) as response:
            short_url = response.read().decode()
        await update.message.reply_text(f"✅ **الرابط المختصر:**\n{short_url}")
    except Exception as e:
        await update.message.reply_text(f"❌ فشل اختصار الرابط: {e}")

async def summarize_command(update, context):
    if not context.args:
        await update.message.reply_text("📌 **الاستعمال:**\n`/summarize النص الطويل`", parse_mode="Markdown")
        return
    text = " ".join(context.args)
    sentences = re.split(r'[.۔!\n]+', text)
    sentences = [s.strip() for s in sentences if len(s.strip()) > 10]
    if len(sentences) <= 3:
        await update.message.reply_text(f"📝 **النص قصير بالفعل:**\n{text[:500]}", parse_mode="Markdown")
        return
    words = re.findall(r'\w+', text.lower())
    word_freq = Counter(words)
    sentence_scores = {}
    for i, sent in enumerate(sentences):
        score = sum(word_freq.get(w.lower(), 0) for w in re.findall(r'\w+', sent))
        sentence_scores[i] = score
    top_sentences = sorted(sentence_scores.items(), key=lambda x: x[1], reverse=True)[:3]
    top_sentences.sort(key=lambda x: x[0])
    summary = ". ".join(sentences[i] for i, _ in top_sentences) + "."
    await update.message.reply_text(f"🧠 **الملخص:**\n{summary}", parse_mode="Markdown")

async def text2pdf_command(update, context):
    if not context.args:
        await update.message.reply_text(
            "📌 **الاستعمال:**\n`/text2pdf عنوان_الملف النص`\n"
            "مثال: `/text2pdf مقالتي هذا نص طويل...`",
            parse_mode="Markdown"
        )
        return
    parts = " ".join(context.args).split(maxsplit=1)
    title = parts[0] if len(parts) > 0 else "مستند"
    text = parts[1] if len(parts) > 1 else ""
    if not text:
        await update.message.reply_text("❌ المرجو كتابة النص بعد العنوان.")
        return
    try:
        font_size = 20
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except:
            font = ImageFont.load_default()
        max_width = 500
        lines = []
        words = text.split()
        current_line = ""
        for word in words:
            test_line = f"{current_line} {word}".strip()
            bbox = font.getbbox(test_line)
            if bbox[2] - bbox[0] <= max_width:
                current_line = test_line
            else:
                lines.append(current_line)
                current_line = word
        if current_line:
            lines.append(current_line)
        line_height = font_size + 10
        img_height = max(800, (len(lines) + 2) * line_height + 100)
        img = Image.new("RGB", (600, img_height), "white")
        draw = ImageDraw.Draw(img)
        title_font_size = 30
        try:
            title_font = ImageFont.truetype("arial.ttf", title_font_size)
        except:
            title_font = ImageFont.load_default()
        draw.text((50, 40), title, fill="black", font=title_font)
        draw.line((50, 80, 550, 80), fill="gray", width=2)
        y = 100
        for line in lines:
            draw.text((50, y), line, fill="black", font=font)
            y += line_height
        bio = io.BytesIO()
        img.save(bio, format="PDF", save_all=True)
        bio.seek(0)
        await update.message.reply_document(document=bio, filename=f"{title}.pdf")
    except Exception as e:
        await update.message.reply_text(f"❌ خطأ: {e}")

# ====================== الأوامر الأساسية ======================
async def start(update, context):
    global update_mode
    if maintenance_mode and update.effective_user.id not in ADMINS:
        await update.message.reply_text("🛠️ البوت في وضع الصيانة حالياً، يرجى العودة لاحقاً.")
        return
    user = update.effective_user
    data = load_data()
    if user.id not in data["users"]:
        data["users"].append(user.id)
        data["log"].append({"id": user.id, "time": str(datetime.now()), "coins": 10, "last_daily": "", "total": 0})
        save_data(data)
    if update_mode and user.id not in ADMINS:
        update_text = get_update_text()
        msg = "📢 **تحديث جديد!**\n\n" + (update_text if update_text.strip() else "تم إضافة ميزات جديدة، الرجاء الضغط على الزر لاستخدام البوت.")
        keyboard = ReplyKeyboardMarkup([[KeyboardButton("/start")]], resize_keyboard=True)
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=keyboard)
        return
    welcome = f"👋 أهلا {user.first_name}!\n\n"
    update_text = get_update_text()
    if update_text.strip():
        welcome += f"📢 **آخر التحديثات:**\n{update_text}\n\n───\n\n"
    welcome += "اختر من الأزرار 👇"
    await update.message.reply_text(welcome, parse_mode="Markdown", reply_markup=MAIN_KEYBOARD)

async def help_command(update, context):
    cancel_modes(context)
    await update.message.reply_text(
        "📋 **الأوامر المتاحة:**\n"
        "🔳 `/qr <رابط>` — QR Code\n📄 `/pdf` — تجميع PDF\n"
        "💧 `/watermark <نص>` — علامة مائية\n📐 `/resize` — تصغير ذكي\n"
        "⚫ `/bw` — أبيض وأسود\n🎨 `/filters` — فلاتر الصور\n"
        "✨ `/enhance` — تحسين تلقائي\n⭕ `/circle` — قص دائري\n"
        "📸 `/exif` — بيانات الصورة\n🪞 `/mirror` — مرآة\n"
        "🌊 `/wave` — تموج\n🧩 `/pixelate` — فسيفساء\n"
        "🟢 `/chroma` — إزالة لون\n🖌️ `/charcoal` — رسم فحم\n"
        "📱 `/cartoon` — رسم كرتوني\n"
        "📡 `/userinfo` — معلومات مستخدم\n🆔 `/id` — معرفك\n"
        "🔗 `/shorten` — اختصار رابط\n🧠 `/summarize` — تلخيص نص\n"
        "📥 `/download` — تحميل فيديو\n📄 `/text2pdf` — نص لـ PDF\n"
        "💬 `/feedback` — ملاحظة\n❌ `/cancel` — إلغاء",
        parse_mode="Markdown", reply_markup=MAIN_KEYBOARD
    )

# ====================== أوامر الصور ======================
async def qr_command(update, context):
    cancel_modes(context)
    if not context.args:
        await update.message.reply_text("📌 **الاستعمال:**\n`/qr https://google.com`", parse_mode="Markdown")
        return
    text = " ".join(context.args)
    msg = await update.message.reply_text("⏳ كنصاوب QR...")
    try:
        qr = qrcode.QRCode(box_size=10, border=4, error_correction=qrcode.constants.ERROR_CORRECT_H)
        qr.add_data(text)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        bio = io.BytesIO()
        img.save(bio, 'PNG')
        bio.seek(0)
        await update.message.reply_photo(photo=bio, caption=f"✅ QR ديال:\n`{text}`", parse_mode="Markdown")
        await msg.delete()
    except Exception as e:
        await msg.edit_text(f"❌ خطأ: {str(e)}")

async def pdf_command(update, context):
    cancel_modes(context)
    context.user_data["pdf_mode"] = True
    context.user_data["pdf_files"] = []
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ إنهاء وصاوب PDF", callback_data="pdf_done")],
        [InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]
    ])
    await update.message.reply_text("📄 **وضع PDF شغال**\n\nصيفط الصور واحدة واحدة\nملي تسالي اضغط الزر 👇",
                                    parse_mode="Markdown", reply_markup=keyboard)

async def pdf_done_command(update, context):
    query = update.callback_query
    message = update.message or (query.message if query else None)
    if not message:
        return
    files = context.user_data.get("pdf_files", [])
    if not files:
        if query:
            await query.answer("❌ ما صيفطي حتى صورة", show_alert=True)
        else:
            await message.reply_text("❌ ما صيفطي حتى صورة")
        return
    if query:
        await query.answer("⏳ كنصاوب PDF...")
    msg = await message.reply_text(f"⏳ كنصاوب PDF من {len(files)} صورة...")
    try:
        images = [Image.open(f).convert('RGB') for f in files]
        bio = io.BytesIO()
        images[0].save(bio, format='PDF', save_all=True, append_images=images[1:])
        bio.seek(0)
        await message.reply_document(document=bio, filename="result.pdf", caption=f"✅ PDF واجد ({len(images)} صفحة)")
        await msg.delete()
    except Exception as e:
        await msg.edit_text(f"❌ خطأ: {str(e)}")
    cancel_modes(context)

async def watermark_command(update, context):
    cancel_modes(context)
    if not context.args:
        await update.message.reply_text("📌 **الاستعمال:**\n`/watermark النص ديالك`\nمن بعد صيفط الصورة", parse_mode="Markdown")
        return
    context.user_data["watermark_mode"] = " ".join(context.args)
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]])
    await update.message.reply_text(f"💧 **العلامة المائية:** `{' '.join(context.args)}`\n\nدابا صيفط الصورة 👇",
                                    parse_mode="Markdown", reply_markup=keyboard)

async def resize_command(update, context):
    cancel_modes(context)
    context.user_data["resize_mode"] = True
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]])
    await update.message.reply_text("📐 **تصغير ذكي**\n\nصيفط الصورة، غادي نصغروها لـ 1080px", parse_mode="Markdown", reply_markup=keyboard)

async def bw_command(update, context):
    cancel_modes(context)
    context.user_data["bw_mode"] = True
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]])
    await update.message.reply_text("⚫ **أبيض وأسود احترافي**\n\nصيفط الصورة 👇", parse_mode="Markdown", reply_markup=keyboard)

async def filters_menu(update, context):
    cancel_modes(context)
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✨ Sharpen", callback_data="filter_sharpen"),
         InlineKeyboardButton("🔥 4K", callback_data="filter_upscale")],
        [InlineKeyboardButton("📜 Sepia", callback_data="filter_sepia"),
         InlineKeyboardButton("🔄 Invert", callback_data="filter_invert")],
        [InlineKeyboardButton("✏️ رسم", callback_data="filter_sketch"),
         InlineKeyboardButton("📽️ فلم قديم", callback_data="filter_oldfilm")],
        [InlineKeyboardButton("🪞 مرآة", callback_data="filter_mirror"),
         InlineKeyboardButton("🌊 تموج", callback_data="filter_wave")],
        [InlineKeyboardButton("🧩 فسيفساء", callback_data="filter_pixelate"),
         InlineKeyboardButton("🖌️ فحم", callback_data="filter_charcoal")],
        [InlineKeyboardButton("📱 كرتوني", callback_data="filter_cartoon")],
        [InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]
    ])
    await update.message.reply_text("🎨 **اختار الفلتر:**\nمن بعد صيفط الصورة 👇", reply_markup=keyboard, parse_mode="Markdown")

async def auto_enhance_command(update, context):
    cancel_modes(context)
    context.user_data["auto_enhance_mode"] = True
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]])
    await update.message.reply_text("✨ **وضع التحسين التلقائي**\n\nصيفط الصورة وغادي نحسنها تلقائياً 👇",
                                    parse_mode="Markdown", reply_markup=keyboard)

async def circle_crop_cmd(update, context):
    cancel_modes(context)
    context.user_data["circle_crop_mode"] = True
    await update.message.reply_text("⭕ صيفط الصورة باش نقصها دائرية 👇",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]]))

async def exif_cmd(update, context):
    cancel_modes(context)
    context.user_data["exif_mode"] = True
    await update.message.reply_text("📸 صيفط الصورة باش نقرا بياناتها 👇",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]]))

async def mirror_cmd(update, context):
    cancel_modes(context)
    context.user_data["mirror_mode"] = True
    await update.message.reply_text("🪞 صيفط الصورة باش نعكسها 👇",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]]))

async def wave_cmd(update, context):
    cancel_modes(context)
    context.user_data["wave_mode"] = True
    await update.message.reply_text("🌊 صيفط الصورة باش نطبق التموج 👇",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]]))

async def pixelate_cmd(update, context):
    cancel_modes(context)
    context.user_data["pixelate_mode"] = True
    await update.message.reply_text("🧩 صيفط الصورة باش نعمل فسيفساء 👇",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]]))

async def chroma_cmd(update, context):
    cancel_modes(context)
    if not context.args:
        await update.message.reply_text("📌 **الاستعمال:**\n`/chroma red` أو `/chroma green`")
        return
    color_name = context.args[0].lower()
    colors = {"red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255), "white": (255, 255, 255), "black": (0, 0, 0)}
    if color_name not in colors:
        await update.message.reply_text("❌ الألوان المدعومة: red, green, blue, white, black")
        return
    context.user_data["chroma_key_mode"] = True
    context.user_data["chroma_color"] = colors[color_name]
    await update.message.reply_text(f"🟢 صيفط الصورة باش نزيل اللون **{color_name}** 👇",
        parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]]))

async def charcoal_cmd(update, context):
    cancel_modes(context)
    context.user_data["filter_type"] = "charcoal"
    await update.message.reply_text("🖌️ صيفط الصورة باش نطبق رسم الفحم 👇",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]]))

async def cartoon_cmd(update, context):
    cancel_modes(context)
    context.user_data["filter_type"] = "cartoon"
    await update.message.reply_text("📱 صيفط الصورة باش نحولها كرتونية 👇",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]]))

# ====================== حساب المستخدم ======================
async def account_command(update, context):
    user_id = update.effective_user.id
    data = load_data()
    user_log = get_user_log(data, user_id)
    vip_status = "✅ VIP" if is_vip(user_id) else "❌ عادي"
    await update.message.reply_text(
        f"👤 **حسابك**\n\n"
        f"💎 الرصيد: {vip_status}\n"
        f"🪙 النقاط: {user_log.get('coins', 0)}\n"
        f"📥 العمليات: {user_log.get('total', 0)}",
        parse_mode="Markdown", reply_markup=MAIN_KEYBOARD
    )

async def daily_command(update, context):
    user_id = update.effective_user.id
    data = load_data()
    user_log = get_user_log(data, user_id)
    today = datetime.now().strftime("%Y-%m-%d")
    if user_log.get("last_daily") == today:
        await update.message.reply_text("❌ خديتي الهدية ديال اليوم\n⏰ رجع غدا", reply_markup=MAIN_KEYBOARD)
        return
    coins_win = 20 if is_vip(user_id) else 10
    user_log["coins"] = user_log.get("coins", 0) + coins_win
    user_log["last_daily"] = today
    update_user_log(data, user_id, user_log)
    save_data(data)
    await update.message.reply_text(f"🎁 مبروك! ربحتي +{coins_win} نقطة\n🪙 رصيدك: {user_log['coins']}", reply_markup=MAIN_KEYBOARD)

async def top_command(update, context):
    data = load_data()
    top_users = sorted(data["log"], key=lambda x: x.get("coins", 0), reverse=True)[:10]
    reply = "🏆 **أعلى 10 نقاط:**\n\n"
    for i, u in enumerate(top_users, 1):
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."
        vip_badge = " 💎" if is_vip(u['id']) else ""
        reply += f"{medal} ID: `{u['id']}`{vip_badge} — {u.get('coins', 0)} نقطة\n"
    await update.message.reply_text(reply, parse_mode="Markdown", reply_markup=MAIN_KEYBOARD)

async def vip_command(update, context):
    cancel_modes(context)
    text = (
        "💎 **VIP Membership**\n\n"
        "**المميزات:**\n"
        "• 🎁 20 نقطة يوميا بدل 10\n"
        "• ⚡ أولوية فـ المعالجة\n"
        "• 🚫 بلا حدود فـ PDF والفلاتر\n"
        "💰 **الثمن:** 50 درهم/شهر\n"
        "📞 **باش تشترك:** تواصل مع الأدمن"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📞 تواصل مع الأدمن", url=f"tg://user?id={ADMIN_ID}")],
        [InlineKeyboardButton("❌ إغلاق", callback_data="cancel_mode")]
    ])
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)

# ====================== لوحة الأدمن ======================
async def admin_panel(update, context):
    if update.effective_user.id not in ADMINS:
        await update.message.reply_text("❌ هاد الأمر للأدمن فقط")
        return
    cancel_modes(context)
    data = load_data()
    await update.message.reply_text(
        f"👨‍💻 **لوحة تحكم الأدمن**\n\n"
        f"👥 المستخدمين: {len(data['users'])}\n"
        f"💎 VIP: {len(data['vip'])}\n"
        f"🚫 محظورين: {len(data.get('banned', []))}",
        parse_mode="Markdown", reply_markup=get_admin_keyboard()
    )

async def addvip_command(update, context):
    if update.effective_user.id not in ADMINS:
        await update.message.reply_text("❌ غير للأدمن")
        return
    if len(context.args) != 2:
        await update.message.reply_text("📌 **الاستعمال:**\n`/addvip 123456789 30`", parse_mode="Markdown")
        return
    try:
        target_id = str(context.args[0])
        days = int(context.args[1])
        expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
        data = load_data()
        data["vip"][target_id] = expiry
        save_data(data)
        await update.message.reply_text(f"✅ VIP تضاف للمستخدم `{target_id}`\n📅 صالحة حتى: {expiry}", parse_mode="Markdown")
        try: await context.bot.send_message(int(target_id), f"🎉 مبروك! تفعّل لك VIP حتى {expiry}\nدابا عندك 20 نقطة يوميا")
        except: pass
    except Exception as e:
        await update.message.reply_text(f"❌ خطأ: {str(e)}")

async def removevip_command(update, context):
    if update.effective_user.id not in ADMINS:
        await update.message.reply_text("❌ غير للأدمن")
        return
    if not context.args:
        await update.message.reply_text("📌 **الاستعمال:**\n`/removevip 123456789`", parse_mode="Markdown")
        return
    target_id = str(context.args[0])
    data = load_data()
    if target_id in data.get("vip", {}):
        del data["vip"][target_id]
        save_data(data)
        await update.message.reply_text(f"✅ تم حذف VIP من `{target_id}`", parse_mode="Markdown")
    else:
        await update.message.reply_text("❌ هاد المستخدم ما عندوش VIP")

async def ban_command(update, context):
    if update.effective_user.id not in ADMINS: return
    if not context.args:
        await update.message.reply_text("📌 `/ban 123456789`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
        data = load_data()
        if target_id in data.get("banned", []):
            await update.message.reply_text(f"⚠️ المستخدم `{target_id}` راه محظور أصلا", parse_mode="Markdown")
            return
        data.setdefault("banned", []).append(target_id)
        save_data(data)
        await update.message.reply_text(f"🚫 تم حظر المستخدم `{target_id}`", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ خطأ: {str(e)}")

async def unban_command(update, context):
    if update.effective_user.id not in ADMINS: return
    if not context.args:
        await update.message.reply_text("📌 `/unban 123456789`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
        data = load_data()
        if target_id not in data.get("banned", []):
            await update.message.reply_text(f"⚠️ المستخدم `{target_id}` ما كانش محظور", parse_mode="Markdown")
            return
        data["banned"].remove(target_id)
        save_data(data)
        await update.message.reply_text(f"✅ تم فك حظر المستخدم `{target_id}`", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ خطأ: {str(e)}")

async def banlist_command(update, context):
    if update.effective_user.id not in ADMINS: return
    data = load_data()
    banned = data.get("banned", [])
    text = "🚫 **لائحة المحظورين:**\n\n" + "\n".join([f"• `{uid}`" for uid in banned]) if banned else "✅ ما كاين حتى واحد محظور"
    if update.message:
        await update.message.reply_text(text, parse_mode="Markdown", reply_markup=get_admin_keyboard())
    elif update.callback_query:
        await update.callback_query.edit_message_text(text, parse_mode="Markdown", reply_markup=get_admin_keyboard())

async def feedback_command(update, context):
    if not context.args:
        await update.message.reply_text("📌 **الاستعمال:**\n`/feedback اقتراحك أو مشكلتك`", parse_mode="Markdown")
        return
    user = update.effective_user
    text = " ".join(context.args)
    fb_list = load_feedback()
    fb_list.append({"user_id": user.id, "name": user.full_name, "text": text, "date": str(datetime.now())})
    save_feedback(fb_list)
    await update.message.reply_text("✅ تم إرسال ملاحظتك بنجاح، شكراً لك! 📬")

async def feedback_button(update, context):
    await update.message.reply_text("📝 اكتب ملاحظتك أو اقتراحك بعد `/feedback`:\nمثال: `/feedback البوت رائع`",
                                    parse_mode="Markdown")

async def setupdate_command(update, context):
    if update.effective_user.id not in ADMINS:
        await update.message.reply_text("❌ غير للأدمن")
        return
    if not context.args:
        await update.message.reply_text("📌 **الاستعمال:**\n`/setupdate النص ديال التحديث`", parse_mode="Markdown")
        return
    text = " ".join(context.args)
    set_update_text(text)
    await update.message.reply_text("✅ تم تحديث رسالة التحديث بنجاح!")

async def clearupdate_command(update, context):
    if update.effective_user.id not in ADMINS:
        await update.message.reply_text("❌ غير للأدمن")
        return
    set_update_text("")
    await update.message.reply_text("✅ تم مسح رسالة التحديث.")

# ====================== معالجة الصور ======================
async def handle_photo(update, context):
    user_id = update.effective_user.id
    if is_banned(user_id):
        await update.message.reply_text("❌ راك محظور من البوت")
        return
    if maintenance_mode and user_id not in ADMINS:
        await update.message.reply_text("🛠️ البوت في وضع الصيانة حالياً، يرجى العودة لاحقاً.")
        return

    if context.user_data.get("pdf_mode"):
        file = await context.bot.get_file(update.message.photo[-1].file_id)
        bio = io.BytesIO()
        await file.download_to_memory(bio)
        bio.seek(0)
        context.user_data.setdefault("pdf_files", []).append(bio)
        count = len(context.user_data["pdf_files"])
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ إنهاء وصاوب PDF", callback_data="pdf_done")],
            [InlineKeyboardButton("❌ إلغاء", callback_data="cancel_mode")]
        ])
        await update.message.reply_text(f"✅ الصورة {count} تضافات", reply_markup=keyboard)
        return

    mode = None
    for m in ["filter_type", "watermark_mode", "resize_mode", "bw_mode",
              "auto_enhance_mode", "circle_crop_mode", "exif_mode",
              "mirror_mode", "wave_mode", "pixelate_mode", "chroma_key_mode"]:
        if context.user_data.get(m):
            mode = m
            break

    if not mode:
        return

    msg = await update.message.reply_text("⏳ جاري المعالجة...")
    try:
        file = await context.bot.get_file(update.message.photo[-1].file_id)
        img_bytes = await file.download_as_bytearray()

        if mode == "exif_mode":
            bio = io.BytesIO(img_bytes)
            exif_text = extract_exif(bio)
            exif_text = escape_markdown(exif_text, version=2)
            await msg.edit_text(f"📸 *البيانات:*\n\n{exif_text}", parse_mode="MarkdownV2")
            cancel_modes(context)
            return

        img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        result = None
        caption = ""

        if mode == "filter_type":
            ft = context.user_data["filter_type"]
            if ft == "sharpen":
                result = img.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=3))
            elif ft == "upscale":
                result = apply_4k_upscale(img)
            elif ft == "sepia":
                result = ImageOps.colorize(img.convert('L'), black=(0, 0, 0), white=(255, 240, 192))
            elif ft == "invert":
                result = ImageOps.invert(img)
            elif ft == "sketch":
                result = apply_sketch(img)
            elif ft == "oldfilm":
                result = apply_oldfilm(img)
            elif ft == "mirror":
                result = apply_mirror(img)
            elif ft == "wave":
                result = apply_wave(img)
            elif ft == "pixelate":
                result = apply_pixelate(img)
            elif ft == "charcoal":
                result = apply_charcoal(img)
            elif ft == "cartoon":
                result = apply_cartoon(img)
            caption = f"✅ فلتر {ft}"
        elif mode == "watermark_mode":
            result = apply_watermark(img, context.user_data["watermark_mode"])
            caption = "✅ علامة مائية"
        elif mode == "resize_mode":
            result = apply_smartresize(img)
            caption = f"✅ تم التصغير إلى {result.size}"
        elif mode == "bw_mode":
            result = apply_bw(img)
            caption = "✅ أبيض وأسود"
        elif mode == "auto_enhance_mode":
            result = apply_auto_enhance(img)
            caption = "✅ تحسين تلقائي"
        elif mode == "circle_crop_mode":
            result = circle_crop(img)
            caption = "✅ قص دائري"
        elif mode == "mirror_mode":
            result = apply_mirror(img)
            caption = "✅ مرآة"
        elif mode == "wave_mode":
            result = apply_wave(img)
            caption = "✅ تموج"
        elif mode == "pixelate_mode":
            result = apply_pixelate(img)
            caption = "✅ فسيفساء"
        elif mode == "chroma_key_mode":
            color = context.user_data["chroma_color"]
            result = chroma_key_remove(img, color)
            caption = "✅ إزالة اللون"

        if result:
            bio = io.BytesIO()
            fmt = "PNG" if mode in ["circle_crop_mode", "chroma_key_mode"] else "JPEG"
            result.save(bio, format=fmt, quality=95)
            bio.seek(0)
            await update.message.reply_photo(photo=bio, caption=caption)
            await msg.delete()
    except Exception as e:
        await msg.edit_text(f"❌ خطأ: {e}")
    cancel_modes(context)

# ====================== الأزرار المنبثقة ======================
async def handle_callback(update, context):
    query = update.callback_query
    await query.answer()
    cb = query.data
    user_id = update.effective_user.id

    if user_id not in ADMINS and cb.startswith("admin_"):
        await query.answer("❌ غير مسموح", show_alert=True)
        return

    if cb == "cancel_mode":
        cancel_modes(context)
        await query.edit_message_text("✅ تلغى")
    elif cb == "pdf_done":
        await pdf_done_command(update, context)
    elif cb.startswith("filter_"):
        context.user_data["filter_type"] = cb.split("_")[1]
        names = {"sharpen": "Sharpen", "upscale": "4K Upscale", "sepia": "Sepia",
                 "invert": "Invert", "sketch": "رسم", "oldfilm": "فلم قديم",
                 "mirror": "مرآة", "wave": "تموج", "pixelate": "فسيفساء",
                 "charcoal": "فحم", "cartoon": "كرتوني"}
        await query.edit_message_text(
            f"✅ اخترتي فلتر **{names.get(cb.split('_')[1], cb.split('_')[1])}**\nدابا صيفط الصورة 👇",
            parse_mode="Markdown"
        )
    elif cb == "admin_stats":
        bd = load_data()
        await query.edit_message_text(
            f"📊 **الإحصائيات**\n\n👥 المستخدمين: {len(bd['users'])}\n💎 VIP: {len(bd['vip'])}\n🚫 محظورين: {len(bd.get('banned',[]))}",
            parse_mode="Markdown", reply_markup=get_admin_keyboard()
        )
    elif cb == "admin_listvip":
        bd = load_data(); vip_dict = bd.get("vip", {})
        text = (f"💎 **VIP ({len(vip_dict)}):**\n\n" + "\n".join([f"• `{uid}` — حتى {exp}" for uid, exp in vip_dict.items()]) if vip_dict else "❌ ما كاين حتى VIP")
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=get_admin_keyboard())
    elif cb == "admin_banlist":
        bd = load_data(); banned = bd.get("banned", [])
        text = ("🚫 **لائحة المحظورين:**\n\n" + "\n".join([f"• `{uid}`" for uid in banned]) if banned else "✅ ما كاين حتى واحد محظور")
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=get_admin_keyboard())
    elif cb == "admin_ban":
        context.user_data["admin_action"] = "ban"
        await query.edit_message_text("🚫 **حظر مستخدم**\n\nكتب ID ديال المستخدم:", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="admin_back")]]))
    elif cb == "admin_unban":
        context.user_data["admin_action"] = "unban"
        await query.edit_message_text("✅ **فك حظر مستخدم**\n\nكتب ID ديال المستخدم:", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="admin_back")]]))
    elif cb == "admin_addvip":
        context.user_data["admin_action"] = "addvip"
        await query.edit_message_text("➕ **إضافة VIP**\n\nكتب:\n`ID عدد_الأيام`\nمثال: `123456789 30`", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="admin_back")]]))
    elif cb == "admin_removevip":
        context.user_data["admin_action"] = "removevip"
        await query.edit_message_text("➖ **حذف VIP**\n\nكتب ID ديال المستخدم:", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="admin_back")]]))
    elif cb == "admin_broadcast":
        context.user_data["admin_action"] = "broadcast"
        await query.edit_message_text("📢 **رسالة جماعية**\n\nكتب الرسالة اللي بغيت تصيفطها لجميع المستخدمين:", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="admin_back")]]))
    elif cb == "admin_search":
        context.user_data["admin_action"] = "search"
        await query.edit_message_text("🔍 **بحث عن مستخدم**\n\nكتب ID ديال المستخدم:", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="admin_back")]]))
    elif cb == "admin_msguser":
        context.user_data["admin_action"] = "msguser"
        await query.edit_message_text("📨 **رسالة لمستخدم**\n\nكتب `ID الرسالة`\nمثال:\n`123456789 مرحبا`", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="admin_back")]]))
    elif cb == "admin_massgift":
        context.user_data["admin_action"] = "massgift"
        await query.edit_message_text("🎁 **هدية جماعية**\n\nكتب عدد النقاط اللي تحب تهدي لكل المستخدمين:", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="admin_back")]]))
    elif cb == "admin_prune":
        bd = load_data()
        threshold = datetime.now() - timedelta(days=30)
        old_count = len(bd["users"])
        active = [u for u in bd["log"] if "time" in u and datetime.strptime(u["time"], "%Y-%m-%d %H:%M:%S.%f") > threshold]
        active_ids = {u["id"] for u in active}
        bd["users"] = [uid for uid in bd["users"] if uid in active_ids]; bd["log"] = active
        bd["vip"] = {k: v for k, v in bd["vip"].items() if int(k) in active_ids}
        bd["banned"] = [uid for uid in bd.get("banned", []) if uid in active_ids]
        save_data(bd); removed = old_count - len(bd["users"])
        await query.edit_message_text(f"🧹 تم تنظيف البيانات!\n🗑️ حذف {removed} مستخدم غير نشط.", reply_markup=get_admin_keyboard())
    elif cb == "admin_maintenance":
        global maintenance_mode
        maintenance_mode = not maintenance_mode
        state = "مفعل 🛠️" if maintenance_mode else "معطل ✅"
        await query.edit_message_text(f"🛠️ وضع الصيانة: **{state}**", parse_mode="Markdown", reply_markup=get_admin_keyboard())
    elif cb == "admin_toggleupdate":
        global update_mode
        update_mode = not update_mode
        state = "مفعل 🔄" if update_mode else "معطل ✅"
        await query.edit_message_text(f"🔄 وضع التحديث: **{state}**\n\nعند التفعيل، يظهر للمستخدمين زر /start فقط.", parse_mode="Markdown", reply_markup=get_admin_keyboard())
    elif cb == "admin_update_notify":
        bd = load_data(); users = bd.get("users", [])
        msg_text = "📢 **أهلاً! تم إضافة ميزات جديدة في البوت.**\nاضغط على الزر أدناه لرؤيتها."
        keyboard = ReplyKeyboardMarkup([[KeyboardButton("/start")]], resize_keyboard=True, one_time_keyboard=True)
        success, fail = 0, 0
        for uid in users:
            try:
                await context.bot.send_message(uid, msg_text, parse_mode="Markdown", reply_markup=keyboard)
                success += 1
            except: fail += 1
        await query.edit_message_text(f"✅ تم إرسال الإشعار إلى {success} مستخدم.\n❌ فشل مع {fail}", reply_markup=get_admin_keyboard())
    elif cb == "admin_feedbacks":
        fb_list = load_feedback()
        if not fb_list:
            await query.edit_message_text("📭 لا توجد ملاحظات حالياً.", reply_markup=get_admin_keyboard()); return
        text = "📬 **آخر 10 ملاحظات:**\n\n"
        for fb in fb_list[-10:]: text += f"• من {fb['name']} (`{fb['user_id']}`): {fb['text']}\n"
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=get_admin_keyboard())
    elif cb == "admin_clearfeedback":
        save_feedback([])
        await query.edit_message_text("🗑️ تم مسح جميع الملاحظات.", reply_markup=get_admin_keyboard())
    elif cb == "admin_userslist":
        data = load_data()
        users = data.get("users", [])
        if not users:
            await query.edit_message_text("❌ لا يوجد مستخدمين.", reply_markup=get_admin_keyboard())
            return
        text = f"📋 **قائمة المستخدمين ({len(users)}):**\n\n"
        for i, uid in enumerate(users[:30], 1):
            name = f"مستخدم {uid}"
            try:
                chat = await context.bot.get_chat(uid)
                name = chat.full_name or chat.first_name or name
            except: pass
            vip_badge = " 💎" if is_vip(uid) else ""
            text += f"{i}. `{uid}` - {name}{vip_badge}\n"
        if len(users) > 30:
            text += f"\n... و {len(users) - 30} مستخدم آخر."
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📥 تصدير كملف", callback_data="admin_export_users")],
            [InlineKeyboardButton("🔙 رجوع", callback_data="admin_back")]
        ])
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=keyboard)
    elif cb == "admin_export_users":
        data = load_data()
        users = data.get("users", [])
        lines = []
        for uid in users:
            name = f"مستخدم {uid}"
            try:
                chat = await context.bot.get_chat(uid)
                name = chat.full_name or chat.first_name or name
            except: pass
            lines.append(f"{uid} - {name}")
        text = "قائمة المستخدمين:\n\n" + "\n".join(lines)
        bio = io.BytesIO(text.encode('utf-8'))
        bio.seek(0)
        await query.message.reply_document(document=bio, filename="users_list.txt", caption=f"📋 {len(users)} مستخدم")
    elif cb == "admin_back":
        cancel_modes(context); bd = load_data()
        await query.edit_message_text(f"👨‍💻 **لوحة تحكم الأدمن**\n\n👥 المستخدمين: {len(bd['users'])}\n💎 VIP: {len(bd['vip'])}\n🚫 محظورين: {len(bd.get('banned',[]))}", parse_mode="Markdown", reply_markup=get_admin_keyboard())

# ====================== النصوص الحرة ======================
async def handle_message(update, context):
    global update_mode, maintenance_mode
    if maintenance_mode and update.effective_user.id not in ADMINS:
        await update.message.reply_text("🛠️ البوت في وضع الصيانة حالياً، يرجى العودة لاحقاً.")
        return
    user_id = update.effective_user.id
    text = update.message.text

    if update_mode and user_id not in ADMINS:
        if text == "/start":
            welcome = f"👋 أهلا {update.effective_user.first_name}!\n\n"
            update_text = get_update_text()
            if update_text.strip(): welcome += f"📢 **آخر التحديثات:**\n{update_text}\n\n───\n\n"
            welcome += "اختر من الأزرار 👇"
            await update.message.reply_text(welcome, parse_mode="Markdown", reply_markup=MAIN_KEYBOARD)
        else:
            await update.message.reply_text("⚠️ الرجاء الضغط على /start لرؤية التحديثات واستخدام البوت.")
        return

    if is_banned(user_id):
        await update.message.reply_text("❌ راك محظور من البوت")
        return

    admin_action = context.user_data.get("admin_action")
    if admin_action and user_id in ADMINS:
        bd = load_data()
        if admin_action == "ban":
            try:
                target_id = int(text.strip())
                if target_id in bd.get("banned", []): await update.message.reply_text(f"⚠️ `{target_id}` راه محظور أصلا", parse_mode="Markdown")
                else:
                    bd.setdefault("banned", []).append(target_id); save_data(bd)
                    await update.message.reply_text(f"🚫 تم حظر `{target_id}`", parse_mode="Markdown")
                    try: await context.bot.send_message(target_id, "🚫 تم حظرك من البوت")
                    except: pass
            except ValueError: await update.message.reply_text("❌ ID غير صحيح")
            context.user_data.pop("admin_action", None); await update.message.reply_text("👨‍💻 لوحة التحكم:", reply_markup=get_admin_keyboard()); return
        elif admin_action == "unban":
            try:
                target_id = int(text.strip())
                if target_id not in bd.get("banned", []): await update.message.reply_text(f"⚠️ `{target_id}` ما كانش محظور", parse_mode="Markdown")
                else:
                    bd["banned"].remove(target_id); save_data(bd)
                    await update.message.reply_text(f"✅ تم فك حظر `{target_id}`", parse_mode="Markdown")
                    try: await context.bot.send_message(target_id, "✅ تم فك حظرك")
                    except: pass
            except ValueError: await update.message.reply_text("❌ ID غير صحيح")
            context.user_data.pop("admin_action", None); await update.message.reply_text("👨‍💻 لوحة التحكم:", reply_markup=get_admin_keyboard()); return
        elif admin_action == "addvip":
            try:
                parts = text.strip().split()
                if len(parts) != 2: raise ValueError("format")
                target_id = str(parts[0]); days = int(parts[1])
                expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
                bd["vip"][target_id] = expiry; save_data(bd)
                await update.message.reply_text(f"✅ VIP تضاف لـ `{target_id}` حتى {expiry}", parse_mode="Markdown")
                try: await context.bot.send_message(int(target_id), f"🎉 مبروك! تفعّل لك VIP حتى {expiry}")
                except: pass
            except: await update.message.reply_text("❌ فورما غلطة\nكتب: `123456789 30`")
            context.user_data.pop("admin_action", None); await update.message.reply_text("👨‍💻 لوحة التحكم:", reply_markup=get_admin_keyboard()); return
        elif admin_action == "removevip":
            target_id = text.strip()
            if target_id in bd.get("vip", {}):
                del bd["vip"][target_id]; save_data(bd)
                await update.message.reply_text(f"✅ تم حذف VIP من `{target_id}`", parse_mode="Markdown")
                try: await context.bot.send_message(int(target_id), "⚠️ انتهت صلاحية VIP ديالك")
                except: pass
            else: await update.message.reply_text("❌ هاد المستخدم ما عندوش VIP")
            context.user_data.pop("admin_action", None); await update.message.reply_text("👨‍💻 لوحة التحكم:", reply_markup=get_admin_keyboard()); return
        elif admin_action == "broadcast":
            users = bd.get("users", []); msg_text = text.strip(); success, fail = 0, 0
            status_msg = await update.message.reply_text(f"📢 كنصيفط لـ {len(users)} مستخدم...")
            for uid in users:
                try:
                    await context.bot.send_message(uid, f"📢 **رسالة من الأدمن:**\n\n{msg_text}", parse_mode="Markdown")
                    success += 1
                except: fail += 1
            await status_msg.edit_text(f"✅ تصيفطت لـ {success} مستخدم\n❌ فشل مع {fail}")
            context.user_data.pop("admin_action", None); await update.message.reply_text("👨‍💻 لوحة التحكم:", reply_markup=get_admin_keyboard()); return
        elif admin_action == "search":
            try:
                target_id = int(text.strip()); user_log = get_user_log(bd, target_id)
                vip_status = "✅ VIP" if is_vip(target_id) else "❌ عادي"
                banned_status = "🚫 محظور" if target_id in bd.get("banned", []) else "✅ نشط"
                await update.message.reply_text(f"🔍 **معلومات المستخدم {target_id}:**\n• الحالة: {banned_status}\n• VIP: {vip_status}\n• النقاط: {user_log.get('coins',0)}\n• العمليات: {user_log.get('total',0)}", parse_mode="Markdown")
            except ValueError: await update.message.reply_text("❌ ID غير صحيح")
            context.user_data.pop("admin_action", None); await update.message.reply_text("👨‍💻 لوحة التحكم:", reply_markup=get_admin_keyboard()); return
        elif admin_action == "msguser":
            parts = text.strip().split(maxsplit=1)
            if len(parts) < 2:
                await update.message.reply_text("❌ استعمل: `ID الرسالة`")
                context.user_data.pop("admin_action", None); await update.message.reply_text("👨‍💻 لوحة التحكم:", reply_markup=get_admin_keyboard()); return
            try:
                target_id = int(parts[0]); msg_text = parts[1]
                await context.bot.send_message(target_id, f"📨 رسالة من الأدمن:\n\n{msg_text}")
                await update.message.reply_text(f"✅ تم إرسال الرسالة إلى `{target_id}`", parse_mode="Markdown")
            except ValueError: await update.message.reply_text("❌ ID غير صحيح")
            except Exception as e: await update.message.reply_text(f"❌ فشل الإرسال: {e}")
            context.user_data.pop("admin_action", None); await update.message.reply_text("👨‍💻 لوحة التحكم:", reply_markup=get_admin_keyboard()); return
        elif admin_action == "massgift":
            try:
                coins = int(text.strip())
                if coins <= 0: raise ValueError
                for u in bd["log"]: u["coins"] = u.get("coins",0) + coins
                save_data(bd)
                await update.message.reply_text(f"🎁 تم منح {coins} نقطة لجميع المستخدمين!")
            except: await update.message.reply_text("❌ كتب عدد النقاط فقط (رقم موجب)")
            context.user_data.pop("admin_action", None); await update.message.reply_text("👨‍💻 لوحة التحكم:", reply_markup=get_admin_keyboard()); return

    # أزرار الكيبورد
    if text == "🔳 QR Code": await update.message.reply_text("📌 **الاستعمال:**\n`/qr https://google.com`", parse_mode="Markdown")
    elif text == "📄 صور لـ PDF": await pdf_command(update, context)
    elif text == "💧 علامة مائية": await update.message.reply_text("📌 **الاستعمال:**\n`/watermark النص ديالك`\nمن بعد صيفط الصورة", parse_mode="Markdown")
    elif text == "🎨 فلاتر الصور": await filters_menu(update, context)
    elif text == "📐 تصغير ذكي": await resize_command(update, context)
    elif text == "⚫ أبيض وأسود": await bw_command(update, context)
    elif text == "✨ تحسين تلقائي": await auto_enhance_command(update, context)
    elif text == "⭕ قص دائري": await circle_crop_cmd(update, context)
    elif text == "📸 بيانات الصورة": await exif_cmd(update, context)
    elif text == "🪞 مرآة": await mirror_cmd(update, context)
    elif text == "📡 معلومات مستخدم": await userinfo_command(update, context)
    elif text == "🆔 معرفي": await myid_command(update, context)
    elif text == "🔗 اختصار رابط": await shorten_command(update, context)
    elif text == "🧠 تلخيص نص": await summarize_command(update, context)
    elif text == "📥 تحميل فيديو": await download_video_command(update, context)
    elif text == "📄 نص لـ PDF": await text2pdf_command(update, context)
    elif text == "💬 ملاحظة": await feedback_button(update, context)
    elif text == "👤 حسابي": await account_command(update, context)
    elif text == "🎁 هدية يومية": await daily_command(update, context)
    elif text == "💎 VIP": await vip_command(update, context)
    elif text == "🏆 المتصدرين": await top_command(update, context)
    elif text == "📋 المساعدة": await help_command(update, context)
    else: await update.message.reply_text("❓ مفهمتش، استعمل الأزرار تحت 👇", reply_markup=MAIN_KEYBOARD)

# ====================== main() ======================
def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("qr", qr_command))
    app.add_handler(CommandHandler("pdf", pdf_command))
    app.add_handler(CommandHandler("done", pdf_done_command))
    app.add_handler(CommandHandler("watermark", watermark_command))
    app.add_handler(CommandHandler("resize", resize_command))
    app.add_handler(CommandHandler("bw", bw_command))
    app.add_handler(CommandHandler("filters", filters_menu))
    app.add_handler(CommandHandler("enhance", auto_enhance_command))
    app.add_handler(CommandHandler("circle", circle_crop_cmd))
    app.add_handler(CommandHandler("exif", exif_cmd))
    app.add_handler(CommandHandler("mirror", mirror_cmd))
    app.add_handler(CommandHandler("wave", wave_cmd))
    app.add_handler(CommandHandler("pixelate", pixelate_cmd))
    app.add_handler(CommandHandler("chroma", chroma_cmd))
    app.add_handler(CommandHandler("charcoal", charcoal_cmd))
    app.add_handler(CommandHandler("cartoon", cartoon_cmd))
    app.add_handler(CommandHandler("id", myid_command))
    app.add_handler(CommandHandler("userinfo", userinfo_command))
    app.add_handler(CommandHandler("shorten", shorten_command))
    app.add_handler(CommandHandler("summarize", summarize_command))
    app.add_handler(CommandHandler("text2pdf", text2pdf_command))
    app.add_handler(CommandHandler("download", download_video_command))
    app.add_handler(CommandHandler("feedback", feedback_command))
    app.add_handler(CommandHandler("setupdate", setupdate_command))
    app.add_handler(CommandHandler("clearupdate", clearupdate_command))
    app.add_handler(CommandHandler("cancel", lambda u, c: (cancel_modes(c), u.message.reply_text("✅ تلغى", reply_markup=MAIN_KEYBOARD))))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CommandHandler("addvip", addvip_command))
    app.add_handler(CommandHandler("removevip", removevip_command))
    app.add_handler(CommandHandler("ban", ban_command))
    app.add_handler(CommandHandler("unban", unban_command))
    app.add_handler(CommandHandler("banlist", banlist_command))
    app.add_handler(CommandHandler("vip", vip_command))
    app.add_handler(CommandHandler("account", account_command))
    app.add_handler(CommandHandler("daily", daily_command))
    app.add_handler(CommandHandler("top", top_command))

    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.PHOTO & ~filters.COMMAND, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("✅ البوت خدام...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
