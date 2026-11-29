# Instagram to Telegram Bot (Bilingual: EN / FA)

> **Version:** `v1.3.1` | **Release Date:** `2026-11-25`  
> **Instagram Compatibility:** Tested with `instagrapi >= 2.1.2` (Instagram Android App profile inside `instagrapi`)

An automated, multi-page, multi-channel **Instagram-to-Telegram** publisher and direct link downloader written in Python.  
Designed primarily for **hourly / near-realtime Instagram-to-Telegram syncing**, with an optional **smart daily backfill ("hunger-fill")** mechanism that keeps your Telegram channel active even on days without new Instagram posts.

---

## How Sync & Backfill Works

1. **Realtime / Hourly Latest-Post Sync (Core Behavior):**
   - On every check (default `POLL_INTERVAL_SECONDS=3600` = every 1 hour; configurable down to minutes e.g. `900` = 15 min), the bot checks the latest Instagram posts (`POST_CHECK_LIMIT=12`).
   - Any brand-new post published after monitoring started is always prioritized and published first.
   - Every published post (including live new posts) counts toward `DAILY_POST_LIMIT` (e.g., `2/day`).
2. **Smart Daily Backfill ("Daily Quota Fill" Backward in Time):**
   - If no new post was published today — or fewer posts than `DAILY_POST_LIMIT` were published (for example, 1 live post sent out of a `2/day` limit) — the bot walks **backward chronologically** from the newest unsent posts (**today → yesterday → 2 days ago → 3 days ago → ...**) down to `MIN_POST_DATE` (e.g., `2026-01-01`).
   - It sends only unsent posts needed to fill today's remaining daily quota and stops once `DAILY_POST_LIMIT` is reached or `MIN_POST_DATE` is reached.
   - Delivered post IDs are stored in SQLite (`data/state.db`) so posts are never duplicated.

---

## Important: `.env` vs `.env.example`

- **`.env.example`** is an English sample template safe to commit to GitHub. **Never put real tokens or passwords in `.env.example`.**
- Copy `.env.example` to **`.env`** (or run `python main.py` once to auto-create `.env`).
- Only **`TELEGRAM_BOT_TOKEN`** and **`TELEGRAM_ADMIN_CHAT_ID`** are required in `.env`. Everything else (`IG_USERNAME`, `IG_PASSWORD`, `TARGET_IG_USERNAME`, `AI_API_KEY`, channels, `MIN_POST_DATE`, `DAILY_POST_LIMIT`, interval, proxy) can be edited live inside Telegram via **`⚙️ System Settings`**.

---

## Key Features

- **Hourly / Near-Realtime Sync + Backward Historical Fill:** Keeps channels up to date with new posts while backfilling older unsent posts (from now back to `MIN_POST_DATE`) only when daily quota remains open.
- **Bilingual Admin Panel (`EN` / `FA`):** Switch language anytime via `.env` (`BOT_LANGUAGE=en|fa`) or live in Telegram using `/lang`.
- **4 Caption Modes (`CAPTION_MODE`):**
  - `ai` — Rewrite & clean Instagram captions using Gemini / Groq / OpenAI / OpenRouter.
  - `original` — Keep the exact original Instagram caption.
  - `template` — Format captions with your own pattern (`{clean_caption}`, `{hashtags}`, `{brand_name}`, `{channel_id}`, `{permalink}`, `{post_date}`, etc.) without AI.
  - `none` — Publish media without any caption.
- **Multi-Page & Multi-Channel:** Connect multiple Instagram pages and Telegram channels directly from Telegram's inline UI.
- **Admin Approval or Auto-Publish:** Review posts in private chat with Approve/Reject buttons (`APPROVAL_MODE=admin_confirm`) or publish automatically (`APPROVAL_MODE=auto`).
- **Direct Link Downloader:** Paste any Instagram post, reel, or carousel URL in Telegram to download and publish it.
- **3 Run Modes:** Continuous polling + scheduler (`main.py`), Cron job (`--once`), or Webhook / Flask WSGI (`app.py`, `passenger_wsgi.py`).

---

## Quick Start

1. **Clone the repository & install dependencies:**
   ```bash
   git clone https://github.com/armipk/instagram-to-telegram-bot.git
   cd instagram-to-telegram-bot
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Open `.env` and fill in `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ADMIN_CHAT_ID` (you can also fill `IG_USERNAME`, `IG_PASSWORD`, `TARGET_IG_USERNAME`, `TELEGRAM_CHANNEL_ID`, or configure them inside Telegram via `⚙️ System Settings`). Use a secondary Instagram account.

3. **Verify credentials & preview output:**
   ```bash
   python main.py --test-setup
   python main.py --dry-run
   ```

4. **Run the bot:**
   ```bash
   # Continuous hourly/realtime polling + interactive Telegram panel
   python main.py

   # Single check (ideal for Cron Job)
   python main.py --once

   # Download & process a specific post URL
   python main.py --url "https://www.instagram.com/p/XXXX/"
   ```

---

## راهنمای فارسی (خلاصه)

این ربات بدون نیاز به API رسمی متا، پست‌های اینستاگرام (تک‌عکس، ریلز و آلبوم) را به‌صورت خودکار به کانال تلگرام منتقل می‌کند.

- **اصل کار ربات (بررسی ساعتی/لحظه‌ای + جبران از روزهای قبل):** در هر نوبت بررسی (پیش‌فرض هر ۱ ساعت)، ابتدا جدیدترین پست‌های پیج چک می‌شوند تا اگر پست تازه‌ای منتشر شده، فوراً منتشر شود (و جزو سهمیه روزانه محاسبه گردد). اگر پست جدیدی نبود یا سقف ارسال روزانه (`DAILY_POST_LIMIT=2`) هنوز پر نشده بود، ربات به‌صورت خودکار از امروز به عقب (دیروز، ۲ روز پیش، ۳ روز پیش و ...) تا تاریخ `MIN_POST_DATE` (مثلاً `2026-01-01`) پیش می‌رود و پست‌های ارسال‌نشده را جایگزین می‌کند.
- **دو زبانه (فارسی / انگلیسی):** با دستور `/lang` یا دکمه تغییر زبان در ربات می‌توانید زبان منوها را تغییر دهید.
- **تنظیم داخل تلگرام:** در فایل `.env` فقط `TELEGRAM_BOT_TOKEN` و `TELEGRAM_ADMIN_CHAT_ID` اجباری است؛ بقیه موارد از منوی `⚙️ تنظیمات سیستم (.env)` داخل تلگرام قابل تغییر هستند.
