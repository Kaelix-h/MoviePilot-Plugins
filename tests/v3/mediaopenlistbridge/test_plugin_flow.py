from __future__ import annotations

import copy
import importlib
import importlib.util
import json
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

from ._support import PLUGIN_DIR, REPO_ROOT
from .test_transport_openlist import LocalHttpServer


LOCAL_TEST_DEPS = REPO_ROOT / ".test-deps"
if LOCAL_TEST_DEPS.is_dir() and str(LOCAL_TEST_DEPS) not in sys.path:
    sys.path.insert(0, str(LOCAL_TEST_DEPS))

try:
    import pydantic  # noqa: F401

    HAS_PYDANTIC = True
except ImportError:
    HAS_PYDANTIC = False


def _install_host_stubs():
    """仅在独立测试进程中安装最小宿主合同，绝不替换真实 MoviePilot 包。"""
    if importlib.util.find_spec("app") is not None:
        raise unittest.SkipTest("检测到真实 MoviePilot 宿主，集成流程测试不在其上注入桩")

    store: dict[tuple[str, str], object] = {}
    logs: list[str] = []
    messages: list[dict] = []

    app = types.ModuleType("app")
    app.__path__ = []
    schemas_module = types.ModuleType("app.schemas")
    schemas_module.__path__ = []
    sdk = types.ModuleType("app.sdk")
    sdk.__path__ = []

    from pydantic import BaseModel
    from typing import Generic, TypeVar

    data_type = TypeVar("data_type")

    class Response(BaseModel, Generic[data_type]):
        success: bool
        message: str = ""
        data: data_type | None = None

    schemas_module.Response = Response

    class MessageStub:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    schemas_module.Message = MessageStub
    sys.modules["app"] = app
    sys.modules["app.schemas"] = schemas_module
    sys.modules["app.sdk"] = sdk
    app.schemas = schemas_module
    app.sdk = sdk
    plugins_package = types.ModuleType("app.plugins")
    plugins_package.__path__ = []
    sys.modules["app.plugins"] = plugins_package
    app.plugins = plugins_package

    types_module = types.ModuleType("app.schemas.types")

    class EventType:
        TransferComplete = "transfer.complete"

    class MessageType:
        Plugin = "插件"

    types_module.EventType = EventType
    types_module.MessageType = MessageType
    sys.modules["app.schemas.types"] = types_module
    schemas_module.types = types_module

    events_module = types.ModuleType("app.sdk.events")

    class Event:
        def __init__(self, event_type, event_data=None):
            self.event_type = event_type
            self.event_data = event_data or {}

    class EventManagerStub:
        def register(self, _event_type):
            def decorator(function):
                return function

            return decorator

    events_module.Event = Event
    events_module.eventmanager = EventManagerStub()
    sys.modules["app.sdk.events"] = events_module

    logging_module = types.ModuleType("app.sdk.logging")

    class FakeLogger:
        def info(self, message):
            logs.append(str(message))

        def warning(self, message):
            logs.append(str(message))

        def error(self, message):
            logs.append(str(message))

        def debug(self, message):
            logs.append(str(message))

    logging_module.logger = FakeLogger()
    sys.modules["app.sdk.logging"] = logging_module

    plugin_module = types.ModuleType("app.sdk.plugin")

    class ChainStub:
        def post_message(self, message, **kwargs):
            payload = copy.deepcopy(vars(message))
            payload.update(copy.deepcopy(kwargs))
            messages.append(payload)

    class PluginBaseStub:
        def __init__(self):
            self._stub_config = {}
            self.chain = ChainStub()

        def save_data(self, key, value, plugin_id=None):
            instance_id = plugin_id or self.__class__.__name__
            store[(instance_id, key)] = json.loads(
                json.dumps(copy.deepcopy(value), ensure_ascii=False)
            )

        def get_data(self, key=None, plugin_id=None):
            instance_id = plugin_id or self.__class__.__name__
            if key is None:
                return {
                    stored_key: copy.deepcopy(value)
                    for (owner, stored_key), value in store.items()
                    if owner == instance_id
                }
            value = store.get((instance_id, key))
            return copy.deepcopy(value) if value is not None else None

        def get_config(self, plugin_id=None):
            instance_id = plugin_id or self.__class__.__name__
            value = store.get((instance_id, "__config__"))
            return copy.deepcopy(value) if value is not None else None

        def update_config(self, config, plugin_id=None):
            instance_id = plugin_id or self.__class__.__name__
            store[(instance_id, "__config__")] = copy.deepcopy(config)
            return True

        def post_message(self, **kwargs):
            payload = copy.deepcopy(kwargs)
            if not payload.get("link"):
                payload["link"] = (
                    "https://mp.test/#/plugins?tab=installed&id=MediaOpenListBridge"
                )
            messages.append(payload)

    plugin_module._PluginBase = PluginBaseStub
    sys.modules["app.sdk.plugin"] = plugin_module

    services_module = types.ModuleType("app.sdk.services")

    class StorageHelperStub:
        storages = []

        @classmethod
        def get_storagies(cls):
            return list(cls.storages)

        @classmethod
        def get_storage(cls, storage_id):
            return next(
                (item for item in cls.storages if getattr(item, "id", None) == storage_id),
                None,
            )

    services_module.StorageHelper = StorageHelperStub
    sys.modules["app.sdk.services"] = services_module
    return store, logs, StorageHelperStub, messages


