"""Bilingual (Persian / English) localization dictionary and helper."""

from typing import Dict

SUPPORTED_LANGUAGES = ("en", "fa")

BUTTON_ALIASES = {
    # Sync
    "🔄 Sync Now": "sync",
    "🔄 بررسی فوری پیج": "sync",
    "/sync": "sync",
    # Channels
    "🎛 Pages & Channels": "channels",
    "🎛 مدیریت پیج‌ها و کانال‌ها": "channels",
    "/channels": "channels",
    # Caption & AI
    "📝 Caption & AI": "prompt",
    "📝 حالت کپشن و پرامپت": "prompt",
    "/prompt": "prompt",
    # Schedule
    "📅 Schedule (Daily Limit)": "schedule",
    "📅 زمان‌بندی و سهمیه روزانه": "schedule",
    "/schedule": "schedule",
    # Status
    "📊 Status & Config": "status",
    "📊 وضعیت و تنظیمات": "status",
    "/status": "status",
    # Logs
    "📋 Recent Logs": "logs",
    "📋 آخرین لاگ‌ها": "logs",
    "/logs": "logs",
    # Language
    "🌐 Language (FA/EN)": "lang",
    "🌐 تغییر زبان (FA/EN)": "lang",
    "/lang": "lang",
    # Reset
    "🧹 Reset History": "reset",
    "🧹 ریست دیتابیس پست‌ها": "reset",
    "/reset": "reset",
    # Help
    "📥 Link Guide": "help",
    "📥 راهنمای دانلود با لینک": "help",
    "/help": "help",
    # Quota / Session
    "🔑 Session Health": "quota",
    "🔑 وضعیت سشن اینستاگرام": "quota",
    "/quota": "quota",
    # Start / Menu
    "/start": "start",
    "/menu": "start",
    "منو": "start",
    "Menu": "start",
    # Settings
    "⚙️ System Settings": "settings",
    "⚙️ تنظیمات سیستم (.env)": "settings",
    "/settings": "settings",
}

