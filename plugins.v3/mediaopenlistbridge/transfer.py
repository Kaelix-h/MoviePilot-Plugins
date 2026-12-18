"""从 MoviePilot V3 整理完成事件中提取本地目标路径。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TransferTargets:
    """一次整理事件中可交给上传规则匹配的本地目标。"""

    paths: tuple[str, ...]
    title: str = ""


def _get(value: Any, key: str, default: Any = None) -> Any:
    """同时支持 V3 模型对象和普通字典。"""
    if value is None:
        return default
    if isinstance(value, Mapping):
        return value.get(key, default)
    return getattr(value, key, default)


def _is_local_item(item: Any) -> bool:
    """只接受本地存储的目标项，远端同名路径不能当成本机文件。"""
    storage = _get(item, "storage", "local")
    return storage in (None, "", "local")


def _looks_like_path(value: str) -> bool:
    """识别不应作为影片标题使用的路径文本。"""
    if value.startswith(("/", "\\")):
        return True
    return len(value) > 2 and value[1] == ":" and value[2] in ("\\", "/")


def _normalize_local_path(value: Any) -> str:
    """读取路径属性并返回当前平台的绝对路径文本。"""
    if isinstance(value, Path):
        text = value.as_posix()
    else:
        text = str(value or "").strip()
    if not text:
        return ""
    path = Path(text)
    if not (path.is_absolute() or text.startswith("/")) or len(path.parts) <= 1:
        return ""
    return path.as_posix()


def _prune_ancestors(paths: list[str]) -> tuple[str, ...]:
    """目标根目录与具体条目同时出现时只保留更具体的条目。"""
    unique: list[str] = []
    for item in paths:
        if item not in unique:
            unique.append(item)
    result: list[str] = []
    for candidate in unique:
        candidate_path = Path(candidate)
        is_ancestor = False
        for other in unique:
            if other == candidate:
                continue
            try:
                Path(other).relative_to(candidate_path)
                is_ancestor = True
                break
            except (OSError, ValueError):
                continue
        if not is_ancestor:
            result.append(candidate)
    return tuple(result)


def extract_transfer_targets(event_data: Any) -> TransferTargets:
    """从 TransferComplete 载荷中读取成功的本地整理结果。"""
    transfer = _get(event_data, "transferinfo")
    if not transfer:
        return TransferTargets(())
    if _get(transfer, "success", True) is False:
        return TransferTargets(())
    if bool(_get(transfer, "overwrite_skipped", False)):
        return TransferTargets(())

    paths: list[str] = []
    has_remote_target = False
    for key in ("target_item", "target_diritem"):
        item = _get(transfer, key)
        if not item:
            continue
        if not _is_local_item(item):
            has_remote_target = True
            continue
        path = _normalize_local_path(_get(item, "path"))
        if path:
            paths.append(path)

    file_list_new = _get(transfer, "file_list_new") or []
    if not has_remote_target and isinstance(file_list_new, (list, tuple, set)):
        for value in file_list_new:
            path = _normalize_local_path(value)
            if path:
                paths.append(path)

    if not paths:
        return TransferTargets(())

    title = ""
    for source in (_get(event_data, "mediainfo"), _get(event_data, "meta")):
        candidate = _get(source, "title")
        if isinstance(candidate, str):
            text = candidate.strip()
            if text and not _looks_like_path(text):
                title = text
                break

    return TransferTargets(_prune_ancestors(paths), title)


def derive_display_name(source_dir: str, media_dir: str, title: str = "") -> str:
    """优先使用事件标题，其次使用媒体库下的相对目录名。"""
    if title:
        return title
    try:
        relative = Path(source_dir).resolve().relative_to(Path(media_dir).resolve())
        if relative.parts:
            return relative.parts[0]
    except (OSError, ValueError):
        pass
    name = Path(source_dir).name
    if name.lower().startswith("season ") and Path(source_dir).parent.name:
        return Path(source_dir).parent.name
    return name or Path(source_dir).as_posix()
