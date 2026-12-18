"""基于标准库的同步 HTTP 传输，供插件后台线程使用。"""

from __future__ import annotations

import json
import socket
import ssl
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class RequestCancelled(Exception):
    """插件停止时中断正在读取的文件上传。"""


@dataclass
class HttpResponse:
    """传输层返回的有限响应内容。"""

    status_code: int
    body: bytes
    headers: dict[str, str]


class TransportError(Exception):
    """不携带请求 URL 的安全传输错误。"""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        outcome_unknown: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        self.outcome_unknown = outcome_unknown


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """不跟随重定向，避免含 Webhook 令牌的请求被转到其他地址。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _CancellableFile:
    """在上传读取每个分块前响应插件停止信号。"""

    def __init__(self, file_object, cancel_event: threading.Event | None):
        self._file = file_object
        self._cancel_event = cancel_event

    def read(self, size: int = -1) -> bytes:
        if self._cancel_event is not None and self._cancel_event.is_set():
            raise RequestCancelled()
        return self._file.read(size)


def _retryable_status(status: int) -> bool:
    return status in (408, 425, 429) or 500 <= status <= 599


class HttpClient:
    """供 OpenList 和 SmartStrm 共用的最小 HTTP 客户端。"""

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect())

    @staticmethod
    def _read_limited(response: Any, limit: int = 256 * 1024) -> bytes:
        return response.read(limit)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        body: bytes | None = None,
        file_path: str | Path | None = None,
        timeout: float | None = None,
        cancel_event: threading.Event | None = None,
    ) -> HttpResponse:
        """发送一次 HTTP 请求；非 2xx 和网络异常转换为 TransportError。"""
        if cancel_event is not None and cancel_event.is_set():
            raise RequestCancelled()
        request_headers = {
            "User-Agent": "MoviePilot-MediaOpenListBridge/1.0",
            **(headers or {}),
        }
        if json_body is not None:
            body = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/json")
        file_object = None
        data: Any = body
        if file_path is not None:
            path = Path(file_path)
            file_object = path.open("rb")
            request_headers.setdefault("Content-Length", str(path.stat().st_size))
            data = _CancellableFile(file_object, cancel_event)
        request = urllib.request.Request(
            url,
            data=data,
            headers=request_headers,
            method=method.upper(),
        )
        try:
            response = self._opener.open(request, timeout=timeout or self.timeout)
            try:
                status = int(response.status)
                payload = self._read_limited(response)
                response_headers = {key.lower(): value for key, value in response.headers.items()}
            finally:
                response.close()
            if status < 200 or status >= 300:
                raise TransportError(
                    f"HTTP {status}",
                    status_code=status,
                    retryable=_retryable_status(status),
                )
            return HttpResponse(status, payload, response_headers)
        except TransportError:
            raise
        except RequestCancelled:
            raise
        except urllib.error.HTTPError as error:
            try:
                self._read_limited(error)
            except Exception:
                pass
            finally:
                try:
                    error.close()
                except Exception:
                    pass
            status = int(error.code)
            raise TransportError(
                f"HTTP {status}",
                status_code=status,
                retryable=_retryable_status(status),
            ) from None
        except urllib.error.URLError as error:
            reason = error.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise TransportError(
                    "请求超时，服务端可能已收到请求",
                    outcome_unknown=True,
                ) from None
            if isinstance(reason, ssl.SSLError):
                raise TransportError("TLS 连接或证书校验失败") from None
            if isinstance(reason, (ConnectionRefusedError, ConnectionResetError, socket.gaierror, OSError)):
                raise TransportError("无法连接目标服务", retryable=True) from None
            raise TransportError("网络请求失败") from None
        except (TimeoutError, socket.timeout):
            raise TransportError("请求超时，服务端可能已收到请求", outcome_unknown=True) from None
        except ssl.SSLError:
            raise TransportError("TLS 连接或证书校验失败") from None
        except (ConnectionError, OSError):
            raise TransportError("网络连接中断", retryable=True) from None
        finally:
            if file_object is not None:
                file_object.close()
