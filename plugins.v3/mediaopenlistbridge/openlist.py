"""面向 OpenList 兼容 API 的上传实现。"""

from __future__ import annotations

import hashlib
import json
import posixpath
import threading
from pathlib import Path, PurePosixPath
from typing import Any, Callable
from urllib.parse import quote

from .transport import HttpClient, RequestCancelled, TransportError


class OpenListError(RuntimeError):
    """OpenList 返回业务错误时抛出的可读异常。"""


class OpenListClient:
    """按 OpenList 兼容 API 检查、建目录并流式上传文件。"""

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        username: str | None = None,
        password: str | None = None,
        http: HttpClient | None = None,
        upload_timeout: float = 600.0,
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self.base_url = str(base_url or "").strip().rstrip("/")
        self.token = str(token or "").strip()
        if self.token.lower().startswith("bearer "):
            self.token = self.token[7:].strip()
        self.username = str(username).strip() if username is not None else None
        self.password = str(password) if password is not None else None
        self._session_token = ""
        self.http = http or HttpClient(timeout=30.0)
        self.upload_timeout = upload_timeout
        self._logger = logger or (lambda _message: None)
        self._cached_hashes_key: tuple[str, int, int] | None = None
        self._cached_hashes: dict[str, str] | None = None
        self._directory_names: dict[str, set[str]] = {}

    def available(self) -> bool:
        """地址存在且登录方式完整时允许创建上传任务。"""
        if not self.base_url:
            return False
        if self.token:
            return True
        if self.username or self.password:
            return bool(self.username and self.password)
        # V3 的 OpenList/Alist 存储支持访客登录：地址和登录方式均为空凭据。
        return True

    def _login(self) -> str:
        """使用用户名密码或访客模式向 OpenList 换取会话令牌。"""
        try:
            response = self.http.request(
                "POST",
                f"{self.base_url}/api/auth/login",
                headers={"Content-Type": "application/json"},
                json_body={"username": self.username, "password": self.password},
                timeout=30.0,
            )
        except TransportError as error:
            raise OpenListError(f"OpenList 登录请求失败：{error.message}") from None
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise OpenListError("OpenList 登录返回了无法解析的响应") from None
        if not isinstance(data, dict):
            raise OpenListError("OpenList 登录返回了无效响应")
        code = data.get("code")
        if code not in (None, 200):
            raise OpenListError(f"OpenList 登录失败：{data.get('message') or '未知错误'}")
        auth_data = data.get("data")
        token = auth_data.get("token") if isinstance(auth_data, dict) else ""
        if not isinstance(token, str) or not token.strip():
            raise OpenListError("OpenList 登录失败：未返回令牌")
        self._session_token = token.strip()
        return self._session_token

    def _auth_token(self) -> str:
        """优先使用永久令牌，否则懒登录并复用本次任务内的会话令牌。"""
        if self.token:
            return self.token
        return self._session_token or self._login()

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {"Authorization": self._auth_token()}
        if extra:
            headers.update(extra)
        return headers

    @staticmethod
    def _parent_dir(remote_path: str) -> str:
        parent = posixpath.dirname(str(remote_path or "").replace("\\", "/"))
        if not parent:
            return "/"
        return parent if parent.startswith("/") else f"/{parent}"

    def _request_json(self, api: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self.http.request(
                "POST",
                f"{self.base_url}{api}",
                headers=self._headers(),
                json_body=payload,
                timeout=30.0,
            )
        except TransportError as error:
            raise OpenListError(f"OpenList 请求失败：{error.message}") from None
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise OpenListError("OpenList 返回了无法解析的响应") from None
        if not isinstance(data, dict):
            raise OpenListError("OpenList 返回了无效响应")
        code = data.get("code")
        if code not in (None, 200):
            raise OpenListError(f"OpenList API {code}：{data.get('message') or '未知错误'}")
        return data

    def _list_directory_names(self, remote_dir: str) -> set[str]:
        """列出远端目录并缓存名称；接口或分页失败时返回已经取得的部分名称。

        该缓存只用于“命中即视为存在”的快速路径：未命中或列表失败时调用方仍会
        回退到 /api/fs/get，因此不完整的结果不会被误判为文件不存在。
        """
        cached = self._directory_names.get(remote_dir)
        if cached is not None:
            return cached
        names: set[str] = set()
        per_page = 100
        for page in range(1, 502):
            try:
                data = self._request_json(
                    "/api/fs/list",
                    {
                        "path": remote_dir,
                        "password": "",
                        "page": page,
                        "per_page": per_page,
                        "refresh": False,
                    },
                )
            except Exception:
                break
            payload = data.get("data")
            if not isinstance(payload, dict):
                break
            content = payload.get("content")
            if content is None:
                content = []
            if not isinstance(content, list):
                break
            for entry in content:
                if not isinstance(entry, dict):
                    continue
                name = entry.get("name")
                if isinstance(name, str) and name:
                    names.add(name)
            total = payload.get("total")
            if not content:
                break
            if isinstance(total, int) and total >= 0 and len(names) >= total:
                break
            if len(content) < per_page:
                break
        self._directory_names[remote_dir] = names
        return names

    def listed_file_exists(self, remote_path: str) -> bool:
        """仅当目录列表明确包含目标名称时返回 True；未命中不代表不存在。"""
        try:
            directory = self._parent_dir(remote_path)
            names = self._list_directory_names(directory)
            return posixpath.basename(str(remote_path)) in names
        except Exception:
            return False

    def exists(self, remote_path: str) -> bool:
        """优先用目录列表快速确认存在，未命中时回退单文件探测。

        所有探测失败仍按不存在处理，由后续上传返回明确错误。
        """
        try:
            if self.listed_file_exists(remote_path):
                return True
            self._request_json("/api/fs/get", {"path": remote_path})
            return True
        except Exception:
            return False

    def _ensure_remote_dir(self, remote_path: str) -> None:
        remote_dir = self._parent_dir(remote_path)
        if remote_dir in ("", "/"):
            return
        try:
            self._request_json("/api/fs/mkdir", {"path": remote_dir})
        except Exception as initial_error:
            current_dir = ""
            for part in PurePosixPath(remote_dir).parts:
                if part == "/":
                    continue
                current_dir = f"{current_dir}/{part}"
                try:
                    self._request_json("/api/fs/mkdir", {"path": current_dir})
                except Exception:
                    if self.exists(current_dir):
                        continue
                    raise OpenListError(f"创建 OpenList 目录失败：{remote_dir}") from initial_error
            if not self.exists(remote_dir):
                raise OpenListError(f"创建 OpenList 目录失败：{remote_dir}") from initial_error

    def _next_available_remote_path(self, remote_path: str) -> str:
        directory = self._parent_dir(remote_path)
        filename = posixpath.basename(remote_path)
        stem, suffix = posixpath.splitext(filename)
        for index in range(1, 10000):
            candidate = f"{stem} ({index}){suffix}"
            candidate_path = posixpath.join(directory.rstrip("/") or "/", candidate)
            if not self.exists(candidate_path):
                return candidate_path
        raise OpenListError("无法为同名文件生成可用名称")

    def _file_hashes(self, local_path: Path, cancel_event: threading.Event | None) -> dict[str, str]:
        stat = local_path.stat()
        cache_key = (local_path.as_posix(), stat.st_size, int(stat.st_mtime))
        if self._cached_hashes_key == cache_key and self._cached_hashes is not None:
            return self._cached_hashes
        md5_hash = hashlib.md5()
        sha1_hash = hashlib.sha1()
        sha256_hash = hashlib.sha256()
        with local_path.open("rb") as file_object:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise RequestCancelled()
                chunk = file_object.read(1024 * 1024)
                if not chunk:
                    break
                md5_hash.update(chunk)
                sha1_hash.update(chunk)
                sha256_hash.update(chunk)
        hashes = {
            "md5": md5_hash.hexdigest(),
            "sha1": sha1_hash.hexdigest(),
            "sha256": sha256_hash.hexdigest(),
        }
        self._cached_hashes_key = cache_key
        self._cached_hashes = hashes
        return hashes

    def _upload_once(
        self,
        local_path: Path,
        remote_path: str,
        overwrite: str,
        *,
        rapid_hashes: dict[str, str] | None,
        cancel_event: threading.Event | None,
    ) -> dict[str, Any]:
        stat = local_path.stat()
        headers = self._headers(
            {
                "Content-Type": "application/octet-stream",
                "File-Path": quote(remote_path),
                "Overwrite": "true" if overwrite == "overwrite" else "false",
                "Content-Length": str(stat.st_size),
                "Last-Modified": str(int(stat.st_mtime * 1000)),
            }
        )
        if rapid_hashes:
            headers["X-File-Md5"] = rapid_hashes["md5"]
            headers["X-File-Sha1"] = rapid_hashes["sha1"]
            headers["X-File-Sha256"] = rapid_hashes["sha256"]
        try:
            response = self.http.request(
                "PUT",
                f"{self.base_url}/api/fs/put",
                headers=headers,
                file_path=local_path,
                timeout=self.upload_timeout,
                cancel_event=cancel_event,
            )
        except RequestCancelled:
            raise
        except TransportError as error:
            raise OpenListError(f"OpenList 上传失败：{error.message}") from None
        data: dict[str, Any] = {}
        if response.body.strip():
            try:
                parsed = json.loads(response.body.decode("utf-8"))
                if isinstance(parsed, dict):
                    data = parsed
            except (UnicodeDecodeError, json.JSONDecodeError):
                data = {}
        code = data.get("code")
        if code not in (None, 200):
            raise OpenListError(f"OpenList 上传 API {code}：{data.get('message') or '未知错误'}")
        return {
            "status": "success",
            "remote_path": remote_path,
            "message": str(data.get("message") or ""),
            "upload_mode": "rapid" if rapid_hashes else "stream",
        }

    def upload(
        self,
        local_path: Path,
        remote_path: str,
        overwrite: str,
        *,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        """按覆盖策略上传单个文件，成功时返回实际使用的远端路径。"""
        local_path = Path(local_path)
        if not local_path.is_file():
            raise OpenListError(f"本地文件不存在：{local_path.as_posix()}")
        if overwrite == "skip" and self.exists(remote_path):
            return {"status": "skipped", "remote_path": remote_path, "message": "目标文件已存在"}
        if overwrite == "rename" and self.exists(remote_path):
            remote_path = self._next_available_remote_path(remote_path)
        self._ensure_remote_dir(remote_path)
        rapid_hashes = self._file_hashes(local_path, cancel_event)
        rapid_error = ""
        for _ in range(2):
            try:
                return self._upload_once(
                    local_path,
                    remote_path,
                    overwrite,
                    rapid_hashes=rapid_hashes,
                    cancel_event=cancel_event,
                )
            except RequestCancelled:
                raise
            except OpenListError as error:
                rapid_error = str(error)
        self._logger(f"OpenList 秒传失败，回退普通上传 remote={remote_path} error={rapid_error}")
        return self._upload_once(
            local_path,
            remote_path,
            overwrite,
            rapid_hashes=None,
            cancel_event=cancel_event,
        )
