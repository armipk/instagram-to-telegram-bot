import argparse
from collections import deque
from datetime import datetime
import json
import logging
import os
import random
import re
import sys
import threading
import time
from typing import Any, Deque, Dict, List, Optional, Tuple
import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from ai_rewriter import AICaptionRewriter
from config import (
    BOT_RELEASE_DATE,
    BOT_VERSION,
    Config,
    DEFAULT_CAPTION_TEMPLATE,
    VALID_CAPTION_MODES,
    get_default_prompt,
    load_config,
)
from database import StateDB
from i18n import BUTTON_ALIASES, normalize_lang, t
from instagram_client import InstagramPublicClient, get_ig_version_info
from telegram_publisher import DEFAULT_UA, TelegramPublisher, get_reply_keyboard

RECENT_LOGS: Deque[str] = deque(maxlen=40)


class RingBufferLogHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            RECENT_LOGS.append(self.format(record))
        except Exception:
            pass


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
)
_ring_handler = RingBufferLogHandler()
_ring_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S"))
logging.getLogger().addHandler(_ring_handler)

logger = logging.getLogger("insta_to_tel.main")

IG_URL_REGEX = re.compile(r"https?://(?:www\.)?instagram\.com/(?:[^/\s]+/)?(?:p|reel|reels|tv)/[A-Za-z0-9_-]+/?")
VALID_CHANNEL_REGEX = re.compile(r"^(?:@[A-Za-z0-9_]{4,64}|-100\d{6,20})$")

DEFAULT_AI_MODELS = {
    "gemini": "gemini-2.5-flash",
    "groq": "llama-3.3-70b-versatile",
    "openai": "gpt-4o-mini",
    "openrouter": "google/gemini-2.5-flash",
    "none": "",
}


def _mask_secret(val: str) -> str:
    s = (val or "").strip()
    if not s:
        return "-"
    if len(s) <= 6:
        return "••••••"
    return f"{s[:3]}•••{s[-3:]}"


