import json
import logging
import os
from typing import Any, Callable, Dict, List, Optional, Tuple
import requests

from config import Config
from i18n import t

logger = logging.getLogger("insta_to_tel.telegram")

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def get_reply_keyboard(lang: str = "en") -> Dict[str, Any]:
    return {
        "keyboard": [
            [{"text": t(lang, "btn_sync")}, {"text": t(lang, "btn_channels")}],
            [{"text": t(lang, "btn_prompt")}, {"text": t(lang, "btn_schedule")}],
            [{"text": t(lang, "btn_settings")}, {"text": t(lang, "btn_status")}],
            [{"text": t(lang, "btn_quota")}, {"text": t(lang, "btn_logs")}],
            [{"text": t(lang, "btn_lang")}, {"text": t(lang, "btn_reset")}],
            [{"text": t(lang, "btn_help")}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


class TelegramPublisher:
    def __init__(self, config: Config, media_fetcher: Optional[Callable[[str], Tuple[bytes, str]]] = None):
        self.config = config
        self.media_fetcher = media_fetcher
        self._byte_cache: Dict[str, Tuple[bytes, str]] = {}
        self.session = requests.Session()
        if config.proxy_url:
            self.session.proxies = {
                "http": config.proxy_url,
                "https": config.proxy_url,
            }
        self.session.headers.update({"User-Agent": DEFAULT_UA})
        self._bot_user_id: Optional[int] = None
        self._bot_username: Optional[str] = None

    def remember_media(self, url: str, data: bytes, content_type: str = "") -> None:
        if url and data:
            self._byte_cache[url] = (data, content_type or "")

    @staticmethod
    def _filename_for(url: str, content_type: str) -> str:
        if "video" in (content_type or "") or ".mp4" in (url or "").lower():
            return "media.mp4"
        return "media.jpg"

    @property
    def api_base(self) -> str:
        base = self.config.telegram_api_base_url.rstrip("/")
        return f"{base}/bot{self.config.telegram_bot_token}"

    def verify_bot(self) -> Dict[str, Any]:
        resp = self.session.get(f"{self.api_base}/getMe", timeout=20)
        data = resp.json()
        if resp.status_code != 200 or not data.get("ok"):
            raise RuntimeError(f"Telegram Bot API Error: {data.get('description', resp.text)}")
        res = data["result"]
        self._bot_user_id = res.get("id")
        self._bot_username = res.get("username")
        return res

    def check_channel_admin_access(self, channel_id: str, lang: Optional[str] = None) -> Tuple[bool, str]:
        lang_code = lang or self.config.bot_language
        ch = channel_id.strip()
        if not ch.startswith("@") and not ch.startswith("-"):
            ch = f"@{ch}"

        try:
            if not self._bot_user_id:
                self.verify_bot()
            bot_user = self._bot_username or "bot"

            chat_resp = self.session.get(f"{self.api_base}/getChat", params={"chat_id": ch}, timeout=15).json()
            if not chat_resp.get("ok"):
                desc = chat_resp.get("description", "not found")
                return False, t(lang_code, "channel_not_found", ch=ch, desc=desc, bot=bot_user)

            chat_title = chat_resp["result"].get("title", ch)
            mem_resp = self.session.get(
                f"{self.api_base}/getChatMember",
                params={"chat_id": ch, "user_id": self._bot_user_id},
                timeout=15,
            ).json()

            if not mem_resp.get("ok"):
                return False, t(lang_code, "channel_not_admin", title=chat_title, ch=ch, status="unknown", bot=bot_user)

            member = mem_resp["result"]
            status = member.get("status", "")
            if status not in ("administrator", "creator"):
                return False, t(lang_code, "channel_not_admin", title=chat_title, ch=ch, status=status, bot=bot_user)

            if status == "administrator" and member.get("can_post_messages") is False:
                return False, t(lang_code, "channel_no_post_perm", title=chat_title, ch=ch)

            return True, t(lang_code, "channel_ok", title=chat_title, ch=ch)
        except Exception as exc:
            return False, f"❌ Error checking `{ch}`: {exc}"

    def register_bot_commands(self, lang: Optional[str] = None) -> None:
        lang_code = lang or self.config.bot_language
        commands = [
            {"command": "start", "description": t(lang_code, "cmd_start")},
            {"command": "channels", "description": t(lang_code, "cmd_channels")},
            {"command": "settings", "description": t(lang_code, "cmd_settings")},
            {"command": "prompt", "description": t(lang_code, "cmd_prompt")},
            {"command": "schedule", "description": t(lang_code, "cmd_schedule")},
            {"command": "sync", "description": t(lang_code, "cmd_sync")},
            {"command": "status", "description": t(lang_code, "cmd_status")},
            {"command": "quota", "description": t(lang_code, "cmd_quota")},
            {"command": "lang", "description": t(lang_code, "cmd_lang")},
            {"command": "logs", "description": t(lang_code, "cmd_logs")},
            {"command": "reset", "description": t(lang_code, "cmd_reset")},
            {"command": "help", "description": t(lang_code, "cmd_help")},
        ]
        try:
            self.session.post(f"{self.api_base}/setMyCommands", json={"commands": commands}, timeout=15)
        except Exception:
            pass

    def prepare_bot_for_polling(self) -> None:
        try:
            resp = self.session.post(
                f"{self.api_base}/deleteWebhook",
                data={"drop_pending_updates": "false"},
                timeout=15,
            )
            data = resp.json()
            if data.get("ok"):
                logger.info("Telegram webhook cleared; polling active.")
        except Exception as exc:
            logger.warning("Could not call deleteWebhook: %s", exc)
        self.register_bot_commands()

    def register_webhook(self, webhook_url: str, secret_token: str = "") -> Tuple[bool, str]:
        try:
            payload: Dict[str, Any] = {"url": webhook_url, "drop_pending_updates": "false"}
            if secret_token:
                payload["secret_token"] = secret_token
            resp = self.session.post(f"{self.api_base}/setWebhook", data=payload, timeout=20)
            data = resp.json()
            self.register_bot_commands()
            if resp.status_code == 200 and data.get("ok"):
                return True, f"✅ Webhook registered: {webhook_url}"
            return False, f"❌ Webhook error: {data.get('description', resp.text)}"
        except Exception as exc:
            return False, f"❌ Request error registering webhook: {exc}"

    def send_message(
        self,
        chat_id: str,
        text: str,
        reply_markup: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        payload: Dict[str, Any] = {"chat_id": chat_id, "text": text[:4000]}
        if reply_markup:
            payload["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
        try:
            resp = self.session.post(f"{self.api_base}/sendMessage", data=payload, timeout=20)
            data = resp.json()
            if resp.status_code == 200 and data.get("ok"):
                return data["result"]
            logger.warning("Telegram sendMessage warning: %s", data.get("description", resp.text))
        except Exception as exc:
            logger.warning("Error in send_message: %s", exc)
        return None

    def send_admin_notification(
        self, text: str, with_keyboard: bool = True, lang: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        admin_id = self.config.telegram_admin_chat_id
        if not admin_id:
            return None
        markup = get_reply_keyboard(lang or self.config.bot_language) if with_keyboard else None
        return self.send_message(admin_id, text, reply_markup=markup)

    def _download_bytes(self, url: str) -> Tuple[bytes, str]:
        cached = self._byte_cache.get(url)
        if cached and cached[0]:
            return cached[0], self._filename_for(url, cached[1])
        if self.media_fetcher and str(url).startswith("http"):
            try:
                fetched = self.media_fetcher(url)
                data = fetched[0]
                ctype = fetched[1] if len(fetched) > 1 else ""
                if data:
                    self._byte_cache[url] = (data, ctype or "")
                    return data, self._filename_for(url, ctype or "")
            except Exception as exc:
                logger.warning("IG media fetch failed, falling back: %s", exc)
        proxy = (os.getenv("IG_PROXY_URL") or os.getenv("PROXY_URL") or "").strip()
        proxies = {"http": proxy, "https": proxy} if proxy else None
        resp = requests.get(url, timeout=60, proxies=proxies, headers={"User-Agent": DEFAULT_UA})
        resp.raise_for_status()
        content_type = resp.headers.get("Content-Type", "")
        return resp.content, self._filename_for(url, content_type)

    def send_single_photo(
        self,
        photo_url_or_file_id: str,
        caption: str,
        chat_id: Optional[str] = None,
        reply_markup: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        target_chat = chat_id or self.config.telegram_channel_id
        payload: Dict[str, Any] = {
            "chat_id": target_chat,
            "photo": photo_url_or_file_id,
            "caption": caption,
        }
        if reply_markup:
            payload["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)

        resp = self.session.post(f"{self.api_base}/sendPhoto", data=payload, timeout=40)
        data = resp.json()
        if resp.status_code == 200 and data.get("ok"):
            return data["result"]

        file_bytes, filename = self._download_bytes(photo_url_or_file_id)
        files = {"photo": (filename, file_bytes)}
        upload_data: Dict[str, Any] = {"chat_id": target_chat, "caption": caption}
        if reply_markup:
            upload_data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)

        resp2 = self.session.post(f"{self.api_base}/sendPhoto", data=upload_data, files=files, timeout=90)
        data2 = resp2.json()
        if resp2.status_code != 200 or not data2.get("ok"):
            raise RuntimeError(f"Telegram sendPhoto to {target_chat} failed: {data2.get('description', resp2.text)}")
        return data2["result"]

    def send_single_video(
        self,
        video_url_or_file_id: str,
        caption: str,
        chat_id: Optional[str] = None,
        reply_markup: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        target_chat = chat_id or self.config.telegram_channel_id
        payload: Dict[str, Any] = {
            "chat_id": target_chat,
            "video": video_url_or_file_id,
            "caption": caption,
            "supports_streaming": True,
        }
        if reply_markup:
            payload["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)

        resp = self.session.post(f"{self.api_base}/sendVideo", data=payload, timeout=60)
        data = resp.json()
        if resp.status_code == 200 and data.get("ok"):
            return data["result"]

        file_bytes, filename = self._download_bytes(video_url_or_file_id)
        files = {"video": (filename, file_bytes)}
        upload_data: Dict[str, Any] = {
            "chat_id": target_chat,
            "caption": caption,
            "supports_streaming": "true",
        }
        if reply_markup:
            upload_data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)

        resp2 = self.session.post(f"{self.api_base}/sendVideo", data=upload_data, files=files, timeout=180)
        data2 = resp2.json()
        if resp2.status_code != 200 or not data2.get("ok"):
            raise RuntimeError(f"Telegram sendVideo to {target_chat} failed: {data2.get('description', resp2.text)}")
        return data2["result"]

    def send_media_group(
        self,
        items: List[Dict[str, str]],
        caption: str,
        chat_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        target_chat = chat_id or self.config.telegram_channel_id
        if not items:
            raise ValueError("send_media_group called with empty items list")

        if len(items) == 1:
            single = items[0]
            ref = single.get("tg_file_id") or single["media_url"]
            if single["media_type"] == "VIDEO":
                return [self.send_single_video(ref, caption, chat_id=target_chat)]
            return [self.send_single_photo(ref, caption, chat_id=target_chat)]

        all_results: List[Dict[str, Any]] = []
        for chunk_idx in range(0, len(items), 10):
            chunk = items[chunk_idx : chunk_idx + 10]
            chunk_caption = caption if chunk_idx == 0 else ""

            if len(chunk) == 1:
                single = chunk[0]
                ref = single.get("tg_file_id") or single["media_url"]
                if single["media_type"] == "VIDEO":
                    all_results.append(self.send_single_video(ref, chunk_caption, chat_id=target_chat))
                else:
                    all_results.append(self.send_single_photo(ref, chunk_caption, chat_id=target_chat))
                continue

            media_array = []
            for idx, item in enumerate(chunk):
                tg_type = "video" if item["media_type"] == "VIDEO" else "photo"
                entry: Dict[str, Any] = {
                    "type": tg_type,
                    "media": item.get("tg_file_id") or item["media_url"],
                }
                if tg_type == "video":
                    entry["supports_streaming"] = True
                if idx == 0 and chunk_caption:
                    entry["caption"] = chunk_caption
                media_array.append(entry)

            payload = {
                "chat_id": target_chat,
                "media": json.dumps(media_array, ensure_ascii=False),
            }
            resp = self.session.post(f"{self.api_base}/sendMediaGroup", data=payload, timeout=90)
            data = resp.json()
            if resp.status_code == 200 and data.get("ok"):
                all_results.extend(data["result"])
                continue

            attach_media = []
            files = {}
            for idx, item in enumerate(chunk):
                tg_type = "video" if item["media_type"] == "VIDEO" else "photo"
                field_name = f"file{idx}"
                file_bytes, filename = self._download_bytes(item["media_url"])
                files[field_name] = (filename, file_bytes)
                entry = {"type": tg_type, "media": f"attach://{field_name}"}
                if tg_type == "video":
                    entry["supports_streaming"] = True
                if idx == 0 and chunk_caption:
                    entry["caption"] = chunk_caption
                attach_media.append(entry)

            resp2 = self.session.post(
                f"{self.api_base}/sendMediaGroup",
                data={"chat_id": target_chat, "media": json.dumps(attach_media, ensure_ascii=False)},
                files=files,
                timeout=240,
            )
            data2 = resp2.json()
            if resp2.status_code != 200 or not data2.get("ok"):
                raise RuntimeError(f"Telegram sendMediaGroup to {target_chat} failed: {data2.get('description', resp2.text)}")
            all_results.extend(data2["result"])

        return all_results

    @staticmethod
    def _extract_tg_file_id(msg_result: Dict[str, Any]) -> Optional[str]:
        if not isinstance(msg_result, dict):
            return None
        if msg_result.get("video") and isinstance(msg_result["video"], dict):
            return msg_result["video"].get("file_id")
        if msg_result.get("photo") and isinstance(msg_result["photo"], list) and msg_result["photo"]:
            return msg_result["photo"][-1].get("file_id")
        return None

    def publish_instagram_post(
        self,
        post: Dict[str, Any],
        caption: str,
        chat_id: Optional[str] = None,
    ) -> Any:
        media_type = post.get("media_type", "IMAGE").upper()
        target_chat = chat_id or self.config.telegram_channel_id

        if media_type == "CAROUSEL_ALBUM":
            children = post.get("children") or []
            if isinstance(children, dict):
                children = children.get("data") or []
            if not isinstance(children, list):
                children = []
            valid_items = [
                {
                    "media_type": child.get("media_type", "IMAGE").upper(),
                    "media_url": child.get("media_url", ""),
                    "tg_file_id": child.get("tg_file_id", ""),
                }
                for child in children
                if isinstance(child, dict) and (child.get("media_url") or child.get("tg_file_id"))
            ]
            if valid_items:
                return self.send_media_group(valid_items, caption, chat_id=target_chat)

        ref = post.get("tg_file_id") or post.get("media_url", "")
        if not ref:
            raise ValueError(f"Instagram post {post.get('id')} has no media_url")

        if media_type == "VIDEO":
            return self.send_single_video(ref, caption, chat_id=target_chat)
        return self.send_single_photo(ref, caption, chat_id=target_chat)

    def send_admin_approval_request(
        self,
        post: Dict[str, Any],
        primary_caption: str,
        target_channels_info: Optional[List[str]] = None,
        custom_markup: Optional[Dict[str, Any]] = None,
        lang: Optional[str] = None,
    ) -> Dict[str, Any]:
        admin_id = self.config.telegram_admin_chat_id
        if not admin_id:
            raise ValueError("TELEGRAM_ADMIN_CHAT_ID is required when APPROVAL_MODE=admin_confirm")

        lang_code = lang or self.config.bot_language
        ig_id = str(post["id"])
        channels_str = ", ".join(target_channels_info) if target_channels_info else self.config.telegram_channel_id
        markup = custom_markup or {
            "inline_keyboard": [
                [
                    {"text": t(lang_code, "approve_btn", channels=channels_str), "callback_data": f"approve:{ig_id}"},
                    {"text": t(lang_code, "reject_btn"), "callback_data": f"reject:{ig_id}"},
                ]
            ]
        }
        media_type = post.get("media_type", "IMAGE").upper()
        if media_type == "CAROUSEL_ALBUM":
            results = self.publish_instagram_post(post, primary_caption, chat_id=admin_id)
            children = post.get("children") or []
            if isinstance(children, dict):
                children = children.get("data") or []
            if isinstance(results, list) and isinstance(children, list):
                for idx, msg_res in enumerate(results):
                    fid = self._extract_tg_file_id(msg_res)
                    if fid and idx < len(children):
                        children[idx]["tg_file_id"] = fid

            self.send_message(
                admin_id,
                t(
                    lang_code,
                    "album_preview_msg",
                    ig_id=ig_id,
                    permalink=post.get("permalink", ""),
                    channels=channels_str,
                ),
                reply_markup=markup,
            )
            return post

        if media_type == "VIDEO":
            res = self.send_single_video(post["media_url"], primary_caption, chat_id=admin_id, reply_markup=markup)
        else:
            res = self.send_single_photo(post["media_url"], primary_caption, chat_id=admin_id, reply_markup=markup)
        fid = self._extract_tg_file_id(res)
        if fid:
            post["tg_file_id"] = fid
        return post