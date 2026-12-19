"""MoviePilot V3 插件：媒体整理后上传 OpenList，并按任务名联动 SmartStrm。"""

from __future__ import annotations

import copy
import threading
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict

from app import schemas
from app.schemas.types import EventType, MessageType
from app.sdk.events import Event, eventmanager
from app.sdk.logging import logger
from app.sdk.plugin import _PluginBase
from app.sdk.services import StorageHelper

from .core import (
    DEFAULT_CONFIG,
    DELIVERY_HISTORY_LIMIT,
    MEDIA_EXTS,
    SCRAPING_EXTS,
    SUBTITLE_EXTS,
    TASK_HISTORY_LIMIT,
    collect_upload_items,
    endpoint_fingerprint,
    enabled_rules,
    load_rules,
    make_file_records,
    match_rule,
    new_task,
    normalize_rule,
    normalize_task_names,
    normalize_webhook_url,
    now_text,
    refresh_task_counts,
    should_notify_smartstrm,
    task_counts,
    to_int,
)
from .openlist import OpenListClient
from .smartstrm import (
    TERMINAL_DELIVERY_STATUSES,
    build_payload,
    decide_after_error,
)
from .transfer import derive_display_name, extract_transfer_targets
from .transport import HttpClient, RequestCancelled, TransportError


STATE_KEY = "state"
OPENLIST_STORAGE_TYPES = frozenset({"openlist", "alist", "alistgo"})


class FileInfoModel(BaseModel):
    """上传文件明细的 API 输出模型。"""

    model_config = ConfigDict(extra="ignore")

    local_path: str = ""
    remote_path: str = ""
    size: int = 0
    is_media: bool = False
    status: str = "pending"
    message: str = ""
    updated_at: str = ""


class TaskInfoModel(BaseModel):
    """上传任务的 API 输出模型，不包含 Webhook 或存储凭据。"""

    model_config = ConfigDict(extra="ignore")

    id: str
    key: str = ""
    rule_id: str = ""
    rule_name: str = ""
    display_name: str = ""
    source_dir: str = ""
    target_dir: str = ""
    storage_id: str = ""
    status: str = ""
    created_at: str = ""
    updated_at: str = ""
    finished_at: str = ""
    file_count: int = 0
    success_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    cancelled_count: int = 0
    error: str = ""
    retry_of: str = ""
    rescan_of: str = ""
    files: list[FileInfoModel] = []


class DeliveryInfoModel(BaseModel):
    """一次 SmartStrm 通知的 API 输出模型。"""

    model_config = ConfigDict(extra="ignore")

    id: str
    upload_task_id: str = ""
    display_name: str = ""
    rule_name: str = ""
    task_name: str = ""
    status: str = ""
    created_at: str = ""
    updated_at: str = ""
    attempts: int = 0
    manual_retries: int = 0
    last_attempt_at: str = ""
    notified_at: str = ""
    next_attempt_at: float = 0
    http_status: int | None = None
    error: str = ""


class TaskPageData(BaseModel):
    """上传任务分页数据。"""

    total: int = 0
    failed_total: int = 0
    active_total: int = 0
    page: int = 1
    page_size: int = 10
    items: list[TaskInfoModel] = []


class TaskDetailData(BaseModel):
    """上传任务详情数据。"""

    task: TaskInfoModel | None = None


class DeliveryPageData(BaseModel):
    """SmartStrm 通知分页数据。"""

    total: int = 0
    failed_total: int = 0
    pending_total: int = 0
    unknown_total: int = 0
    page: int = 1
    page_size: int = 20
    items: list[DeliveryInfoModel] = []


class StorageOptionModel(BaseModel):
    """可选择的 OpenList 兼容存储实例。"""

    id: str
    name: str
    type: str = ""
    configured: bool = False
    auth_mode: str = ""
    config_keys: list[str] = []
    status_note: str = ""


class StorageListData(BaseModel):
    """存储实例下拉数据。"""

    items: list[StorageOptionModel] = []


class OperationData(BaseModel):
    """手动操作的业务结果。"""

    success: bool
    message: str = ""
    id: str = ""


class ClearHistoryData(BaseModel):
    """清空终态历史后的数量。"""

    cleared_tasks: int = 0
    cleared_deliveries: int = 0


