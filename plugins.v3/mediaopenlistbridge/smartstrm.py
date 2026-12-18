"""SmartStrm 任务通知的最小请求契约与结果判定。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .core import retry_wait_seconds
from .transport import TransportError


MAX_NOTIFY_ATTEMPTS = 3
TERMINAL_DELIVERY_STATUSES = frozenset({"notified", "failed", "cancelled", "unknown"})


def build_payload(task_name: str) -> dict[str, Any]:
    """只按任务名触发 SmartStrm 的完整任务。"""
    return {"event": "a_task", "task": {"name": task_name}}


@dataclass(frozen=True)
class DeliveryDecision:
    """一次发送结果对应的持久状态转换。"""

    status: str
    error: str = ""
    next_delay: int | None = None


def decide_after_error(error: TransportError, attempts: int) -> DeliveryDecision:
    """把传输错误转换为自动重试、最终失败或结果未知。"""
    if error.outcome_unknown:
        return DeliveryDecision(
            status="unknown",
            error="请求超时或结果不确定，未自动重试，可手动重新通知",
        )
    if error.retryable and attempts < MAX_NOTIFY_ATTEMPTS:
        delay = retry_wait_seconds(attempts)
        return DeliveryDecision(
            status="retry_wait",
            error=f"通知失败（{error.message}），将在 {delay} 秒后重试",
            next_delay=delay,
        )
    if error.retryable:
        return DeliveryDecision(
            status="failed",
            error=f"通知连续失败 {attempts} 次（{error.message}）",
        )
    return DeliveryDecision(status="failed", error=f"通知失败（{error.message}）")