class InstaToTelegramService:
    def __init__(self, config: Config):
        self.config = config
        self.db = StateDB(config.db_path, default_admin_id=config.telegram_admin_chat_id)
        self.ig = InstagramPublicClient(config, self.db)
        self.ai = AICaptionRewriter(config)
        self.tg = TelegramPublisher(config, media_fetcher=self._fetch_ig_media)

        self.poll_session = requests.Session()
        if config.proxy_url:
            self.poll_session.proxies = {"http": config.proxy_url, "https": config.proxy_url}
        self.poll_session.headers.update({"User-Agent": DEFAULT_UA})

        self._tg_update_offset = 0
        self._sync_lock = threading.Lock()

        self.db.ensure_default_mappings(
            default_ig=config.target_ig_username,
            ch1=config.telegram_channel_id,
            ch2=config.telegram_second_channel_id,
            shop_name=config.shop_name,
            shop_admin_id=config.shop_admin_id,
            shop_phone=config.shop_phone,
            shop_extra_desc=config.shop_extra_desc,
            prompt_description=config.prompt_description,
        )
        self.reload_config()

    @property
    def lang(self) -> str:
        return normalize_lang(self.config.bot_language)

    def _fetch_ig_media(self, url: str) -> Tuple[bytes, str]:
        return self.ig.download_media_bytes(url)

    def _prefetch_post_media(self, post: Dict[str, Any]) -> None:
        urls: List[str] = []
        media_url = str(post.get("media_url") or "")
        if media_url.startswith("http"):
            urls.append(media_url)
        children = post.get("children") or []
        if isinstance(children, dict):
            children = children.get("data") or []
        if isinstance(children, list):
            for child in children:
                if isinstance(child, dict):
                    child_url = str(child.get("media_url") or "")
                    if child_url.startswith("http") and child_url not in urls:
                        urls.append(child_url)
        pk = str(post.get("id") or "")
        for item_url in urls:
            try:
                data, content_type = self.ig.download_media_bytes(item_url, media_pk=pk)
                self.tg.remember_media(item_url, data, content_type)
            except Exception as exc:
                logger.warning("Media prefetch failed for %s: %s", pk, exc)

    def _apply_proxy_to_sessions(self, proxy_url: str) -> None:
        proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else {}
        self.tg.session.proxies = dict(proxies)
        self.poll_session.proxies = dict(proxies)
        self.ai._apply_ai_proxy()

    def reload_config(self) -> None:
        old_ig_user = self.config.ig_username if hasattr(self, "config") else ""
        old_ig_pass = self.config.ig_password if hasattr(self, "config") else ""
        old_proxy = self.config.proxy_url if hasattr(self, "config") else ""

        new_cfg = load_config()
        new_cfg.db_path = self.config.db_path
        self.db.default_admin_id = new_cfg.telegram_admin_chat_id

        db_lang = self.db.get_setting("bot_language")
        if db_lang in ("en", "fa"):
            new_cfg.bot_language = db_lang

        if self.db.has_setting("ig_username"):
            new_cfg.ig_username = self.db.get_setting("ig_username")
        if self.db.has_setting("ig_password"):
            new_cfg.ig_password = self.db.get_setting("ig_password")
        if self.db.has_setting("target_ig_username"):
            new_cfg.target_ig_username = self.db.normalize_page(self.db.get_setting("target_ig_username"))

        if self.db.has_setting("ai_provider"):
            prov = self.db.get_setting("ai_provider").lower()
            if prov in DEFAULT_AI_MODELS:
                new_cfg.ai_provider = prov
                if not self.db.has_setting("ai_model"):
                    new_cfg.ai_model = DEFAULT_AI_MODELS[prov]
        if self.db.has_setting("ai_api_key"):
            new_cfg.ai_api_key = self.db.get_setting("ai_api_key")
        if self.db.has_setting("ai_model"):
            model_val = self.db.get_setting("ai_model")
            if model_val:
                new_cfg.ai_model = model_val

        if self.db.has_setting("approval_mode"):
            app_mode = self.db.get_setting("approval_mode").lower()
            if app_mode in ("admin_confirm", "auto"):
                new_cfg.approval_mode = app_mode

        if self.db.has_setting("poll_interval_seconds"):
            raw_sec = self.db.get_setting("poll_interval_seconds")
            if raw_sec.isdigit():
                new_cfg.poll_interval_seconds = max(60, int(raw_sec))

        if self.db.has_setting("post_check_limit"):
            raw_lim = self.db.get_setting("post_check_limit")
            if raw_lim.isdigit():
                new_cfg.post_check_limit = max(1, int(raw_lim))
                new_cfg.post_scan_limit = max(new_cfg.post_scan_limit, new_cfg.post_check_limit)

        if self.db.has_setting("proxy_url"):
            p_val = self.db.get_setting("proxy_url")
            new_cfg.proxy_url = "" if p_val.lower() in ("none", "off", "-") else p_val

        db_mode = self.db.get_setting("caption_mode")
        if db_mode in VALID_CAPTION_MODES:
            new_cfg.caption_mode = db_mode

        db_tpl = self.db.get_setting("caption_template")
        if db_tpl:
            new_cfg.caption_template = db_tpl

        custom_prompt = self.db.get_global_prompt_description("")
        if custom_prompt:
            new_cfg.prompt_description = custom_prompt
        elif not os.getenv("PROMPT_DESCRIPTION", "").strip():
            new_cfg.prompt_description = get_default_prompt(new_cfg.bot_language)

        db_min_date = self.db.get_setting("min_post_date")
        if db_min_date:
            new_cfg.min_post_date = "" if db_min_date.lower() in ("none", "off") else db_min_date

        db_daily = self.db.get_setting("daily_post_limit")
        if db_daily.isdigit():
            new_cfg.daily_post_limit = int(db_daily)

        db_hours = self.db.get_setting("min_hours_between_posts")
        if db_hours.isdigit():
            new_cfg.min_hours_between_posts = int(db_hours)

        db_sort = self.db.get_setting("post_sort_order")
        if db_sort in ("oldest_first", "newest_first"):
            new_cfg.post_sort_order = db_sort

        self.config = new_cfg
        self.ig.config = new_cfg
        self.ai.config = new_cfg
        self.tg.config = new_cfg

        if new_cfg.ig_username != old_ig_user:
            self.ig.reset_client(clear_session_file=bool(old_ig_user))
        elif new_cfg.ig_password != old_ig_pass or new_cfg.proxy_url != old_proxy:
            self.ig.reset_client(clear_session_file=False)

        self._apply_proxy_to_sessions(new_cfg.proxy_url)

    def notify_admin_log(self, text: str) -> None:
        if self.config.send_logs_to_admin and self.config.telegram_admin_chat_id:
            self.tg.send_admin_notification(text, with_keyboard=True, lang=self.lang)

    def _mode_label(self, mode: str) -> str:
        m = (mode or self.config.caption_mode or "ai").strip().lower()
        return t(self.lang, f"mode_{m}") if m in VALID_CAPTION_MODES else m

    @staticmethod
    def _map_field(ch_map: Dict[str, Any], key: str) -> str:
        value = ch_map.get(key)
        return "" if value is None else str(value).strip()

    def _build_caption_for_channel_map(
        self,
        raw_caption: str,
        ch_map: Dict[str, Any],
        default_style: int = 1,
        permalink: str = "",
        post_date: str = "",
    ) -> str:
        ch_id = ch_map["channel_id"]
        style_idx = int(ch_map.get("caption_style") or default_style)
        ch_mode = self._map_field(ch_map, "caption_mode") or self.config.caption_mode
        ch_tpl = self._map_field(ch_map, "caption_template") or self.config.caption_template
        ch_prompt = self._map_field(ch_map, "prompt_description") or self.config.prompt_description
        return self.ai.build_caption(
            raw_caption=raw_caption,
            mode=ch_mode,
            style_index=style_idx,
            lang=self.lang,
            channel_id=ch_id,
            shop_name=self._map_field(ch_map, "shop_name") or self.config.shop_name,
            shop_admin_id=self._map_field(ch_map, "shop_admin_id") or self.config.shop_admin_id,
            shop_phone=self._map_field(ch_map, "shop_phone") or self.config.shop_phone,
            shop_extra_desc=self._map_field(ch_map, "shop_extra_desc") or self.config.shop_extra_desc,
            prompt_description=ch_prompt,
            caption_template=ch_tpl,
            permalink=permalink,
            post_date=post_date,
        )

    def _build_channel_captions(
        self,
        raw_caption: str,
        target_channels: List[Dict[str, Any]],
        permalink: str = "",
        post_date: str = "",
    ) -> Tuple[str, Dict[str, str]]:
        channel_captions: Dict[str, str] = {}
        primary_caption = ""
        for idx, ch_map in enumerate(target_channels):
            ch_id = ch_map["channel_id"]
            cap = self._build_caption_for_channel_map(
                raw_caption, ch_map, default_style=idx + 1, permalink=permalink, post_date=post_date
            )
            channel_captions[ch_id] = cap
            if idx == 0:
                primary_caption = cap

        if not target_channels:
            primary_caption = self.ai.build_caption(
                raw_caption, mode=self.config.caption_mode, lang=self.lang, permalink=permalink, post_date=post_date
            )
        return primary_caption, channel_captions

    def _get_target_channels_for_page(self, ig_username: str) -> List[Dict[str, Any]]:
        channels = self.db.get_channels_for_page(ig_username)
        if channels:
            return channels
        if self.config.telegram_channel_id:
            return [
                {
                    "id": 0,
                    "ig_username": self.db.normalize_page(ig_username),
                    "channel_id": self.config.telegram_channel_id,
                    "shop_name": self.config.shop_name,
                    "shop_admin_id": self.config.shop_admin_id,
                    "shop_phone": self.config.shop_phone,
                    "shop_extra_desc": self.config.shop_extra_desc,
                    "prompt_description": self.config.prompt_description,
                    "caption_mode": "",
                    "caption_template": "",
                    "caption_style": 1,
                }
            ]
        return []

    def _can_send_to_channel_today(self, ig_page: str, ch_id: str) -> Tuple[bool, str]:
        daily_limit = self.config.daily_post_limit
        if daily_limit > 0:
            sent_today = self.db.get_daily_delivery_count(ig_page, ch_id)
            if sent_today >= daily_limit:
                return False, "daily_limit"

        min_hours = self.config.min_hours_between_posts
        if min_hours > 0:
            last_ts = self.db.get_last_delivery_time(ig_page, ch_id)
            if last_ts and (time.time() - last_ts) < (min_hours * 3600):
                return False, "spacing"
        return True, ""

    def _build_approval_markup(self, ig_id: str, primary_channels: List[str], page: str = "") -> Dict[str, Any]:
        page_key = self.db.normalize_page(page)
        token = f"{page_key}:{ig_id}" if page_key else str(ig_id)
        primary_str = ", ".join(primary_channels) if primary_channels else self.config.telegram_channel_id
        rows: List[List[Dict[str, str]]] = [
            [
                {"text": t(self.lang, "approve_btn", channels=primary_str), "callback_data": f"approve:{token}"},
                {"text": t(self.lang, "reject_btn"), "callback_data": f"reject:{token}"},
            ]
        ]

        seen = set(primary_channels)
        for m in self.db.get_all_mappings():
            ch_id = m["channel_id"]
            if ch_id not in seen:
                seen.add(ch_id)
                b_name = m.get("shop_name") or ch_id
                rows.append([{"text": f"📤 {b_name} ({ch_id})", "callback_data": f"approve_ch:{token}:{m['id']}"}])
        return {"inline_keyboard": rows}

    @staticmethod
    def _parse_approval_token(token: str) -> Tuple[str, str]:
        token = token or ""
        if ":" in token:
            page, ig_id = token.split(":", 1)
            if page and not page.isdigit():
                return page.strip().lstrip("@").lower(), ig_id
        return "", token

    def publish_to_all_mapped_channels(
        self, post: Dict[str, Any], default_caption: str
    ) -> Tuple[List[str], List[str]]:
        channel_captions: Dict[str, str] = post.get("channel_captions") or {
            self.config.telegram_channel_id: default_caption
        }
        succeeded: List[str] = []
        failed_msgs: List[str] = []

        for ch_id, ch_caption in channel_captions.items():
            is_ok, status_msg = self.tg.check_channel_admin_access(ch_id, lang=self.lang)
            if not is_ok:
                failed_msgs.append(status_msg)
                self.tg.send_message(self.config.telegram_admin_chat_id, status_msg)
                continue
            try:
                self.tg.publish_instagram_post(post, ch_caption, chat_id=ch_id)
                succeeded.append(ch_id)
                time.sleep(1)
            except Exception as exc:
                err_str = f"❌ Failed publishing to {ch_id}: {exc}"
                failed_msgs.append(err_str)
                logger.error(err_str)
        return succeeded, failed_msgs

    def send_startup_flag_to_admin(self, mode_label: str = "Auto-Sync") -> None:
        self.reload_config()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        mappings = self.db.get_all_mappings()
        map_lines = [
            f"  • @{m['ig_username']} ➔ {m['channel_id']} ({m.get('shop_name') or m['channel_id']})"
            for m in mappings
        ]
        map_summary = "\n".join(map_lines) if map_lines else t(self.lang, "no_mappings")
        hours_val = round(self.config.poll_interval_seconds / 3600, 2)
        interval_hours = str(int(hours_val)) if hours_val.is_integer() else str(hours_val)
        daily_str = str(self.config.daily_post_limit) if self.config.daily_post_limit > 0 else t(self.lang, "unlimited")
        min_date_str = self.config.min_post_date or t(self.lang, "none_label")

        ig_ver = get_ig_version_info()
        msg = t(
            self.lang,
            "startup_flag",
            version=BOT_VERSION,
            release_date=BOT_RELEASE_DATE,
            ig_app_ver=ig_ver["ig_app_version"],
            now=now_str,
            mode=mode_label,
            hours=interval_hours,
            caption_mode=self._mode_label(self.config.caption_mode),
            min_date=min_date_str,
            daily_limit=daily_str,
            mappings=map_summary,
        )
        self.tg.send_admin_notification(msg, with_keyboard=True, lang=self.lang)

    def process_single_url(self, url: str, dry_run: bool = False, reply_chat_id: Optional[str] = None) -> bool:
        self.reload_config()
        post = self.ig.fetch_post_by_url(url)
        ig_id = str(post["id"])
        media_type = post.get("media_type", "IMAGE")
        raw_caption = post.get("caption") or ""
        permalink = post.get("permalink", url)
        post_date = post.get("post_date", "")
        post["raw_caption"] = raw_caption

        page_key = self.db.normalize_page(self.config.target_ig_username)
        post["source_page"] = page_key
        self._prefetch_post_media(post)

        target_channels = self._get_target_channels_for_page(page_key)
        primary_caption, channel_captions = self._build_channel_captions(
            raw_caption, target_channels, permalink=permalink, post_date=post_date
        )
        post["channel_captions"] = channel_captions
        ch_names = list(channel_captions.keys())

        if dry_run:
            for ch_name, cap in channel_captions.items():
                print(f"\n{'='*60}\n[DRY-RUN] Channel: {ch_name} | Post: {ig_id} ({media_type})\n{'-'*60}\n{cap}\n{'='*60}\n")
            return True

        target_user = reply_chat_id or self.config.telegram_admin_chat_id
        is_admin = not target_user or str(target_user) == str(self.config.telegram_admin_chat_id)

        if is_admin and self.config.approval_mode == "admin_confirm" and ch_names:
            custom_markup = self._build_approval_markup(ig_id, ch_names, page_key)
            updated_post = self.tg.send_admin_approval_request(
                post,
                primary_caption,
                target_channels_info=ch_names,
                custom_markup=custom_markup,
                lang=self.lang,
            )
            updated_post["source_page"] = page_key
            self.db.save_pending_approval(ig_id, updated_post, primary_caption, page=page_key)
            for ch in ch_names:
                self.db.mark_page_delivery(page_key, ch, ig_id, "awaiting_approval")
        elif target_user and not is_admin:
            self.tg.publish_instagram_post(post, primary_caption, chat_id=str(target_user))
        else:
            succeeded, _ = self.publish_to_all_mapped_channels(post, primary_caption)
            for ch in succeeded:
                self.db.mark_page_delivery(page_key, ch, ig_id, "sent_via_link")
            if succeeded:
                self.db.mark_processed(ig_id, media_type, permalink, primary_caption, status="sent_via_link")
        return True

    def sync_posts_once(self, dry_run: bool = False, triggered_by_admin: bool = False) -> int:
        if not self._sync_lock.acquire(blocking=False):
            if triggered_by_admin:
                self.notify_admin_log(t(self.lang, "sync_already_running"))
            return 0

        try:
            self.reload_config()
            limit = self.config.post_check_limit
            tracked_pages = self.db.get_tracked_ig_pages(self.config.target_ig_username)
            total_published = 0
            fetched_cache: Dict[str, Tuple[List[Dict[str, Any]], bool]] = {}

            for ig_page in tracked_pages:
                ig_page_key = self.db.normalize_page(ig_page)
                target_channels = self._get_target_channels_for_page(ig_page_key)
                if not target_channels:
                    continue
                ch_names = [c["channel_id"] for c in target_channels]

                max_slots_needed = self.config.daily_post_limit if self.config.daily_post_limit > 0 else limit
                if not dry_run:
                    allowed_slots: List[int] = []
                    blocked_reasons: Dict[str, str] = {}
                    for cid in ch_names:
                        allowed, reason = self._can_send_to_channel_today(ig_page_key, cid)
                        if allowed:
                            if self.config.daily_post_limit > 0:
                                sent_today = self.db.get_daily_delivery_count(ig_page_key, cid)
                                allowed_slots.append(max(0, self.config.daily_post_limit - sent_today))
                            else:
                                allowed_slots.append(limit)
                        else:
                            blocked_reasons[cid] = reason

                    if not allowed_slots:
                        if triggered_by_admin:
                            for cid, reason in blocked_reasons.items():
                                if reason == "daily_limit":
                                    self.notify_admin_log(
                                        t(
                                            self.lang,
                                            "sync_daily_limit_reached",
                                            limit=self.config.daily_post_limit,
                                            page=ig_page_key,
                                            channel=cid,
                                        )
                                    )
                        continue
                    max_slots_needed = max(allowed_slots)

                if triggered_by_admin and not dry_run:
                    self.notify_admin_log(
                        t(self.lang, "sync_checking_page", limit=limit, page=ig_page_key, targets=", ".join(ch_names))
                    )

                if ig_page_key in fetched_cache:
                    posts, used_deep = fetched_cache[ig_page_key]
                else:
                    posts = self.ig.fetch_recent_posts(
                        username=ig_page_key,
                        limit=limit,
                        min_post_date=self.config.min_post_date,
                        sort_order=self.config.post_sort_order,
                        deep_scan=False,
                    )
                    used_deep = False
                    fetched_cache[ig_page_key] = (posts, used_deep)

                if not posts and not used_deep and self.config.post_scan_limit > limit:
                    posts = self.ig.fetch_recent_posts(
                        username=ig_page_key,
                        limit=limit,
                        min_post_date=self.config.min_post_date,
                        sort_order=self.config.post_sort_order,
                        deep_scan=True,
                    )
                    used_deep = True
                    fetched_cache[ig_page_key] = (posts, used_deep)

                if not posts:
                    if triggered_by_admin and not dry_run:
                        self.notify_admin_log(t(self.lang, "sync_no_posts", page=ig_page_key))
                    continue

                max_taken_ts = max((float(p.get("taken_ts") or 0.0) for p in posts), default=0.0)
                baseline = self.db.get_page_baseline(ig_page_key)
                if baseline is None:
                    baseline = max_taken_ts if max_taken_ts > 0 else time.time()
                    if not dry_run:
                        self.db.set_page_baseline(ig_page_key, baseline)

                reverse_sort = (self.config.post_sort_order or "newest_first").strip().lower() != "oldest_first"

                def _prioritize_and_filter(post_list: List[Dict[str, Any]]) -> List[Tuple[Dict[str, Any], List[str], bool]]:
                    # Priority 1: Live new posts published after monitoring started (taken_ts > baseline)
                    # Priority 2: Unsent older posts walking backward toward MIN_POST_DATE to fill daily quota
                    new_posts = [p for p in post_list if float(p.get("taken_ts") or 0.0) > baseline]
                    new_posts.sort(key=lambda item: float(item.get("taken_ts") or 0.0), reverse=reverse_sort)
                    new_ids = {str(p["id"]) for p in new_posts}

                    backfill_posts = [p for p in post_list if str(p["id"]) not in new_ids]
                    backfill_posts.sort(key=lambda item: float(item.get("taken_ts") or 0.0), reverse=reverse_sort)

                    work: List[Tuple[Dict[str, Any], List[str], bool]] = []
                    for p in new_posts + backfill_posts:
                        needed = self.db.channels_still_needed(ig_page_key, ch_names, str(p["id"]))
                        if needed:
                            work.append((p, needed, str(p["id"]) in new_ids))
                    return work

                pending_work = _prioritize_and_filter(posts)

                # If recent posts are already sent and daily quota still has open slots, scan deeper history
                if (
                    len(pending_work) < max_slots_needed
                    and not used_deep
                    and self.config.post_scan_limit > limit
                ):
                    deep_posts = self.ig.fetch_recent_posts(
                        username=ig_page_key,
                        limit=limit,
                        min_post_date=self.config.min_post_date,
                        sort_order=self.config.post_sort_order,
                        deep_scan=True,
                    )
                    if deep_posts:
                        posts = deep_posts
                        fetched_cache[ig_page_key] = (posts, True)
                        pending_work = _prioritize_and_filter(posts)

                if not pending_work:
                    if triggered_by_admin and not dry_run:
                        self.notify_admin_log(t(self.lang, "sync_no_new", page=ig_page_key, count=len(posts)))
                    continue

                is_first_run = not self.db.page_has_deliveries(ig_page_key) and self.db.get_processed_count() == 0
                if is_first_run and not dry_run and self.config.seed_without_sending_on_first_run:
                    for p, needed, _ in pending_work:
                        for ch in needed:
                            self.db.mark_page_delivery(ig_page_key, ch, str(p["id"]), "seeded_initial")
                    continue

                quota_notified = set()
                for post, needed_channels, is_new_post in pending_work:
                    eligible_channels: List[Dict[str, Any]] = []
                    for ch_map in target_channels:
                        cid = ch_map["channel_id"]
                        if cid not in needed_channels:
                            continue
                        if dry_run:
                            eligible_channels.append(ch_map)
                            continue
                        allowed, reason = self._can_send_to_channel_today(ig_page_key, cid)
                        if allowed:
                            eligible_channels.append(ch_map)
                        elif reason == "daily_limit" and cid not in quota_notified and triggered_by_admin:
                            quota_notified.add(cid)
                            self.notify_admin_log(
                                t(
                                    self.lang,
                                    "sync_daily_limit_reached",
                                    limit=self.config.daily_post_limit,
                                    page=ig_page_key,
                                    channel=cid,
                                )
                            )

                    if not eligible_channels:
                        continue

                    ig_id = str(post["id"])
                    media_type = post.get("media_type", "IMAGE")
                    raw_caption = post.get("caption", "")
                    permalink = post.get("permalink", "")
                    post_date = post.get("post_date", "")
                    post["raw_caption"] = raw_caption
                    post["source_page"] = ig_page_key
                    kind_tag = "NEW" if is_new_post else "BACKFILL"

                    if not dry_run:
                        self._prefetch_post_media(post)

                    active_names = [c["channel_id"] for c in eligible_channels]
                    primary_caption, channel_captions = self._build_channel_captions(
                        raw_caption, eligible_channels, permalink=permalink, post_date=post_date
                    )
                    post["channel_captions"] = channel_captions

                    if dry_run:
                        for ch_name, cap in channel_captions.items():
                            print(
                                f"\n{'='*60}\n[DRY-RUN] [{kind_tag}] @{ig_page_key} -> {ch_name} | Post {ig_id} ({post.get('timestamp','')[:10]})\n"
                                f"{'-'*60}\n{cap}\n{'='*60}\n"
                            )
                        total_published += 1
                        continue

                    try:
                        if self.config.approval_mode == "admin_confirm":
                            custom_markup = self._build_approval_markup(ig_id, active_names, ig_page_key)
                            updated_post = self.tg.send_admin_approval_request(
                                post,
                                primary_caption,
                                target_channels_info=active_names,
                                custom_markup=custom_markup,
                                lang=self.lang,
                            )
                            updated_post["source_page"] = ig_page_key
                            self.db.save_pending_approval(ig_id, updated_post, primary_caption, page=ig_page_key)
                            for ch in active_names:
                                self.db.mark_page_delivery(ig_page_key, ch, ig_id, "awaiting_approval")
                            if len(channel_captions) >= 2:
                                second_ch = active_names[1]
                                self.tg.send_message(
                                    str(self.config.telegram_admin_chat_id),
                                    t(self.lang, "second_ch_preview", channel=second_ch, caption=channel_captions[second_ch]),
                                )
                        else:
                            succeeded, _ = self.publish_to_all_mapped_channels(post, primary_caption)
                            for ch in succeeded:
                                self.db.mark_page_delivery(ig_page_key, ch, ig_id, "sent")
                            if succeeded and not self.db.channels_still_needed(ig_page_key, ch_names, ig_id):
                                self.db.mark_processed(ig_id, media_type, permalink, primary_caption, status="sent")
                        total_published += 1
                        time.sleep(2)
                    except Exception as exc:
                        err_text = t(self.lang, "post_processing_error", ig_id=ig_id, error=exc)
                        logger.error(err_text)
                        self.notify_admin_log(err_text)

            return total_published
        except Exception as exc:
            err_msg = t(self.lang, "sync_error", error=exc)
            logger.error(err_msg)
            if not dry_run:
                self.notify_admin_log(err_msg)
            return 0
        finally:
            self._sync_lock.release()

    def _send_language_panel(self, chat_id: str) -> None:
        self.tg.send_message(
            chat_id,
            t(self.lang, "lang_panel"),
            reply_markup={
                "inline_keyboard": [
                    [
                        {"text": "🇬🇧 English", "callback_data": "set_lang:en"},
                        {"text": "🇮🇷 فارسی", "callback_data": "set_lang:fa"},
                    ]
                ]
            },
        )

    def _send_caption_panel(self, chat_id: str) -> None:
        self.reload_config()
        text = t(
            self.lang,
            "caption_panel_header",
            mode_label=self._mode_label(self.config.caption_mode),
            ai_provider=self.config.ai_provider,
            ai_model=self.config.ai_model,
            prompt=self.config.prompt_description,
            template=self.config.caption_template,
        )
        buttons = [
            [
                {"text": t(self.lang, "btn_set_mode_ai"), "callback_data": "set_cap_mode:ai"},
                {"text": t(self.lang, "btn_set_mode_original"), "callback_data": "set_cap_mode:original"},
            ],
            [
                {"text": t(self.lang, "btn_set_mode_template"), "callback_data": "set_cap_mode:template"},
                {"text": t(self.lang, "btn_set_mode_none"), "callback_data": "set_cap_mode:none"},
            ],
            [
                {"text": t(self.lang, "btn_edit_prompt"), "callback_data": "edit_global_prompt"},
                {"text": t(self.lang, "btn_edit_template"), "callback_data": "edit_global_template"},
            ],
            [
                {"text": t(self.lang, "btn_reset_prompt"), "callback_data": "reset_global_prompt"},
                {"text": t(self.lang, "btn_preview_caption"), "callback_data": "preview_prompt_output"},
            ],
        ]
        self.tg.send_message(chat_id, text, reply_markup={"inline_keyboard": buttons})

    def _send_schedule_panel(self, chat_id: str) -> None:
        self.reload_config()
        mappings = self.db.get_all_mappings()
        today_parts = []
        for m in mappings:
            cnt = self.db.get_daily_delivery_count(m["ig_username"], m["channel_id"])
            today_parts.append(f"@{m['ig_username']}➔{m['channel_id']}: {cnt}")
        today_summary = " | ".join(today_parts) if today_parts else "0"

        daily_str = str(self.config.daily_post_limit) if self.config.daily_post_limit > 0 else t(self.lang, "unlimited")
        min_date_str = self.config.min_post_date or t(self.lang, "none_label")
        sort_str = t(self.lang, self.config.post_sort_order)

        text = t(
            self.lang,
            "schedule_panel",
            min_date=min_date_str,
            daily_limit=daily_str,
            min_hours=self.config.min_hours_between_posts,
            sort_order=sort_str,
            today_summary=today_summary,
        )
        buttons = [
            [{"text": t(self.lang, "btn_edit_min_date"), "callback_data": "sched_edit:min_post_date"}],
            [
                {"text": t(self.lang, "btn_edit_daily_limit"), "callback_data": "sched_edit:daily_post_limit"},
                {"text": t(self.lang, "btn_edit_min_hours"), "callback_data": "sched_edit:min_hours_between_posts"},
            ],
            [{"text": t(self.lang, "btn_toggle_sort"), "callback_data": "sched_toggle_sort"}],
        ]
        self.tg.send_message(chat_id, text, reply_markup={"inline_keyboard": buttons})

    def _send_settings_panel(self, chat_id: str) -> None:
        self.reload_config()
        hours_val = round(self.config.poll_interval_seconds / 3600, 2)
        hours_str = str(int(hours_val)) if hours_val.is_integer() else str(hours_val)
        text = t(
            self.lang,
            "settings_panel",
            ig_user=self.config.ig_username or "-",
            ig_pass=_mask_secret(self.config.ig_password),
            target_ig=f"@{self.config.target_ig_username}" if self.config.target_ig_username else "-",
            ai_provider=self.config.ai_provider,
            ai_model=self.config.ai_model or "-",
            ai_key=_mask_secret(self.config.ai_api_key),
            approval_mode=self.config.approval_mode,
            interval_hours=hours_str,
            fetch_limit=self.config.post_check_limit,
            proxy=self.config.proxy_url or "-",
        )
        buttons = [
            [
                {"text": t(self.lang, "btn_cfg_ig_user"), "callback_data": "cfg_edit:ig_username"},
                {"text": t(self.lang, "btn_cfg_ig_pass"), "callback_data": "cfg_edit:ig_password"},
            ],
            [
                {"text": t(self.lang, "btn_cfg_target_ig"), "callback_data": "cfg_edit:target_ig_username"},
                {"text": t(self.lang, "btn_cfg_reset_ig"), "callback_data": "cfg_reset_ig_session"},
            ],
            [
                {"text": t(self.lang, "btn_cfg_ai_provider", provider=self.config.ai_provider), "callback_data": "cfg_cycle_ai_provider"},
                {"text": t(self.lang, "btn_cfg_ai_key"), "callback_data": "cfg_edit:ai_api_key"},
            ],
            [
                {"text": t(self.lang, "btn_cfg_ai_model"), "callback_data": "cfg_edit:ai_model"},
                {"text": t(self.lang, "btn_cfg_approval", mode=self.config.approval_mode), "callback_data": "cfg_toggle_approval"},
            ],
            [
                {"text": t(self.lang, "btn_cfg_interval"), "callback_data": "cfg_edit:poll_interval_hours"},
                {"text": t(self.lang, "btn_cfg_fetch_limit"), "callback_data": "cfg_edit:post_check_limit"},
            ],
            [
                {"text": t(self.lang, "btn_cfg_proxy"), "callback_data": "cfg_edit:proxy_url"},
            ],
        ]
        self.tg.send_message(chat_id, text, reply_markup={"inline_keyboard": buttons})

    def _send_api_quota_panel(self, chat_id: str) -> None:
        self.reload_config()
        quota = self.ig.get_api_quota_and_expiry()
        if quota.get("ok"):
            ig_section = t(
                self.lang,
                "ig_ok",
                username=quota["username"],
                device=quota.get("device", "-"),
                session_file=quota.get("session_file", "session.json"),
                delay_seconds=quota.get("delay_seconds", "1-3"),
                instagrapi_ver=quota.get("instagrapi_version", "unknown"),
                ig_app_ver=quota.get("ig_app_version", "unknown"),
                ig_version_code=quota.get("ig_version_code", "unknown"),
            )
        else:
            ig_section = t(
                self.lang,
                "ig_err",
                error=quota.get("error"),
                instagrapi_ver=quota.get("instagrapi_version", "unknown"),
                ig_app_ver=quota.get("ig_app_version", "unknown"),
            )

        ai_section = t(
            self.lang,
            "ai_status_section",
            provider=self.config.ai_provider,
            model=self.config.ai_model,
            configured=t(self.lang, "yes" if self.config.ai_api_key else "no"),
        )
        msg = t(self.lang, "quota_panel", ig_section=ig_section, ai_section=ai_section)
        self.tg.send_message(
            chat_id,
            msg,
            reply_markup={"inline_keyboard": [[{"text": t(self.lang, "btn_refresh_quota"), "callback_data": "refresh_api_quota"}]]},
        )

    def _send_channel_management_panel(self, chat_id: str) -> None:
        mappings = self.db.get_all_mappings()
        lines = [t(self.lang, "channels_panel_title")]
        inline_buttons: List[List[Dict[str, str]]] = []
        verified_count = 0

        for m in mappings:
            map_id = m["id"]
            ig_u = m["ig_username"]
            ch_id = m["channel_id"]
            s_name = m.get("shop_name") or ch_id
            s_phone = m.get("shop_phone") or "-"
            s_admin = m.get("shop_admin_id") or "-"
            ch_mode = m.get("caption_mode") or self.config.caption_mode

            is_ok, status_desc = self.tg.check_channel_admin_access(ch_id, lang=self.lang)
            if not is_ok:
                lines.append(f"⚠️ {ch_id}: {status_desc}")
                inline_buttons.append([{"text": t(self.lang, "btn_del_map", channel=ch_id), "callback_data": f"del_map:{map_id}"}])
                continue

            verified_count += 1
            lines.append(
                t(
                    self.lang,
                    "channel_item",
                    idx=verified_count,
                    name=s_name,
                    channel=ch_id,
                    ig=ig_u,
                    cap_mode=self._mode_label(ch_mode),
                    phone=s_phone,
                    admin=s_admin,
                    status=status_desc,
                )
            )
            inline_buttons.append(
                [
                    {"text": t(self.lang, "btn_edit_map", name=s_name), "callback_data": f"edit_map:{map_id}"},
                    {"text": t(self.lang, "btn_del_map", channel=ch_id), "callback_data": f"del_map:{map_id}"},
                ]
            )

        if verified_count == 0 and len(lines) == 1:
            lines.append(t(self.lang, "channels_none"))

        inline_buttons.append([{"text": t(self.lang, "btn_add_mapping"), "callback_data": "wizard_add_mapping"}])
        inline_buttons.append([{"text": t(self.lang, "btn_check_channels"), "callback_data": "check_all_channels"}])
        self.tg.send_message(chat_id, "\n\n".join(lines), reply_markup={"inline_keyboard": inline_buttons})

    def _send_single_channel_editor(self, chat_id: str, map_id: int) -> None:
        m = self.db.get_mapping_by_id(map_id)
        if not m:
            self.tg.send_message(chat_id, t(self.lang, "not_found"))
            return
        ch_mode = m.get("caption_mode") or self.config.caption_mode
        text = t(
            self.lang,
            "single_editor_text",
            channel=m["channel_id"],
            name=m.get("shop_name") or m["channel_id"],
            ig=m["ig_username"],
            cap_mode=self._mode_label(ch_mode),
            phone=m.get("shop_phone") or "-",
            admin=m.get("shop_admin_id") or "-",
            extra=m.get("shop_extra_desc") or "-",
        )
        buttons = [
            [
                {"text": "🏷 Brand/Name", "callback_data": f"edit_field:{map_id}:shop_name"},
                {"text": "📸 Instagram", "callback_data": f"edit_field:{map_id}:ig_username"},
            ],
            [
                {"text": "📞 Phone", "callback_data": f"edit_field:{map_id}:shop_phone"},
                {"text": "📩 Admin ID", "callback_data": f"edit_field:{map_id}:shop_admin_id"},
            ],
            [
                {"text": t(self.lang, "btn_change_ch_mode", mode=ch_mode), "callback_data": f"cycle_ch_mode:{map_id}"},
                {"text": "📝 Prompt", "callback_data": f"edit_field:{map_id}:prompt_description"},
            ],
            [
                {"text": "🧩 Template", "callback_data": f"edit_field:{map_id}:caption_template"},
                {"text": "✨ Extra Desc", "callback_data": f"edit_field:{map_id}:shop_extra_desc"},
            ],
            [{"text": t(self.lang, "btn_back_channels"), "callback_data": "check_all_channels"}],
        ]
        self.tg.send_message(chat_id, text, reply_markup={"inline_keyboard": buttons})

    def _update_admin_button_after_decision(self, cb: Dict[str, Any], label_text: str) -> None:
        msg = cb.get("message") or {}
        chat_id = msg.get("chat", {}).get("id")
        message_id = msg.get("message_id")
        if not chat_id or not message_id:
            return
        markup = {"inline_keyboard": [[{"text": label_text, "callback_data": "done"}]]}
        try:
            self.tg.session.post(
                f"{self.tg.api_base}/editMessageReplyMarkup",
                data={
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "reply_markup": json.dumps(markup, ensure_ascii=False),
                },
                timeout=10,
            )
        except Exception:
            pass

    def _handle_wizard_input(self, sender_chat_id: str, text: str, raw_state: str) -> bool:
        kb = get_reply_keyboard(self.lang)
        if text in ("❌ لغو", "/cancel", "cancel"):
            self.db.delete_kv(f"wizard_{sender_chat_id}")
            self.tg.send_message(sender_chat_id, t(self.lang, "cancelled"), reply_markup=kb)
            return True

        try:
            state = json.loads(raw_state) if raw_state.startswith("{") else {"step": raw_state}
        except Exception:
            state = {"step": raw_state}

        step = state.get("step", "")

        if step == "cfg_edit":
            field = state["field"]
            val = text.strip()
            clear_val = val in ("-", "حذف", "ندارد", "none", "off")

            if field == "poll_interval_hours":
                try:
                    hours_f = float(val)
                    if hours_f <= 0:
                        raise ValueError
                    self.db.set_setting("poll_interval_seconds", str(max(60, int(round(hours_f * 3600)))))
                except ValueError:
                    self.tg.send_message(sender_chat_id, t(self.lang, "cfg_invalid_positive_num"))
                    return True
            elif field == "post_check_limit":
                if not val.isdigit() or int(val) <= 0:
                    self.tg.send_message(sender_chat_id, t(self.lang, "cfg_invalid_positive_num"))
                    return True
                self.db.set_setting("post_check_limit", val)
            elif field in ("ig_username", "target_ig_username"):
                self.db.set_setting(field, "" if clear_val else self.db.normalize_page(val))
            elif field == "proxy_url":
                self.db.set_setting("proxy_url", "" if clear_val else val)
            elif field in ("ig_password", "ai_api_key"):
                self.db.set_setting(field, "" if clear_val else val)
            elif field == "ai_model" and not clear_val:
                self.db.set_setting("ai_model", val)

            self.db.delete_kv(f"wizard_{sender_chat_id}")
            self.reload_config()
            self.tg.send_message(sender_chat_id, t(self.lang, "cfg_saved"), reply_markup=kb)
            self._send_settings_panel(sender_chat_id)
            return True

        if step == "edit_global_prompt":
            self.db.set_global_prompt_description(text.strip())
            self.db.delete_kv(f"wizard_{sender_chat_id}")
            self.tg.send_message(sender_chat_id, t(self.lang, "prompt_saved"), reply_markup=kb)
            self._send_caption_panel(sender_chat_id)
            return True

        if step == "edit_global_template":
            self.db.set_setting("caption_template", text.strip())
            self.db.delete_kv(f"wizard_{sender_chat_id}")
            self.tg.send_message(sender_chat_id, t(self.lang, "template_saved"), reply_markup=kb)
            self._send_caption_panel(sender_chat_id)
            return True

        if step == "sched_edit":
            field = state["field"]
            val = text.strip()
            if field == "min_post_date":
                if val.lower() in ("none", "off", "0", "-"):
                    self.db.set_setting("min_post_date", "none")
                elif self.ig.parse_min_date_ts(val) is None:
                    self.tg.send_message(sender_chat_id, t(self.lang, "invalid_date"))
                    return True
                else:
                    self.db.set_setting("min_post_date", val[:10])
            else:
                if not val.isdigit():
                    self.tg.send_message(sender_chat_id, t(self.lang, "invalid_number"))
                    return True
                self.db.set_setting(field, val)
            self.db.delete_kv(f"wizard_{sender_chat_id}")
            self.tg.send_message(sender_chat_id, t(self.lang, "schedule_updated"), reply_markup=kb)
            self._send_schedule_panel(sender_chat_id)
            return True

        if step == "edit_field":
            map_id = int(state["map_id"])
            field = state["field"]
            new_val = "" if text.strip() in ("-", "حذف", "ندارد", "none") else text.strip()
            self.db.update_channel_mapping_field(map_id, field, new_val)
            self.db.delete_kv(f"wizard_{sender_chat_id}")
            self.tg.send_message(sender_chat_id, t(self.lang, "field_updated"), reply_markup=kb)
            self._send_single_channel_editor(sender_chat_id, map_id)
            return True

        if step == "step_channel_id":
            ch_candidate = text.strip()
            if not ch_candidate.startswith("@") and not ch_candidate.startswith("-"):
                if re.fullmatch(r"[A-Za-z0-9_]{4,64}", ch_candidate):
                    ch_candidate = f"@{ch_candidate}"
            if not VALID_CHANNEL_REGEX.fullmatch(ch_candidate):
                self.tg.send_message(sender_chat_id, t(self.lang, "wizard_invalid_channel"))
                return True
            is_ok, check_msg = self.tg.check_channel_admin_access(ch_candidate, lang=self.lang)
            if not is_ok:
                self.tg.send_message(sender_chat_id, check_msg)
                return True
            state["channel_id"] = ch_candidate
            state["step"] = "step_ig_username"
            self.db.set_kv(f"wizard_{sender_chat_id}", json.dumps(state, ensure_ascii=False))
            self.tg.send_message(sender_chat_id, t(self.lang, "wizard_step2", channel=ch_candidate))
            return True

        if step == "step_ig_username":
            ig_clean = self.db.normalize_page(text)
            if not re.fullmatch(r"[a-z0-9._]{2,50}", ig_clean):
                self.tg.send_message(sender_chat_id, t(self.lang, "wizard_invalid_ig"))
                return True
            state["ig_username"] = ig_clean
            state["step"] = "step_shop_name"
            self.db.set_kv(f"wizard_{sender_chat_id}", json.dumps(state, ensure_ascii=False))
            self.tg.send_message(sender_chat_id, t(self.lang, "wizard_step3", ig=ig_clean))
            return True

        if step == "step_shop_name":
            state["shop_name"] = "" if text.strip() == "-" else text.strip()
            state["step"] = "step_shop_phone"
            self.db.set_kv(f"wizard_{sender_chat_id}", json.dumps(state, ensure_ascii=False))
            self.tg.send_message(sender_chat_id, t(self.lang, "wizard_step4"))
            return True

        if step == "step_shop_phone":
            state["shop_phone"] = "" if text.strip() == "-" else text.strip()
            state["step"] = "step_shop_admin_id"
            self.db.set_kv(f"wizard_{sender_chat_id}", json.dumps(state, ensure_ascii=False))
            self.tg.send_message(sender_chat_id, t(self.lang, "wizard_step5"))
            return True

        if step == "step_shop_admin_id":
            admin_id_val = "" if text.strip() == "-" else text.strip()
            if admin_id_val and not admin_id_val.startswith("@"):
                admin_id_val = f"@{admin_id_val}"
            self.db.delete_kv(f"wizard_{sender_chat_id}")
            map_id = self.db.add_channel_mapping(
                ig_username=state["ig_username"],
                channel_id=state["channel_id"],
                shop_name=state.get("shop_name", ""),
                shop_admin_id=admin_id_val,
                shop_phone=state.get("shop_phone", ""),
                shop_extra_desc=self.config.shop_extra_desc,
                prompt_description="",
            )
            self.tg.send_message(
                sender_chat_id,
                t(self.lang, "wizard_done", channel=state["channel_id"], ig=state["ig_username"]),
                reply_markup=kb,
            )
            self._send_single_channel_editor(sender_chat_id, map_id)
            return True

        return False

    def _handle_admin_command_or_button(self, sender_chat_id: str, text: str) -> bool:
        if not self.config.telegram_admin_chat_id:
            if text.startswith("/start"):
                self.tg.send_message(
                    sender_chat_id,
                    f"👋 Your Chat ID: `{sender_chat_id}`\nPut `TELEGRAM_ADMIN_CHAT_ID={sender_chat_id}` in `.env`.\n\n"
                    f"آیدی تلگرام شما: `{sender_chat_id}`\nاین عدد را در `.env` مقابل `TELEGRAM_ADMIN_CHAT_ID` قرار دهید.",
                )
            return False

        if sender_chat_id != str(self.config.telegram_admin_chat_id):
            return False

        action = BUTTON_ALIASES.get(text)
        if action:
            self.db.delete_kv(f"wizard_{sender_chat_id}")

        wizard_state = self.db.get_kv(f"wizard_{sender_chat_id}")
        if wizard_state and wizard_state.get("value"):
            return self._handle_wizard_input(sender_chat_id, text, wizard_state["value"])

        url_match = IG_URL_REGEX.search(text)
        if url_match:
            ig_url = url_match.group(0)
            self.tg.send_message(
                sender_chat_id,
                t(self.lang, "dl_link_wait", url=ig_url),
                reply_markup=get_reply_keyboard(self.lang),
            )

            def _dl_worker() -> None:
                try:
                    self.process_single_url(ig_url, dry_run=False, reply_chat_id=sender_chat_id)
                except Exception as exc:
                    self.tg.send_message(
                        sender_chat_id,
                        t(self.lang, "dl_link_error", url=ig_url, error=exc),
                        reply_markup=get_reply_keyboard(self.lang),
                    )

            threading.Thread(target=_dl_worker, daemon=True).start()
            return True

        if action == "start":
            self.reload_config()
            self.tg.send_message(sender_chat_id, t(self.lang, "welcome"), reply_markup=get_reply_keyboard(self.lang))
            return True

        if action == "channels":
            self._send_channel_management_panel(sender_chat_id)
            return True

        if action == "settings":
            self._send_settings_panel(sender_chat_id)
            return True

        if action == "prompt":
            self._send_caption_panel(sender_chat_id)
            return True

        if action == "schedule":
            self._send_schedule_panel(sender_chat_id)
            return True

        if action == "quota":
            self._send_api_quota_panel(sender_chat_id)
            return True

        if action == "lang":
            self._send_language_panel(sender_chat_id)
            return True

        if action == "sync":
            threading.Thread(
                target=self.sync_posts_once,
                kwargs={"dry_run": False, "triggered_by_admin": True},
                daemon=True,
            ).start()
            return True

        if action == "status":
            self.reload_config()
            ig_ver = get_ig_version_info()
            mappings = self.db.get_all_mappings()
            map_str = "\n".join(
                f"  • @{m['ig_username']} ➔ {m['channel_id']} ({m.get('shop_name') or m['channel_id']})"
                for m in mappings
            ) or t(self.lang, "no_mappings")
            hours_val = round(self.config.poll_interval_seconds / 3600, 2)
            interval_hours = str(int(hours_val)) if hours_val.is_integer() else str(hours_val)
            daily_str = str(self.config.daily_post_limit) if self.config.daily_post_limit > 0 else t(self.lang, "unlimited")
            min_date_str = self.config.min_post_date or t(self.lang, "none_label")
            msg = t(
                self.lang,
                "status_text",
                version=BOT_VERSION,
                release_date=BOT_RELEASE_DATE,
                instagrapi_ver=ig_ver["instagrapi_version"],
                ig_app_ver=ig_ver["ig_app_version"],
                tg_base=self.config.telegram_api_base_url,
                hours=interval_hours,
                seconds=self.config.poll_interval_seconds,
                fetch_limit=self.config.post_check_limit,
                min_date=min_date_str,
                daily_limit=daily_str,
                caption_mode=self._mode_label(self.config.caption_mode),
                ai_provider=self.config.ai_provider,
                ai_model=self.config.ai_model,
                processed=self.db.get_processed_count(),
                pending=self.db.get_pending_approvals_count(),
                mappings=map_str,
            )
            self.tg.send_message(sender_chat_id, msg, reply_markup=get_reply_keyboard(self.lang))
            return True

        if action == "logs":
            if not RECENT_LOGS:
                log_text = t(self.lang, "logs_empty")
            else:
                log_text = t(self.lang, "logs_header", logs="\n".join(list(RECENT_LOGS)[-20:]))
            self.tg.send_message(sender_chat_id, log_text, reply_markup=get_reply_keyboard(self.lang))
            return True

        if action == "reset":
            cleared = self.db.reset_processed_media()
            self.tg.send_message(
                sender_chat_id,
                t(self.lang, "reset_done", count=cleared),
                reply_markup=get_reply_keyboard(self.lang),
            )
            return True

        if action == "help":
            self.tg.send_message(sender_chat_id, t(self.lang, "help_text"), reply_markup=get_reply_keyboard(self.lang))
            return True

        return False

    def _answer_cb(self, cb_id: str, text: str = "", alert: bool = False) -> None:
        try:
            self.tg.session.post(
                f"{self.tg.api_base}/answerCallbackQuery",
                data={"callback_query_id": cb_id, "text": text, "show_alert": alert},
                timeout=10,
            )
        except Exception:
            pass

    def process_single_telegram_update(self, update: Dict[str, Any]) -> None:
        msg = update.get("message")
        if msg and msg.get("text"):
            text = msg["text"].strip()
            sender_chat_id = str(msg.get("chat", {}).get("id", ""))
            self._handle_admin_command_or_button(sender_chat_id, text)

        cb = update.get("callback_query")
        if not cb:
            return
        cb_data = cb.get("data", "")
        chat_id = str(cb.get("message", {}).get("chat", {}).get("id", ""))

        if self.config.telegram_admin_chat_id and chat_id != str(self.config.telegram_admin_chat_id):
            return

        if cb_data == "done":
            self._answer_cb(cb["id"], t(self.lang, "already_decided"))
            return

        if cb_data.startswith("set_lang:"):
            new_lang = normalize_lang(cb_data.split(":", 1)[1])
            self.db.set_setting("bot_language", new_lang)
            self.reload_config()
            self.tg.register_bot_commands(lang=new_lang)
            self._answer_cb(cb["id"], "OK")
            self.tg.send_message(
                chat_id,
                t(new_lang, "lang_switched"),
                reply_markup=get_reply_keyboard(new_lang),
            )
            return

        if cb_data.startswith("set_cap_mode:"):
            mode = cb_data.split(":", 1)[1]
            if mode in VALID_CAPTION_MODES:
                self.db.set_setting("caption_mode", mode)
                self.reload_config()
                self._answer_cb(cb["id"], t(self.lang, "mode_updated", mode_label=self._mode_label(mode)))
                self._send_caption_panel(chat_id)
            return

        if cb_data == "edit_global_prompt":
            self.db.set_kv(f"wizard_{chat_id}", json.dumps({"step": "edit_global_prompt"}))
            self._answer_cb(cb["id"])
            self.tg.send_message(chat_id, t(self.lang, "ask_new_prompt"))
            return

        if cb_data == "edit_global_template":
            self.db.set_kv(f"wizard_{chat_id}", json.dumps({"step": "edit_global_template"}))
            self._answer_cb(cb["id"])
            self.tg.send_message(chat_id, t(self.lang, "ask_new_template"))
            return

        if cb_data == "reset_global_prompt":
            default_p = get_default_prompt(self.lang)
            self.db.set_global_prompt_description(default_p)
            self.reload_config()
            self._answer_cb(cb["id"], t(self.lang, "prompt_reset_done"))
            self._send_caption_panel(chat_id)
            return

        if cb_data == "preview_prompt_output":
            self._answer_cb(cb["id"], "...")
            sample_raw = (
                "New minimalist desk setup for 2026! Comment 'SETUP' and check link in bio for details. #workspace #2026"
                if self.lang == "en"
                else "معرفی محصول جدید سال ۲۰۲۶! کلمه «جزئیات» رو کامنت بذارید یا لینک بیو رو ببینید. #محصول_جدید #کیفیت"
            )
            mappings = self.db.get_all_mappings()
            if mappings:
                m = mappings[0]
                preview = self._build_caption_for_channel_map(sample_raw, m, permalink="https://instagram.com/p/demo/")
                mode_lbl = self._mode_label(m.get("caption_mode") or self.config.caption_mode)
            else:
                preview = self.ai.build_caption(sample_raw, mode=self.config.caption_mode, lang=self.lang)
                mode_lbl = self._mode_label(self.config.caption_mode)
            self.tg.send_message(chat_id, t(self.lang, "preview_title", mode_label=mode_lbl, preview=preview or "(empty)"))
            return

        if cb_data.startswith("sched_edit:"):
            field = cb_data.split(":", 1)[1]
            self.db.set_kv(f"wizard_{chat_id}", json.dumps({"step": "sched_edit", "field": field}))
            self._answer_cb(cb["id"])
            key_map = {
                "min_post_date": "ask_min_date",
                "daily_post_limit": "ask_daily_limit",
                "min_hours_between_posts": "ask_min_hours",
            }
            self.tg.send_message(chat_id, t(self.lang, key_map.get(field, "ask_daily_limit")))
            return

        if cb_data == "sched_toggle_sort":
            new_sort = "newest_first" if self.config.post_sort_order == "oldest_first" else "oldest_first"
            self.db.set_setting("post_sort_order", new_sort)
            self.reload_config()
            self._answer_cb(cb["id"], t(self.lang, "schedule_updated"))
            self._send_schedule_panel(chat_id)
            return

        if cb_data == "refresh_api_quota":
            self._answer_cb(cb["id"], "...")
            self._send_api_quota_panel(chat_id)
            return

        if cb_data == "wizard_add_mapping":
            self.db.set_kv(f"wizard_{chat_id}", json.dumps({"step": "step_channel_id"}))
            self._answer_cb(cb["id"])
            self.tg.send_message(chat_id, t(self.lang, "wizard_step1"))
            return

        if cb_data == "check_all_channels":
            self.db.delete_kv(f"wizard_{chat_id}")
            self._answer_cb(cb["id"])
            self._send_channel_management_panel(chat_id)
            return

        if cb_data.startswith("edit_map:"):
            map_id = int(cb_data.split(":", 1)[1])
            self._answer_cb(cb["id"])
            self._send_single_channel_editor(chat_id, map_id)
            return

        if cb_data.startswith("cycle_ch_mode:"):
            map_id = int(cb_data.split(":", 1)[1])
            m = self.db.get_mapping_by_id(map_id)
            if m:
                order = ["", "ai", "original", "template", "none"]
                curr = (m.get("caption_mode") or "").lower()
                nxt = order[(order.index(curr) + 1) % len(order)] if curr in order else "ai"
                self.db.update_channel_mapping_field(map_id, "caption_mode", nxt)
            self._answer_cb(cb["id"], "OK")
            self._send_single_channel_editor(chat_id, map_id)
            return

        if cb_data.startswith("edit_field:"):
            _, map_id_s, field = cb_data.split(":", 2)
            self.db.set_kv(
                f"wizard_{chat_id}",
                json.dumps({"step": "edit_field", "map_id": int(map_id_s), "field": field}),
            )
            self._answer_cb(cb["id"])
            self.tg.send_message(chat_id, t(self.lang, "ask_edit_field", field=field))
            return

        if cb_data.startswith("del_map:"):
            map_id = int(cb_data.split(":", 1)[1])
            self.db.remove_channel_mapping_by_id(map_id)
            self._answer_cb(cb["id"], t(self.lang, "channel_deleted"))
            self._send_channel_management_panel(chat_id)
            return

        if cb_data.startswith("approve_ch:"):
            parts = cb_data.split(":")
            page_key, ig_id, map_id = (parts[1], parts[2], int(parts[3])) if len(parts) >= 4 else ("", parts[1], int(parts[2]))
            token = f"{page_key}:{ig_id}" if page_key else ig_id
            record = self.db.get_pending_approval(token, page_key)
            ch_map = self.db.get_mapping_by_id(map_id)
            if not record or not ch_map:
                self._answer_cb(cb["id"], t(self.lang, "not_found"), alert=True)
                return

            target_ch = ch_map["channel_id"]
            is_ok, status_msg = self.tg.check_channel_admin_access(target_ch, lang=self.lang)
            if not is_ok:
                self._answer_cb(cb["id"], status_msg[:180], alert=True)
                return

            payload_post = record["payload"]
            raw_cap = payload_post.get("raw_caption") or payload_post.get("caption") or ""
            custom_cap = self._build_caption_for_channel_map(
                raw_cap,
                ch_map,
                permalink=payload_post.get("permalink", ""),
                post_date=payload_post.get("post_date", ""),
            )
            self.tg.publish_instagram_post(payload_post, custom_cap, chat_id=target_ch)
            target_page = self.db.normalize_page(ch_map.get("ig_username") or "")
            self.db.mark_page_delivery(target_page, target_ch, ig_id, "approved_and_sent")
            self._answer_cb(cb["id"], t(self.lang, "approved_done", channels=target_ch))
            return

        if cb_data.startswith("approve:"):
            self.reload_config()
            token = cb_data.split(":", 1)[1]
            page_key, ig_id = self._parse_approval_token(token)
            record = self.db.get_pending_approval(token, page_key)
            if not record:
                self._answer_cb(cb["id"], t(self.lang, "not_found"), alert=True)
                return
            payload = record["payload"]
            source_page = page_key or self.db.normalize_page(payload.get("source_page") or "")
            succeeded, failed_msgs = self.publish_to_all_mapped_channels(payload, record["caption"])
            for ch in succeeded:
                if source_page:
                    self.db.mark_page_delivery(source_page, ch, ig_id, "approved_and_sent")
            if succeeded and not failed_msgs:
                self.db.mark_processed(
                    ig_id,
                    payload.get("media_type", "IMAGE"),
                    payload.get("permalink", ""),
                    record["caption"],
                    status="approved_and_sent",
                )
                self.db.delete_pending_approval(record.get("_key") or token)
                done_lbl = t(self.lang, "approved_done", channels=", ".join(succeeded))
                self._answer_cb(cb["id"], done_lbl)
                self._update_admin_button_after_decision(cb, done_lbl)
            else:
                self._answer_cb(cb["id"], (failed_msgs[0] if failed_msgs else "Error")[:180], alert=True)
            return

        if cb_data.startswith("reject:"):
            token = cb_data.split(":", 1)[1]
            page_key, ig_id = self._parse_approval_token(token)
            record = self.db.get_pending_approval(token, page_key)
            source_page = page_key
            if record and not source_page:
                source_page = self.db.normalize_page((record.get("payload") or {}).get("source_page") or "")
            self.db.delete_pending_approval((record or {}).get("_key") or token)
            if source_page:
                for ch_map in self.db.get_channels_for_page(source_page):
                    self.db.mark_page_delivery(source_page, ch_map["channel_id"], ig_id, "rejected_by_admin")
            if not page_key:
                self.db.mark_processed(ig_id, "REJECTED", status="rejected_by_admin")
            rej_lbl = t(self.lang, "rejected_done")
            self._answer_cb(cb["id"], rej_lbl)
            self._update_admin_button_after_decision(cb, rej_lbl)
            return

        if cb_data.startswith("cfg_edit:"):
            field = cb_data.split(":", 1)[1]
            self.db.set_kv(f"wizard_{chat_id}", json.dumps({"step": "cfg_edit", "field": field}))
            self._answer_cb(cb["id"])
            self.tg.send_message(chat_id, t(self.lang, f"ask_cfg_{field}"))
            return

        if cb_data == "cfg_reset_ig_session":
            self.ig.reset_client(clear_session_file=True)
            self._answer_cb(cb["id"], t(self.lang, "cfg_ig_session_reset"), alert=True)
            return

        if cb_data == "cfg_cycle_ai_provider":
            providers = ["gemini", "groq", "openai", "openrouter", "none"]
            curr = (self.config.ai_provider or "gemini").lower()
            nxt = providers[(providers.index(curr) + 1) % len(providers)] if curr in providers else "gemini"
            self.db.set_setting("ai_provider", nxt)
            self.db.set_setting("ai_model", DEFAULT_AI_MODELS[nxt])
            self.reload_config()
            self._answer_cb(cb["id"], nxt)
            self._send_settings_panel(chat_id)
            return

        if cb_data == "cfg_toggle_approval":
            nxt = "auto" if self.config.approval_mode == "admin_confirm" else "admin_confirm"
            self.db.set_setting("approval_mode", nxt)
            self.reload_config()
            self._answer_cb(cb["id"], nxt)
            self._send_settings_panel(chat_id)
            return

    def process_telegram_updates(self) -> None:
        if not self.config.telegram_bot_token:
            return
        try:
            resp = self.poll_session.get(
                f"{self.tg.api_base}/getUpdates",
                params={"offset": self._tg_update_offset, "timeout": 2},
                timeout=10,
            )
            data = resp.json()
            if not data.get("ok"):
                if data.get("error_code") == 409:
                    self.tg.prepare_bot_for_polling()
                return
            for update in data.get("result", []):
                self._tg_update_offset = update["update_id"] + 1
                self.process_single_telegram_update(update)
        except Exception as exc:
            logger.debug("Error polling Telegram updates: %s", exc)


