import logging
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from instagrapi import Client
from instagrapi.exceptions import (
    ChallengeRequired,
    ClientError,
    LoginRequired,
    PleaseWaitFewMinutes,
    TwoFactorRequired,
)

from config import BASE_DIR, Config

logger = logging.getLogger("insta_to_tel.instagram")

REQUEST_DELAY_RANGE = [1, 3]
MIN_USER_FEED_COUNT = 12
MIN_DATE_SCAN_LIMIT = 150
SESSION_PATH = BASE_DIR / "session.json"


def get_ig_version_info() -> Dict[str, str]:
    ig_lib_ver = "unknown"
    app_ver = "unknown"
    version_code = "unknown"
    try:
        import instagrapi

        ig_lib_ver = str(getattr(instagrapi, "__version__", "") or "unknown")
    except Exception:
        pass
    try:
        from instagrapi import config as ig_config

        app_ver = str(getattr(ig_config, "DEFAULT_APP_VERSION", "") or "unknown")
        profile = (getattr(ig_config, "APP_SETTINGS", None) or {}).get(app_ver) or {}
        version_code = str(profile.get("version_code") or "unknown")
    except Exception:
        pass
    return {
        "instagrapi_version": ig_lib_ver,
        "ig_app_version": app_ver,
        "ig_version_code": version_code,
    }


def _parse_taken_ts(taken: Any) -> float:
    if taken is None:
        return 0.0
    if hasattr(taken, "timestamp"):
        try:
            dt = taken
            if getattr(dt, "tzinfo", None) is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return float(dt.timestamp())
        except Exception:
            return 0.0
    if isinstance(taken, (int, float)):
        return float(taken)
    if isinstance(taken, str):
        raw = taken.strip()
        if raw.isdigit():
            return float(raw)
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return float(dt.timestamp())
        except Exception:
            return 0.0
    return 0.0


def _extract_caption_from_source(source: Any) -> str:
    if source is None:
        return ""
    is_dict = isinstance(source, dict)
    for key in ("caption_text", "caption", "text"):
        val = source.get(key) if is_dict else getattr(source, key, None)
        if isinstance(val, dict):
            val = val.get("text")
        elif val is not None and not isinstance(val, str):
            val = getattr(val, "text", None)
        if val:
            text = str(val).strip()
            if text:
                return text
    if is_dict:
        edges = (source.get("edge_media_to_caption") or {}).get("edges") or []
        if edges and isinstance(edges[0], dict):
            node = edges[0].get("node") or {}
            text = str(node.get("text") or "").strip()
            if text:
                return text
    return ""


class _DictMedia:
    """Raw private-API item shaped enough for _media_to_post."""

    def __init__(self, data: Dict[str, Any]):
        self.pk = str(data.get("pk") or data.get("id") or "")
        self.id = str(data.get("id") or self.pk)
        self.code = str(data.get("code") or "")
        try:
            self.media_type = int(data.get("media_type") or 1)
        except (TypeError, ValueError):
            self.media_type = 1
        self.product_type = str(data.get("product_type") or "")
        self.caption_text = _extract_caption_from_source(data)
        versions = data.get("video_versions") or []
        version_url = ""
        if isinstance(versions, list) and versions and isinstance(versions[0], dict):
            version_url = str(versions[0].get("url") or "")
        self.video_url = str(data.get("video_url") or version_url or "")
        thumb = str(data.get("thumbnail_url") or "")
        if not thumb and isinstance(data.get("thumbnail_url_info"), dict):
            thumb = str(data["thumbnail_url_info"].get("url") or "")
        if not thumb:
            candidates = (data.get("image_versions2") or {}).get("candidates") or []
            if candidates and isinstance(candidates[0], dict):
                thumb = str(candidates[0].get("url") or "")
        self.thumbnail_url = thumb
        self.taken_at = data.get("taken_at")
        resources = data.get("resources") or data.get("carousel_media") or []
        self.resources = [
            _DictMedia(item) if isinstance(item, dict) else item
            for item in resources
            if item is not None
        ]


