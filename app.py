import hmac
import logging
import threading
from flask import Flask, jsonify, request

from config import BOT_RELEASE_DATE, BOT_VERSION, load_config
from instagram_client import get_ig_version_info
from main import InstaToTelegramService

logger = logging.getLogger("insta_to_tel.webhook")

app = Flask(__name__)
application = app

_service_instance = None
_service_lock = threading.Lock()


def get_service() -> InstaToTelegramService:
    global _service_instance
    with _service_lock:
        if _service_instance is None:
            cfg = load_config()
            _service_instance = InstaToTelegramService(cfg)
        return _service_instance


def _check_secret(expected: str, header_name: str) -> bool:
    if not expected:
        return True
    provided = request.headers.get(header_name, "") or request.args.get("secret", "")
    return hmac.compare_digest(provided, expected)


@app.route("/", methods=["GET"])
def index():
    service = get_service()
    service.reload_config()
    base_url = service.config.webhook_domain.rstrip("/")
    prefix = service.config.webhook_path_prefix
    return jsonify(
        {
            "ok": True,
            "service": "Instagram to Telegram Bot",
            "version": BOT_VERSION,
            "release_date": BOT_RELEASE_DATE,
            "instagram": get_ig_version_info(),
            "webhook_endpoint": f"{base_url}{prefix}/webhook" if base_url else f"{prefix}/webhook",
            "set_webhook_endpoint": f"{base_url}{prefix}/set-webhook" if base_url else f"{prefix}/set-webhook",
            "cron_endpoint": f"{base_url}{prefix}/cron" if base_url else f"{prefix}/cron",
        }
    )


@app.route("/webhook", methods=["POST"])
def telegram_webhook():
    service = get_service()
    if not _check_secret(service.config.webhook_secret, "X-Telegram-Bot-Api-Secret-Token"):
        return jsonify({"ok": False, "error": "unauthorized"}), 403

    update = request.get_json(silent=True)
    if not update:
        return jsonify({"ok": False, "error": "empty payload"}), 400

    threading.Thread(
        target=service.process_single_telegram_update,
        args=(update,),
        daemon=True,
    ).start()
    return jsonify({"ok": True})


@app.route("/set-webhook", methods=["GET"])
def setup_webhook_route():
    service = get_service()
    service.reload_config()
    if not _check_secret(service.config.cron_secret, "X-Cron-Secret"):
        return jsonify({"ok": False, "error": "unauthorized"}), 403

    prefix = service.config.webhook_path_prefix
    webhook_url = f"{service.config.webhook_domain.rstrip('/')}{prefix}/webhook"
    ok, msg = service.tg.register_webhook(webhook_url, secret_token=service.config.webhook_secret)
    if ok:
        service.send_startup_flag_to_admin(mode_label=f"Webhook ({webhook_url})")
    return jsonify({"ok": ok, "webhook_url": webhook_url, "message": msg}), (200 if ok else 500)


@app.route("/cron", methods=["GET", "POST"])
def trigger_cron_route():
    service = get_service()
    service.reload_config()
    if not _check_secret(service.config.cron_secret, "X-Cron-Secret"):
        return jsonify({"ok": False, "error": "unauthorized"}), 403

    threading.Thread(
        target=service.sync_posts_once,
        kwargs={"dry_run": False, "triggered_by_admin": False},
        daemon=True,
    ).start()
    return jsonify({"ok": True, "status": "Instagram sync triggered in background"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)