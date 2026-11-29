import logging
import os
import re
import time
from typing import Any, Dict, List, Optional
import requests

from config import Config, DEFAULT_CAPTION_TEMPLATE, get_default_prompt

logger = logging.getLogger("insta_to_tel.ai")

TELEGRAM_MAX_CAPTION_LEN = 1024

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_BIDI_CONTROL_CHARS = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")

IG_LINE_DROP_PATTERNS = [
    r"کامنت",
    r"""(?:عدد|کلمه|کلمه‌ی|کلمه\u200cی|عبارت)\s*[«"'”‟]?\s*[\w\u0600-\u06FF0-9۰-۹]+\s*[»"'“”]?.{0,40}(?:بفرست|ارسال|دایرکت|پیام)""",
    r"لینک\s*(?:در|تو|توی)\s*بیو",
    r"قیمت\s*(?:در|تو|توی|=)?\s*دایرکت",
    r"(?:برای|جهت)\s*(?:اطلاع|استعلام)\s*از\s*قیمت.*دایرکت",
    r"لایک\s*و\s*سیو\s*یادت(?:ون)?\s*نره",
    r"سیو\s*کن(?:ید)?\s*تا\s*گمش\s*نکن(?:ید|ی)",
    r"پست\s*رو\s*سیو\s*کن",
    r"ورق\s*بزنید",
    r"هایلایت.*چک\s*کن(?:ید)?",
    r"\blink\s+in\s+(?:my\s+|our\s+)?bio\b",
    r"""\bcomment\b.{0,35}(?:\bbelow\b|\bdown\b|\bfor\b|["'«])""",
    r"\bdm\s+(?:us\s+)?for\s+(?:price|details|info|link)",
    r"\bsave\s+this\s+post\b",
    r"\bdouble\s+tap\b",
    r"\bswipe\s+left\b",
    r"\bcheck\s+(?:our\s+)?highlights?\b",
]

PHONE_REGEX = re.compile(
    r"(?:\+?\d[\d\s\-_()]{7,16}\d)|(?:(?:\+98|\+۹۸|0098|0|۰)?9[0-9۰-۹]{2}[\s\-_]*[0-9۰-۹]{3}[\s\-_]*[0-9۰-۹]{4})"
)

_NETWORK_EXC_NAMES = {
    "Timeout",
    "ReadTimeout",
    "ConnectTimeout",
    "ConnectionError",
    "RequestException",
    "SSLError",
    "ProxyError",
}


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _normalize_digits(s: str) -> str:
    return re.sub(r"\D", "", s.translate(_DIGIT_MAP))


def _same_phone(p1: str, p2: str) -> bool:
    d1 = _normalize_digits(p1)
    d2 = _normalize_digits(p2)
    if not d1 or not d2:
        return False
    return d1[-10:] == d2[-10:]