STRINGS: Dict[str, Dict[str, str]] = {
    "en": {
        "btn_sync": "🔄 Sync Now",
        "btn_channels": "🎛 Pages & Channels",
        "btn_prompt": "📝 Caption & AI",
        "btn_schedule": "📅 Schedule (Daily Limit)",
        "btn_status": "📊 Status & Config",
        "btn_logs": "📋 Recent Logs",
        "btn_lang": "🌐 Language (FA/EN)",
        "btn_reset": "🧹 Reset History",
        "btn_help": "📥 Link Guide",
        "btn_quota": "🔑 Session Health",
        "btn_settings": "⚙️ System Settings",
        "cmd_start": "Show control panel & keyboard",
        "cmd_channels": "Manage Instagram pages & Telegram channels",
        "cmd_settings": "Edit IG login, AI key, proxy & .env settings in Telegram",
        "cmd_prompt": "Caption mode (AI / Original / Template / None) & prompt",
        "cmd_schedule": "Daily post limit & start date filter (e.g. 2026+)",
        "cmd_sync": "Check Instagram pages immediately",
        "cmd_status": "Current bot status & settings",
        "cmd_quota": "Check Instagram session & AI status",
        "cmd_lang": "Switch language (English / Persian)",
        "cmd_logs": "Show last 20 system logs",
        "cmd_reset": "Reset processed posts history",
        "cmd_help": "Direct link downloader guide",
        "welcome": (
            "👋 Hello! The Instagram-to-Telegram control panel is active.\n\n"
            "🔹 Available features:\n"
            "• 🔄 Sync Now: Check connected Instagram pages right away.\n"
            "• 🎛 Pages & Channels: Connect multiple Instagram pages & Telegram channels.\n"
            "• 📝 Caption & AI: Choose AI Rewrite, Original Caption, Custom Template, or No Caption.\n"
            "• 📅 Schedule: Set minimum post date (e.g. 2026-01-01) & daily post limit (e.g. 2/day).\n"
            "• 🌐 Language: Switch between English and Persian anytime.\n"
            "• 📥 Send any Instagram post/reel link directly here to download & publish!"
        ),
        "startup_flag": (
            "🟢 Bot Started: Instagram-to-Telegram v{version} ({release_date})\n"
            "📲 IG App Profile: v{ig_app_ver}\n"
            "━━━━━━━━━━━━━━\n"
            "🕒 Time: {now}\n"
            "⚙️ Mode: {mode}\n"
            "⏱ Auto-check interval: every {hours} hour(s)\n"
            "📝 Caption mode: {caption_mode}\n"
            "📅 Backfill Bound & Daily Limit: down to {min_date} | max {daily_limit}/day (Newest first)\n"
            "🔗 Connected mappings:\n{mappings}\n\n"
            "👇 Use the menu buttons below to manage your bot:"
        ),
        "sync_already_running": "⏳ A sync operation is already in progress. Please wait a moment...",
        "sync_checking_page": "🔍 Checking up to {limit} posts on @{page} for: {targets}",
        "sync_no_posts": "ℹ️ No posts were returned for @{page}.",
        "sync_no_new": "✅ Checked @{page} ({count} posts inspected): no new eligible posts found.",
        "sync_daily_limit_reached": "⏸ Daily limit ({limit}/day) already reached for @{page} ➔ {channel}. Remaining posts will resume tomorrow.",
        "sync_error": "❌ Error during page sync:\n{error}",
        "post_processing_error": "❌ Error processing post {ig_id}: {error}",
        "dl_link_wait": "⏳ Downloading media from:\n{url}\nPlease wait 10-30 seconds...",
        "dl_link_error": "❌ Error downloading link {url}:\n{error}",
        "help_text": (
            "📥 Direct Link Downloader Guide:\n"
            "━━━━━━━━━━━━━━\n"
            "Simply paste any Instagram post, reel, or carousel URL in this chat. "
            "The bot will download it and prepare it with your selected caption mode."
        ),
        "reset_done": "🧹 Cleared {count} processed records from the database.\nYou can now press '🔄 Sync Now' to re-process posts.",
        "logs_empty": "📋 No logs recorded yet.",
        "logs_header": "📋 Last 20 System Logs:\n━━━━━━━━━━━━━━\n{logs}",
        "status_text": (
            "📊 Current Bot Status & Configuration:\n"
            "━━━━━━━━━━━━━━\n"
            "🏷 Bot Version: v{version} (Released: {release_date})\n"
            "📲 Instagram Client: instagrapi v{instagrapi_ver} | IG App v{ig_app_ver}\n"
            "🌐 Telegram API Base: {tg_base}\n"
            "⏱ Check Interval: every {hours}h ({seconds}s)\n"
            "🔢 Fetch Limit per Check: {fetch_limit}\n"
            "📅 Start Date Filter: {min_date}\n"
            "📆 Daily Post Limit: {daily_limit} (Live new first, then newest unsent backfill)\n"
            "📝 Caption Mode: {caption_mode}\n"
            "🤖 AI Provider: {ai_provider} ({ai_model})\n"
            "✅ Processed Posts: {processed}\n"
            "⏳ Pending Approvals: {pending}\n\n"
            "📢 Connected Channels:\n{mappings}"
        ),
        "settings_panel": (
            "⚙️ **System Settings (Overrides .env live):**\n"
            "━━━━━━━━━━━━━━\n"
            "• 👤 **IG Login Username:** `{ig_user}`\n"
            "• 🔐 **IG Password:** `{ig_pass}`\n"
            "• 📸 **Default Target IG:** `{target_ig}`\n"
            "• 🤖 **AI Provider:** `{ai_provider}` | **Model:** `{ai_model}`\n"
            "• 🔑 **AI API Key:** `{ai_key}`\n"
            "• 🛡 **Approval Mode:** `{approval_mode}`\n"
            "• ⏱ **Check Interval:** every `{interval_hours}` hour(s)\n"
            "• 🔢 **Posts Per Check:** `{fetch_limit}`\n"
            "• 🌐 **Proxy URL:** `{proxy}`\n\n"
            "ℹ️ *Only `TELEGRAM_BOT_TOKEN` & `TELEGRAM_ADMIN_CHAT_ID` are needed in `.env`.*"
        ),
        "btn_cfg_ig_user": "👤 IG Username",
        "btn_cfg_ig_pass": "🔐 IG Password",
        "btn_cfg_target_ig": "📸 Default Target IG",
        "btn_cfg_reset_ig": "♻️ Reset IG Session",
        "btn_cfg_ai_provider": "🤖 AI: {provider}",
        "btn_cfg_ai_key": "🔑 AI API Key",
        "btn_cfg_ai_model": "🧠 AI Model",
        "btn_cfg_approval": "🛡 Mode: {mode}",
        "btn_cfg_interval": "⏱ Interval (Hours)",
        "btn_cfg_fetch_limit": "🔢 Check Limit",
        "btn_cfg_proxy": "🌐 Proxy URL",
        "ask_cfg_ig_username": "👤 Enter secondary Instagram login **username** (or `-` to clear, `/cancel` to abort):",
        "ask_cfg_ig_password": "🔐 Enter secondary Instagram login **password** (or `-` to clear, `/cancel` to abort):",
        "ask_cfg_target_ig_username": "📸 Enter default target Instagram **username** to monitor (or `-` to clear, `/cancel` to abort):",
        "ask_cfg_ai_api_key": "🔑 Enter your **AI API Key** (or `-` to clear, `/cancel` to abort):",
        "ask_cfg_ai_model": "🧠 Enter **AI Model** name (e.g. `gemini-2.5-flash` or `gpt-4o-mini`) (`/cancel` to abort):",
        "ask_cfg_poll_interval_hours": "⏱ Enter auto-check interval in **hours** (e.g. `1` for hourly, `0.25` for 15 min, `0.5` for 30 min) (`/cancel` to abort):",
        "ask_cfg_post_check_limit": "🔢 Enter max posts to inspect per sync check (e.g. `12`) (`/cancel` to abort):",
        "ask_cfg_proxy_url": "🌐 Enter **Proxy URL** (e.g. `socks5h://127.0.0.1:1080` or `http://...`), or `none` to disable (`/cancel` to abort):",
        "cfg_saved": "✅ Setting updated and applied live!",
        "cfg_ig_session_reset": "♻️ Instagram session.json cleared. Next check will perform a fresh login.",
        "cfg_invalid_positive_num": "⚠️ Please enter a valid number greater than 0.",
        "no_mappings": "  (No verified channels connected yet)",
        "lang_switched": "✅ Language switched to **English**.",
        "lang_panel": "🌐 **Select Bot Language / انتخاب زبان ربات:**",
        "cancelled": "✅ Operation cancelled.",
        "caption_panel_header": (
            "📝 **Caption Mode & AI Prompt Settings:**\n"
            "━━━━━━━━━━━━━━\n"
            "• Current global mode: **{mode_label}**\n"
            "• AI Provider: `{ai_provider}` | Model: `{ai_model}`\n\n"
            "Choose how captions are generated:\n"
            "1️⃣ **AI Rewrite** — Rewrites caption using AI + your custom prompt\n"
            "2️⃣ **Original Caption** — Copies original Instagram caption as-is\n"
            "3️⃣ **Custom Template** — Uses your pattern with placeholders (no AI needed)\n"
            "4️⃣ **No Caption** — Sends media only with empty caption\n\n"
            "✏️ **Current AI Prompt:**\n«{prompt}»\n\n"
            "🧩 **Current Custom Template:**\n`{template}`"
        ),
        "mode_ai": "🤖 AI Rewrite",
        "mode_original": "📄 Original Caption",
        "mode_template": "🧩 Custom Template",
        "mode_none": "🚫 No Caption",
        "btn_set_mode_ai": "🤖 AI Rewrite",
        "btn_set_mode_original": "📄 Original",
        "btn_set_mode_template": "🧩 Template",
        "btn_set_mode_none": "🚫 No Caption",
        "btn_edit_prompt": "✏️ Edit AI Prompt",
        "btn_edit_template": "🧩 Edit Custom Template",
        "btn_reset_prompt": "🔄 Reset Default Prompt",
        "btn_preview_caption": "👁 Preview Caption Output",
        "mode_updated": "✅ Global caption mode updated to: {mode_label}",
        "ask_new_prompt": (
            "✏️ **Edit AI Prompt:**\n"
            "Send your new prompt instructions for rewriting Instagram captions.\n"
            "*(Send `/cancel` to abort)*"
        ),
        "ask_new_template": (
            "🧩 **Edit Custom Caption Template:**\n"
            "Available placeholders:\n"
            "`{caption}` — Original Instagram caption\n"
            "`{clean_caption}` — Cleaned caption (without spam/comment CTAs)\n"
            "`{brand_name}` — Channel brand name\n"
            "`{phone}` — Contact phone\n"
            "`{admin_id}` — Support/Admin ID\n"
            "`{channel_id}` — Telegram channel ID\n"
            "`{extra_desc}` — Extra description\n"
            "`{permalink}` — Instagram post link\n"
            "`{hashtags}` — Extracted hashtags\n\n"
            "Send your template text now (or `/cancel` to abort):"
        ),
        "prompt_saved": "✅ AI prompt saved successfully.",
        "template_saved": "✅ Custom template saved successfully.",
        "prompt_reset_done": "✅ Default AI prompt restored.",
        "preview_title": "👁 **Caption Preview ({mode_label}):**\n\n{preview}",
        "schedule_panel": (
            "📅 **Schedule, Date Filter & Daily Drip-Feed Limit:**\n"
            "━━━━━━━━━━━━━━\n"
            "• 📅 **Minimum Post Date:** `{min_date}`\n"
            "  *(Only posts published on or after this date are synced. Example: `2026-01-01`)*\n"
            "• 📆 **Daily Post Limit per Channel:** `{daily_limit}`\n"
            "  *(Max posts sent per day per channel. `0` = unlimited)*\n"
            "• ⏳ **Minimum Hours Between Posts:** `{min_hours}`\n"
            "  *(Optional spacing in hours between posts. `0` = send daily batch immediately)*\n"
            "• 🔢 **Sort Order:** `{sort_order}`\n"
            "• 📊 **Sent Today:** {today_summary}"
        ),
        "btn_edit_min_date": "📅 Change Start Date (e.g. 2026-01-01)",
        "btn_edit_daily_limit": "📆 Change Daily Limit (e.g. 2)",
        "btn_edit_min_hours": "⏳ Change Spacing Hours",
        "btn_toggle_sort": "🔃 Toggle Sort Order",
        "ask_min_date": "📅 Enter minimum post date in `YYYY-MM-DD` format (e.g. `2026-01-01`), or send `none` to disable date filtering (`/cancel` to abort):",
        "ask_daily_limit": "📆 Enter max posts per day per channel as an integer (e.g. `2`, or `0` for unlimited) (`/cancel` to abort):",
        "ask_min_hours": "⏳ Enter minimum hours between posts as an integer (e.g. `0` or `6`) (`/cancel` to abort):",
        "invalid_date": "⚠️ Invalid date format. Please use `YYYY-MM-DD` (example: `2026-01-01`) or `none`.",
        "invalid_number": "⚠️ Please enter a valid non-negative integer (e.g. `2` or `0`).",
        "schedule_updated": "✅ Schedule setting updated.",
        "quota_panel": (
            "🔑 **Instagram Session & AI Status:**\n"
            "━━━━━━━━━━━━━━\n"
            "{ig_section}\n\n"
            "━━━━━━━━━━━━━━\n"
            "{ai_section}"
        ),
        "ig_ok": (
            "📲 **1. Instagram Client (`instagrapi` v{instagrapi_ver}):**\n"
            "• Status: **Active ✅** (Account `{username}`)\n"
            "• IG App Profile: `v{ig_app_ver}` (code `{ig_version_code}`)\n"
            "• Saved Device: `{device}`\n"
            "• Session File: `{session_file}`\n"
            "• Request Delay: {delay_seconds}s"
        ),
        "ig_err": (
            "❌ **1. Instagram Client (`instagrapi` v{instagrapi_ver} | IG v{ig_app_ver}):**\n"
            "Error: {error}"
        ),
        "ai_status_section": (
            "🤖 **2. AI Rewriter Status:**\n"
            "• Provider: `{provider}` | Model: `{model}`\n"
            "• API Key Configured: **{configured}**"
        ),
        "yes": "Yes ✅",
        "no": "No",
        "btn_refresh_quota": "🔄 Refresh Status",
        "channels_panel_title": "🎛 **Pages & Channels Manager:**\n━━━━━━━━━━━━━━",
        "channels_none": "⚠️ No verified channels configured yet.",
        "btn_add_mapping": "➕ Add New Page & Channel",
        "btn_check_channels": "🔍 Re-check All Channels",
        "btn_edit_map": "✏️ Edit {name}",
        "btn_del_map": "🗑 Delete {channel}",
        "wizard_step1": (
            "➕ **Add Page & Channel (Step 1/5 — Channel ID):**\n"
            "First add this bot as **Admin** (with Post Messages permission) in your Telegram channel, then send the channel `@username` or `-100...` ID:\n"
            "*(Send `/cancel` to abort)*"
        ),
        "wizard_step2": "✅ Channel `{channel}` verified!\n\n📸 **Step 2/5 — Instagram Username:**\nSend the public Instagram username or URL to monitor:",
        "wizard_step3": "✅ Instagram `@{ig}` saved.\n\n🏷 **Step 3/5 — Brand / Page Title:**\nSend the display name for this channel (or send `-` to skip):",
        "wizard_step4": "✅ Brand name saved.\n\n📞 **Step 4/5 — Contact Phone (optional):**\nSend contact phone number (or `-` to skip):",
        "wizard_step5": "✅ Saved.\n\n📩 **Step 5/5 — Admin / Contact @ID (optional):**\nSend Telegram support `@username` (or `-` to skip):",
        "wizard_done": "🎉 **Channel `{channel}` connected to `@{ig}` successfully!**",
        "wizard_invalid_channel": "⚠️ Invalid channel ID. Send `@channel_username` or `-1001234567890` (`/cancel` to abort):",
        "wizard_invalid_ig": "⚠️ Invalid Instagram username. Send only the username like `natgeo` (`/cancel` to abort):",
        "channel_not_found": "❌ Channel `{ch}` not found or bot has no access ({desc}). Add @{bot} as Admin with Post Messages permission.",
        "channel_not_admin": "🚫 Bot is not an Admin in `{title}` ({ch}) (status: `{status}`). Add @{bot} as Admin first.",
        "channel_no_post_perm": "⚠️ Bot is Admin in `{title}` ({ch}), but **Post Messages** permission is disabled.",
        "channel_ok": "✅ `{title}` ({ch}) — Bot is Admin with full permissions.",
        "approve_btn": "✅ Approve & Publish ({channels})",
        "reject_btn": "❌ Reject",
        "approved_done": "✅ Published to {channels}",
        "rejected_done": "❌ Rejected by admin",
        "already_decided": "This post has already been processed.",
        "second_ch_preview": "📝 Caption preview for {channel}:\n\n{caption}",
        "album_preview_msg": "👆 Album preview (ID: {ig_id})\n🔗 Link: {permalink}\n📢 Target(s): {channels}\n\nPublish this post?",
        "unlimited": "Unlimited",
        "none_label": "None (All dates)",
        "oldest_first": "Oldest first (chronological)",
        "newest_first": "Newest first (Live -> Yesterday -> Older)",
        "channel_item": (
            "{idx}. 📢 **{name}** (`{channel}`)\n"
            "   • 📸 Instagram: `@{ig}`\n"
            "   • 📝 Caption Mode: `{cap_mode}`\n"
            "   • 📞 Phone: `{phone}` | 📩 Admin: `{admin}`\n"
            "   • 🛡 Access: {status}"
        ),
        "single_editor_text": (
            "✏️ **Channel Settings: `{channel}` ({name})**\n"
            "━━━━━━━━━━━━━━\n"
            "• 📸 Instagram: `@{ig}`\n"
            "• 📝 Caption Mode: `{cap_mode}`\n"
            "• 📞 Phone: `{phone}` | 📩 Admin: `{admin}`\n"
            "• ✨ Extra Desc: `{extra}`\n\n"
            "👇 Choose a field to edit:"
        ),
        "btn_back_channels": "🔙 Back to Channels",
        "btn_change_ch_mode": "📝 Mode: {mode}",
        "ask_edit_field": "✏️ Send new value for **{field}** (send `-` to clear, or `/cancel` to abort):",
        "field_updated": "✅ Field updated successfully.",
        "channel_deleted": "🗑 Channel mapping removed.",
        "not_found": "⚠️ Item not found.",
    },
    "fa": {
        "btn_sync": "🔄 بررسی فوری پیج",
        "btn_channels": "🎛 مدیریت پیج‌ها و کانال‌ها",
        "btn_prompt": "📝 حالت کپشن و پرامپت",
        "btn_schedule": "📅 زمان‌بندی و سهمیه روزانه",
        "btn_status": "📊 وضعیت و تنظیمات",
        "btn_logs": "📋 آخرین لاگ‌ها",
        "btn_lang": "🌐 تغییر زبان (FA/EN)",
        "btn_reset": "🧹 ریست دیتابیس پست‌ها",
        "btn_help": "📥 راهنمای دانلود با لینک",
        "btn_quota": "🔑 وضعیت سشن اینستاگرام",
        "btn_settings": "⚙️ تنظیمات سیستم (.env)",
        "cmd_start": "نمایش پنل مدیریت و دکمه‌ها",
        "cmd_channels": "مدیریت پیج‌های اینستاگرام و کانال‌های تلگرام",
        "cmd_settings": "تنظیم اکانت اینستاگرام، کلید AI، پروکسی و سایر موارد .env در تلگرام",
        "cmd_prompt": "تنظیم حالت کپشن (هوش مصنوعی / اصلی / الگو / بدون کپشن) و پرامپت",
        "cmd_schedule": "سهمیه ارسال روزانه و فیلتر تاریخ شروع (مثلاً 2026+)",
        "cmd_sync": "بررسی فوری پیج‌های اینستاگرام",
        "cmd_status": "نمایش وضعیت ربات و تنظیمات فعلی",
        "cmd_quota": "بررسی وضعیت سشن اینستاگرام و هوش مصنوعی",
        "cmd_lang": "تنظییر زبان ربات (فارسی / انگلیسی)",
        "cmd_logs": "نمایش ۲۰ لاگ آخر سیستم",
        "cmd_reset": "پاک کردن تاریخچه پست‌های پردازش‌شده",
        "cmd_help": "راهنمای دانلود مستقیم با لینک",
        "welcome": (
            "👋 سلام! پنل مدیریت ربات انتقال خودکار اینستاگرام به تلگرام فعال است.\n\n"
            "🔹 امکانات ربات:\n"
            "• 🔄 بررسی فوری پیج: همین لحظه پیج‌های متصل را بررسی می‌کند.\n"
            "• 🎛 مدیریت پیج‌ها و کانال‌ها: اتصال چند پیج اینستاگرام و کانال تلگرام.\n"
            "• 📝 حالت کپشن و پرامپت: انتخاب بین بازنویسی با AI، کپشن اصلی، الگوی دلخواه یا بدون کپشن.\n"
            "• 📅 زمان‌بندی و سهمیه روزانه: تعیین تاریخ شروع (مثلاً 2026-01-01) و تعداد ارسال روزانه (مثلاً روزی ۲ پست).\n"
            "• 🌐 تغییر زبان: سوییچ سریع بین فارسی و انگلیسی.\n"
            "• 📥 لینک هر پست یا ریلز را بفرستید تا دانلود و منتشر شود!"
        ),
        "startup_flag": (
            "🟢 ربات فعال شد: نسخه v{version} (انتشار: {release_date})\n"
            "📲 پروفایل اپلیکیشن اینستاگرام: v{ig_app_ver}\n"
            "━━━━━━━━━━━━━━\n"
            "🕒 زمان: {now}\n"
            "⚙️ حالت اجرا: {mode}\n"
            "⏱ دوره بررسی خودکار: هر {hours} ساعت یک‌بار\n"
            "📝 حالت کپشن: {caption_mode}\n"
            "📅 بازه آرشیو و سهمیه روزانه: تا {min_date} | حداکثر {daily_limit} پست در روز (جدیدترین به قبل)\n"
            "🔗 اتصال‌های فعال:\n{mappings}\n\n"
            "👇 از دکمه‌های زیر برای مدیریت ربات استفاده کنید:"
        ),
        "sync_already_running": "⏳ یک عملیات بررسی پیج هم‌اکنون در حال انجام است، لطفاً چند لحظه صبر کنید...",
        "sync_checking_page": "🔍 در حال بررسی حداکثر {limit} پست پیج @{page} برای: {targets}",
        "sync_no_posts": "ℹ️ پستی از پیج @{page} دریافت نشد.",
        "sync_no_new": "✅ پیج @{page} بررسی شد ({count} پست چک شد): پست جدیدی مطابق فیلتر وجود نداشت.",
        "sync_daily_limit_reached": "⏸ سهمیه روزانه ({limit} پست در روز) برای @{page} ➔ {channel} تکمیل شده است. ادامه پست‌ها فردا ارسال می‌شوند.",
        "sync_error": "❌ خطا هنگام بررسی پیج:\n{error}",
        "post_processing_error": "❌ خطا در پردازش پست {ig_id}: {error}",
        "dl_link_wait": "⏳ در حال دانلود از لینک:\n{url}\nلطفاً ۱۰ تا ۳۰ ثانیه صبر کنید...",
        "dl_link_error": "❌ خطا در دانلود لینک {url}:\n{error}",
        "help_text": (
            "📥 راهنمای دانلودر لینک اینستاگرام:\n"
            "━━━━━━━━━━━━━━\n"
            "کافیست لینک هر پست، ریلز یا آلبوم اینستاگرام را در همین چت ارسال کنید "
            "تا ربات آن را دانلود کرده و طبق حالت کپشن انتخابی آماده انتشار کند."
        ),
        "reset_done": "🧹 تاریخچه {count} رکورد از دیتابیس پاک شد.\nاکنون می‌توانید دکمه «🔄 بررسی فوری پیج» را بزنید.",
        "logs_empty": "📋 هنوز لاگی ثبت نشده است.",
        "logs_header": "📋 ۲۰ لاگ آخر سیستم:\n━━━━━━━━━━━━━━\n{logs}",
        "status_text": (
            "📊 وضعیت فعلی ربات و تنظیمات:\n"
            "━━━━━━━━━━━━━━\n"
            "🏷 نسخه ربات: v{version} (تاریخ انتشار: {release_date})\n"
            "📲 کلاینت اینستاگرام: instagrapi v{instagrapi_ver} | IG App v{ig_app_ver}\n"
            "🌐 آدرس API تلگرام: {tg_base}\n"
            "⏱ فاصله بررسی خودکار: هر {hours} ساعت ({seconds} ثانیه)\n"
            "🔢 تعداد دریافت در هر بررسی: {fetch_limit}\n"
            "📅 فیلتر تاریخ شروع: {min_date}\n"
            "📆 سهمیه ارسال روزانه: {daily_limit} (جدیدترین پست‌ها اول، سپس جبران از روزهای قبل)\n"
            "📝 حالت کپشن: {caption_mode}\n"
            "🤖 هوش مصنوعی: {ai_provider} ({ai_model})\n"
            "✅ پست‌های پردازش‌شده: {processed}\n"
            "⏳ در انتظار تایید ادمین: {pending}\n\n"
            "📢 کانال‌های متصل:\n{mappings}"
        ),
        "settings_panel": (
            "⚙️ **تنظیمات سیستم (جایگزین فایل .env به صورت زنده):**\n"
            "━━━━━━━━━━━━━━\n"
            "• 👤 **یوزرنیم لاگین اینستاگرام:** `{ig_user}`\n"
            "• 🔐 **پسورد لاگین اینستاگرام:** `{ig_pass}`\n"
            "• 📸 **پیج پیش‌فرض هدف:** `{target_ig}`\n"
            "• 🤖 **سرویس AI:** `{ai_provider}` | **مدل:** `{ai_model}`\n"
            "• 🔑 **کلید API هوش مصنوعی:** `{ai_key}`\n"
            "• 🛡 **حالت انتشار:** `{approval_mode}`\n"
            "• ⏱ **فاصله بررسی خودکار:** هر `{interval_hours}` ساعت\n"
            "• 🔢 **تعداد پست در هر چک:** `{fetch_limit}`\n"
            "• 🌐 **پروکسی:** `{proxy}`\n\n"
            "ℹ️ *در فایل `.env` فقط توکن ربات و چت‌آیدی ادمین الزامی است؛ بقیه را همینجا تنظیم کنید.*"
        ),
        "btn_cfg_ig_user": "👤 یوزرنیم اینستاگرام",
        "btn_cfg_ig_pass": "🔐 پسورد اینستاگرام",
        "btn_cfg_target_ig": "📸 پیج پیش‌فرض هدف",
        "btn_cfg_reset_ig": "♻️ ریست سشن اینستاگرام",
        "btn_cfg_ai_provider": "🤖 سرویس AI: {provider}",
        "btn_cfg_ai_key": "🔑 کلید AI API",
        "btn_cfg_ai_model": "🧠 مدل AI",
        "btn_cfg_approval": "🛡 انتشار: {mode}",
        "btn_cfg_interval": "⏱ بازه بررسی (ساعت)",
        "btn_cfg_fetch_limit": "🔢 سقف بررسی پست",
        "btn_cfg_proxy": "🌐 تنظیم پروکسی",
        "ask_cfg_ig_username": "👤 یوزرنیم اکانت فرعی اینستاگرام (برای لاگین) را بفرستید (یا `-` برای پاک کردن، `/cancel` برای انصراف):",
        "ask_cfg_ig_password": "🔐 رمز عبور اکانت فرعی اینستاگرام را بفرستید (یا `-` برای پاک کردن، `/cancel` برای انصراف):",
        "ask_cfg_target_ig_username": "📸 یوزرنیم پیج هدف اینستاگرام را بفرستید (یا `-` برای پاک کردن، `/cancel` برای انصراف):",
        "ask_cfg_ai_api_key": "🔑 کلید **API Key** هوش مصنوعی را بفرستید (یا `-` برای پاک کردن، `/cancel` برای انصراف):",
        "ask_cfg_ai_model": "🧠 نام مدل هوش مصنوعی را بفرستید (مثلاً `gemini-2.5-flash` یا `gpt-4o-mini`) (`/cancel` برای انصراف):",
        "ask_cfg_poll_interval_hours": "⏱ فاصله بررسی خودکار را به **ساعت** بفرستید (مثلاً `1` برای هر ساعت، `0.25` برای ۱۵ دقیقه، `0.5` برای ۳۰ دقیقه) (`/cancel` برای انصراف):",
        "ask_cfg_post_check_limit": "🔢 حداکثر تعداد پست بررسی‌شده در هر نوبت را بفرستید (مثلاً `12`) (`/cancel` برای انصراف):",
        "ask_cfg_proxy_url": "🌐 آدرس **پروکسی** را بفرستید (مثلاً `socks5h://127.0.0.1:1080`) یا `none` برای غیرفعال کردن (`/cancel` برای انصراف):",
        "cfg_saved": "✅ تنظیم ذخیره شد و بلافاصله اعمال گردید!",
        "cfg_ig_session_reset": "♻️ فایل session.json اینستاگرام پاک شد. در بررسی بعدی لاگین تازه انجام می‌شود.",
        "cfg_invalid_positive_num": "⚠️ لطفاً یک عدد معتبر بزرگ‌تر از صفر وارد کنید.",
        "no_mappings": "  (هنوز کانال تاییدشده‌ای ثبت نشده است)",
        "lang_switched": "✅ زبان ربات به **فارسی** تغییر یافت.",
        "lang_panel": "🌐 **انتخاب زبان ربات / Select Bot Language:**",
        "cancelled": "✅ عملیات لغو شد.",
        "caption_panel_header": (
            "📝 **تنظیمات حالت کپشن و پرامپت هوش مصنوعی:**\n"
            "━━━━━━━━━━━━━━\n"
            "• حالت فعال فعلی: **{mode_label}**\n"
            "• سرویس هوش مصنوعی: `{ai_provider}` | مدل: `{ai_model}`\n\n"
            "تعیین کنید کپشن پست‌ها چطور ساخته شود:\n"
            "1️⃣ **بازنویسی با AI** — اصلاح و بازنویسی کپشن با هوش مصنوعی و پرامپت شما\n"
            "2️⃣ **فقط کپشن اصلی** — کپی دقیق کپشن اصلی اینستاگرام بدون تغییر\n"
            "3️⃣ **الگوی خاص (قالب آماده)** — ساخت کپشن با الگوی متنی و متغیرها (بدون نیاز به AI)\n"
            "4️⃣ **بدون کپشن** — ارسال فقط عکس/ویدیو با کپشن خالی\n\n"
            "✏️ **پرامپت AI فعلی:**\n«{prompt}»\n\n"
            "🧩 **الگوی خاص فعلی:**\n`{template}`"
        ),
        "mode_ai": "🤖 بازنویسی با هوش مصنوعی",
        "mode_original": "📄 فقط کپشن اصلی اینستاگرام",
        "mode_template": "🧩 الگوی خاص (قالب متنی)",
        "mode_none": "🚫 بدون کپشن",
        "btn_set_mode_ai": "🤖 بازنویسی AI",
        "btn_set_mode_original": "📄 کپشن اصلی",
        "btn_set_mode_template": "🧩 الگوی خاص",
        "btn_set_mode_none": "🚫 بدون کپشن",
        "btn_edit_prompt": "✏️ ویرایش پرامپت AI",
        "btn_edit_template": "🧩 ویرایش الگوی خاص",
        "btn_reset_prompt": "🔄 بازگردانی پرامپت پیش‌فرض",
        "btn_preview_caption": "👁 پیش‌نمایش خروجی کپشن",
        "mode_updated": "✅ حالت کپشن سراسری تغییر یافت به: {mode_label}",
        "ask_new_prompt": (
            "✏️ **ویرایش پرامپت هوش مصنوعی:**\n"
            "دستورالعمل جدید برای بازنویسی کپشن‌ها توسط هوش مصنوعی را ارسال کنید:\n"
            "*(برای انصراف `/cancel` بفرستید)*"
        ),
        "ask_new_template": (
            "🧩 **ویرایش الگوی خاص کپشن:**\n"
            "متغیرهای قابل استفاده:\n"
            "`{caption}` — کپشن اصلی اینستاگرام\n"
            "`{clean_caption}` — کپشن تمیز شده (بدون جملات کامنت‌گیری)\n"
            "`{brand_name}` — نام برند/صفحه\n"
            "`{phone}` — شماره تماس\n"
            "`{admin_id}` — آیدی پشتیبانی/ادمین\n"
            "`{channel_id}` — آیدی کانال تلگرام\n"
            "`{extra_desc}` — توضیحات اضافه\n"
            "`{permalink}` — لینک پست اینستاگرام\n"
            "`{hashtags}` — هشتگ‌های استخراج‌شده\n\n"
            "متن الگوی دلخواه خود را بفرستید (یا `/cancel` برای انصراف):"
        ),
        "prompt_saved": "✅ پرامپت هوش مصنوعی با موفقیت ذخیره شد.",
        "template_saved": "✅ الگوی خاص با موفقیت ذخیره شد.",
        "prompt_reset_done": "✅ پرامپت پیش‌فرض بازگردانی شد.",
        "preview_title": "👁 **پیش‌نمایش کپشن ({mode_label}):**\n\n{preview}",
        "schedule_panel": (
            "📅 **تنظیمات زمان‌بندی، فیلتر تاریخ و سهمیه روزانه:**\n"
            "━━━━━━━━━━━━━━\n"
            "• 📅 **حداقل تاریخ پست‌ها:** `{min_date}`\n"
            "  *(فقط پست‌هایی که از این تاریخ به بعد منتشر شده‌اند ارسال می‌شوند. مثال: `2026-01-01`)*\n"
            "• 📆 **سهمیه ارسال روزانه هر کانال:** `{daily_limit}`\n"
            "  *(حداکثر تعداد پست ارسالی در هر روز. `0` = نامحدود)*\n"
            "• ⏳ **حداقل فاصله ساعتی بین پست‌ها:** `{min_hours}`\n"
            "  *(فاصله زمانی اختیاری بین ارسال پست‌ها بر حسب ساعت. `0` = بدون تاخیر اضافه)*\n"
            "• 🔃 **ترتیب ارسال:** `{sort_order}`\n"
            "• 📊 **ارسال‌شده امروز:** {today_summary}"
        ),
        "btn_edit_min_date": "📅 تغییر تاریخ شروع (مثلاً 2026-01-01)",
        "btn_edit_daily_limit": "📆 تغییر سهمیه روزانه (مثلاً 2)",
        "btn_edit_min_hours": "⏳ تغییر فاصله ساعتی",
        "btn_toggle_sort": "🔃 تغییر ترتیب ارسال",
        "ask_min_date": "📅 تاریخ شروع را به فرمت `YYYY-MM-DD` بفرستید (مثال: `2026-01-01`) یا `none` را بفرستید تا فیلتر تاریخ غیرفعال شود (`/cancel` برای انصراف):",
        "ask_daily_limit": "📆 حداکثر تعداد پست روزانه برای هر کانال را به صورت عدد صحیح بفرستید (مثال: `2` یا `0` برای نامحدود) (`/cancel` برای انصراف):",
        "ask_min_hours": "⏳ حداقل فاصله زمانی بین پست‌ها (ساعت) را بفرستید (مثال: `0` یا `6`) (`/cancel` برای انصراف):",
        "invalid_date": "⚠️ فرمت تاریخ نامعتبر است. لطفاً به صورت `YYYY-MM-DD` (مثال: `2026-01-01`) یا `none` بفرستید.",
        "invalid_number": "⚠️ لطفاً یک عدد صحیح غیرمنفی وارد کنید (مثال: `2` یا `0`).",
        "schedule_updated": "✅ تنظیمات زمان‌بندی ذخیره شد.",
        "quota_panel": (
            "🔑 **وضعیت سشن اینستاگرام و هوش مصنوعی:**\n"
            "━━━━━━━━━━━━━━\n"
            "{ig_section}\n\n"
            "━━━━━━━━━━━━━━\n"
            "{ai_section}"
        ),
        "ig_ok": (
            "📲 **۱. کلاینت اینستاگرام (`instagrapi` v{instagrapi_ver}):**\n"
            "• وضعیت: **فعال ✅** (اکانت `{username}`)\n"
            "• نسخه اپ اینستاگرام: `v{ig_app_ver}` (کد `{ig_version_code}`)\n"
            "• دستگاه ذخیره‌شده: `{device}`\n"
            "• فایل سشن: `{session_file}`\n"
            "• تاخیر درخواست‌ها: {delay_seconds} ثانیه"
        ),
        "ig_err": (
            "❌ **۱. کلاینت اینستاگرام (`instagrapi` v{instagrapi_ver} | IG v{ig_app_ver}):**\n"
            "خطا: {error}"
        ),
        "ai_status_section": (
            "🤖 **۲. وضعیت هوش مصنوعی:**\n"
            "• سرویس: `{provider}` | مدل: `{model}`\n"
            "• کلید API تنظیم شده: **{configured}**"
        ),
        "yes": "بله ✅",
        "no": "خیر",
        "btn_refresh_quota": "🔄 بروزرسانی وضعیت",
        "channels_panel_title": "🎛 **پنل مدیریت پیج‌ها و کانال‌ها:**\n━━━━━━━━━━━━━━",
        "channels_none": "⚠️ هنوز کانال تاییدشده‌ای ثبت نشده است.",
        "btn_add_mapping": "➕ افزودن پیج و کانال جدید",
        "btn_check_channels": "🔍 بررسی مجدد دسترسی کانال‌ها",
        "btn_edit_map": "✏️ ویرایش {name}",
        "btn_del_map": "🗑 حذف {channel}",
        "wizard_step1": (
            "➕ **افزودن پیج و کانال (گام ۱ از ۵ — آیدی کانال):**\n"
            "ابتدا ربات را در کانال تلگرام **ادمین (Admin)** کنید (با دسترسی Post Messages)، سپس آیدی کانال را بفرستید (مثال: `@MyChannel` یا `-100...`):\n"
            "*(برای انصراف `/cancel` بفرستید)*"
        ),
        "wizard_step2": "✅ کانال `{channel}` تایید شد!\n\n📸 **گام ۲ از ۵ — یوزرنیم پیج اینستاگرام:**\nآیدی یا لینک پیج اینستاگرام موردنظر را بفرستید:",
        "wizard_step3": "✅ پیج `@{ig}` ثبت شد.\n\n🏷 **گام ۳ از ۵ — نام برند / عنوان کانال:**\nنام نمایشی برای این کانال را بفرستید (یا `-` برای رد شدن):",
        "wizard_step4": "✅ نام برند ثبت شد.\n\n📞 **گام ۴ از ۵ — شماره تماس (اختیاری):**\nشماره تماس را بفرستید (یا `-` برای رد شدن):",
        "wizard_step5": "✅ ثبت شد.\n\n📩 **گام ۵ از ۵ — آیدی پشتیبانی/ادمین (اختیاری):**\nآیدی تلگرام ادمین را بفرستید (مثال `@AdminID` یا `-` برای رد شدن):",
        "wizard_done": "🎉 **کانال `{channel}` با موفقیت به پیج `@{ig}` متصل شد!**",
        "wizard_invalid_channel": "⚠️ آیدی کانال معتبر نیست. به صورت `@ChannelName` یا `-1001234567890` بفرستید (`/cancel` برای انصراف):",
        "wizard_invalid_ig": "⚠️ نام کاربری اینستاگرام معتبر نیست. مثال: `natgeo` (`/cancel` برای انصراف):",
        "channel_not_found": "❌ کانال `{ch}` پیدا نشد یا ربات دسترسی ندارد ({desc}). ابتدا @{bot} را با دسترسی Post Messages ادمین کنید.",
        "channel_not_admin": "🚫 ربات در کانال `{title}` ({ch}) ادمین نیست (وضعیت: `{status}`). ابتدا @{bot} را ادمین کنید.",
        "channel_no_post_perm": "⚠️ ربات در کانال `{title}` ({ch}) ادمین هست اما دسترسی **ارسال پیام (Post Messages)** بسته است.",
        "channel_ok": "✅ `{title}` ({ch}) — ربات ادمین است و دسترسی کامل دارد.",
        "approve_btn": "✅ تایید و ارسال ({channels})",
        "reject_btn": "❌ رد کردن",
        "approved_done": "✅ منتشر شد در {channels}",
        "rejected_done": "❌ رد شده توسط ادمین",
        "already_decided": "این پست قبلاً تعیین وضعیت شده است.",
        "second_ch_preview": "📝 پیش‌نمایش کپشن برای {channel}:\n\n{caption}",
        "album_preview_msg": "👆 پیش‌نمایش پست آلبومی (ID: {ig_id})\n🔗 لینک: {permalink}\n📢 کانال(ها): {channels}\n\nآیا منتشر شود؟",
        "unlimited": "نامحدود",
        "none_label": "بدون محدودیت (همه تاریخ‌ها)",
        "oldest_first": "قدیمی‌ترین به جدیدترین",
        "newest_first": "جدیدترین به قدیمی‌ترین (امروز -> دیروز -> قبل‌تر)",
        "channel_item": (
            "{idx}. 📢 **{name}** (`{channel}`)\n"
            "   • 📸 اینستاگرام: `@{ig}`\n"
            "   • 📝 حالت کپشن: `{cap_mode}`\n"
            "   • 📞 تماس: `{phone}` | 📩 ادمین: `{admin}`\n"
            "   • 🛡 وضعیت: {status}"
        ),
        "single_editor_text": (
            "✏️ **تنظیمات کانال `{channel}` ({name}):**\n"
            "━━━━━━━━━━━━━━\n"
            "• 📸 اینستاگرام: `@{ig}`\n"
            "• 📝 حالت کپشن: `{cap_mode}`\n"
            "• 📞 تماس: `{phone}` | 📩 ادمین: `{admin}`\n"
            "• ✨ توضیحات اضافه: `{extra}`\n\n"
            "👇 موردی که می‌خواهید ویرایش کنید را انتخاب کنید:"
        ),
        "btn_back_channels": "🔙 بازگشت به لیست کانال‌ها",
        "btn_change_ch_mode": "📝 حالت کپشن: {mode}",
        "ask_edit_field": "✏️ مقدار جدید برای **{field}** را بفرستید (یا `-` برای پاک کردن، `/cancel` برای انصراف):",
        "field_updated": "✅ با موفقیت ذخیره شد.",
        "channel_deleted": "🗑 اتصال کانال حذف شد.",
        "not_found": "⚠️ مورد یافت نشد.",
    },
}


def normalize_lang(lang: str) -> str:
    val = (lang or "en").strip().lower()
    return val if val in SUPPORTED_LANGUAGES else "en"


def t(lang: str, key: str, **kwargs) -> str:
    code = normalize_lang(lang)
    template = STRINGS.get(code, STRINGS["en"]).get(key) or STRINGS["en"].get(key, key)
    if kwargs:
        try:
            return template.format(**kwargs)
        except Exception:
            return template
    return template