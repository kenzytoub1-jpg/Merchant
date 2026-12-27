import os
import logging
import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from dotenv import load_dotenv
from telethon.errors import FloodWaitError

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

import merchant_bot
import currency_bot


# ============================================================
# HEALTH SERVER (RENDER)
# ============================================================

class HealthHandler(BaseHTTPRequestHandler):
    def _send_ok(self, send_body: bool = True):
        body = b"OK"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if send_body:
            self.wfile.write(body)

    def do_GET(self):
        self._send_ok(send_body=True)

    def do_HEAD(self):
        self._send_ok(send_body=False)

    def log_message(self, format, *args):
        return


def start_health_server():
    raw_port = os.getenv("PORT", "").strip()
    port = int(raw_port) if raw_port else 10000
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    logging.info("Health server listening on 0.0.0.0:%s", port)


# ============================================================
# RUNNERS & SUPERVISOR
# ============================================================

async def run_merchant():
    try:
        await merchant_bot.main()
    finally:
        for name, client in (
            ("bot_client", merchant_bot.bot_client),
            ("user_client", merchant_bot.user_client),
        ):
            try:
                if client.is_connected():
                    await client.disconnect()
            except Exception:
                logging.warning("[MERCHANT] Error disconnecting %s", name)


async def supervise(name, coro_func, delay=15):
    while True:
        try:
            logging.info("[%s] Starting...", name)
            await coro_func()
            logging.warning(
                "[%s] Stopped unexpectedly, restarting in %ss",
                name,
                delay,
            )
        except asyncio.CancelledError:
            logging.info("[%s] Cancelled.", name)
            raise
        except FloodWaitError as e:
            wait_time = max(int(e.seconds) + 15, delay)
            logging.warning(
                "[%s] FloodWaitError: waiting %ss before restart",
                name,
                wait_time,
            )
            await asyncio.sleep(wait_time)
            continue
        except Exception:
            logging.exception(
                "[%s] Crashed, restarting in %ss",
                name,
                delay,
            )
        await asyncio.sleep(delay)


async def main():
    await asyncio.gather(
        supervise("MERCHANT", run_merchant),
        supervise("CURRENCY", currency_bot.main),
    )


if __name__ == "__main__":
    start_health_server()
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("All bots stopped.")
