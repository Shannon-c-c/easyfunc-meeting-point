from __future__ import annotations

from datetime import datetime


def log_zh(message: str) -> None:
    """输出中文简洁节点日志，便于在终端跟踪链路。"""
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}][相会点] {message}", flush=True)
