"""
Telegram alerts and command handler for Poly_Weather.
Sends outbound alerts AND listens for /status, /pnl, /positions commands.
"""
import os
import logging
import threading
import time
import requests as _req
from config import settings

logger = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Global reference to the executor (set by main.py)
_executor = None
_last_update_id = 0


def set_executor(executor):
    global _executor
    _executor = executor


def send_alert_sync(message: str):
    if not settings.TELEGRAM_ENABLED or not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        _req.post(url, json={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "parse_mode": "Markdown",
        }, timeout=10)
    except Exception as e:
        logger.error(f"Telegram alert failed: {e}")


def send_trade_alert(signal: dict, size_usdc: float):
    if not settings.TELEGRAM_ALERT_ON_TRADE:
        return
    msg = (
        f"🎯 *VALUE* trade\n"
        f"BUY {signal['direction']} @ {signal['buy_price']:.3f}\n"
        f"${size_usdc:.2f} | edge={signal['edge']:.3f}\n"
        f"`{signal['question'][:60]}`"
    )
    send_alert_sync(msg)


def send_daily_report(report: str):
    send_alert_sync(f"```\n{report}\n```")


def _handle_command(command: str, chat_id: int):
    """Handle an incoming command from Telegram."""
    from data.trade_log import get_open_trades, get_today_stats, get_strategy_win_rate
    from data.pnl_tracker import get_daily_report

    cmd = command.strip().lower().split("@")[0]  # strip bot username

    if cmd == "/status":
        if _executor:
            s = _executor.get_status()
            msg = (
                f"*Poly Weather Status*\n"
                f"Mode: {s['mode']}\n"
                f"Bankroll: ${s['bankroll']:.2f}\n"
                f"Value positions: {s['value_positions']}\n"
                f"Value deployed: ${s['value_deployed']:.2f}\n"
            )
        else:
            msg = "Bot running but executor not initialized yet."
        _reply(chat_id, msg)

    elif cmd == "/pnl":
        report = get_daily_report()
        _reply(chat_id, f"```\n{report}\n```")

    elif cmd == "/positions":
        trades = get_open_trades("value")
        if not trades:
            _reply(chat_id, "No open positions.")
            return
        lines = [f"*Open Positions ({len(trades)})*\n"]
        for t in trades[:20]:
            q = t["question"][:45]
            lines.append(f"`{t['direction']} @{t['price']:.3f} ${t['cost_usdc']:.2f} e={t['edge']:.2f}`\n{q}\n")
        if len(trades) > 20:
            lines.append(f"_...and {len(trades)-20} more_")
        _reply(chat_id, "\n".join(lines))

    elif cmd == "/help":
        _reply(chat_id, (
            "*Commands:*\n"
            "/status - Bot status\n"
            "/pnl - P&L report\n"
            "/positions - Open positions\n"
            "/help - This message"
        ))

    else:
        _reply(chat_id, f"Unknown command: {cmd}\nTry /help")


def _reply(chat_id: int, text: str):
    try:
        _req.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
            timeout=10,
        )
    except Exception as e:
        logger.error(f"Telegram reply failed: {e}")


def _poll_commands():
    """Long-poll Telegram for incoming commands."""
    global _last_update_id
    while True:
        try:
            resp = _req.get(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates",
                params={"offset": _last_update_id + 1, "timeout": 30},
                timeout=35,
            )
            if resp.status_code != 200:
                time.sleep(5)
                continue
            updates = resp.json().get("result", [])
            for u in updates:
                _last_update_id = u["update_id"]
                msg = u.get("message", {})
                text = msg.get("text", "")
                chat_id = msg.get("chat", {}).get("id")
                if text.startswith("/") and chat_id:
                    _handle_command(text, chat_id)
        except Exception as e:
            logger.error(f"Telegram poll error: {e}")
            time.sleep(10)


def start_command_listener():
    """Start the command listener in a background thread."""
    if not settings.TELEGRAM_ENABLED or not TELEGRAM_BOT_TOKEN:
        return
    t = threading.Thread(target=_poll_commands, daemon=True)
    t.start()
    logger.info("Telegram command listener started")