class MediaOpenListBridge(_PluginBase):
    """按整理规则上传 OpenList，并在上传完成后通知 SmartStrm。"""

    plugin_name = "整理后上传 OpenList 并联动 SmartStrm"
    plugin_desc = "在 MoviePilot 整理媒体后按规则上传到 OpenList，并在上传完成后按任务名触发 SmartStrm 任务。"
    plugin_icon = "cloud.png"
    plugin_color = "#1976D2"
    plugin_version = "1.0.10"
    plugin_author = "Kaelix-h"
    author_url = "https://github.com/Kaelix-h"
    plugin_config_prefix = "mediaopenlistbridge_"
    plugin_order = 99
    auth_level = 1

    _enabled = False
    _notify_summary = True
    _webhook_url = ""
    _smartstrm_delay = 10
    _merge_delay = 60
    _max_retries = 3
    _retry_interval = 30
    _rules: list[dict[str, Any]] = []
    _state: dict[str, Any] = {"version": 1, "tasks": [], "deliveries": []}
    _stop_event: threading.Event | None = None
    _lock: threading.RLock | None = None
    _cond: threading.Condition | None = None
    _threads: list[threading.Thread] = []
    _generation: object | None = None
    _active_upload_keys: set[str] = set()
    _pending_batches: dict[str, dict[str, Any]] = {}
    _UPLOAD_WORKER_COUNT = 2

    def init_plugin(self, config: dict[str, Any] | None = None) -> None:
        """读取配置与持久状态，恢复通知队列并启动当前实例的工作线程。"""
        self.stop_service()
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._stop_event = threading.Event()
        self._generation = object()
        self._active_upload_keys = set()
        self._pending_batches = {}
        self._threads = []

        if config is None:
            try:
                config = self.get_config() or {}
            except Exception as error:
                logger.warning(f"媒体上传联动：读取已保存配置失败 error={type(error).__name__}")
                config = {}
        config = config or {}
        self._enabled = bool(config.get("enabled", False))
        self._notify_summary = bool(config.get("notify_summary", True))
        run_once_requested = bool(config.get("run_once", False))
        raw_webhook_url = str(config.get("webhook_url") or "").strip()
        self._webhook_url = normalize_webhook_url(raw_webhook_url)
        if raw_webhook_url and not self._webhook_url:
            logger.warning("媒体上传联动：SmartStrm Webhook 地址无效，已忽略该地址")
        self._merge_delay = to_int(config.get("merge_delay"), 60, minimum=0)
        self._smartstrm_delay = to_int(config.get("smartstrm_delay"), 10, minimum=0)
        self._max_retries = to_int(config.get("max_retries"), 3, minimum=0)
        self._retry_interval = to_int(config.get("retry_interval"), 30, minimum=0)
        self._rules = load_rules(config)
        self._state = self._normalize_state(self.get_data(STATE_KEY))

        with self._cond:
            changed = self._recover_persisted_state_locked()
            if changed:
                self._prune_locked()
                self._persist_locked()

        if self._enabled:
            if not enabled_rules(self._rules):
                logger.warning("媒体上传联动：插件已启用，但没有已配置存储实例的启用规则")
            self._start_workers()
            if run_once_requested:
                self._schedule_run_once()
                try:
                    config_copy = dict(config)
                    config_copy["run_once"] = False
                    self.update_config(config_copy)
                    logger.info("媒体上传联动：已把“立即运行一次”开关复位为关闭")
                except Exception as error:
                    logger.warning(f"媒体上传联动：复位运行一次开关失败 error={type(error).__name__}")

    def get_state(self) -> bool:
        """只有启用且至少有一条可用上传规则时才监听整理事件。"""
        return bool(self._enabled and enabled_rules(self._rules))

    @staticmethod
    def get_command() -> list[dict[str, Any]]:
        """本插件不注册远程命令。"""
        return []

    def get_render_mode(self) -> tuple[str, str]:
        """使用 Vue 联邦组件承载规则配置和结果页。"""
        return "vue", "dist/assets"

    def get_form(self) -> tuple[list[dict], dict[str, Any]]:
        """Vue 模式下返回配置初值，配置表单由远程组件绘制。"""
        defaults = dict(DEFAULT_CONFIG)
        defaults["rules"] = []
        defaults["storage_items"] = [item.model_dump() for item in self._get_storage_options()]
        return [], defaults

    def get_page(self) -> list[dict]:
        """Vue 模式下详情页由远程组件绘制。"""
        return []

    def get_api(self) -> list[dict[str, Any]]:
        """注册实例作用域的上传、通知和存储查询接口。"""
        return [
            {
                "path": "/tasks",
                "endpoint": self.api_tasks,
                "methods": ["GET"],
                "auth": "bear",
                "summary": "获取上传任务列表",
                "response_model": schemas.Response[TaskPageData],
            },
            {
                "path": "/tasks/{task_id}",
                "endpoint": self.api_task_detail,
                "methods": ["GET"],
                "auth": "bear",
                "summary": "获取上传任务详情",
                "response_model": schemas.Response[TaskDetailData],
            },
            {
                "path": "/tasks/{task_id}/retry",
                "endpoint": self.api_retry_task,
                "methods": ["POST"],
                "auth": "bear",
                "summary": "重试失败的上传任务",
                "response_model": schemas.Response[OperationData],
            },
            {
                "path": "/tasks/{task_id}/rescan",
                "endpoint": self.api_rescan_task,
                "methods": ["POST"],
                "auth": "bear",
                "summary": "重新扫描目录并创建上传任务",
                "response_model": schemas.Response[OperationData],
            },
            {
                "path": "/history/clear",
                "endpoint": self.api_clear_history,
                "methods": ["POST"],
                "auth": "bear",
                "summary": "清空终态上传任务与通知历史",
                "response_model": schemas.Response[ClearHistoryData],
            },
            {
                "path": "/deliveries",
                "endpoint": self.api_deliveries,
                "methods": ["GET"],
                "auth": "bear",
                "summary": "获取 SmartStrm 通知列表",
                "response_model": schemas.Response[DeliveryPageData],
            },
            {
                "path": "/deliveries/{delivery_id}/retry",
                "endpoint": self.api_retry_delivery,
                "methods": ["POST"],
                "auth": "bear",
                "summary": "手动重新通知 SmartStrm",
                "response_model": schemas.Response[OperationData],
            },
            {
                "path": "/storages",
                "endpoint": self.api_storages,
                "methods": ["GET"],
                "auth": "bear",
                "summary": "获取 OpenList 兼容存储实例",
                "response_model": schemas.Response[StorageListData],
            },
        ]

    def stop_service(self) -> None:
        """停止本实例的工作线程；旧线程失去写回权，避免重载时覆盖新状态。"""
        stop_event = getattr(self, "_stop_event", None)
        if stop_event is None:
            return
        stop_event.set()
        with self._lock:
            self._generation = None
            self._pending_batches = {}
            self._active_upload_keys = set()
            if self._cond is not None:
                self._cond.notify_all()
        current = threading.current_thread()
        for thread in list(self._threads):
            if thread is not current and thread.is_alive():
                thread.join(timeout=2.0)
        self._threads = []

    def close(self) -> None:
        """宿主释放插件对象时停止本实例线程。"""
        self.stop_service()

    @eventmanager.register(EventType.TransferComplete)
    def on_transfer_complete(self, event: Event) -> None:
        """接收整理完成事件，在合并等待窗口后生成上传任务。"""
        if not self.get_state() or self._cond is None:
            return
        targets = extract_transfer_targets(event.event_data)
        if not targets.paths:
            return
        now = time.time()
        with self._cond:
            if self._generation is None or self._stop_event is None or self._stop_event.is_set():
                return
            for raw_path in targets.paths:
                media_path = Path(raw_path)
                rule = match_rule(media_path, self._rules)
                if not rule:
                    continue
                if media_path.is_file() or media_path.suffix.lower() in (
                    MEDIA_EXTS | SUBTITLE_EXTS | SCRAPING_EXTS
                ):
                    source_dir = media_path.parent
                else:
                    source_dir = media_path
                source_text = source_dir.as_posix()
                batch_key = f"{rule['id']}::{source_text}"
                batch = self._pending_batches.setdefault(
                    batch_key,
                    {
                        "key": batch_key,
                        "rule": dict(rule),
                        "source_dir": source_text,
                        "display_name": derive_display_name(source_text, rule["media_dir"], targets.title),
                        "paths": set(),
                        "updated_at": now,
                    },
                )
                batch["rule"] = dict(rule)
                batch["paths"].add(media_path.as_posix())
                batch["updated_at"] = now
                batch["due_at"] = now + max(self._merge_delay, 0)
            self._cond.notify_all()

    def api_tasks(self, page: int = 1, page_size: int = 10) -> schemas.Response[TaskPageData]:
        """分页返回当前实例的上传任务。"""
        page = to_int(page, 1, minimum=1)
        page_size = min(to_int(page_size, 10, minimum=1), 100)
        with self._lock:
            tasks = copy.deepcopy(self._state["tasks"])
        failed_total = sum(1 for task in tasks if task.get("status") == "failed")
        active_total = sum(
            1 for task in tasks if task.get("status") in ("pending", "running")
        )
        start = (page - 1) * page_size
        items = [
            TaskInfoModel.model_validate(task)
            for task in list(reversed(tasks))[start : start + page_size]
        ]
        return schemas.Response(
            success=True,
            data=TaskPageData(
                total=len(tasks),
                failed_total=failed_total,
                active_total=active_total,
                page=page,
                page_size=page_size,
                items=items,
            ),
        )

    def api_task_detail(self, task_id: str) -> schemas.Response[TaskDetailData]:
        """返回包含文件级结果的上传任务详情。"""
        task = self._find_task(task_id)
        model = TaskInfoModel.model_validate(task) if task else None
        return schemas.Response(success=True, data=TaskDetailData(task=model))

    def api_retry_task(self, task_id: str) -> schemas.Response[OperationData]:
        """复制失败的上传任务并以新的任务 ID 重新排队。"""
        if not self._enabled or self._cond is None:
            return schemas.Response(
                success=False,
                message="插件未启用，无法重试上传任务",
                data=OperationData(success=False, message="插件未启用"),
            )
        with self._cond:
            task = self._find_task_locked(task_id)
            if not task:
                return schemas.Response(
                    success=False,
                    message="上传任务不存在",
                    data=OperationData(success=False, message="上传任务不存在"),
                )
            if task.get("status") != "failed":
                return schemas.Response(
                    success=False,
                    message="只有失败的上传任务可以重试",
                    data=OperationData(success=False, message="只有失败的上传任务可以重试"),
                )
            retry_task = copy.deepcopy(task)
            created_at = now_text()
            retry_task["id"] = uuid.uuid4().hex
            retry_task["status"] = "pending"
            retry_task["created_at"] = created_at
            retry_task["updated_at"] = created_at
            retry_task["finished_at"] = ""
            retry_task["error"] = ""
            retry_task["retry_of"] = task_id
            retry_task["success_count"] = 0
            retry_task["failed_count"] = 0
            retry_task["skipped_count"] = 0
            retry_task["cancelled_count"] = 0
            for file_info in retry_task.get("files", []):
                file_info["status"] = "pending"
                file_info["message"] = ""
                file_info["updated_at"] = ""
            self._state["tasks"].append(retry_task)
            self._prune_locked()
            self._persist_locked()
            self._cond.notify_all()
        logger.info(f"媒体上传联动：上传任务已重新排队 task_id={retry_task['id']} retry_of={task_id}")
        return schemas.Response(
            success=True,
            data=OperationData(success=True, message="已创建重试任务", id=retry_task["id"]),
        )

    def api_rescan_task(self, task_id: str) -> schemas.Response[OperationData]:
        """按当前规则重新扫描目录，创建新的上传任务。"""
        if not self._enabled or self._cond is None:
            return schemas.Response(
                success=False,
                message="插件未启用，无法扫描目录",
                data=OperationData(success=False, message="插件未启用"),
            )
        with self._cond:
            task = self._find_task_locked(task_id)
            if not task:
                return schemas.Response(
                    success=False,
                    message="上传任务不存在",
                    data=OperationData(success=False, message="上传任务不存在"),
                )
            if task.get("status") in ("pending", "running"):
                return schemas.Response(
                    success=False,
                    message="上传任务仍在执行，不能重新扫描",
                    data=OperationData(success=False, message="上传任务仍在执行"),
                )
            rule = self._resolve_rule_for_task(task)
            source_dir = str(task.get("source_dir") or "").strip()
            if not rule or not source_dir:
                return schemas.Response(
                    success=False,
                    message="上传任务缺少可用规则或源目录",
                    data=OperationData(success=False, message="缺少可用规则或源目录"),
                )
            completed_paths = {
                str(file_info.get("local_path"))
                for file_info in task.get("files", [])
                if isinstance(file_info, dict) and file_info.get("status") == "success"
            }
            try:
                items = collect_upload_items(source_dir, rule, exclude_local_paths=completed_paths)
            except Exception as error:
                logger.error(f"媒体上传联动：重新扫描失败 task_id={task_id} error={type(error).__name__}")
                return schemas.Response(
                    success=False,
                    message="重新扫描目录失败",
                    data=OperationData(success=False, message="重新扫描目录失败"),
                )
            rescan_task = new_task(
                rule=rule,
                source_dir=source_dir,
                display_name=str(task.get("display_name") or ""),
                files=make_file_records(items),
                rescan_of=task_id,
            )
            self._state["tasks"].append(rescan_task)
            self._prune_locked()
            self._persist_locked()
            self._cond.notify_all()
        logger.info(f"媒体上传联动：已创建重新扫描任务 task_id={rescan_task['id']} source={source_dir}")
        return schemas.Response(
            success=True,
            data=OperationData(success=True, message="已创建扫描任务", id=rescan_task["id"]),
        )

    def api_clear_history(self) -> schemas.Response[ClearHistoryData]:
        """只清理终态记录，保留未完成任务和待发送通知。"""
        with self._cond:
            tasks = self._state["tasks"]
            deliveries = self._state["deliveries"]
            kept_tasks = [
                task for task in tasks if task.get("status") in ("pending", "running")
            ]
            kept_deliveries = [
                delivery
                for delivery in deliveries
                if delivery.get("status") not in TERMINAL_DELIVERY_STATUSES
            ]
            cleared_tasks = len(tasks) - len(kept_tasks)
            cleared_deliveries = len(deliveries) - len(kept_deliveries)
            self._state["tasks"] = kept_tasks
            self._state["deliveries"] = kept_deliveries
            self._persist_locked()
            self._cond.notify_all()
        return schemas.Response(
            success=True,
            message="已清空终态历史",
            data=ClearHistoryData(
                cleared_tasks=cleared_tasks,
                cleared_deliveries=cleared_deliveries,
            ),
        )

    def api_deliveries(self, page: int = 1, page_size: int = 20) -> schemas.Response[DeliveryPageData]:
        """分页返回 SmartStrm 通知状态。"""
        page = to_int(page, 1, minimum=1)
        page_size = min(to_int(page_size, 20, minimum=1), 100)
        with self._lock:
            deliveries = copy.deepcopy(self._state["deliveries"])
        total = len(deliveries)
        failed_total = sum(1 for item in deliveries if item.get("status") == "failed")
        pending_total = sum(
            1 for item in deliveries if item.get("status") in ("pending", "sending", "retry_wait")
        )
        unknown_total = sum(1 for item in deliveries if item.get("status") == "unknown")
        start = (page - 1) * page_size
        items = [
            DeliveryInfoModel.model_validate(item)
            for item in list(reversed(deliveries))[start : start + page_size]
        ]
        return schemas.Response(
            success=True,
            data=DeliveryPageData(
                total=total,
                failed_total=failed_total,
                pending_total=pending_total,
                unknown_total=unknown_total,
                page=page,
                page_size=page_size,
                items=items,
            ),
        )

    def api_retry_delivery(self, delivery_id: str) -> schemas.Response[OperationData]:
        """人工确认后重新投递失败或结果未知的通知。"""
        if self._cond is None:
            return schemas.Response(
                success=False,
                message="插件尚未初始化",
                data=OperationData(success=False, message="插件尚未初始化"),
            )
        if not self._webhook_url:
            return schemas.Response(
                success=False,
                message="请先配置有效的 SmartStrm Webhook 地址",
                data=OperationData(success=False, message="未配置有效的 Webhook 地址"),
            )
        with self._cond:
            delivery = self._find_delivery_locked(delivery_id)
            if not delivery:
                return schemas.Response(
                    success=False,
                    message="通知记录不存在",
                    data=OperationData(success=False, message="通知记录不存在"),
                )
            if delivery.get("status") not in ("failed", "unknown", "cancelled"):
                return schemas.Response(
                    success=False,
                    message="只有失败、已取消或结果未知的通知可以手动重新通知",
                    data=OperationData(success=False, message="当前通知状态不支持重新通知"),
                )
            delivery.update(
                {
                    "status": "pending",
                    "attempts": 0,
                    "manual_retries": to_int(delivery.get("manual_retries"), 0, minimum=0) + 1,
                    "error": "",
                    "http_status": None,
                    "fingerprint": endpoint_fingerprint(self._webhook_url),
                    "next_attempt_at": time.time(),
                    "updated_at": now_text(),
                }
            )
            self._persist_locked()
            self._cond.notify_all()
        logger.info(f"媒体上传联动：通知已人工重新排队 delivery_id={delivery_id}")
        return schemas.Response(
            success=True,
            data=OperationData(success=True, message="已重新排队通知", id=delivery_id),
        )

    def api_storages(self) -> schemas.Response[StorageListData]:
        """返回脱敏后的 OpenList 兼容存储实例列表。"""
        return schemas.Response(success=True, data=StorageListData(items=self._get_storage_options()))

    def _normalize_state(self, value: Any) -> dict[str, Any]:
        """把持久化数据收拢为当前版本允许的结构。"""
        if not isinstance(value, dict):
            return {"version": 1, "tasks": [], "deliveries": []}
        tasks = value.get("tasks") if isinstance(value.get("tasks"), list) else []
        deliveries = (
            value.get("deliveries") if isinstance(value.get("deliveries"), list) else []
        )
        return {
            "version": 1,
            "tasks": [copy.deepcopy(item) for item in tasks if isinstance(item, dict)],
            "deliveries": [
                copy.deepcopy(item) for item in deliveries if isinstance(item, dict)
            ],
        }

    def _recover_persisted_state_locked(self) -> bool:
        """重载后把中断上传标为失败，并将正在发送的通知标为结果未知。"""
        changed = False
        now = now_text()
        for task in self._state["tasks"]:
            if task.get("status") not in ("pending", "running"):
                continue
            for file_info in task.get("files", []):
                if isinstance(file_info, dict) and file_info.get("status") in (
                    "pending",
                    "running",
                ):
                    file_info["status"] = "failed"
                    file_info["message"] = "插件重载或进程中断，上传未完成"
                    file_info["updated_at"] = now
            refresh_task_counts(task)
            task["status"] = "failed"
            task["error"] = "插件重载或进程中断，上传未完成；可手动重试"
            task["updated_at"] = now
            task["finished_at"] = now
            changed = True
        current_fingerprint = endpoint_fingerprint(self._webhook_url)
        for delivery in self._state["deliveries"]:
            status = delivery.get("status")
            if status == "sending":
                delivery["status"] = "unknown"
                delivery["error"] = "发送过程中插件重载或进程中断，结果未知；可手动重新通知"
                delivery["updated_at"] = now
                changed = True
            elif status in ("pending", "retry_wait") and (
                not self._webhook_url or delivery.get("fingerprint") != current_fingerprint
            ):
                delivery["status"] = "cancelled"
                delivery["error"] = "Webhook 地址已变更或未配置，旧通知未发送；可手动重新通知"
                delivery["updated_at"] = now
                changed = True
        return changed

    def _prune_locked(self) -> None:
        """保留活动记录及最近的历史记录。"""
        tasks = self._state["tasks"]
        terminal_tasks = [
            task for task in tasks if task.get("status") not in ("pending", "running")
        ][-TASK_HISTORY_LIMIT:]
        keep_task_ids = {task.get("id") for task in terminal_tasks}
        keep_task_ids.update(
            task.get("id") for task in tasks if task.get("status") in ("pending", "running")
        )
        self._state["tasks"] = [task for task in tasks if task.get("id") in keep_task_ids]
        deliveries = self._state["deliveries"]
        terminal_deliveries = [
            item
            for item in deliveries
            if item.get("status") in TERMINAL_DELIVERY_STATUSES
        ][-DELIVERY_HISTORY_LIMIT:]
        keep_delivery_ids = {item.get("id") for item in terminal_deliveries}
        keep_delivery_ids.update(
            item.get("id")
            for item in deliveries
            if item.get("status") not in TERMINAL_DELIVERY_STATUSES
        )
        self._state["deliveries"] = [
            item for item in deliveries if item.get("id") in keep_delivery_ids
        ]

    def _persist_locked(self) -> None:
        """在已持有实例锁时保存完整状态。"""
        try:
            self.save_data(STATE_KEY, self._state)
        except Exception as error:
            logger.error(f"媒体上传联动：保存运行状态失败 error={type(error).__name__}")

    def _find_task(self, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            task = self._find_task_locked(task_id)
            return copy.deepcopy(task) if task else None

    def _find_task_locked(self, task_id: str) -> dict[str, Any] | None:
        for task in self._state["tasks"]:
            if task.get("id") == task_id:
                return task
        return None

    def _find_delivery_locked(self, delivery_id: str) -> dict[str, Any] | None:
        for delivery in self._state["deliveries"]:
            if delivery.get("id") == delivery_id:
                return delivery
        return None

    def _resolve_rule_for_task(self, task: dict[str, Any]) -> dict[str, Any] | None:
        """优先使用规则当前配置，规则已删除时回退到任务快照。"""
        rule_id = str(task.get("rule_id") or "")
        for rule in self._rules:
            if str(rule.get("id")) == rule_id:
                return rule
        stored = task.get("rule") if isinstance(task.get("rule"), dict) else None
        if stored:
            normalized = normalize_rule(stored)
            if normalized["media_dir"] and normalized["target_dir"] and normalized["storage_id"]:
                return normalized
        return None

    def _is_current(self, generation: object, stop_event: threading.Event) -> bool:
        """确认异步工作仍属于当前插件实例且未要求停止。"""
        return generation is self._generation and not stop_event.is_set()

    def _start_workers(self) -> None:
        """启动本实例的两类上传线程、合并调度线程和通知线程。"""
        if self._cond is None or self._stop_event is None or self._generation is None:
            return
        generation = self._generation
        stop_event = self._stop_event
        cond = self._cond
        threads = [
            threading.Thread(
                target=self._coordinator_loop,
                args=(cond, stop_event, generation),
                name=f"{self.__class__.__name__}-merge",
                daemon=True,
            ),
            threading.Thread(
                target=self._delivery_worker_loop,
                args=(cond, stop_event, generation),
                name=f"{self.__class__.__name__}-webhook",
                daemon=True,
            ),
        ]
        for index in range(max(self._UPLOAD_WORKER_COUNT, 1)):
            threads.append(
                threading.Thread(
                    target=self._upload_worker_loop,
                    args=(cond, stop_event, generation),
                    name=f"{self.__class__.__name__}-upload-{index + 1}",
                    daemon=True,
                )
            )
        self._threads = threads
        for thread in threads:
            thread.start()

    def _schedule_run_once(self) -> None:
        """配置页勾选“立即运行一次”后，扫描所有启用规则的媒体目录并上传。"""
        if self._cond is None or self._stop_event is None or self._generation is None:
            return
        rules = enabled_rules(self._rules)
        if not rules:
            logger.warning("媒体上传联动：立即运行一次已请求，但没有可用的启用规则")
            return
        generation = self._generation
        stop_event = self._stop_event
        cond = self._cond
        thread = threading.Thread(
            target=self._run_once_worker,
            args=(cond, stop_event, generation, rules),
            name=f"{self.__class__.__name__}-run-once",
            daemon=True,
        )
        self._threads.append(thread)
        thread.start()
        logger.info(f"媒体上传联动：已请求立即运行一次，将扫描 {len(rules)} 条启用规则")

    def _run_once_worker(
        self,
        cond: threading.Condition,
        stop_event: threading.Event,
        generation: object,
        rules: list[dict[str, Any]],
    ) -> None:
        """在后台扫描启用规则并创建任务，避免阻塞插件初始化。"""
        for rule in rules:
            if stop_event.is_set():
                return
            source_dir = rule["media_dir"]
            logger.info(
                f"媒体上传联动：立即运行扫描开始 rule={rule['name']} "
                f"source={source_dir} target={rule['target_dir']} storage_id={rule['storage_id']}"
            )
            try:
                items = collect_upload_items(source_dir, rule)
            except Exception as error:
                logger.error(
                    f"媒体上传联动：立即运行扫描失败 rule={rule['name']} "
                    f"source={source_dir} error={type(error).__name__}: {error}"
                )
                continue
            files = make_file_records(items)
            with cond:
                if not self._is_current(generation, stop_event):
                    return
                task = new_task(
                    rule=rule,
                    source_dir=source_dir,
                    display_name=f"[立即运行] {rule['name']}",
                    files=files,
                )
                self._state["tasks"].append(task)
                self._prune_locked()
                self._persist_locked()
                cond.notify_all()
            logger.info(
                f"媒体上传联动：立即运行已创建任务 rule={rule['name']} "
                f"task_id={task['id']} files={len(files)} source={source_dir}"
            )

    def _coordinator_loop(
        self,
        cond: threading.Condition,
        stop_event: threading.Event,
        generation: object,
    ) -> None:
        """在合并等待到期后把批次转换为持久上传任务。"""
        while not stop_event.is_set():
            due_batches: list[dict[str, Any]] = []
            with cond:
                if not self._is_current(generation, stop_event):
                    return
                now = time.time()
                for key, batch in list(self._pending_batches.items()):
                    if float(batch.get("due_at") or 0) <= now:
                        due_batches.append(self._pending_batches.pop(key))
                if not due_batches:
                    if self._pending_batches:
                        next_due = min(
                            float(batch.get("due_at") or 0)
                            for batch in self._pending_batches.values()
                        )
                        timeout = min(max(next_due - now, 0.05), 2.0)
                    else:
                        timeout = 2.0
                    cond.wait(timeout)
                    continue

            built_tasks: list[dict[str, Any]] = []
            for batch in due_batches:
                if stop_event.is_set():
                    return
                rule = batch["rule"]
                try:
                    items = collect_upload_items(batch["source_dir"], rule)
                except Exception as error:
                    logger.error(
                        f"媒体上传联动：扫描上传目录失败 source={batch.get('source_dir')} "
                        f"error={type(error).__name__}"
                    )
                    items = []
                built_tasks.append(
                    new_task(
                        rule=rule,
                        source_dir=batch["source_dir"],
                        display_name=batch.get("display_name", ""),
                        files=make_file_records(items),
                    )
                )

            with cond:
                if not self._is_current(generation, stop_event):
                    return
                for task in built_tasks:
                    self._state["tasks"].append(task)
                    logger.info(
                        f"媒体上传联动：创建上传任务 task_id={task['id']} "
                        f"files={task['file_count']} source={task['source_dir']}"
                    )
                self._prune_locked()
                self._persist_locked()
                cond.notify_all()

    def _upload_worker_loop(
        self,
        cond: threading.Condition,
        stop_event: threading.Event,
        generation: object,
    ) -> None:
        """领取同一目录之外的上传任务并执行。"""
        while not stop_event.is_set():
            task: dict[str, Any] | None = None
            with cond:
                if not self._is_current(generation, stop_event):
                    return
                for candidate in self._state["tasks"]:
                    if candidate.get("status") != "pending":
                        continue
                    key = str(candidate.get("key") or candidate.get("id"))
                    if key in self._active_upload_keys:
                        continue
                    self._active_upload_keys.add(key)
                    candidate["status"] = "running"
                    candidate["updated_at"] = now_text()
                    self._persist_locked()
                    task = candidate
                    break
                if task is None:
                    cond.wait(2.0)
                    continue
            try:
                self._execute_upload(task, cond, stop_event, generation)
            except RequestCancelled:
                return
            except Exception as error:
                logger.error(
                    f"媒体上传联动：上传任务异常 task_id={task.get('id')} "
                    f"error={type(error).__name__}"
                )
                with cond:
                    if self._is_current(generation, stop_event):
                        message = "上传任务执行异常"
                        for file_info in task.get("files", []):
                            if file_info.get("status") in ("pending", "running"):
                                file_info["status"] = "failed"
                                file_info["message"] = message
                                file_info["updated_at"] = now_text()
                        refresh_task_counts(task)
                        task["status"] = "failed"
                        task["error"] = message
                        task["updated_at"] = now_text()
                        task["finished_at"] = now_text()
                        self._persist_locked()
                if self._is_current(generation, stop_event):
                    self._send_task_summary_safe(task)
            finally:
                with cond:
                    if self._is_current(generation, stop_event):
                        self._active_upload_keys.discard(
                            str(task.get("key") or task.get("id")) if task else ""
                        )
                        cond.notify_all()

    def _execute_upload(
        self,
        task: dict[str, Any],
        cond: threading.Condition,
        stop_event: threading.Event,
        generation: object,
    ) -> None:
        """上传任务中的文件，并在终态落库时生成通知记录。"""
        if not task.get("files"):
            with cond:
                if not self._is_current(generation, stop_event):
                    return
                task.update(
                    status="skipped",
                    error="没有匹配的文件",
                    updated_at=now_text(),
                    finished_at=now_text(),
                )
                refresh_task_counts(task)
                self._prune_locked()
                self._persist_locked()
            self._send_task_summary_safe(task)
            return

        storage_id = str(task.get("storage_id") or "")
        try:
            client = self._build_upload_client(storage_id)
        except Exception as error:
            with cond:
                if not self._is_current(generation, stop_event):
                    return
                message = str(error)
                for file_info in task.get("files", []):
                    if file_info.get("status") in ("pending", "running"):
                        file_info["status"] = "failed"
                        file_info["message"] = message
                        file_info["updated_at"] = now_text()
                task["status"] = "failed"
                task["error"] = message
                task["updated_at"] = now_text()
                task["finished_at"] = now_text()
                refresh_task_counts(task)
                self._persist_locked()
            logger.warning(
                f"媒体上传联动：无法开始上传 task_id={task.get('id')} error={error}"
            )
            self._send_task_summary_safe(task)
            return

        rule = task.get("rule") if isinstance(task.get("rule"), dict) else {}
        api_interval = to_int(rule.get("api_interval"), 0, minimum=0)
        overwrite = str(rule.get("overwrite") or "skip")
        for index, file_info in enumerate(list(task.get("files") or [])):
            if stop_event.is_set():
                raise RequestCancelled()
            local_path = Path(str(file_info.get("local_path") or ""))
            remote_path = str(file_info.get("remote_path") or "")
            result: dict[str, Any] | None = None
            if overwrite == "skip" and local_path.is_file():
                try:
                    if client.listed_file_exists(remote_path):
                        # 目录列表已明确命中时直接记为跳过，不再等待上传间隔。
                        result = {
                            "status": "skipped",
                            "remote_path": remote_path,
                            "message": "目标文件已存在",
                        }
                except Exception:
                    result = None
            if result is None:
                if index > 0 and api_interval > 0:
                    if stop_event.wait(api_interval):
                        raise RequestCancelled()
                try:
                    result = self._upload_with_retries(
                        client,
                        local_path,
                        remote_path,
                        overwrite,
                        stop_event,
                    )
                except RequestCancelled:
                    raise
                except Exception as error:
                    with cond:
                        if not self._is_current(generation, stop_event):
                            return
                        file_info["status"] = "failed"
                        file_info["message"] = self._safe_error(error)
                        file_info["updated_at"] = now_text()
                        task["updated_at"] = file_info["updated_at"]
                        refresh_task_counts(task)
                        self._persist_locked()
                    logger.warning(
                        f"媒体上传联动：文件上传失败 task_id={task.get('id')} "
                        f"file={local_path.as_posix()} error={self._safe_error(error)}"
                    )
                    continue

            with cond:
                if not self._is_current(generation, stop_event):
                    return
                if result.get("remote_path"):
                    file_info["remote_path"] = str(result["remote_path"])
                file_info["status"] = str(result.get("status") or "success")
                file_info["message"] = str(result.get("message") or "")
                file_info["updated_at"] = now_text()
                task["updated_at"] = file_info["updated_at"]
                refresh_task_counts(task)
                self._persist_locked()

        with cond:
            if not self._is_current(generation, stop_event):
                return
            counts = task_counts(task)
            if counts["failed_count"] or counts["cancelled_count"]:
                status = "failed"
            elif counts["success_count"]:
                status = "success"
            elif counts["skipped_count"]:
                status = "skipped"
            else:
                status = "skipped"
            error = ""
            if status == "failed":
                messages = [
                    str(item.get("message") or "")
                    for item in task.get("files", [])
                    if item.get("status") == "failed"
                ]
                error = "；".join(item for item in messages if item)[:1000]
            task.update(
                counts,
                status=status,
                error=error,
                updated_at=now_text(),
                finished_at=now_text(),
            )
            self._enqueue_deliveries_locked(task)
            self._prune_locked()
            self._persist_locked()
            cond.notify_all()
            logger.info(
                f"媒体上传联动：上传任务完成 task_id={task.get('id')} status={status} "
                f"success={counts['success_count']} skipped={counts['skipped_count']} "
                f"failed={counts['failed_count']}"
            )
        self._send_task_summary_safe(task)

    def _send_task_summary_safe(self, task: dict[str, Any]) -> None:
        """发送任务完成汇总通知；通知失败只记录警告，不影响上传任务终态。"""
        if not self._notify_summary:
            return
        try:
            counts = task_counts(task)
            status = str(task.get("status") or "")
            status_label = {
                "success": "成功",
                "failed": "失败",
                "skipped": "已完成（无可上传文件或文件均已存在）",
            }.get(status, status or "未知")
            rule = task.get("rule") if isinstance(task.get("rule"), dict) else {}
            targets = normalize_task_names(rule.get("smartstrm_tasks"))
            lines = [
                f"规则：{task.get('rule_name') or '-'}",
                f"结果：{status_label}",
                f"来源：{task.get('source_dir') or '-'}",
                f"OpenList 目标：{task.get('target_dir') or '-'}",
                f"文件：共 {counts['file_count']} 个，成功 {counts['success_count']}，"
                f"跳过 {counts['skipped_count']}，失败 {counts['failed_count']}",
            ]
            if task.get("error"):
                lines.append(f"错误：{task.get('error')}")
            if targets:
                if should_notify_smartstrm(task):
                    lines.append(f"SmartStrm：已生成 {len(targets)} 个任务的通知记录（{'、'.join(targets)}）")
                else:
                    lines.append(f"SmartStrm：本次未触发（已配置任务：{'、'.join(targets)}）")
            else:
                lines.append("SmartStrm：未配置联动任务")
            lines.append(f"时间：{task.get('finished_at') or task.get('updated_at') or '-'}")
            status_title = {"success": "成功", "failed": "失败", "skipped": "已跳过"}.get(status, "结束")
            title = (
                f"媒体上传{status_title}："
                f"{task.get('display_name') or task.get('rule_name') or '任务'}"
            )
            icon = str(getattr(self, "plugin_icon", "") or "").strip()
            if icon and not icon.lower().startswith(("http://", "https://")):
                icon = f"plugin:{icon.rsplit('/', 1)[-1]}"
            # 基类 post_message 会在未提供 link 时自动补上插件详情页链接；
            # 汇总通知直接提交 Message，避免通知末尾出现无用的“点击查看”。
            self.chain.post_message(
                schemas.Message(
                    mtype=MessageType.Plugin,
                    title=title,
                    text="\n".join(lines),
                    icon=icon or None,
                )
            )
            logger.info(
                f"媒体上传联动：已发送任务汇总通知 task_id={task.get('id')} status={status}"
            )
        except Exception as error:
            logger.warning(
                f"媒体上传联动：发送任务汇总通知失败 task_id={task.get('id')} error={type(error).__name__}"
            )

    def _upload_with_retries(
        self,
        client: OpenListClient,
        local_path: Path,
        remote_path: str,
        overwrite: str,
        stop_event: threading.Event,
    ) -> dict[str, Any]:
        """对单个文件执行有界的指数退避重试。"""
        attempts = max(self._max_retries, 0) + 1
        for index in range(attempts):
            if stop_event.is_set():
                raise RequestCancelled()
            try:
                return client.upload(
                    local_path,
                    remote_path,
                    overwrite,
                    cancel_event=stop_event,
                )
            except RequestCancelled:
                raise
            except Exception as error:
                if index >= attempts - 1:
                    raise
                wait_seconds = self._retry_interval * (index + 1)
                logger.warning(
                    f"媒体上传联动：准备重试文件 file={local_path.as_posix()} "
                    f"attempt={index + 1}/{attempts} wait={wait_seconds}s error={self._safe_error(error)}"
                )
                if stop_event.wait(wait_seconds):
                    raise RequestCancelled() from None
        raise RuntimeError("上传失败")

    def _enqueue_deliveries_locked(self, task: dict[str, Any]) -> None:
        """为符合条件且尚未存在的目标任务创建持久通知记录。"""
        if not should_notify_smartstrm(task):
            return
        rule = task.get("rule") if isinstance(task.get("rule"), dict) else {}
        targets = normalize_task_names(rule.get("smartstrm_tasks"))
        if not targets:
            return
        existing = {
            (str(item.get("upload_task_id") or ""), str(item.get("task_name") or ""))
            for item in self._state["deliveries"]
        }
        fingerprint = endpoint_fingerprint(self._webhook_url)
        now = now_text()
        for target_name in targets:
            if (str(task.get("id")), target_name) in existing:
                continue
            configured = bool(self._webhook_url and fingerprint)
            delivery = {
                "id": uuid.uuid4().hex,
                "upload_task_id": str(task.get("id") or ""),
                "display_name": str(task.get("display_name") or ""),
                "rule_name": str(task.get("rule_name") or ""),
                "source_dir": str(task.get("source_dir") or ""),
                "task_name": target_name,
                "status": "pending" if configured else "failed",
                "created_at": now,
                "updated_at": now,
                "attempts": 0,
                "manual_retries": 0,
                "last_attempt_at": "",
                "notified_at": "",
                "next_attempt_at": (time.time() + max(self._smartstrm_delay, 0)) if configured else 0,
                "http_status": None,
                "error": "" if configured else "未配置有效的 SmartStrm Webhook 地址，未发送",
                "fingerprint": fingerprint,
            }
            self._state["deliveries"].append(delivery)

    def _delivery_worker_loop(
        self,
        cond: threading.Condition,
        stop_event: threading.Event,
        generation: object,
    ) -> None:
        """按持久记录投递 SmartStrm 通知，不阻塞文件上传。"""
        while not stop_event.is_set():
            delivery: dict[str, Any] | None = None
            url = ""
            with cond:
                if not self._is_current(generation, stop_event):
                    return
                now = time.time()
                current_fingerprint = endpoint_fingerprint(self._webhook_url)
                changed = False
                for item in self._state["deliveries"]:
                    if item.get("status") not in ("pending", "retry_wait"):
                        continue
                    if (
                        not self._webhook_url
                        or item.get("fingerprint") != current_fingerprint
                    ):
                        item["status"] = "cancelled"
                        item["error"] = "Webhook 地址已变更或未配置，旧通知未发送；可手动重新通知"
                        item["updated_at"] = now_text()
                        changed = True
                if changed:
                    self._persist_locked()
                for item in self._state["deliveries"]:
                    if item.get("status") not in ("pending", "retry_wait"):
                        continue
                    if float(item.get("next_attempt_at") or 0) > now:
                        continue
                    item["status"] = "sending"
                    item["attempts"] = to_int(item.get("attempts"), 0, minimum=0) + 1
                    item["last_attempt_at"] = now_text()
                    item["updated_at"] = item["last_attempt_at"]
                    item["next_attempt_at"] = 0
                    self._persist_locked()
                    delivery = copy.deepcopy(item)
                    url = self._webhook_url
                    break
                if delivery is None:
                    next_times = [
                        float(item.get("next_attempt_at") or 0)
                        for item in self._state["deliveries"]
                        if item.get("status") in ("pending", "retry_wait")
                        and item.get("fingerprint") == current_fingerprint
                        and self._webhook_url
                    ]
                    timeout = (
                        min(max(min(next_times) - time.time(), 0.05), 5.0)
                        if next_times
                        else 5.0
                    )
                    cond.wait(timeout)
                    continue

            payload = build_payload(str(delivery.get("task_name") or ""))
            try:
                HttpClient(timeout=15.0).request(
                    "POST",
                    url,
                    json_body=payload,
                    timeout=15.0,
                )
                status = "notified"
                error_text = ""
                next_attempt_at = 0.0
                http_status: int | None = 200
            except RequestCancelled:
                return
            except TransportError as transport_error:
                http_status = transport_error.status_code
                decision = decide_after_error(transport_error, int(delivery.get("attempts") or 1))
                status = decision.status
                error_text = decision.error
                next_attempt_at = (
                    time.time() + decision.next_delay if decision.next_delay is not None else 0.0
                )
            except Exception as error:
                status = "failed"
                error_text = f"通知发送异常（{type(error).__name__}）"
                next_attempt_at = 0.0
                http_status = None

            with cond:
                if not self._is_current(generation, stop_event):
                    return
                live = self._find_delivery_locked(str(delivery.get("id") or ""))
                if live is None:
                    continue
                was_notified = status == "notified"
                live["status"] = status
                live["error"] = error_text
                live["http_status"] = http_status
                live["next_attempt_at"] = next_attempt_at
                live["updated_at"] = now_text()
                if was_notified:
                    live["notified_at"] = live["updated_at"]
                self._prune_locked()
                self._persist_locked()
                cond.notify_all()
                logger.info(
                    f"媒体上传联动：通知结果 delivery_id={live.get('id')} "
                    f"task_name={live.get('task_name')} status={status} "
                    f"attempts={live.get('attempts')} http_status={http_status}"
                )

    def _build_upload_client(self, storage_id: str) -> OpenListClient:
        """按存储实例 ID 读取当前凭据并构建直连 OpenList 客户端。"""
        if not storage_id:
            raise RuntimeError("上传规则未选择 OpenList 存储实例")
        conf = StorageHelper().get_storage(storage_id)
        if conf is None:
            raise RuntimeError("指定的 OpenList 存储实例不存在")
        conf_id = str(getattr(conf, "id", "") or "")
        if conf_id != storage_id:
            raise RuntimeError("无法按实例 ID 解析 OpenList 存储")
        storage_type = str(getattr(conf, "type", "") or "")
        if not self._is_openlist_type(storage_type):
            raise RuntimeError("指定存储不是 OpenList/Alist 兼容类型")
        config = getattr(conf, "config", None) or {}
        if not isinstance(config, dict):
            raise RuntimeError("OpenList 存储配置无效")
        diagnostic = self._openlist_storage_diagnostic(config)
        logger.info(
            f"媒体上传联动：准备使用存储 storage_id={storage_id} type={storage_type} "
            f"name={getattr(conf, 'name', '')} configured={diagnostic['configured']} "
            f"auth_mode={diagnostic['auth_mode']} keys={diagnostic['config_keys']} "
            f"note={diagnostic['status_note']}"
        )
        base_url, token, username, password = self._extract_openlist_credentials(config)
        client = OpenListClient(
            base_url,
            token,
            username=username,
            password=password,
            logger=lambda message: logger.warning(message),
        )
        if not client.available():
            raise RuntimeError(f"OpenList 存储配置不可用：{diagnostic['status_note']}")
        return client

    @staticmethod
    def _extract_openlist_credentials(
        config: dict[str, Any],
    ) -> tuple[str, str, str | None, str | None]:
        """读取 V3 OpenList/Alist 的地址、永久令牌或用户名密码，不写入日志。"""
        base_url = ""
        for key in (
            "base_url",
            "url",
            "host",
            "endpoint",
            "server",
            "server_url",
            "api_url",
            "address",
            "openlist_url",
        ):
            value = str(config.get(key) or "").strip()
            if value:
                base_url = value
                break
        token = ""
        for key in (
            "token",
            "access_token",
            "authorization",
            "Authorization",
            "api_token",
            "api_key",
            "apikey",
            "accessKey",
            "openlist_token",
        ):
            value = str(config.get(key) or "").strip()
            if value:
                token = value
                break
        username_value = next(
            (config.get(key) for key in ("username", "account", "user") if config.get(key) is not None),
            None,
        )
        password_value = next(
            (config.get(key) for key in ("password", "passwd") if config.get(key) is not None),
            None,
        )
        username = str(username_value) if username_value is not None else None
        password = str(password_value) if password_value is not None else None
        return base_url, token, username, password

    @classmethod
    def _openlist_storage_diagnostic(cls, config: dict[str, Any]) -> dict[str, Any]:
        """判断存储配置完整度，并生成不含任何凭据值的诊断文本。"""
        config_keys = [str(key) for key in (config.keys() if isinstance(config, dict) else [])]
        base_url, token, username, password = cls._extract_openlist_credentials(config)
        configured = False
        auth_mode = ""
        missing: list[str] = []
        if not base_url:
            missing.append("地址字段")
        else:
            configured = True
            auth_mode = "guest"
        if base_url and token:
            auth_mode = "token"
        elif base_url and (username or password):
            if username and password:
                auth_mode = "password"
            else:
                configured = False
                auth_mode = "incomplete"
                missing.append("账号或密码")
        note = f"配置键:{','.join(config_keys) or '无'}"
        if missing:
            note += f";缺少:{','.join(missing)}"
        elif configured:
            note += f";登录方式:{auth_mode}"
        return {
            "configured": configured,
            "auth_mode": auth_mode,
            "config_keys": config_keys,
            "status_note": note,
        }

    @staticmethod
    def _is_openlist_type(storage_type: str) -> bool:
        normalized = str(storage_type or "").strip().lower()
        return normalized in OPENLIST_STORAGE_TYPES or "openlist" in normalized

    def _get_storage_options(self) -> list[StorageOptionModel]:
        """获取可用的 OpenList 兼容存储实例，只返回脱敏信息。"""
        try:
            storages = StorageHelper().get_storagies()
        except Exception as error:
            logger.warning(f"媒体上传联动：读取存储实例失败 error={type(error).__name__}")
            return []
        options: list[StorageOptionModel] = []
        for conf in storages or []:
            storage_type = str(getattr(conf, "type", "") or "")
            if not self._is_openlist_type(storage_type):
                continue
            storage_id = str(getattr(conf, "id", "") or "")
            config = getattr(conf, "config", None) or {}
            config_dict = config if isinstance(config, dict) else {}
            diagnostic = self._openlist_storage_diagnostic(config_dict)
            logger.info(
                f"媒体上传联动：发现存储实例 storage_id={storage_id} type={storage_type} "
                f"name={getattr(conf, 'name', '')} configured={diagnostic['configured']} "
                f"auth_mode={diagnostic['auth_mode']} keys={diagnostic['config_keys']} "
                f"note={diagnostic['status_note']}"
            )
            options.append(
                StorageOptionModel(
                    id=storage_id,
                    name=str(getattr(conf, "name", "") or storage_id or storage_type),
                    type=storage_type,
                    configured=diagnostic["configured"],
                    auth_mode=diagnostic["auth_mode"],
                    config_keys=diagnostic["config_keys"],
                    status_note=diagnostic["status_note"],
                )
            )
        return options

    @staticmethod
    def _safe_error(error: Exception) -> str:
        """限制错误文本长度，并避免把完整 URL 或敏感查询参数写入任务。"""
        text = str(error) or type(error).__name__
        text = " ".join(text.split())
        tokens = []
        for word in text.split(" "):
            if "://" in word:
                try:
                    parsed = urlsplit(word.strip("（）(),;"))
                    if parsed.netloc:
                        tokens.append(f"{parsed.scheme}://{parsed.netloc}")
                        continue
                except ValueError:
                    pass
            tokens.append(word)
        return " ".join(tokens)[:500]