class InstagramPublicClient:
    """
    Logged-in Instagram client (instagrapi) with persistent device fingerprint in session.json.
    """

    def __init__(self, config: Config, db: Any = None):
        self.db = db
        self.config = config
        self.session_path: Path = SESSION_PATH
        self._cl: Optional[Client] = None
        self._lock = threading.RLock()

    def reset_client(self, clear_session_file: bool = False) -> None:
        with self._lock:
            self._cl = None
            if clear_session_file and self.session_path.exists():
                try:
                    self.session_path.unlink()
                except Exception as exc:
                    logger.warning("Could not delete session.json: %s", exc)

    def has_logged_in_session(self) -> bool:
        return bool(self.config.ig_username and self.config.ig_password)

    @staticmethod
    def extract_shortcode(text: str) -> Optional[str]:
        match = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", text)
        return match.group(1) if match else None

    def _proxy_url(self) -> str:
        dedicated = os.getenv("IG_PROXY_URL", "").strip()
        if dedicated:
            return dedicated
        return (self.config.proxy_url or "").strip()

    def _new_client(self) -> Client:
        cl = Client()
        cl.delay_range = REQUEST_DELAY_RANGE
        cl.with_challenge_flow = False
        proxy = self._proxy_url()
        if proxy:
            cl.set_proxy(proxy)
        return cl

    def _apply_locale(self, cl: Client) -> None:
        if (self.config.bot_language or "en").lower() == "fa":
            cl.set_country("IR")
            cl.set_country_code(98)
            cl.set_locale("fa_IR")
            cl.set_timezone_offset(3 * 3600 + 30 * 60)
        else:
            cl.set_country("US")
            cl.set_country_code(1)
            cl.set_locale("en_US")
            cl.set_timezone_offset(0)

    def _login_locked(self) -> Client:
        if self._cl is not None:
            return self._cl

        username = (self.config.ig_username or "").strip()
        password = self.config.ig_password or ""
        if not username or not password:
            raise RuntimeError("IG_USERNAME and IG_PASSWORD must be configured (in System Settings or .env).")

        cl = self._new_client()
        if self.session_path.exists():
            try:
                cl.load_settings(self.session_path, override_app_version=True)
            except TypeError:
                cl.load_settings(self.session_path)
        else:
            self._apply_locale(cl)

        self._pin_supported_app(cl)
        cl = self._login_with_saved_device(cl, username, password)

        cl.dump_settings(self.session_path)
        self._cl = cl
        logger.info("Instagram session ready for @%s | device: %s", username, self._device_label(cl))
        return cl

    def _login_with_saved_device(self, cl: Client, username: str, password: str) -> Client:
        verification_code = os.getenv("IG_VERIFICATION_CODE", "").strip()

        def do_login(client: Client) -> None:
            if verification_code:
                client.login(username, password, verification_code=verification_code)
            else:
                client.login(username, password)

        def attempt() -> None:
            try:
                do_login(cl)
                cl.get_timeline_feed()
            except Exception as exc:
                self._raise_login_error(exc)

        def retry_if_app_outdated(exc: BaseException) -> None:
            if not self._is_outdated_app(exc):
                raise exc
            logger.info("Instagram rejected the app version; refreshing profile and retrying once.")
            self._pin_supported_app(cl)
            try:
                attempt()
            except Exception as retry_exc:
                if self._is_outdated_app(retry_exc):
                    raise RuntimeError(
                        "Instagram reports the app version is outdated. Update instagrapi to the latest version and retry."
                    ) from retry_exc
                raise

        try:
            attempt()
        except LoginRequired:
            logger.info("Saved Instagram session expired; re-logging in with saved device UUIDs.")
            old_session = cl.get_settings() or {}
            uuids = old_session.get("uuids") or {}
            cl.set_settings({})
            if uuids:
                cl.set_uuids(uuids)
            self._apply_locale(cl)
            cl.delay_range = REQUEST_DELAY_RANGE
            cl.with_challenge_flow = False
            proxy = self._proxy_url()
            if proxy:
                cl.set_proxy(proxy)
            self._pin_supported_app(cl)
            try:
                attempt()
            except Exception as exc:
                retry_if_app_outdated(exc)
        except Exception as exc:
            retry_if_app_outdated(exc)
        return cl

    def _pin_supported_app(self, cl: Client) -> None:
        version = ""
        version_code = ""
        bloks_id = ""
        try:
            from instagrapi import config as ig_config

            version = str(getattr(ig_config, "DEFAULT_APP_VERSION", "") or "")
            profile = (getattr(ig_config, "APP_SETTINGS", None) or {}).get(version) or {}
            version_code = str(profile.get("version_code") or "")
            bloks_id = str(profile.get("bloks_versioning_id") or "")
        except Exception:
            cl.with_challenge_flow = False
            return

        device = dict(getattr(cl, "device_settings", None) or {})
        if version:
            device["app_version"] = version
        if version_code:
            device["version_code"] = version_code
        if bloks_id:
            device["bloks_versioning_id"] = bloks_id
        try:
            cl.set_device(device)
        except TypeError:
            cl.device_settings = device
        if bloks_id:
            cl.bloks_versioning_id = bloks_id
        cl.set_user_agent()
        cl.with_challenge_flow = False

    @staticmethod
    def _is_outdated_app(exc: BaseException) -> bool:
        parts = [str(exc or "")]
        current = exc
        for _ in range(4):
            current = getattr(current, "__cause__", None) or getattr(current, "__context__", None)
            if current is None:
                break
            parts.append(str(current))
            parts.append(str(getattr(current, "message", "") or ""))
            parts.append(str(getattr(current, "error_type", "") or ""))
        blob = " ".join(parts)
        low = blob.lower()
        if "needs_upgrade" in low or "update your app" in low or "out of date" in low or "outdated" in low:
            return True
        return "نسخه" in blob and any(tok in blob for tok in ("قدیم", "به‌روز", "به روز", "بروزرسان", "منقضی"))

    @staticmethod
    def _is_challenge_required(exc: BaseException) -> bool:
        if isinstance(exc, ChallengeRequired):
            return True
        for value in (getattr(exc, "message", None), getattr(exc, "raw_message", None), exc):
            if str(value or "").strip().lower() == "challenge_required":
                return True
        return False

    @classmethod
    def _raise_login_error(cls, exc: BaseException) -> None:
        if isinstance(exc, LoginRequired):
            raise exc
        if isinstance(exc, TwoFactorRequired):
            raise RuntimeError("Instagram requested 2FA verification code (set IG_VERIFICATION_CODE in .env).") from exc
        if cls._is_challenge_required(exc):
            raise RuntimeError(
                "Instagram triggered a security challenge. Please verify the account in the official Instagram app and retry."
            ) from exc
        if isinstance(exc, PleaseWaitFewMinutes):
            raise RuntimeError("Instagram rate limit hit (Please wait a few minutes). Increase POLL_INTERVAL_SECONDS.") from exc
        if isinstance(exc, ClientError):
            raise RuntimeError(f"Instagram login failed: {exc}") from exc
        raise exc

    @staticmethod
    def _device_label(cl: Client) -> str:
        settings = cl.get_settings() or {}
        device = settings.get("device_settings") or {}
        manufacturer = device.get("manufacturer") or "?"
        model = device.get("model") or "?"
        android = device.get("android_release") or device.get("android_version") or "?"
        return f"{manufacturer} {model} / Android {android}"

    @staticmethod
    def _as_text(value: Any) -> str:
        return "" if value is None else str(value)

    def download_media_bytes(self, url: str, media_pk: str = "") -> Tuple[bytes, str]:
        url = (url or "").strip()
        if not url:
            raise ValueError("empty media url")
        data, ctype = self._http_get_media(url, private=False)
        if data:
            return data, ctype
        data, ctype = self._http_get_media(url, private=True)
        if data:
            return data, ctype
        if media_pk:
            alt = self._refresh_media_url(str(media_pk))
            if alt and alt != url:
                data, ctype = self._http_get_media(alt, private=True)
                if data:
                    return data, ctype
        raise RuntimeError("Failed to download Instagram media bytes")

    def _session_for_media(self, private: bool):
        with self._lock:
            cl = self._login_locked()
            return cl.private if private else cl.public

    def _http_get_media(self, url: str, private: bool) -> Tuple[bytes, str]:
        try:
            sess = self._session_for_media(private)
            resp = sess.get(url, timeout=60)
            if resp.status_code == 200 and resp.content:
                ctype = (resp.headers.get("Content-Type") or "application/octet-stream").split(";")[0].strip()
                return resp.content, ctype or "application/octet-stream"
        except Exception as exc:
            logger.warning("media GET failed (%s): %s", "private" if private else "public", exc)
        return b"", ""

    def _refresh_media_url(self, media_pk: str) -> str:
        try:
            with self._lock:
                cl = self._login_locked()
                info = cl.media_info(media_pk)
            for attr in ("video_url", "thumbnail_url"):
                val = getattr(info, attr, None)
                if val:
                    return str(val)
            resources = getattr(info, "resources", None) or []
            if resources:
                res0 = resources[0]
                return str(getattr(res0, "video_url", None) or getattr(res0, "thumbnail_url", None) or "")
        except Exception as exc:
            logger.warning("media_info refresh failed: %s", exc)
        return ""

    def _media_to_post(self, media: Any) -> Optional[Dict[str, Any]]:
        if isinstance(media, dict):
            media = _DictMedia(media)
        code = self._as_text(getattr(media, "code", "") or "")
        pk = self._as_text(getattr(media, "pk", "") or getattr(media, "id", "") or code)
        raw_type = int(getattr(media, "media_type", 1) or 1)
        product = self._as_text(getattr(media, "product_type", "") or "")

        if raw_type == 2:
            media_type = "VIDEO"
        elif raw_type == 8:
            media_type = "CAROUSEL_ALBUM"
        else:
            media_type = "IMAGE"

        caption = _extract_caption_from_source(media)
        video_url = self._as_text(getattr(media, "video_url", "") or "")
        thumb_url = self._as_text(getattr(media, "thumbnail_url", "") or "")
        media_url = video_url if media_type == "VIDEO" and video_url else thumb_url

        children: List[Dict[str, str]] = []
        if media_type == "CAROUSEL_ALBUM":
            for idx, child in enumerate(getattr(media, "resources", None) or []):
                child_type_n = int(getattr(child, "media_type", 1) or 1)
                child_video = self._as_text(getattr(child, "video_url", "") or "")
                child_thumb = self._as_text(getattr(child, "thumbnail_url", "") or "")
                child_type = "VIDEO" if child_type_n == 2 else "IMAGE"
                child_url = child_video if child_type == "VIDEO" and child_video else child_thumb
                if not child_url:
                    continue
                children.append(
                    {
                        "id": self._as_text(getattr(child, "pk", "") or f"{pk}_{idx}"),
                        "media_type": child_type,
                        "media_url": child_url,
                    }
                )

        if media_type == "CAROUSEL_ALBUM":
            if not children:
                return None
        elif not media_url:
            return None

        taken = getattr(media, "taken_at", None)
        taken_ts = _parse_taken_ts(taken)
        if taken_ts > 0:
            dt = datetime.fromtimestamp(taken_ts, tz=timezone.utc)
            timestamp = dt.isoformat()
            post_date = dt.strftime("%Y-%m-%d")
        else:
            now_dt = datetime.now(timezone.utc)
            timestamp = now_dt.isoformat()
            post_date = ""

        if product == "clips":
            permalink = f"https://www.instagram.com/reel/{code}/" if code else ""
        elif product == "igtv":
            permalink = f"https://www.instagram.com/tv/{code}/" if code else ""
        else:
            permalink = f"https://www.instagram.com/p/{code}/" if code else ""

        return {
            "id": pk or code,
            "shortcode": code,
            "media_type": media_type,
            "media_url": media_url,
            "caption": caption,
            "permalink": permalink,
            "timestamp": timestamp,
            "post_date": post_date,
            "taken_ts": taken_ts,
            "children": children,
        }

    def get_api_quota_and_expiry(self) -> Dict[str, Any]:
        ver_info = get_ig_version_info()
        if not self.has_logged_in_session():
            return {
                "ok": False,
                "error": "IG_USERNAME or IG_PASSWORD is not configured (set them in System Settings or .env).",
                **ver_info,
            }
        try:
            with self._lock:
                cl = self._login_locked()
                settings = cl.get_settings() or {}
                logged_in_as = self._as_text(getattr(cl, "username", "") or self.config.ig_username)
                device = self._device_label(cl)
                uuids = settings.get("uuids") or {}
            return {
                "ok": True,
                "username": logged_in_as,
                "device": device,
                "fingerprint_saved": bool(uuids) and self.session_path.exists(),
                "session_file": str(self.session_path),
                "delay_seconds": f"{REQUEST_DELAY_RANGE[0]}-{REQUEST_DELAY_RANGE[1]}",
                **ver_info,
                "error": "",
            }
        except Exception as exc:
            logger.warning("Instagram login check failed: %s", exc)
            return {"ok": False, "error": str(exc), **ver_info}

    @staticmethod
    def _media_sort_key(media: Any) -> float:
        taken = media.get("taken_at") if isinstance(media, dict) else getattr(media, "taken_at", None)
        return _parse_taken_ts(taken)

    @staticmethod
    def _media_uid(media: Any) -> str:
        if isinstance(media, dict):
            return str(media.get("pk") or media.get("id") or media.get("code") or "")
        return str(getattr(media, "pk", "") or getattr(media, "id", "") or getattr(media, "code", "") or "")

    def _fetch_unranked_feed(
        self, cl: Client, user_id: str, amount: int, min_ts: Optional[float] = None
    ) -> List[Any]:
        try:
            from instagrapi.extractors import extract_media_v1
        except ImportError:
            extract_media_v1 = None

        collected: List[Any] = []
        seen_ids = set()
        next_max_id = ""
        for page_idx in range(1, 16):
            if len(collected) >= amount:
                break
            params: Dict[str, Any] = {
                "count": max(min(amount, 30), MIN_USER_FEED_COUNT),
                "ranked_content": "false",
            }
            rank_token = getattr(cl, "rank_token", None)
            if rank_token:
                params["rank_token"] = rank_token
            if next_max_id:
                params["max_id"] = next_max_id
            result = cl.private_request(f"feed/user/{user_id}/", params=params)
            if not isinstance(result, dict):
                break
            items = result.get("items") or []
            if not items:
                break

            page_max_ts = 0.0
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_ts = _parse_taken_ts(item.get("taken_at"))
                if item_ts > page_max_ts:
                    page_max_ts = item_ts
                item_id = str(item.get("pk") or item.get("id") or "")
                if not item_id or item_id in seen_ids:
                    continue
                seen_ids.add(item_id)
                parsed_item: Any = item
                if extract_media_v1 is not None:
                    try:
                        parsed_item = extract_media_v1(item)
                    except Exception:
                        parsed_item = item
                collected.append(parsed_item)
                if len(collected) >= amount:
                    break

            if page_idx >= 2 and min_ts is not None and page_max_ts > 0 and page_max_ts < min_ts:
                break
            next_max_id = result.get("next_max_id") or ""
            if not next_max_id:
                break
        return collected

    def _collect_user_medias(
        self,
        cl: Client,
        user_id: str,
        amount: int,
        min_ts: Optional[float] = None,
        deep_scan: bool = False,
    ) -> Tuple[List[Any], str]:
        request_amount = max(amount, MIN_USER_FEED_COUNT)
        errors: List[str] = []

        try:
            medias = list(cl.user_medias(user_id, amount=request_amount) or [])
            if medias:
                if deep_scan and min_ts is not None and len(medias) < request_amount:
                    ts_values = [self._media_sort_key(m) for m in medias if self._media_sort_key(m) > 0]
                    oldest_ts = min(ts_values) if ts_values else 0.0
                    if oldest_ts >= min_ts:
                        try:
                            extra = self._fetch_unranked_feed(cl, user_id, request_amount, min_ts=min_ts)
                            seen = {self._media_uid(m) for m in medias if self._media_uid(m)}
                            for item in extra:
                                uid = self._media_uid(item)
                                if uid and uid not in seen:
                                    seen.add(uid)
                                    medias.append(item)
                            return medias, "user_medias+feed"
                        except Exception as extra_exc:
                            logger.debug("Supplement feed/user skipped: %s", extra_exc)
                return medias, "user_medias"
        except Exception as exc:
            errors.append(f"user_medias: {exc}")

        try:
            clips = list(cl.user_clips(user_id, amount=request_amount) or [])
            if clips:
                return clips, "user_clips"
        except Exception as exc:
            errors.append(f"user_clips: {exc}")

        try:
            raw_items = self._fetch_unranked_feed(cl, user_id, request_amount, min_ts=min_ts)
            if raw_items:
                return raw_items, "feed/user"
        except Exception as exc:
            errors.append(f"feed/user: {exc}")

        if errors:
            raise RuntimeError("Failed to fetch Instagram posts: " + " | ".join(errors))
        return [], "empty"

    @staticmethod
    def parse_min_date_ts(min_date_str: str) -> Optional[float]:
        val = (min_date_str or "").strip()
        if not val or val.lower() in ("none", "off", "0"):
            return None
        try:
            dt = datetime.strptime(val[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            return None

    def fetch_recent_posts(
        self,
        username: Optional[str] = None,
        limit: Optional[int] = None,
        min_post_date: str = "",
        sort_order: str = "newest_first",
        deep_scan: bool = False,
    ) -> List[Dict[str, Any]]:
        target_username = (username or self.config.target_ig_username or "").strip().lstrip("@")
        if not target_username:
            raise RuntimeError("Instagram target username is empty.")

        amount = max(1, int(limit or self.config.post_check_limit or 12))
        min_ts = self.parse_min_date_ts(min_post_date)
        scan_cap = max(amount, int(getattr(self.config, "post_scan_limit", MIN_DATE_SCAN_LIMIT) or MIN_DATE_SCAN_LIMIT))
        scan_amount = scan_cap if deep_scan else amount

        with self._lock:
            cl = self._login_locked()
            user_id = cl.user_id_from_username(target_username)
            medias, source = self._collect_user_medias(
                cl, str(user_id), scan_amount, min_ts=min_ts, deep_scan=deep_scan
            )

        medias = sorted(medias, key=self._media_sort_key, reverse=True)[:scan_amount]

        posts: List[Dict[str, Any]] = []
        for media in medias:
            parsed = self._media_to_post(media)
            if not parsed:
                continue
            if min_ts is not None and parsed.get("taken_ts", 0.0) > 0 and parsed["taken_ts"] < min_ts:
                continue
            posts.append(parsed)

        reverse_sort = (sort_order or "newest_first").strip().lower() != "oldest_first"
        posts.sort(key=lambda item: item.get("taken_ts") or 0.0, reverse=reverse_sort)
        logger.info(
            "Fetched %d eligible posts for @%s (scanned=%d, deep=%s, source=%s, min_date=%s, sort=%s)",
            len(posts),
            target_username,
            len(medias),
            deep_scan,
            source,
            min_post_date or "none",
            sort_order,
        )
        return posts

    def fetch_post_by_url(self, url: str) -> Dict[str, Any]:
        clean_url = (url or "").strip()
        if not clean_url:
            raise RuntimeError("Instagram URL is empty.")
        with self._lock:
            cl = self._login_locked()
            pk = cl.media_pk_from_url(clean_url)
            media = cl.media_info(pk)
        parsed = self._media_to_post(media)
        if not parsed:
            raise RuntimeError(f"Could not extract post from URL: {clean_url}")
        return parsed

    def fetch_post_by_shortcode(self, shortcode: str) -> Dict[str, Any]:
        return self.fetch_post_by_url(f"https://www.instagram.com/p/{shortcode}/")