class AICaptionRewriter:
    def __init__(self, config: Config):
        self.config = config
        self.session = requests.Session()
        self._apply_ai_proxy()

    def _apply_ai_proxy(self) -> None:
        proxy = (self.config.proxy_url or os.getenv("IG_PROXY_URL") or "").strip()
        if proxy:
            self.session.proxies = {"http": proxy, "https": proxy}
        else:
            self.session.proxies = {}

    def _get_candidate_models(self, strip_models_prefix: bool = False) -> List[str]:
        raw_primary = (self.config.ai_model or os.getenv("AI_MODEL") or "").strip()
        raw_extra = (os.getenv("AI_FALLBACK_MODELS") or "").strip()
        combined = ",".join(part for part in (raw_primary, raw_extra) if part)

        models: List[str] = []
        seen = set()
        for token in re.split(r"[,;\s]+", combined):
            name = token.strip()
            if not name:
                continue
            if strip_models_prefix and name.startswith("models/"):
                name = name.split("/", 1)[-1]
            if name and name not in seen:
                seen.add(name)
                models.append(name)

        if not models:
            raise RuntimeError("No AI model configured in AI_MODEL.")
        return models

    @staticmethod
    def _is_comment_or_cta_line(line: str) -> bool:
        for pat in IG_LINE_DROP_PATTERNS:
            if re.search(pat, line, flags=re.IGNORECASE):
                return True
        return False

    @staticmethod
    def extract_hashtags(text: str) -> str:
        tags = re.findall(r"#[\w\u0600-\u06FF_]+", text or "")
        seen = set()
        unique = []
        for tag in tags:
            low = tag.lower()
            if low not in seen:
                seen.add(low)
                unique.append(tag)
        return " ".join(unique)

    @classmethod
    def rule_based_clean(
        cls,
        raw_caption: str,
        allowed_phone: str = "",
        allowed_mentions: Optional[List[str]] = None,
    ) -> str:
        if not raw_caption:
            return ""

        clean_input = _BIDI_CONTROL_CHARS.sub("", raw_caption)
        kept_lines = [line for line in clean_input.strip().splitlines() if not cls._is_comment_or_cta_line(line)]
        text = "\n".join(kept_lines)

        allowed_set = {m.strip().lower().lstrip("@") for m in (allowed_mentions or []) if m and m.strip()}

        def _mention_replacer(match: re.Match) -> str:
            full_m = match.group(0)
            bare_m = full_m.lstrip("@").lower()
            return full_m if bare_m in allowed_set else ""

        text = re.sub(r"@[A-Za-z0-9_.]+", _mention_replacer, text)
        text = re.sub(r"https?://(?:www\.)?instagram\.com/\S+", "", text)

        if allowed_phone:
            def _phone_replacer(match: re.Match) -> str:
                found_phone = match.group(0)
                return found_phone if _same_phone(found_phone, allowed_phone) else ""

            text = PHONE_REGEX.sub(_phone_replacer, text)

        cleaned_lines: List[str] = []
        blank_count = 0
        for line in text.splitlines():
            s = line.strip()
            if not s or s in (".", "…", "-", "_"):
                blank_count += 1
                if blank_count <= 1 and cleaned_lines:
                    cleaned_lines.append("")
            else:
                blank_count = 0
                cleaned_lines.append(s)

        return "\n".join(cleaned_lines).strip()

    @staticmethod
    def _at_handle(value: str) -> str:
        val = (value or "").strip()
        if not val:
            return ""
        if not val.startswith("@") and not val.startswith("-"):
            return f"@{val}"
        return val

    @classmethod
    def render_template(
        cls,
        template: str,
        raw_caption: str = "",
        brand_name: str = "",
        phone: str = "",
        admin_id: str = "",
        channel_id: str = "",
        extra_desc: str = "",
        permalink: str = "",
        post_date: str = "",
    ) -> str:
        tpl = (template or DEFAULT_CAPTION_TEMPLATE).replace("\\n", "\n").strip()
        clean_caption = cls.rule_based_clean(
            raw_caption,
            allowed_phone=phone,
            allowed_mentions=[admin_id, channel_id],
        )
        hashtags = cls.extract_hashtags(raw_caption)
        values = _SafeDict(
            caption=(raw_caption or "").strip(),
            clean_caption=clean_caption,
            brand_name=(brand_name or "").strip(),
            phone=(phone or "").strip(),
            admin_id=cls._at_handle(admin_id),
            channel_id=cls._at_handle(channel_id),
            extra_desc=(extra_desc or "").strip(),
            permalink=(permalink or "").strip(),
            post_date=(post_date or "").strip(),
            hashtags=hashtags,
        )
        rendered = tpl.format_map(values)
        rendered = re.sub(r"\n{3,}", "\n\n", rendered).strip()
        return rendered[:TELEGRAM_MAX_CAPTION_LEN]

    def _build_system_prompt(
        self,
        lang: str = "en",
        style_index: int = 1,
        shop_name: str = "",
        shop_phone: str = "",
        shop_admin_id: str = "",
        channel_id: str = "",
        shop_extra_desc: str = "",
        prompt_description: str = "",
    ) -> str:
        is_fa = (lang or self.config.bot_language).strip().lower() == "fa"
        var_prompt = (prompt_description or self.config.prompt_description or get_default_prompt(lang)).strip()

        info_lines: List[str] = []
        if shop_name:
            info_lines.append(f"- Brand/Page Name: {shop_name}")
        if shop_extra_desc:
            info_lines.append(f"- Extra Note: {shop_extra_desc}")
        if shop_admin_id:
            info_lines.append(f"- Contact/Admin ID: {self._at_handle(shop_admin_id)}")
        if shop_phone:
            info_lines.append(f"- Phone: {shop_phone}")
        if channel_id:
            info_lines.append(f"- Telegram Channel: {self._at_handle(channel_id)}")

        info_block = "\n".join(info_lines)
        style_hint_en = (
            "Style: structured, clean bullet points, Telegram-ready."
            if style_index == 1
            else "Style: fresh engaging rewrite with distinct phrasing."
        )
        style_hint_fa = (
            "سبک نگارش: ساختاریافته، تمیز و مناسب کانال تلگرام."
            if style_index == 1
            else "سبک نگارش: بازنویسی خلاقانه و متمایز با جمله‌بندی جدید."
        )

        if is_fa:
            base = (
                "تو یک کپی‌رایتر حرفه‌ای برای کانال‌های تلگرام هستی.\n"
                f"{style_hint_fa}\n"
                "وظیفه: کپشن پست اینستاگرام را به یک کپشن کوتاه، واضح و خوانا برای تلگرام (حداکثر ۹۵۰ کاراکتر) تبدیل کن.\n"
                "قوانین:\n"
                "1. جملات کامنت‌گیری یا تبلیغاتی مخصوص اینستاگرام (مثل «کامنت کن»، «لینک در بیو»، «قیمت در دایرکت») را حذف کن.\n"
                "2. آیدی‌های پیج‌های متفرقه اینستاگرام و شماره‌های متفرقه را حذف کن.\n"
                "3. فقط متن نهایی کپشن را بدون هیچ مقدمه یا توضیح اضافی برگردان.\n"
            )
            if info_block:
                base += f"\nاطلاعات اختیاری کانال (در صورت نیاز در انتهای پیام درج شود):\n{info_block}\n"
            base += f"\nدستورالعمل سفارشی کاربر:\n{var_prompt}"
            return base

        base = (
            "You are a professional copywriter for Telegram channels.\n"
            f"{style_hint_en}\n"
            "Task: Rewrite the Instagram caption into a concise, engaging, readable Telegram caption (under 950 characters).\n"
            "Rules:\n"
            "1. Remove Instagram-only engagement bait ('comment below', 'link in bio', 'DM for price', 'save this post').\n"
            "2. Remove unrelated @mentions and foreign contact numbers.\n"
            "3. Output ONLY the final Telegram caption text with no extra commentary.\n"
        )
        if info_block:
            base += f"\nChannel metadata to include cleanly at the bottom if relevant:\n{info_block}\n"
        base += f"\nCustom instructions:\n{var_prompt}"
        return base

    def _call_gemini(self, system_prompt: str, user_text: str) -> str:
        api_key = self.config.ai_api_key.strip()
        self._apply_ai_proxy()
        candidate_models = self._get_candidate_models(strip_models_prefix=True)

        headers: Dict[str, str] = {"Content-Type": "application/json"}
        params: Dict[str, str] = {}
        if api_key.startswith("ya29."):
            headers["Authorization"] = f"Bearer {api_key}"
        elif api_key.startswith("AQ."):
            headers["x-goog-api-key"] = api_key
        else:
            params["key"] = api_key
            headers["x-goog-api-key"] = api_key

        last_err = ""
        for model_index, model_name in enumerate(candidate_models):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            has_next_model = model_index + 1 < len(candidate_models)
            use_system_instruction = True

            for attempt in range(2):
                if use_system_instruction:
                    payload: Dict[str, Any] = {
                        "system_instruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"role": "user", "parts": [{"text": user_text}]}],
                        "generationConfig": {"temperature": 0.45, "maxOutputTokens": 2048},
                    }
                else:
                    merged = f"{system_prompt}\n\n{user_text}" if system_prompt else user_text
                    payload = {
                        "contents": [{"role": "user", "parts": [{"text": merged}]}],
                        "generationConfig": {"temperature": 0.45, "maxOutputTokens": 2048},
                    }

                try:
                    resp = self.session.post(url, params=params, headers=headers, json=payload, timeout=(10, 35))
                except Exception as exc:
                    if exc.__class__.__name__ not in _NETWORK_EXC_NAMES:
                        raise
                    last_err = f"{model_name}: {exc}"
                    if attempt == 0 and not has_next_model:
                        time.sleep(1)
                        continue
                    break

                try:
                    data = resp.json()
                except Exception:
                    data = {}

                if resp.status_code == 200:
                    candidates = data.get("candidates", [])
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        text_out = "".join(p.get("text", "") for p in parts).strip()
                        if text_out:
                            return text_out
                    last_err = f"{model_name}: empty response"
                    break

                err_msg = data.get("error", {}).get("message", resp.text) if isinstance(data, dict) else resp.text
                last_err = f"{model_name} ({resp.status_code}): {err_msg}"

                if resp.status_code == 400 and use_system_instruction and "instruction" in (err_msg or "").lower():
                    use_system_instruction = False
                    continue

                if resp.status_code in (408, 429, 500, 502, 503, 504) and attempt == 0 and not has_next_model:
                    time.sleep(1)
                    continue
                break

        raise RuntimeError(f"Gemini API error: {last_err}")

    def _call_openai_compatible(self, base_url: str, system_prompt: str, user_text: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.config.ai_api_key}",
            "Content-Type": "application/json",
        }
        candidate_models = self._get_candidate_models(strip_models_prefix=False)
        self._apply_ai_proxy()
        last_err = ""

        for model_index, model_name in enumerate(candidate_models):
            has_next_model = model_index + 1 < len(candidate_models)
            payload = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                ],
                "temperature": 0.45,
                "max_tokens": 2048,
            }

            for attempt in range(2):
                try:
                    resp = self.session.post(
                        f"{base_url}/chat/completions", headers=headers, json=payload, timeout=(10, 35)
                    )
                except Exception as exc:
                    if exc.__class__.__name__ not in _NETWORK_EXC_NAMES:
                        raise
                    last_err = f"{model_name}: {exc}"
                    if attempt == 0 and not has_next_model:
                        time.sleep(1)
                        continue
                    break

                try:
                    data = resp.json()
                except Exception:
                    data = {}

                if resp.status_code == 200:
                    content = (
                        data.get("choices", [{}])[0].get("message", {}).get("content", "")
                        if isinstance(data, dict)
                        else ""
                    )
                    if content and content.strip():
                        return content.strip()
                    last_err = f"{model_name}: empty response"
                    break

                err = data.get("error", {}).get("message", resp.text) if isinstance(data, dict) else resp.text
                last_err = f"{model_name} ({resp.status_code}): {err}"
                if resp.status_code in (408, 429, 500, 502, 503, 504) and attempt == 0 and not has_next_model:
                    time.sleep(1)
                    continue
                break

        raise RuntimeError(f"AI API error: {last_err}")

    def _call_ai(self, system_prompt: str, user_prompt: str) -> str:
        provider = (self.config.ai_provider or "none").strip().lower()
        if provider == "gemini":
            return self._call_gemini(system_prompt, user_prompt)
        if provider == "groq":
            return self._call_openai_compatible("https://api.groq.com/openai/v1", system_prompt, user_prompt)
        if provider == "openrouter":
            return self._call_openai_compatible("https://openrouter.ai/api/v1", system_prompt, user_prompt)
        if provider == "openai":
            return self._call_openai_compatible("https://api.openai.com/v1", system_prompt, user_prompt)
        raise RuntimeError("AI provider is disabled.")

    def build_caption(
        self,
        raw_caption: str,
        mode: Optional[str] = None,
        style_index: int = 1,
        lang: Optional[str] = None,
        channel_id: Optional[str] = None,
        shop_name: Optional[str] = None,
        shop_admin_id: Optional[str] = None,
        shop_phone: Optional[str] = None,
        shop_extra_desc: Optional[str] = None,
        prompt_description: Optional[str] = None,
        caption_template: Optional[str] = None,
        permalink: str = "",
        post_date: str = "",
    ) -> str:
        eff_mode = (mode or self.config.caption_mode or "ai").strip().lower()
        eff_lang = (lang or self.config.bot_language or "en").strip().lower()
        eff_brand = (shop_name if shop_name is not None else self.config.shop_name).strip()
        eff_admin = (shop_admin_id if shop_admin_id is not None else self.config.shop_admin_id).strip()
        eff_phone = (shop_phone if shop_phone is not None else self.config.shop_phone).strip()
        eff_extra = (shop_extra_desc if shop_extra_desc is not None else self.config.shop_extra_desc).strip()
        eff_ch = (channel_id if channel_id is not None else self.config.telegram_channel_id).strip()
        eff_prompt = (
            prompt_description if prompt_description and prompt_description.strip() else self.config.prompt_description
        ).strip()
        eff_tpl = (
            caption_template if caption_template and caption_template.strip() else self.config.caption_template
        ).strip()

        raw_text = (raw_caption or "").strip()

        if eff_mode == "none":
            return ""

        if eff_mode == "original":
            return raw_text[:TELEGRAM_MAX_CAPTION_LEN]

        if eff_mode == "template":
            return self.render_template(
                eff_tpl,
                raw_caption=raw_text,
                brand_name=eff_brand,
                phone=eff_phone,
                admin_id=eff_admin,
                channel_id=eff_ch,
                extra_desc=eff_extra,
                permalink=permalink,
                post_date=post_date,
            )

        cleaned_input = self.rule_based_clean(
            raw_text,
            allowed_phone=eff_phone,
            allowed_mentions=[eff_admin, eff_ch],
        )
        if self.config.ai_provider != "none" and self.config.ai_api_key:
            try:
                sys_prompt = self._build_system_prompt(
                    lang=eff_lang,
                    style_index=style_index,
                    shop_name=eff_brand,
                    shop_phone=eff_phone,
                    shop_admin_id=eff_admin,
                    channel_id=eff_ch,
                    shop_extra_desc=eff_extra,
                    prompt_description=eff_prompt,
                )
                user_prompt = (
                    f"Instagram caption:\n{raw_text or '(no text caption)'}\n\n"
                    "Write the final Telegram caption:"
                )
                ai_out = self._call_ai(sys_prompt, user_prompt)
                if ai_out and ai_out.strip():
                    return ai_out.strip()[:TELEGRAM_MAX_CAPTION_LEN]
            except Exception as exc:
                logger.warning("AI caption rewrite failed, falling back to clean caption: %s", exc)

        if eff_tpl and eff_tpl != DEFAULT_CAPTION_TEMPLATE:
            return self.render_template(
                eff_tpl,
                raw_caption=raw_text,
                brand_name=eff_brand,
                phone=eff_phone,
                admin_id=eff_admin,
                channel_id=eff_ch,
                extra_desc=eff_extra,
                permalink=permalink,
                post_date=post_date,
            )
        return cleaned_input[:TELEGRAM_MAX_CAPTION_LEN]

    def rewrite_post_caption(self, raw_caption: str, **kwargs: Any) -> str:
        return self.build_caption(raw_caption, **kwargs)