def run_diagnostics(config: Config) -> int:
    print("\n🔍 Running setup diagnostics...\n")
    service = InstaToTelegramService(config)
    errors = 0

    try:
        bot_info = service.tg.verify_bot()
        print(f"✅ [Telegram] Connected as @{bot_info.get('username')} | Admin: {config.telegram_admin_chat_id}")
    except Exception as exc:
        print(f"❌ [Telegram] Connection failed: {exc}")
        errors += 1

    quota = service.ig.get_api_quota_and_expiry()
    if quota.get("ok"):
        print(f"✅ [Instagram] Logged in as @{quota['username']} | Device: {quota.get('device')}")
    else:
        print(f"❌ [Instagram] Error: {quota.get('error')}")
        errors += 1

    sample = "Amazing workspace setup 2026! Comment SETUP and check link in bio. #setup #2026"
    print("\n📝 [Caption Preview]:")
    print("-" * 50)
    print(service.ai.build_caption(sample, mode=config.caption_mode, lang=config.bot_language))
    print("-" * 50)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Instagram to Telegram Automation Bot")
    parser.add_argument("--once", action="store_true", help="Run a single sync cycle and exit (Cron mode)")
    parser.add_argument("--dry-run", action="store_true", help="Preview eligible posts without sending")
    parser.add_argument("--url", type=str, default="", help="Download & publish a specific Instagram URL")
    parser.add_argument("--reset-db", action="store_true", help="Clear processed posts history in SQLite")
    parser.add_argument("--set-webhook", action="store_true", help="Register Telegram webhook from WEBHOOK_DOMAIN")
    parser.add_argument("--test-setup", action="store_true", help="Verify credentials and preview caption")
    args = parser.parse_args()

    config = load_config()

    if args.reset_db:
        db = StateDB(config.db_path)
        cleared = db.reset_processed_media()
        print(f"🧹 Cleared {cleared} records from database.")
        return 0

    if args.test_setup:
        return run_diagnostics(config)

    service = InstaToTelegramService(config)

    if args.set_webhook:
        prefix = config.webhook_path_prefix
        webhook_url = f"{config.webhook_domain}{prefix}/webhook"
        ok, msg = service.tg.register_webhook(webhook_url, secret_token=config.webhook_secret)
        print(msg)
        if ok:
            service.send_startup_flag_to_admin(mode_label=f"Webhook ({webhook_url})")
        return 0 if ok else 1

    if args.once or args.dry_run:
        service.sync_posts_once(dry_run=args.dry_run, triggered_by_admin=False)
        return 0

    if args.url:
        service.process_single_url(args.url, dry_run=args.dry_run)
        return 0

    service.tg.prepare_bot_for_polling()
    service.send_startup_flag_to_admin(mode_label="Polling + Scheduler")

    next_sync_time = time.time()
    try:
        while True:
            now = time.time()
            if now >= next_sync_time:
                wait_seconds = service.config.poll_interval_seconds + random.randint(0, 45)
                next_sync_time = now + wait_seconds
                threading.Thread(
                    target=service.sync_posts_once, kwargs={"dry_run": False}, daemon=True
                ).start()

            service.process_telegram_updates()
            time.sleep(0.5)
    except KeyboardInterrupt:
        logger.info("Stopped by user.")

    return 0


if __name__ == "__main__":
    sys.exit(main())