if HAS_PYDANTIC:
    try:
        STORE, LOGS, STORAGE_HELPER, MESSAGES = _install_host_stubs()
        PACKAGE_NAME = "app.plugins.mediaopenlistbridge"
        if PACKAGE_NAME not in sys.modules:
            spec = importlib.util.spec_from_file_location(
                PACKAGE_NAME,
                PLUGIN_DIR / "__init__.py",
                submodule_search_locations=[str(PLUGIN_DIR)],
            )
            package = importlib.util.module_from_spec(spec)
            sys.modules[PACKAGE_NAME] = package
            spec.loader.exec_module(package)
        PLUGIN_MODULE = importlib.import_module(PACKAGE_NAME)
        PLUGIN_LOAD_ERROR = None
    except Exception as error:  # pragma: no cover - 仅用于定位本地引导问题
        PLUGIN_MODULE = None
        PLUGIN_LOAD_ERROR = error
else:
    STORE = {}
    LOGS = []
    MESSAGES = []
    STORAGE_HELPER = None
    PLUGIN_MODULE = None
    PLUGIN_LOAD_ERROR = None


class FakeUploadClient:
    def __init__(self):
        self.fail = False
        self.calls = []
        self.existing = set()

    def upload(self, local_path, remote_path, overwrite, cancel_event=None):
        self.calls.append((Path(local_path).as_posix(), remote_path, overwrite))
        if self.fail:
            raise RuntimeError("HTTP 503 upload failed")
        if overwrite == "skip" and remote_path in self.existing:
            return {"status": "skipped", "remote_path": remote_path, "message": "存在"}
        self.existing.add(remote_path)
        return {"status": "success", "remote_path": remote_path, "message": "ok"}

    def listed_file_exists(self, remote_path):
        return remote_path in self.existing

    def exists(self, remote_path):
        return remote_path in self.existing


