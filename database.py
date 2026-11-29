import contextlib
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

DELIVERED_PAGE_STATUSES = (
    "sent",
    "approved_and_sent",
    "seeded_initial",
    "rejected_by_admin",
    "awaiting_approval",
    "sent_via_link",
)

DAILY_QUOTA_STATUSES = (
    "sent",
    "approved_and_sent",
    "awaiting_approval",
    "sent_via_link",
)


class StateDB:
    def __init__(self, db_path: Path, default_admin_id: str = ""):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.default_admin_id = str(default_admin_id or "").strip()
        self._init_db()

    @contextlib.contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS processed_media (
                    ig_media_id TEXT PRIMARY KEY,
                    media_type TEXT NOT NULL,
                    permalink TEXT,
                    caption_sent TEXT,
                    status TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pending_stories (
                    ig_story_id TEXT PRIMARY KEY,
                    media_type TEXT NOT NULL,
                    media_url TEXT NOT NULL,
                    caption TEXT,
                    timestamp TEXT,
                    added_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pending_approvals (
                    ig_media_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    caption TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS channel_mappings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ig_username TEXT NOT NULL,
                    channel_id TEXT NOT NULL,
                    shop_name TEXT DEFAULT '',
                    shop_admin_id TEXT DEFAULT '',
                    shop_phone TEXT DEFAULT '',
                    shop_extra_desc TEXT DEFAULT '',
                    prompt_description TEXT DEFAULT '',
                    caption_mode TEXT DEFAULT '',
                    caption_template TEXT DEFAULT '',
                    caption_style INTEGER DEFAULT 1,
                    owner_user_id TEXT DEFAULT '',
                    created_at INTEGER NOT NULL,
                    UNIQUE(ig_username, channel_id)
                );

                CREATE TABLE IF NOT EXISTS kv_store (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS page_deliveries (
                    ig_username TEXT NOT NULL,
                    channel_id TEXT NOT NULL,
                    ig_media_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    UNIQUE(ig_username, channel_id, ig_media_id)
                );
                """
            )
            cols = [r["name"] for r in conn.execute("PRAGMA table_info(channel_mappings)").fetchall()]
            if "shop_extra_desc" not in cols:
                conn.execute("ALTER TABLE channel_mappings ADD COLUMN shop_extra_desc TEXT DEFAULT ''")
            if "prompt_description" not in cols:
                conn.execute("ALTER TABLE channel_mappings ADD COLUMN prompt_description TEXT DEFAULT ''")
            if "caption_mode" not in cols:
                conn.execute("ALTER TABLE channel_mappings ADD COLUMN caption_mode TEXT DEFAULT ''")
            if "caption_template" not in cols:
                conn.execute("ALTER TABLE channel_mappings ADD COLUMN caption_template TEXT DEFAULT ''")
            if "owner_user_id" not in cols:
                conn.execute("ALTER TABLE channel_mappings ADD COLUMN owner_user_id TEXT DEFAULT ''")

            if self.default_admin_id:
                conn.execute(
                    """
                    UPDATE channel_mappings
                    SET owner_user_id = ?
                    WHERE owner_user_id IS NULL OR TRIM(owner_user_id) = ''
                    """,
                    (self.default_admin_id,),
                )

    def ensure_default_mappings(
        self,
        default_ig: str,
        ch1: str,
        ch2: str = "",
        shop_name: str = "",
        shop_admin_id: str = "",
        shop_phone: str = "",
        shop_extra_desc: str = "",
        prompt_description: str = "",
    ) -> None:
        if not default_ig or not ch1:
            return
        if self.get_all_mappings():
            return
        self.add_channel_mapping(
            default_ig,
            ch1,
            shop_name=shop_name,
            shop_admin_id=shop_admin_id,
            shop_phone=shop_phone,
            shop_extra_desc=shop_extra_desc,
            prompt_description=prompt_description,
            caption_style=1,
        )
        if ch2:
            self.add_channel_mapping(
                default_ig,
                ch2,
                shop_name=shop_name,
                shop_admin_id=shop_admin_id,
                shop_phone=shop_phone,
                shop_extra_desc=shop_extra_desc,
                prompt_description=prompt_description,
                caption_style=2,
            )

    def add_channel_mapping(
        self,
        ig_username: str,
        channel_id: str,
        shop_name: str = "",
        shop_admin_id: str = "",
        shop_phone: str = "",
        shop_extra_desc: str = "",
        prompt_description: str = "",
        caption_mode: str = "",
        caption_template: str = "",
        caption_style: Optional[int] = None,
        owner_user_id: str = "",
    ) -> int:
        ig_clean = self.normalize_page(ig_username)
        ch_clean = channel_id.strip()
        if not ch_clean.startswith("@") and not ch_clean.startswith("-"):
            ch_clean = f"@{ch_clean}"

        owner = str(owner_user_id or self.default_admin_id or "").strip()

        if caption_style is None:
            current_for_page = self.get_channels_for_page(ig_clean)
            caption_style = len(current_for_page) + 1

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, owner_user_id FROM channel_mappings WHERE ig_username = ? AND channel_id = ?",
                (ig_clean, ch_clean),
            ).fetchone()
            if existing:
                current_owner = str(existing["owner_user_id"] or "").strip() or self.default_admin_id
                if owner and current_owner and owner != current_owner:
                    return 0
                owner = current_owner or owner
            conn.execute(
                """
                INSERT OR REPLACE INTO channel_mappings
                (ig_username, channel_id, shop_name, shop_admin_id, shop_phone, shop_extra_desc,
                 prompt_description, caption_mode, caption_template, caption_style, created_at, owner_user_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ig_clean,
                    ch_clean,
                    shop_name.strip(),
                    shop_admin_id.strip(),
                    shop_phone.strip(),
                    shop_extra_desc.strip(),
                    prompt_description.strip(),
                    caption_mode.strip().lower(),
                    caption_template.strip(),
                    int(caption_style),
                    int(time.time()),
                    owner,
                ),
            )
            row = conn.execute(
                "SELECT id FROM channel_mappings WHERE ig_username = ? AND channel_id = ?",
                (ig_clean, ch_clean),
            ).fetchone()
            return int(row["id"]) if row else 0

    def get_mapping_by_id(self, mapping_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM channel_mappings WHERE id = ?", (int(mapping_id),)).fetchone()
            return dict(row) if row else None

    def update_channel_mapping_field(self, mapping_id: int, field: str, value: Any) -> bool:
        allowed_fields = {
            "ig_username",
            "channel_id",
            "shop_name",
            "shop_admin_id",
            "shop_phone",
            "shop_extra_desc",
            "prompt_description",
            "caption_mode",
            "caption_template",
            "caption_style",
        }
        if field not in allowed_fields:
            raise ValueError(f"Invalid channel_mappings field: {field}")

        if field == "ig_username":
            value = self.normalize_page(str(value))
        elif field == "channel_id":
            val = str(value).strip()
            if not val.startswith("@") and not val.startswith("-"):
                val = f"@{val}"
            value = val
        elif field == "caption_style":
            value = int(value)
        elif field == "caption_mode":
            value = str(value).strip().lower()
        else:
            value = str(value).strip()

        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE channel_mappings SET {field} = ? WHERE id = ?",
                (value, int(mapping_id)),
            )
            return cur.rowcount > 0

    def remove_channel_mapping_by_id(self, mapping_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM channel_mappings WHERE id = ?", (int(mapping_id),))
            return cur.rowcount > 0

    def get_all_mappings(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM channel_mappings ORDER BY ig_username ASC, caption_style ASC, id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def mapping_owner(self, mapping: Dict[str, Any]) -> str:
        return str(mapping.get("owner_user_id") or "").strip() or self.default_admin_id

    def get_mappings_for_owner(self, user_id: str) -> List[Dict[str, Any]]:
        uid = str(user_id or "").strip()
        if not uid:
            return []
        return [m for m in self.get_all_mappings() if self.mapping_owner(m) == uid]

    def get_tracked_ig_pages(self, default_ig: str = "", owner_user_id: str = "") -> List[str]:
        mappings = self.get_mappings_for_owner(owner_user_id) if owner_user_id else self.get_all_mappings()
        pages = list(dict.fromkeys(m["ig_username"] for m in mappings if m.get("ig_username")))
        if not pages and default_ig:
            return [self.normalize_page(default_ig)]
        return pages

    def get_channels_for_page(self, ig_username: str, owner_user_id: str = "") -> List[Dict[str, Any]]:
        ig_clean = self.normalize_page(ig_username)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM channel_mappings WHERE ig_username = ? ORDER BY caption_style ASC, id ASC",
                (ig_clean,),
            ).fetchall()
            found = [dict(r) for r in rows]
        if owner_user_id:
            uid = str(owner_user_id).strip()
            found = [m for m in found if self.mapping_owner(m) == uid]
        return found

    def is_processed(self, ig_media_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM processed_media WHERE ig_media_id = ?",
                (str(ig_media_id),),
            ).fetchone()
            return row is not None

    def get_processed_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM processed_media").fetchone()
            return int(row["cnt"]) if row else 0

    def reset_processed_media(self) -> int:
        with self._connect() as conn:
            c1 = conn.execute("SELECT COUNT(*) AS cnt FROM processed_media").fetchone()
            c2 = conn.execute("SELECT COUNT(*) AS cnt FROM page_deliveries").fetchone()
            c3 = conn.execute("SELECT COUNT(*) AS cnt FROM pending_approvals").fetchone()
            total = int(c1["cnt"] if c1 else 0) + int(c2["cnt"] if c2 else 0) + int(c3["cnt"] if c3 else 0)
            conn.execute("DELETE FROM processed_media")
            conn.execute("DELETE FROM page_deliveries")
            conn.execute("DELETE FROM pending_approvals")
            conn.execute("DELETE FROM kv_store WHERE key LIKE 'page_baseline:%'")
            return total

    @staticmethod
    def normalize_page(username: str) -> str:
        val = (username or "").strip()
        if "instagram.com/" in val:
            val = val.split("instagram.com/", 1)[1].split("/")[0].split("?")[0]
        return val.lstrip("@").lower().strip()

    def pending_storage_key(self, ig_media_id: str, page: str = "") -> str:
        page_key = self.normalize_page(page)
        media_id = str(ig_media_id or "")
        if page_key and (media_id == page_key or media_id.startswith(f"{page_key}:")):
            return media_id
        if page_key:
            return f"{page_key}:{media_id}"
        return media_id

    def get_page_baseline(self, ig_username: str) -> Optional[float]:
        page = self.normalize_page(ig_username)
        if not page:
            return None
        rec = self.get_kv(f"page_baseline:{page}")
        if rec and rec.get("value"):
            try:
                return float(rec["value"])
            except ValueError:
                return None
        return None

    def set_page_baseline(self, ig_username: str, ts: float) -> None:
        page = self.normalize_page(ig_username)
        if page:
            self.set_kv(f"page_baseline:{page}", str(float(ts)))

    def mark_page_delivery(self, ig_username: str, channel_id: str, ig_media_id: str, status: str) -> None:
        page = self.normalize_page(ig_username)
        channel = (channel_id or "").strip()
        if not page or not channel:
            return
        now = int(time.time())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO page_deliveries (ig_username, channel_id, ig_media_id, status, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(ig_username, channel_id, ig_media_id)
                DO UPDATE SET status = excluded.status, created_at = excluded.created_at
                """,
                (page, channel, str(ig_media_id), status, now),
            )

    def get_daily_delivery_count(self, ig_username: str, channel_id: str) -> int:
        page = self.normalize_page(ig_username)
        channel = (channel_id or "").strip()
        now_dt = datetime.now()
        day_start = int(datetime(now_dt.year, now_dt.month, now_dt.day).timestamp())
        marks = ",".join("?" for _ in DAILY_QUOTA_STATUSES)
        with self._connect() as conn:
            row = conn.execute(
                f"""
                SELECT COUNT(*) AS cnt FROM page_deliveries
                WHERE ig_username = ? AND channel_id = ?
                  AND created_at >= ?
                  AND status IN ({marks})
                """,
                (page, channel, day_start, *DAILY_QUOTA_STATUSES),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def get_last_delivery_time(self, ig_username: str, channel_id: str) -> int:
        page = self.normalize_page(ig_username)
        channel = (channel_id or "").strip()
        marks = ",".join("?" for _ in DAILY_QUOTA_STATUSES)
        with self._connect() as conn:
            row = conn.execute(
                f"""
                SELECT MAX(created_at) AS ts FROM page_deliveries
                WHERE ig_username = ? AND channel_id = ?
                  AND status IN ({marks})
                """,
                (page, channel, *DAILY_QUOTA_STATUSES),
            ).fetchone()
            return int(row["ts"] or 0) if row else 0

    def is_page_channel_delivered(self, ig_username: str, channel_id: str, ig_media_id: str) -> bool:
        page = self.normalize_page(ig_username)
        channel = (channel_id or "").strip()
        marks = ",".join("?" for _ in DELIVERED_PAGE_STATUSES)
        with self._connect() as conn:
            row = conn.execute(
                f"""
                SELECT 1 FROM page_deliveries
                WHERE ig_username = ? AND channel_id = ? AND ig_media_id = ?
                  AND status IN ({marks})
                """,
                (page, channel, str(ig_media_id), *DELIVERED_PAGE_STATUSES),
            ).fetchone()
            return row is not None

    def channels_still_needed(self, ig_username: str, channel_ids: List[str], ig_media_id: str) -> List[str]:
        return [
            channel_id
            for channel_id in channel_ids
            if not self.is_page_channel_delivered(ig_username, channel_id, ig_media_id)
        ]

    def page_has_deliveries(self, ig_username: str) -> bool:
        page = self.normalize_page(ig_username)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM page_deliveries WHERE ig_username = ? LIMIT 1",
                (page,),
            ).fetchone()
            return row is not None

    def get_pending_approvals_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM pending_approvals").fetchone()
            return int(row["cnt"]) if row else 0

    def mark_processed(
        self,
        ig_media_id: str,
        media_type: str,
        permalink: str = "",
        caption_sent: str = "",
        status: str = "sent",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO processed_media
                (ig_media_id, media_type, permalink, caption_sent, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (str(ig_media_id), media_type, permalink, caption_sent, status, int(time.time())),
            )

    def save_pending_approval(
        self,
        ig_media_id: str,
        payload: Dict[str, Any],
        caption: str,
        page: str = "",
    ) -> None:
        key = self.pending_storage_key(ig_media_id, page)
        stored = dict(payload)
        page_key = self.normalize_page(page)
        if page_key:
            stored["source_page"] = page_key
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO pending_approvals (ig_media_id, payload_json, caption, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (key, json.dumps(stored, ensure_ascii=False), caption, int(time.time())),
            )

    def get_pending_approval(self, ig_media_id: str, page: str = "") -> Optional[Dict[str, Any]]:
        keys: List[str] = []
        if page:
            keys.append(self.pending_storage_key(ig_media_id, page))
        bare = str(ig_media_id)
        if bare not in keys:
            keys.append(bare)
        if ":" in bare:
            legacy = bare.split(":", 1)[1]
            if legacy and legacy not in keys:
                keys.append(legacy)
        with self._connect() as conn:
            for key in keys:
                row = conn.execute(
                    "SELECT * FROM pending_approvals WHERE ig_media_id = ?",
                    (key,),
                ).fetchone()
                if not row:
                    continue
                return {
                    "ig_media_id": row["ig_media_id"],
                    "_key": row["ig_media_id"],
                    "payload": json.loads(row["payload_json"]),
                    "caption": row["caption"],
                    "created_at": row["created_at"],
                }
        return None

    def delete_pending_approval(self, ig_media_id: str, page: str = "") -> None:
        key = self.pending_storage_key(ig_media_id, page) if page else str(ig_media_id)
        with self._connect() as conn:
            conn.execute("DELETE FROM pending_approvals WHERE ig_media_id = ?", (key,))

    def set_kv(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO kv_store (key, value, updated_at)
                VALUES (?, ?, ?)
                """,
                (key, value, int(time.time())),
            )

    def get_kv(self, key: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT value, updated_at FROM kv_store WHERE key = ?", (key,)).fetchone()
            if not row:
                return None
            return {"value": row["value"], "updated_at": int(row["updated_at"])}

    def delete_kv(self, key: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM kv_store WHERE key = ?", (key,))

    def get_setting(self, key: str, default: str = "") -> str:
        rec = self.get_kv(f"setting:{key}")
        if rec is not None:
            return str(rec.get("value", "")).strip()
        return default

    def has_setting(self, key: str) -> bool:
        return self.get_kv(f"setting:{key}") is not None

    def set_setting(self, key: str, value: str) -> None:
        self.set_kv(f"setting:{key}", str(value).strip())

    def delete_setting(self, key: str) -> None:
        self.delete_kv(f"setting:{key}")

    def get_global_prompt_description(self, default_val: str = "") -> str:
        rec = self.get_kv("global_prompt_description")
        if rec and rec.get("value", "").strip():
            return rec["value"].strip()
        return default_val

    def set_global_prompt_description(self, val: str) -> None:
        self.set_kv("global_prompt_description", val.strip())