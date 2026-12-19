"""不依赖宿主环境的配置、路径和任务判定逻辑。"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
import uuid
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit


MEDIA_EXTS = frozenset(
    {
        ".avi",
        ".flv",
        ".m2ts",
        ".m4v",
        ".mkv",
        ".mov",
        ".mp4",
        ".mpeg",
        ".mpg",
        ".rmvb",
        ".ts",
        ".webm",
        ".wmv",
    }
)
SUBTITLE_EXTS = frozenset({".ass", ".srt", ".ssa", ".sub", ".sup", ".vtt"})
SCRAPING_EXTS = frozenset(
    {
        ".banner",
        ".fanart",
        ".jpg",
        ".jpeg",
        ".nfo",
        ".png",
        ".poster",
        ".tbn",
        ".webp",
    }
)

TASK_HISTORY_LIMIT = 100
DELIVERY_HISTORY_LIMIT = 200
DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": False,
    "run_once": False,
    "notify_summary": True,
    "webhook_url": "",
    "smartstrm_delay": 10,
    "merge_delay": 60,
    "max_retries": 3,
    "retry_interval": 30,
    "rules": [],
}


def now_text() -> str:
    """返回带时区信息的本地时间文本。"""
    from datetime import datetime

    return datetime.now().astimezone().isoformat(timespec="seconds")


def format_display_time(value: Any) -> str:
    """把持久化的 ISO 时间转换为通知中易读的本地时间。"""
    text = str(value or "").strip()
    if not text:
        return "-"
    from datetime import datetime

    try:
        normalized = text
        if normalized.lower().endswith("z"):
            normalized = f"{normalized[:-1]}+00:00"
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone()
        return parsed.strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return text.replace("T", " ")


def new_id() -> str:
    """生成任务和通知记录标识。"""
    return uuid.uuid4().hex


def to_int(value: Any, default: int, minimum: int | None = None) -> int:
    """把配置值转换为有下界的整数。"""
    try:
        result = int(value)
    except (TypeError, ValueError):
        result = default
    if minimum is not None:
        result = max(result, minimum)
    return result


def normalize_local_dir(value: Any) -> str:
    """规范化绝对本地目录；相对路径不参与规则匹配。"""
    text = str(value or "").strip()
    if not text:
        return ""
    path = Path(text)
    if not path.is_absolute():
        return ""
    return path.as_posix()


def normalize_remote_dir(value: Any) -> str:
    """规范化 OpenList 内的 POSIX 目标目录。"""
    text = str(value or "").strip().replace("\\", "/")
    if not text:
        return ""
    if not text.startswith("/"):
        text = f"/{text}"
    normalized = posixpath.normpath(text)
    if normalized in ("", "."):
        return ""
    return normalized


def normalize_overwrite(value: Any) -> str:
    """限制覆盖策略为受支持的三种模式。"""
    text = str(value or "skip").strip().lower()
    return text if text in ("skip", "overwrite", "rename") else "skip"


def parse_exts(value: Any) -> set[str]:
    """解析逗号或分号分隔的扩展名列表。"""
    if isinstance(value, (list, tuple, set)):
        parts = [str(item) for item in value]
    else:
        parts = re.split(r"[,，;；\s]+", str(value or ""))
    result: set[str] = set()
    for part in parts:
        ext = part.strip().lower()
        if not ext:
            continue
        if not ext.startswith("."):
            ext = f".{ext}"
        if ext != ".":
            result.add(ext)
    return result


def normalize_task_names(value: Any) -> list[str]:
    """解析并去重 SmartStrm 任务名，同时保留任务名的原始写法。"""
    if isinstance(value, str):
        raw_items: Iterable[Any] = re.split(r"[,，;；\r\n]+", value)
    elif isinstance(value, (list, tuple, set)):
        raw_items = value
    else:
        raw_items = []
    result: list[str] = []
    for item in raw_items:
        if item is None:
            continue
        text = str(item).strip()
        if not text or len(text) > 200:
            continue
        if any(ord(char) < 32 for char in text):
            continue
        if text not in result:
            result.append(text)
    return result


def normalize_rule(rule: dict[str, Any], index: int = 0) -> dict[str, Any]:
    """把配置页传来的单条规则转换为固定结构。"""
    name = str(rule.get("name") or f"规则 {index + 1}").strip() or f"规则 {index + 1}"
    return {
        "id": str(rule.get("id") or name or index),
        "enabled": bool(rule.get("enabled", False)),
        "name": name,
        "storage_id": str(rule.get("storage_id") or "").strip(),
        "media_dir": normalize_local_dir(rule.get("media_dir")),
        "target_dir": normalize_remote_dir(rule.get("target_dir")),
        "api_interval": to_int(rule.get("api_interval"), 0, minimum=0),
        "overwrite": normalize_overwrite(rule.get("overwrite")),
        "exclude_exts": str(rule.get("exclude_exts") or ""),
        "include_scraping": bool(rule.get("include_scraping", True)),
        "smartstrm_tasks": normalize_task_names(rule.get("smartstrm_tasks")),
        "smartstrm_on_skipped": bool(rule.get("smartstrm_on_skipped", False)),
    }


def load_rules(config: dict[str, Any]) -> list[dict[str, Any]]:
    """只保留具备本地源目录和远端目标目录的规则。"""
    raw_rules = config.get("rules") or []
    if not isinstance(raw_rules, list):
        return []
    result: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    for index, raw in enumerate(raw_rules):
        if not isinstance(raw, dict):
            continue
        normalized = normalize_rule(raw, index)
        if not normalized["media_dir"] or not normalized["target_dir"]:
            continue
        rule_id = normalized["id"]
        if rule_id in used_ids:
            rule_id = f"{rule_id}-{index}"
            normalized["id"] = rule_id
        used_ids.add(rule_id)
        result.append(normalized)
    return result


def enabled_rules(rules: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """返回已启用且已选择 OpenList 存储实例的规则。"""
    return [
        rule
        for rule in rules
        if rule.get("enabled")
        and rule.get("storage_id")
        and rule.get("media_dir")
        and rule.get("target_dir")
    ]


def match_rule(media_path: str | Path, rules: Iterable[dict[str, Any]]) -> dict[str, Any] | None:
    """按规则顺序返回第一条命中的上传规则。"""
    path = Path(media_path)
    try:
        resolved_path = path.resolve()
    except OSError:
        resolved_path = path
    for rule in enabled_rules(rules):
        try:
            resolved_path.relative_to(Path(rule["media_dir"]).resolve())
            return rule
        except (OSError, ValueError):
            continue
    return None


def join_remote(*parts: str) -> str:
    """拼接并规范化 OpenList 远端路径。"""
    cleaned: list[str] = []
    for part in parts:
        text = str(part or "").replace("\\", "/").strip("/")
        if text and text != ".":
            cleaned.append(text)
    return "/" + posixpath.join(*cleaned) if cleaned else "/"


def collect_upload_items(
    source_dir: str | Path,
    rule: dict[str, Any],
    exclude_local_paths: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """扫描命中的媒体目录并按规则生成待上传文件清单。"""
    root = Path(source_dir)
    media_dir = Path(rule.get("media_dir") or "")
    target_dir = str(rule.get("target_dir") or "")
    if not media_dir.is_absolute() or not target_dir:
        return []
    if root.is_file():
        candidates = [root]
    elif root.is_dir():
        candidates = [path for path in root.rglob("*") if path.is_file()]
    else:
        return []
    excludes = parse_exts(rule.get("exclude_exts"))
    include_scraping = bool(rule.get("include_scraping", True))
    excluded_local = {
        Path(item).as_posix() for item in (exclude_local_paths or []) if str(item or "").strip()
    }
    try:
        media_root = media_dir.resolve()
    except OSError:
        media_root = media_dir
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for candidate in sorted(candidates, key=lambda item: item.as_posix()):
        suffix = candidate.suffix.lower()
        if suffix in excludes:
            continue
        if suffix not in MEDIA_EXTS and suffix not in SUBTITLE_EXTS:
            if not include_scraping or suffix not in SCRAPING_EXTS:
                continue
        try:
            local_resolved = candidate.resolve()
            relative = local_resolved.relative_to(media_root)
        except (OSError, ValueError):
            continue
        local_key = local_resolved.as_posix()
        if local_key in seen or local_key in excluded_local:
            continue
        seen.add(local_key)
        remote_path = join_remote(target_dir, relative.as_posix())
        try:
            stat = local_resolved.stat()
            size = int(stat.st_size)
            mtime_ns = int(stat.st_mtime_ns)
        except OSError:
            size = 0
            mtime_ns = 0
        items.append(
            {
                "local_path": local_key,
                "remote_path": remote_path,
                "size": size,
                "mtime_ns": mtime_ns,
                "is_media": suffix in MEDIA_EXTS,
            }
        )
    return items


def make_file_records(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """为待上传文件补齐任务内的初始状态。"""
    result: list[dict[str, Any]] = []
    for item in items:
        result.append(
            {
                "local_path": str(item.get("local_path") or ""),
                "remote_path": str(item.get("remote_path") or ""),
                "size": to_int(item.get("size"), 0, minimum=0),
                "mtime_ns": to_int(item.get("mtime_ns"), 0, minimum=0),
                "is_media": bool(item.get("is_media", False)),
                "status": "pending",
                "message": "",
                "updated_at": "",
            }
        )
    return result


def upload_index_key(rule_id: str, storage_id: str, local_path: str) -> str:
    """返回上传记录的稳定键，不直接把路径拼成可能含分隔符的明文键。"""
    payload = json.dumps(
        [str(rule_id), str(storage_id), str(local_path)],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def upload_index_matches(
    record: Any,
    *,
    rule: dict[str, Any],
    scope: str,
    item: dict[str, Any],
) -> bool:
    """判断上传记录能否作为该文件的本地快速跳过依据。"""
    if not isinstance(record, dict) or not scope:
        return False
    item_mtime = to_int(item.get("mtime_ns"), 0, minimum=0)
    if item_mtime <= 0:
        return False
    return (
        record.get("rule_id") == str(rule.get("id") or "")
        and record.get("storage_id") == str(rule.get("storage_id") or "")
        and record.get("scope") == scope
        and record.get("local_path") == str(item.get("local_path") or "")
        and record.get("target_dir") == str(rule.get("target_dir") or "")
        and record.get("overwrite") == normalize_overwrite(rule.get("overwrite"))
        and to_int(record.get("size"), -1) == to_int(item.get("size"), -2)
        and to_int(record.get("mtime_ns"), -1) == item_mtime
    )


def task_counts(task: dict[str, Any]) -> dict[str, int]:
    """根据文件状态重新汇总任务计数。"""
    files = task.get("files") if isinstance(task.get("files"), list) else []
    counts = {
        "file_count": len(files),
        "success_count": 0,
        "failed_count": 0,
        "skipped_count": 0,
        "cancelled_count": 0,
    }
    for file_info in files:
        status = file_info.get("status") if isinstance(file_info, dict) else ""
        key = f"{status}_count"
        if key in counts:
            counts[key] += 1
    return counts


def refresh_task_counts(task: dict[str, Any]) -> None:
    """就地更新任务计数。"""
    task.update(task_counts(task))


def should_notify_smartstrm(task: dict[str, Any]) -> bool:
    """判断上传终态是否满足自动通知 SmartStrm 的条件。"""
    if task.get("status") not in ("success", "skipped"):
        return False
    files = task.get("files") if isinstance(task.get("files"), list) else []
    if not files:
        return False
    if any(
        file_info.get("status") in ("failed", "cancelled", "pending", "running")
        for file_info in files
        if isinstance(file_info, dict)
    ):
        return False
    new_media = sum(
        1
        for file_info in files
        if isinstance(file_info, dict)
        and file_info.get("is_media")
        and file_info.get("status") == "success"
    )
    present_media = sum(
        1
        for file_info in files
        if isinstance(file_info, dict)
        and file_info.get("is_media")
        and file_info.get("status") in ("success", "skipped")
    )
    if new_media > 0:
        return True
    rule = task.get("rule") if isinstance(task.get("rule"), dict) else {}
    return bool(rule.get("smartstrm_on_skipped")) and present_media > 0


def build_task_summary(task: dict[str, Any]) -> tuple[str, str]:
    """生成突出结果的上传汇总标题与简短正文。"""
    counts = task_counts(task)
    status = str(task.get("status") or "")
    rule = task.get("rule") if isinstance(task.get("rule"), dict) else {}
    rule_name = str(task.get("rule_name") or "").strip()
    raw_name = str(task.get("display_name") or rule_name or "任务").strip() or "任务"
    mode_tag = ""
    display_name = raw_name
    for prefix, label in (("[立即运行] ", "立即运行"), ("[全量校验] ", "全量校验")):
        if raw_name.startswith(prefix):
            display_name = raw_name[len(prefix):].strip()
            mode_tag = label
            break
    if not display_name:
        display_name = rule_name or "任务"
    status_label = {
        "success": "成功",
        "failed": "失败",
        "skipped": "已跳过",
        "cancelled": "已取消",
    }.get(status, "结束")
    title = f"媒体上传{status_label}：{display_name}"
    if mode_tag:
        title += f"（{mode_tag}）"

    total = counts["file_count"]
    success = counts["success_count"]
    skipped = counts["skipped_count"]
    failed = counts["failed_count"]
    cancelled = counts["cancelled_count"]
    if status == "success":
        summary = f"成功上传 {success} 个文件"
        extras: list[str] = []
        if skipped:
            extras.append(f"跳过 {skipped} 个已存在文件")
        if failed:
            extras.append(f"失败 {failed} 个")
        if cancelled:
            extras.append(f"取消 {cancelled} 个")
        if extras:
            summary += "（" + "，".join(extras) + "）"
        summary += "。"
    elif status == "failed":
        if failed:
            summary = f"上传失败 {failed} 个文件"
        elif cancelled:
            summary = f"上传已取消 {cancelled} 个文件"
        else:
            summary = "上传失败"
        extras = []
        if success:
            extras.append(f"成功 {success} 个")
        if skipped:
            extras.append(f"跳过 {skipped} 个已存在文件")
        if cancelled and failed:
            extras.append(f"取消 {cancelled} 个")
        if extras:
            summary += "（" + "，".join(extras) + "）"
        summary += "。"
    elif status == "skipped":
        if total == 0:
            summary = "没有可上传的文件。"
        elif skipped:
            summary = f"{skipped} 个文件均已存在，本次无需上传。"
        else:
            summary = "任务已跳过。"
    elif status == "cancelled":
        summary = "上传任务已取消。"
    else:
        summary = (
            f"共 {total} 个文件：成功 {success} 个，"
            f"跳过 {skipped} 个，失败 {failed} 个。"
        )

    details: list[str] = []
    if rule_name and rule_name != display_name:
        details.append(f"规则：{rule_name}")
    target_dir = str(task.get("target_dir") or "").strip()
    if target_dir:
        details.append(f"OpenList 目标：{target_dir}")
    if status == "failed" and task.get("error"):
        error_text = " ".join(str(task.get("error") or "").split())
        if len(error_text) > 200:
            error_text = f"{error_text[:200]}…"
        if error_text:
            details.append(f"错误：{error_text}")
    targets = normalize_task_names(rule.get("smartstrm_tasks"))
    if targets:
        names = "、".join(targets)
        if should_notify_smartstrm(task):
            details.append(f"SmartStrm：已排队（{names}）")
        else:
            details.append(f"SmartStrm：未触发（任务：{names}）")
    details.append(
        f"时间：{format_display_time(task.get('finished_at') or task.get('updated_at'))}"
    )
    return title, "\n".join([summary, "", *details])


def normalize_webhook_url(value: Any) -> str:
    """校验 HTTP(S) Webhook 地址；无效地址返回空字符串。"""
    text = str(value or "").strip()
    if not text or len(text) > 4096 or any(char.isspace() for char in text):
        return ""
    try:
        parsed = urlsplit(text)
    except ValueError:
        return ""
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    return text


def endpoint_fingerprint(webhook_url: str) -> str:
    """返回 Webhook 地址的不可逆指纹，用于识别配置变更。"""
    if not webhook_url:
        return ""
    return hashlib.sha256(webhook_url.encode("utf-8")).hexdigest()[:32]


def retry_wait_seconds(attempt: int) -> int:
    """首次失败等待 30 秒，再次失败等待 120 秒。"""
    return 30 if attempt <= 1 else 120


def new_task(
    *,
    rule: dict[str, Any],
    source_dir: str,
    display_name: str,
    files: list[dict[str, Any]],
    retry_of: str = "",
    rescan_of: str = "",
) -> dict[str, Any]:
    """创建待执行的上传任务。"""
    created_at = now_text()
    task = {
        "id": new_id(),
        "key": f"{rule['id']}::{Path(source_dir).as_posix()}",
        "rule_id": rule["id"],
        "rule_name": rule["name"],
        "display_name": display_name or Path(source_dir).name or source_dir,
        "source_dir": Path(source_dir).as_posix(),
        "target_dir": rule["target_dir"],
        "storage_id": rule["storage_id"],
        "rule": dict(rule),
        "status": "pending",
        "created_at": created_at,
        "updated_at": created_at,
        "finished_at": "",
        "file_count": len(files),
        "success_count": 0,
        "failed_count": 0,
        "skipped_count": 0,
        "cancelled_count": 0,
        "error": "",
        "files": files,
        "retry_of": retry_of,
        "rescan_of": rescan_of,
    }
    return task
