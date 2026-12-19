"""Launch Stonic Core and redirect directly to the default web browser."""

from __future__ import annotations

import socket
import threading
import time
import webbrowser

import requests
import uvicorn

HOST = "0.0.0.0"
LOCAL_HOST = "127.0.0.1"


def _pick_port(preferred: int = 8765) -> int:
    for port in range(preferred, preferred + 15):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex((LOCAL_HOST, port)) != 0:
                return port
    return preferred


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return LOCAL_HOST


def _open_browser_when_ready(url: str) -> None:
    for _ in range(40):
        try:
            r = requests.get(f"{url}/api/health", timeout=0.5)
            if r.ok:
                break
        except Exception:
            time.sleep(0.25)
    webbrowser.open(url, new=2)
    time.sleep(2.0)
    try:
        requests.post(f"{url}/api/dual-monitor-layout", timeout=3)
    except Exception:
        pass


def main() -> None:
    port = _pick_port(8765)
    local_url = f"http://{LOCAL_HOST}:{port}"
    lan_url = f"http://{_get_lan_ip()}:{port}"
    print(f"Padam's Agent Desktop HUD: {local_url}")
    print(f"Padam's Agent Android/LAN: {lan_url}")
    threading.Thread(target=_open_browser_when_ready, args=(local_url,), daemon=True).start()
    uvicorn.run("app:app", host=HOST, port=port, reload=False, log_level="warning")


if __name__ == "__main__":
    main()