@unittest.skipUnless(HAS_PYDANTIC, "缺少测试用 Pydantic，可从 MoviePilot 宿主环境运行")
class PluginFlowTests(unittest.TestCase):
    def setUp(self):
        if PLUGIN_MODULE is None:
            self.fail(f"加载插件失败：{PLUGIN_LOAD_ERROR}")
        STORE.clear()
        LOGS.clear()
        MESSAGES.clear()
        STORAGE_HELPER.storages = [
            SimpleNamespace(
                id="openlist-id",
                type="openlist",
                name="OpenList A",
                config={"url": "http://127.0.0.1:1", "token": "must-not-leak"},
            )
        ]
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.media_root = self.root / "Movies"
        self.title_dir = self.media_root / "示例电影 (2026)"
        self.title_dir.mkdir(parents=True)
        self.video = self.title_dir / "movie.mkv"
        self.subtitle = self.title_dir / "movie.srt"
        self.video.write_bytes(b"video")
        self.subtitle.write_bytes(b"subtitle")
        self.upload_client = FakeUploadClient()
        self.plugins = []

    def tearDown(self):
        for plugin in reversed(self.plugins):
            try:
                plugin.stop_service()
            except Exception:
                pass
        self.temp_dir.cleanup()

    def _config(self, webhook_url: str, **overrides):
        rule = {
            "id": "rule-1",
            "enabled": True,
            "name": "电影规则",
            "storage_id": "openlist-id",
            "media_dir": self.media_root.as_posix(),
            "target_dir": "/Remote/Movies",
            "api_interval": 0,
            "overwrite": "skip",
            "exclude_exts": ".tmp,.part",
            "include_scraping": False,
            "smartstrm_tasks": ["movie_task", "tv_task"],
            "smartstrm_on_skipped": False,
        }
        rule.update(overrides.pop("rule", {}))
        config = {
            "enabled": True,
            "webhook_url": webhook_url,
            "smartstrm_delay": 0,
            "merge_delay": 0,
            "max_retries": 0,
            "retry_interval": 0,
            "rules": [rule],
        }
        config.update(overrides)
        return config

    def _new_plugin(self, config):
        plugin = PLUGIN_MODULE.MediaOpenListBridge()
        plugin._build_upload_client = lambda _storage_id: self.upload_client
        self.plugins.append(plugin)
        plugin.init_plugin(config)
        return plugin

    def _event(self):
        return PLUGIN_MODULE.Event(
            "transfer.complete",
            {
                "transferinfo": {
                    "success": True,
                    "target_item": {"path": self.video.as_posix(), "storage": "local"},
                    "target_diritem": {"path": self.title_dir.as_posix(), "storage": "local"},
                    "file_list_new": [self.video.as_posix()],
                },
                "mediainfo": {"title": "示例电影"},
            },
        )

    @staticmethod
    def _wait(predicate, timeout=8.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if predicate():
                return True
            time.sleep(0.03)
        return False

    def _snapshot(self, plugin):
        with plugin._lock:
            return copy.deepcopy(plugin._state)

    def test_upload_success_triggers_exact_payload_for_each_task_name(self):
        with LocalHttpServer() as (base, server_state):
            url = f"{base}/webhook/tokensecret"
            plugin = self._new_plugin(self._config(url))
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: self._snapshot(plugin)["deliveries"]
                    and all(item["status"] == "notified" for item in self._snapshot(plugin)["deliveries"])
                    and len(MESSAGES) >= 1
                ),
                self._snapshot(plugin),
            )
            snapshot = self._snapshot(plugin)
            self.assertEqual(snapshot["tasks"][0]["status"], "success")
            self.assertEqual(snapshot["tasks"][0]["success_count"], 2)
            self.assertEqual(len(snapshot["deliveries"]), 2)
            self.assertTrue(all(item["attempts"] == 1 for item in snapshot["deliveries"]))
            self.assertEqual(
                server_state.webhooks,
                [
                    {"event": "a_task", "task": {"name": "movie_task"}},
                    {"event": "a_task", "task": {"name": "tv_task"}},
                ],
            )
            self.assertEqual(len(self.upload_client.calls), 2)
            self.assertTrue(all("/Remote/Movies/示例电影 (2026)/" in item[1] for item in self.upload_client.calls))
            self.assertEqual(len(MESSAGES), 1)
            summary = MESSAGES[0]
            self.assertIn("媒体上传成功", summary["title"])
            self.assertIn("示例电影", summary["title"])
            self.assertIn("成功上传 2 个文件。", summary["text"])
            self.assertIn("规则：电影规则", summary["text"])
            self.assertIn("SmartStrm：已排队（movie_task、tv_task）", summary["text"])
            self.assertNotRegex(summary["text"], r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
            self.assertNotIn("点击查看", summary["text"])
            self.assertIsNone(summary.get("link"))

            tasks_response = plugin.api_tasks()
            self.assertTrue(tasks_response.success)
            self.assertEqual(tasks_response.data.total, 1)
            self.assertEqual(tasks_response.data.items[0].status, "success")
            delivery_response = plugin.api_deliveries()
            self.assertEqual(delivery_response.data.total, 2)
            self.assertNotIn("must-not-leak", json.dumps(delivery_response.model_dump()))
            self.assertNotIn("tokensecret", json.dumps(delivery_response.model_dump()))
            self.assertNotIn("tokensecret", "\n".join(LOGS))
            self.assertNotIn("must-not-leak", "\n".join(LOGS))

    def test_failed_upload_does_not_notify_and_manual_retry_does(self):
        with LocalHttpServer() as (base, server_state):
            plugin = self._new_plugin(self._config(f"{base}/webhook/tokensecret"))
            self.upload_client.fail = True
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: self._snapshot(plugin)["tasks"]
                    and self._snapshot(plugin)["tasks"][0]["status"] == "failed"
                ),
                self._snapshot(plugin),
            )
            failed = self._snapshot(plugin)
            self.assertEqual(failed["deliveries"], [])
            self.assertEqual(server_state.webhooks, [])

            self.upload_client.fail = False
            response = plugin.api_retry_task(failed["tasks"][0]["id"])
            self.assertTrue(response.success)
            self.assertTrue(
                self._wait(
                    lambda: any(
                        item["status"] == "notified"
                        for item in self._snapshot(plugin)["deliveries"]
                    )
                    and len(self._snapshot(plugin)["deliveries"]) == 2
                    and all(
                        item["status"] == "notified"
                        for item in self._snapshot(plugin)["deliveries"]
                    )
                    and len(MESSAGES) >= 2
                ),
                self._snapshot(plugin),
            )
            snapshot = self._snapshot(plugin)
            retry_task = next(task for task in snapshot["tasks"] if task["id"] == response.data.id)
            self.assertEqual(retry_task["status"], "success")
            self.assertEqual(retry_task["retry_of"], failed["tasks"][0]["id"])
            self.assertEqual(len(snapshot["deliveries"]), 2)
            self.assertTrue(all(item["upload_task_id"] == retry_task["id"] for item in snapshot["deliveries"]))
            self.assertEqual([item["task"]["name"] for item in server_state.webhooks], ["movie_task", "tv_task"])
            self.assertEqual(len(MESSAGES), 2)
            self.assertIn("媒体上传失败", MESSAGES[0]["title"])
            self.assertIn("媒体上传成功", MESSAGES[1]["title"])

    def test_all_skipped_notifies_only_when_rule_option_enabled(self):
        with LocalHttpServer() as (base, server_state):
            self.upload_client.existing.update(
                {
                    "/Remote/Movies/示例电影 (2026)/movie.mkv",
                    "/Remote/Movies/示例电影 (2026)/movie.srt",
                }
            )
            plugin = self._new_plugin(
                self._config(
                    f"{base}/webhook/tokensecret",
                    rule={"smartstrm_on_skipped": False},
                )
            )
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: self._snapshot(plugin)["tasks"]
                    and self._snapshot(plugin)["tasks"][0]["status"] == "skipped"
                ),
                self._snapshot(plugin),
            )
            self.assertEqual(self._snapshot(plugin)["deliveries"], [])
            self.assertEqual(server_state.webhooks, [])
            self.assertEqual(self.upload_client.calls, [])
            self.assertEqual(len(MESSAGES), 1)
            skipped_summary = MESSAGES[0]
            self.assertEqual(skipped_summary["title"], "媒体上传已跳过：示例电影")
            self.assertIn("2 个文件均已存在，本次无需上传。", skipped_summary["text"])
            self.assertIn("规则：电影规则", skipped_summary["text"])
            self.assertIn("SmartStrm：未触发（任务：movie_task、tv_task）", skipped_summary["text"])
            self.assertNotIn("来源：", skipped_summary["text"])
            self.assertNotIn("结果：", skipped_summary["text"])
            plugin.stop_service()
            self.plugins.remove(plugin)

            STORE.clear()
            plugin = self._new_plugin(
                self._config(
                    f"{base}/webhook/tokensecret",
                    rule={"smartstrm_on_skipped": True},
                )
            )
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: len(self._snapshot(plugin)["deliveries"]) == 2
                    and all(item["status"] == "notified" for item in self._snapshot(plugin)["deliveries"])
                ),
                self._snapshot(plugin),
            )
            self.assertEqual(len(server_state.webhooks), 2)

    def test_reload_marks_interrupted_upload_failed_and_old_endpoint_delivery_cancelled(self):
        with LocalHttpServer() as (base, _server_state):
            old_url = f"{base}/webhook/oldsecret"
            STORE[("MediaOpenListBridge", "state")] = {
                "version": 1,
                "tasks": [
                    {
                        "id": "interrupted",
                        "key": "rule-1::/media/old",
                        "rule_id": "rule-1",
                        "rule_name": "旧任务",
                        "display_name": "旧任务",
                        "source_dir": "/media/old",
                        "target_dir": "/Remote/Movies",
                        "storage_id": "openlist-id",
                        "rule": {"id": "rule-1"},
                        "status": "running",
                        "files": [
                            {
                                "local_path": "/media/old/a.mkv",
                                "remote_path": "/Remote/Movies/old/a.mkv",
                                "is_media": True,
                                "status": "running",
                            }
                        ],
                        "created_at": "old",
                        "updated_at": "old",
                    }
                ],
                "deliveries": [
                    {
                        "id": "pending-old",
                        "upload_task_id": "old",
                        "display_name": "旧电影",
                        "task_name": "movie_task",
                        "status": "pending",
                        "fingerprint": PLUGIN_MODULE.endpoint_fingerprint(old_url),
                        "attempts": 0,
                        "next_attempt_at": time.time(),
                    },
                    {
                        "id": "sending-old",
                        "upload_task_id": "old",
                        "display_name": "旧电影",
                        "task_name": "tv_task",
                        "status": "sending",
                        "fingerprint": PLUGIN_MODULE.endpoint_fingerprint(old_url),
                        "attempts": 1,
                    },
                ],
            }
            config = self._config(f"{base}/webhook/tokensecret")
            config["rules"] = []
            plugin = self._new_plugin(config)
            snapshot = self._snapshot(plugin)
            self.assertEqual(snapshot["tasks"][0]["status"], "failed")
            self.assertIn("中断", snapshot["tasks"][0]["error"])
            self.assertEqual(snapshot["tasks"][0]["files"][0]["status"], "failed")
            delivery_map = {item["id"]: item for item in snapshot["deliveries"]}
            self.assertEqual(delivery_map["pending-old"]["status"], "cancelled")
            self.assertIn("Webhook 地址已变更", delivery_map["pending-old"]["error"])
            self.assertEqual(delivery_map["sending-old"]["status"], "unknown")
            self.assertIn("结果未知", delivery_map["sending-old"]["error"])

    def test_storages_api_returns_only_sanitized_openlist_compatible_instances(self):
        plugin = self._new_plugin(self._config("http://127.0.0.1:1/webhook/secret"))
        STORAGE_HELPER.storages.append(
            SimpleNamespace(id="u115-id", type="u115", name="115", config={"cookie": "secret"})
        )
        response = plugin.api_storages()
        self.assertTrue(response.success)
        self.assertEqual(len(response.data.items), 1)
        item = response.data.items[0]
        self.assertEqual(
            (item.id, item.name, item.type, item.configured, item.auth_mode),
            ("openlist-id", "OpenList A", "openlist", True, "token"),
        )
        dumped = json.dumps(response.model_dump())
        self.assertNotIn("must-not-leak", dumped)
        self.assertNotIn("http://127.0.0.1:1", dumped)

        STORAGE_HELPER.storages[0] = SimpleNamespace(
            id="openlist-id",
            type="alist",
            name="OpenList 账号密码",
            config={"url": "http://127.0.0.1:1", "username": "alice", "password": "password-secret"},
        )
        password_response = plugin.api_storages()
        password_item = password_response.data.items[0]
        self.assertTrue(password_item.configured)
        self.assertEqual(password_item.auth_mode, "password")
        self.assertNotIn("password-secret", json.dumps(password_response.model_dump()))
        password_client = PLUGIN_MODULE.MediaOpenListBridge._build_upload_client(plugin, "openlist-id")
        self.assertTrue(password_client.available())
        self.assertEqual((password_client.username, password_client.password), ("alice", "password-secret"))

        STORAGE_HELPER.storages[0] = SimpleNamespace(
            id="openlist-id",
            type="alist",
            name="OpenList 访客",
            config={"url": "http://127.0.0.1:1"},
        )
        guest_response = plugin.api_storages()
        guest_item = guest_response.data.items[0]
        self.assertTrue(guest_item.configured)
        self.assertEqual(guest_item.auth_mode, "guest")

    def test_transient_notification_failure_retries_with_bound_then_needs_manual_retry(self):
        with LocalHttpServer() as (base, _server_state):
            config = self._config(
                f"{base}/status/500",
                rule={"smartstrm_tasks": ["movie_task"]},
            )
            plugin = self._new_plugin(config)
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: self._snapshot(plugin)["deliveries"]
                    and self._snapshot(plugin)["deliveries"][0]["attempts"] == 1
                    and self._snapshot(plugin)["deliveries"][0]["status"] == "retry_wait"
                ),
                self._snapshot(plugin),
            )
            delivery = self._snapshot(plugin)["deliveries"][0]
            self.assertGreaterEqual(delivery["next_attempt_at"], time.time() + 20)
            self.assertIn("30 秒", delivery["error"])

            for expected_attempts in (2, 3):
                with plugin._cond:
                    live = plugin._state["deliveries"][0]
                    live["next_attempt_at"] = time.time()
                    plugin._cond.notify_all()
                self.assertTrue(
                    self._wait(
                        lambda expected=expected_attempts: self._snapshot(plugin)["deliveries"][0]["attempts"]
                        == expected
                        and (
                            self._snapshot(plugin)["deliveries"][0]["status"] == "failed"
                            if expected == 3
                            else self._snapshot(plugin)["deliveries"][0]["status"] == "retry_wait"
                        )
                    ),
                    self._snapshot(plugin),
                )
            final = self._snapshot(plugin)["deliveries"][0]
            self.assertEqual(final["status"], "failed")
            self.assertEqual(final["http_status"], 500)
            self.assertIn("连续失败 3 次", final["error"])

            # 换成可达地址并重新初始化后，人工确认可以恢复旧失败通知。
            plugin.stop_service()
            recovered = self._new_plugin(
                self._config(
                    f"{base}/webhook/tokensecret",
                    rule={"smartstrm_tasks": ["movie_task"]},
                )
            )
            response = recovered.api_retry_delivery(final["id"])
            self.assertTrue(response.success)
            self.assertTrue(
                self._wait(
                    lambda: self._snapshot(recovered)["deliveries"][0]["status"] == "notified"
                ),
                self._snapshot(recovered),
            )
            after = self._snapshot(recovered)["deliveries"][0]
            self.assertEqual(after["attempts"], 1)
            self.assertEqual(after["manual_retries"], 1)
            self.assertEqual(after["http_status"], 200)

    def test_run_once_scans_enabled_rules_and_resets_switch(self):
        with LocalHttpServer() as (base, _server_state):
            config = self._config(
                f"{base}/webhook/tokensecret",
                rule={"smartstrm_tasks": []},
            )
            config["run_once"] = True
            plugin = self._new_plugin(config)
            self.assertTrue(
                self._wait(
                    lambda: any(
                        task.get("status") == "success"
                        and task.get("display_name", "").startswith("[立即运行]")
                        for task in self._snapshot(plugin)["tasks"]
                    )
                ),
                self._snapshot(plugin),
            )
            snapshot = self._snapshot(plugin)
            run_task = next(
                task
                for task in snapshot["tasks"]
                if task.get("display_name", "").startswith("[立即运行]")
            )
            self.assertEqual(run_task["status"], "success")
            self.assertGreaterEqual(run_task["success_count"], 2)
            saved = STORE.get(("MediaOpenListBridge", "__config__"))
            self.assertIsNotNone(saved)
            self.assertFalse(saved.get("run_once"))

    def test_run_once_uses_upload_index_without_creating_empty_task(self):
        with LocalHttpServer() as (base, _server_state):
            config = self._config(
                f"{base}/webhook/tokensecret",
                rule={"smartstrm_tasks": []},
            )
            plugin = self._new_plugin(config)
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: self._snapshot(plugin)["tasks"]
                    and self._snapshot(plugin)["tasks"][0]["status"] == "success"
                ),
                self._snapshot(plugin),
            )
            self.assertEqual(len(self.upload_client.calls), 2)
            index = STORE.get(("MediaOpenListBridge", "upload_index"))
            self.assertIsInstance(index, dict)
            self.assertEqual(len(index), 2)
            stored = json.dumps(index, ensure_ascii=False)
            self.assertNotIn("must-not-leak", stored)
            self.assertNotIn("127.0.0.1", stored)

            plugin.stop_service()
            self.plugins.remove(plugin)
            MESSAGES.clear()
            LOGS.clear()
            self.upload_client.calls.clear()
            config["run_once"] = True
            reloaded = self._new_plugin(config)
            self.assertTrue(
                self._wait(
                    lambda: any(
                        "立即运行扫描完成" in line
                        and "扫描=2 已有=2 新增=0" in line
                        for line in LOGS
                    ),
                ),
                LOGS,
            )
            snapshot = self._snapshot(reloaded)
            self.assertEqual(len(snapshot["tasks"]), 1)
            self.assertEqual(snapshot["tasks"][0]["status"], "success")
            self.assertEqual(MESSAGES, [])
            self.assertEqual(self.upload_client.calls, [])

    def test_event_scan_uses_upload_index_without_creating_empty_task(self):
        with LocalHttpServer() as (base, _server_state):
            config = self._config(
                f"{base}/webhook/tokensecret",
                rule={"smartstrm_tasks": []},
            )
            plugin = self._new_plugin(config)
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: self._snapshot(plugin)["tasks"]
                    and self._snapshot(plugin)["tasks"][0]["status"] == "success"
                ),
                self._snapshot(plugin),
            )
            plugin.stop_service()
            self.plugins.remove(plugin)
            MESSAGES.clear()
            LOGS.clear()
            self.upload_client.calls.clear()
            reloaded = self._new_plugin(config)
            reloaded.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: any(
                        "整理完成扫描无新增" in line
                        and "扫描=2 已有=2 新增=0" in line
                        for line in LOGS
                    ),
                ),
                LOGS,
            )
            snapshot = self._snapshot(reloaded)
            self.assertEqual(len(snapshot["tasks"]), 1)
            self.assertEqual(snapshot["deliveries"], [])
            self.assertEqual(MESSAGES, [])
            self.assertEqual(self.upload_client.calls, [])

    def test_event_scan_uploads_only_the_new_file(self):
        with LocalHttpServer() as (base, _server_state):
            config = self._config(
                f"{base}/webhook/tokensecret",
                rule={"smartstrm_tasks": []},
            )
            plugin = self._new_plugin(config)
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: self._snapshot(plugin)["tasks"]
                    and self._snapshot(plugin)["tasks"][0]["status"] == "success"
                ),
                self._snapshot(plugin),
            )
            plugin.stop_service()
            self.plugins.remove(plugin)

            new_file = self.title_dir / "extra.mkv"
            new_file.write_bytes(b"new episode")
            MESSAGES.clear()
            LOGS.clear()
            self.upload_client.calls.clear()
            reloaded = self._new_plugin(config)
            reloaded.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: len(self._snapshot(reloaded)["tasks"]) == 2
                    and self._snapshot(reloaded)["tasks"][1]["status"] == "success"
                ),
                self._snapshot(reloaded),
            )
            new_task = self._snapshot(reloaded)["tasks"][1]
            self.assertEqual(new_task["file_count"], 1)
            self.assertEqual(new_task["success_count"], 1)
            self.assertEqual(
                new_task["files"][0]["local_path"],
                new_file.resolve().as_posix(),
            )
            self.assertEqual(
                new_task["files"][0]["remote_path"],
                "/Remote/Movies/示例电影 (2026)/extra.mkv",
            )
            self.assertEqual(len(self.upload_client.calls), 1)
            self.assertEqual(self.upload_client.calls[0][1], "/Remote/Movies/示例电影 (2026)/extra.mkv")

    def test_full_verify_reuploads_missing_and_is_quiet_when_all_exist(self):
        with LocalHttpServer() as (base, _server_state):
            config = self._config(
                f"{base}/webhook/tokensecret",
                rule={"smartstrm_tasks": []},
            )
            plugin = self._new_plugin(config)
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(
                    lambda: self._snapshot(plugin)["tasks"]
                    and self._snapshot(plugin)["tasks"][0]["status"] == "success"
                ),
                self._snapshot(plugin),
            )
            self.assertEqual(len(self.upload_client.calls), 2)

            self.upload_client.existing.clear()
            self.upload_client.calls.clear()
            MESSAGES.clear()
            LOGS.clear()
            response = plugin.api_verify_remote()
            self.assertTrue(response.success)
            self.assertTrue(
                self._wait(
                    lambda: any(
                        task.get("display_name") == "[全量校验] 电影规则"
                        and task.get("status") == "success"
                        for task in self._snapshot(plugin)["tasks"]
                    )
                    and any(
                        "全量校验远端完成" in line and "缺失=2" in line
                        for line in LOGS
                    ),
                ),
                self._snapshot(plugin),
            )
            snapshot = self._snapshot(plugin)
            self.assertEqual(len(snapshot["tasks"]), 2)
            verify_task = next(
                task for task in snapshot["tasks"]
                if task.get("display_name") == "[全量校验] 电影规则"
            )
            self.assertEqual(verify_task["file_count"], 2)
            self.assertEqual(verify_task["success_count"], 2)
            self.assertEqual(len(self.upload_client.calls), 2)
            self.assertEqual(len(MESSAGES), 1)
            self.assertIn("全量校验", MESSAGES[0]["title"])
            self.assertEqual(len(STORE[("MediaOpenListBridge", "upload_index")]), 2)

            MESSAGES.clear()
            LOGS.clear()
            self.upload_client.calls.clear()
            response = plugin.api_verify_remote()
            self.assertTrue(response.success)
            self.assertTrue(
                self._wait(
                    lambda: not plugin._verify_running
                    and any(
                        "全量校验远端完成" in line and "缺失=0" in line
                        for line in LOGS
                    ),
                ),
                LOGS,
            )
            self.assertEqual(len(self._snapshot(plugin)["tasks"]), 2)
            self.assertEqual(MESSAGES, [])
            self.assertEqual(self.upload_client.calls, [])

    def test_smartstrm_notification_waits_configured_delay(self):
        with LocalHttpServer() as (base, server_state):
            config = self._config(
                f"{base}/webhook/tokensecret",
                rule={"smartstrm_tasks": ["movie_task"]},
            )
            config.pop("smartstrm_delay", None)
            plugin = self._new_plugin(config)
            plugin.on_transfer_complete(self._event())
            self.assertTrue(
                self._wait(lambda: len(self._snapshot(plugin)["deliveries"]) == 1),
                self._snapshot(plugin),
            )
            delivery = self._snapshot(plugin)["deliveries"][0]
            self.assertEqual(delivery["status"], "pending")
            self.assertGreaterEqual(delivery["next_attempt_at"], time.time() + 8)
            self.assertLessEqual(delivery["next_attempt_at"], time.time() + 12)
            self.assertEqual(server_state.webhooks, [])


if __name__ == "__main__":
    unittest.main()
