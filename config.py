import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
logger = logging.getLogger("insta_to_tel.config")

BOT_VERSION = "1.3.1"
BOT_RELEASE_DATE = "2026-11-25"

DEFAULT_PROMPT_DESCRIPTION_EN = (
    "Rewrite the Instagram post caption into a clean, concise, engaging Telegram post. "
    "Remove Instagram-only calls to action (such as 'comment below', 'link in bio', or 'DM for details'). "
    "Keep the key product/topic details clear and natural, and add 3-5 relevant hashtags at the end."
)

DEFAULT_PROMPT_DESCRIPTION_FA = (
    "کپشن اینستاگرام را به یک متن کوتاه، جذاب، خوانا و استاندارد برای کانال تلگرام بازنویسی کن. "
    "عبارات مخصوص اینستاگرام (مثل «کامنت بذارید»، «لینک در بیو»، «کلمه فلان رو بفرست» یا «قیمت در دایرکت») را حذف کن. "
    "اطلاعات کلیدی پست را حفظ کن و در پایان ۳ تا ۵ هشتگ مرتبط قرار بده."
)

DEFAULT_CAPTION_TEMPLATE = "{clean_caption}\n\n📢 {channel_id}"
VALID_CAPTION_MODES = ("ai", "original", "template", "none")

DEFAULT_ENV_CONTENT = """# Minimal required in .env (configure everything else inside Telegram -> System Settings):
TELEGRAM_BOT_TOKEN=
TELEGRAM_ADMIN_CHAT_ID=

# Optional defaults (also editable live inside Telegram bot):
BOT_LANGUAGE=en
IG_USERNAME=
IG_PASSWORD=
TARGET_IG_USERNAME=
TELEGRAM_CHANNEL_ID=
AI_PROVIDER=gemini
AI_API_KEY=
AI_MODEL=gemini-2.5-flash
CAPTION_MODE=ai
MIN_POST_DATE=2026-01-01
DAILY_POST_LIMIT=2
POST_SORT_ORDER=newest_first
APPROVAL_MODE=admin_confirm
POLL_INTERVAL_SECONDS=3600
POST_CHECK_LIMIT=12
POST_SCAN_LIMIT=150
"""


def ensure_env_file() -> Path:
    env_path = BASE_DIR / ".env"
    example_path = BASE_DIR / ".env.example"
    if not env_path.exists():
        if example_path.exists():
            shutil.copyfile(example_path, env_path)
            logger.info("Created .env automatically from .env.example")
        else:
            env_path.write_text(DEFAULT_ENV_CONTENT, encoding="utf-8")
            logger.info("Created default .env file at %s", env_path)
    return env_path


def get_default_prompt(lang: str = "en") -> str:
    return DEFAULT_PROMPT_DESCRIPTION_FA if (lang or "").strip().lower() == "fa" else DEFAULT_PROMPT_DESCRIPTION_EN


def _clean_username(raw: str) -> str:
    val = (raw or "").strip()
    if "instagram.com/" in val:
        val = val.split("instagram.com/", 1)[1].split("/")[0].split("?")[0]
    return val.lstrip("@").strip()


@dataclass
class Config:
    bot_language: str
    target_ig_username: str
    ig_username: str
    ig_password: str
    telegram_api_base_url: str
    telegram_bot_token: str
    telegram_channel_id: str
    telegram_second_channel_id: str
    telegram_admin_chat_id: str
    webhook_domain: str
    webhook_secret: str
    webhook_path_prefix: str
    cron_secret: str
    shop_name: str
    shop_admin_id: str
    shop_phone: str
    shop_extra_desc: str
    caption_mode: str
    caption_template: str
    ai_provider: str
    ai_api_key: str
    ai_model: str
    prompt_description: str
    poll_interval_seconds: int
    post_check_limit: int
    post_scan_limit: int
    min_post_date: str
    daily_post_limit: int
    min_hours_between_posts: int
    post_sort_order: str
    seed_without_sending_on_first_run: bool
    approval_mode: str
    send_logs_to_admin: bool
    proxy_url: str
    db_path: Path


def load_config() -> Config:
    env_path = ensure_env_file()
    load_dotenv(env_path, override=True)

    bot_language = os.getenv("BOT_LANGUAGE", "en").strip().lower()
    if bot_language not in ("en", "fa"):
        bot_language = "en"

    ai_provider = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    default_models = {
        "gemini": "gemini-2.5-flash",
        "groq": "llama-3.3-70b-versatile",
        "openai": "gpt-4o-mini",
        "openrouter": "google/gemini-2.5-flash",
        "none": "",
    }
    ai_model = os.getenv("AI_MODEL", "").strip() or default_models.get(ai_provider, "gemini-2.5-flash")

    caption_mode = os.getenv("CAPTION_MODE", "ai").strip().lower()
    if caption_mode not in VALID_CAPTION_MODES:
        caption_mode = "ai"

    caption_template = os.getenv("CAPTION_TEMPLATE", "").strip() or DEFAULT_CAPTION_TEMPLATE

    shop_name = (os.getenv("BRAND_NAME") or os.getenv("SHOP_NAME") or "").strip()
    shop_admin_id = (os.getenv("BRAND_ADMIN_ID") or os.getenv("SHOP_ADMIN_ID") or "").strip()
    shop_phone = (os.getenv("BRAND_PHONE") or os.getenv("SHOP_PHONE") or "").strip()
    shop_extra_desc = (os.getenv("BRAND_EXTRA_DESC") or os.getenv("SHOP_EXTRA_DESC") or "").strip()

    prompt_description = os.getenv("PROMPT_DESCRIPTION", "").strip() or get_default_prompt(bot_language)

    raw_limit = (
        os.getenv("POST_CHECK_LIMIT", "").strip()
        or os.getenv("INITIAL_SYNC_LIMIT", "").strip()
        or "12"
    )
    post_check_limit = max(1, int(raw_limit))
    post_scan_limit = max(post_check_limit, int(os.getenv("POST_SCAN_LIMIT", "150").strip() or "150"))

    min_post_date = os.getenv("MIN_POST_DATE", "").strip()
    daily_post_limit = max(0, int(os.getenv("DAILY_POST_LIMIT", "0").strip() or "0"))
    min_hours_between_posts = max(0, int(os.getenv("MIN_HOURS_BETWEEN_POSTS", "0").strip() or "0"))
    post_sort_order = os.getenv("POST_SORT_ORDER", "newest_first").strip().lower()
    if post_sort_order not in ("oldest_first", "newest_first"):
        post_sort_order = "newest_first"

    tg_base = os.getenv("TELEGRAM_API_BASE_URL", "https://api.telegram.org").strip().rstrip("/")
    webhook_domain = os.getenv("WEBHOOK_DOMAIN", "").strip().rstrip("/")
    if webhook_domain and not webhook_domain.startswith("http"):
        webhook_domain = f"https://{webhook_domain}"

    prefix = os.getenv("WEBHOOK_PATH_PREFIX", "").strip().strip("/")
    webhook_path_prefix = f"/{prefix}" if prefix else ""

    db_file = os.getenv("DB_PATH", str(BASE_DIR / "data" / "state.db")).strip()

    return Config(
        bot_language=bot_language,
        target_ig_username=_clean_username(os.getenv("TARGET_IG_USERNAME", "")),
        ig_username=os.getenv("IG_USERNAME", "").strip(),
        ig_password=os.getenv("IG_PASSWORD", "").strip(),
        telegram_api_base_url=tg_base,
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_channel_id=os.getenv("TELEGRAM_CHANNEL_ID", "").strip(),
        telegram_second_channel_id=os.getenv("TELEGRAM_SECOND_CHANNEL_ID", "").strip(),
        telegram_admin_chat_id=os.getenv("TELEGRAM_ADMIN_CHAT_ID", "").strip(),
        webhook_domain=webhook_domain,
        webhook_secret=os.getenv("WEBHOOK_SECRET", "").strip(),
        webhook_path_prefix=webhook_path_prefix,
        cron_secret=os.getenv("CRON_SECRET", "").strip(),
        shop_name=shop_name,
        shop_admin_id=shop_admin_id,
        shop_phone=shop_phone,
        shop_extra_desc=shop_extra_desc,
        caption_mode=caption_mode,
        caption_template=caption_template,
        ai_provider=ai_provider,
        ai_api_key=os.getenv("AI_API_KEY", "").strip(),
        ai_model=ai_model,
        prompt_description=prompt_description,
        poll_interval_seconds=max(60, int(os.getenv("POLL_INTERVAL_SECONDS", "3600").strip() or "3600")),
        post_check_limit=post_check_limit,
        post_scan_limit=post_scan_limit,
        min_post_date=min_post_date,
        daily_post_limit=daily_post_limit,
        min_hours_between_posts=min_hours_between_posts,
        post_sort_order=post_sort_order,
        seed_without_sending_on_first_run=os.getenv("SEED_WITHOUT_SENDING_ON_FIRST_RUN", "false").strip().lower()
        in ("1", "true", "yes"),
        approval_mode=os.getenv("APPROVAL_MODE", "admin_confirm").strip().lower(),
        send_logs_to_admin=os.getenv("SEND_LOGS_TO_ADMIN", "true").strip().lower() in ("1", "true", "yes"),
        proxy_url=os.getenv("PROXY_URL", "").strip(),
        db_path=Path(db_file),
    )