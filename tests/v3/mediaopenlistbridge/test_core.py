from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ._support import import_pure


core = import_pure("core")
transfer = import_pure("transfer")
smartstrm = import_pure("smartstrm")


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.media_root = self.root / "Movies"
        self.title_dir = self.media_root / "示例电影 (2026)"
        season_dir = self.title_dir / "Season 1"
        season_dir.mkdir(parents=True)
        self.video = season_dir / "episode.mkv"
        self.subtitle = season_dir / "episode.srt"
        self.poster = season_dir / "poster.jpg"
        self.note = season_dir / "note.txt"
        self.partial = season_dir / "episode.mkv.tmp"
        for path in (self.video, self.subtitle, self.poster, self.note, self.partial):
            path.write_bytes(b"data")
        self.rule = core.normalize_rule(
            {
                "id": "rule-1",
                "enabled": True,
                "name": "电影",
                "storage_id": "storage-openlist-id",
                "media_dir": self.media_root.as_posix(),
                "target_dir": "/Remote/Movies",
                "exclude_exts": "tmp, part",
                "include_scraping": True,
                "smartstrm_tasks": "movie,动画;movie, ,new",
                "smartstrm_on_skipped": False,
            }
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_normalize_rule_and_task_names(self):
        self.assertEqual(self.rule["storage_id"], "storage-openlist-id")
        self.assertEqual(self.rule["target_dir"], "/Remote/Movies")
        self.assertEqual(self.rule["smartstrm_tasks"], ["movie", "动画", "new"])
        self.assertEqual(
            core.normalize_task_names(["任务,带逗号", "任务,带逗号", "另一个"]),
            ["任务,带逗号", "另一个"],
        )
        self.assertEqual(core.normalize_remote_dir("Remote\\TV/../Movies"), "/Remote/Movies")
        self.assertEqual(core.normalize_overwrite("RENAME"), "rename")
        self.assertEqual(core.normalize_overwrite("unknown"), "skip")
        self.assertEqual(core.parse_exts(".TMP，part; .nfo"), {".tmp", ".part", ".nfo"})
        self.assertEqual(core.normalize_local_dir("relative/path"), "")
        self.assertEqual(core.normalize_local_dir(""), "")

    def test_load_rules_ignores_invalid_paths_and_duplicate_ids(self):
        rules = core.load_rules(
            {
                "rules": [
                    self.rule,
                    {"id": "rule-1", "name": "副本", "media_dir": self.media_root.as_posix(), "target_dir": "/Other"},
                    {"media_dir": "relative", "target_dir": "/x"},
                    "not-a-rule",
                ]
            }
        )
        self.assertEqual(len(rules), 2)
        self.assertEqual(rules[1]["id"], "rule-1-1")

    def test_match_rule_requires_storage_instance_and_matches_children_only(self):
        self.assertEqual(core.match_rule(self.video, [self.rule])["id"], "rule-1")
        without_storage = dict(self.rule, storage_id="")
        self.assertIsNone(core.match_rule(self.video, [without_storage]))
        self.assertIsNone(core.match_rule(self.root / "outside.mkv", [self.rule]))

    def test_collect_upload_items_preserves_relative_paths_and_filters(self):
        items = core.collect_upload_items(self.title_dir, self.rule)
        relative_paths = sorted(item["remote_path"] for item in items)
        self.assertEqual(
            relative_paths,
            [
                "/Remote/Movies/示例电影 (2026)/Season 1/episode.mkv",
                "/Remote/Movies/示例电影 (2026)/Season 1/episode.srt",
                "/Remote/Movies/示例电影 (2026)/Season 1/poster.jpg",
            ],
        )
        media = next(item for item in items if item["local_path"].endswith("episode.mkv"))
        self.assertTrue(media["is_media"])
        self.assertEqual(media["size"], 4)
        self.assertEqual(media["mtime_ns"], self.video.stat().st_mtime_ns)

        no_scraping = dict(self.rule, include_scraping=False)
        without_poster = core.collect_upload_items(self.title_dir, no_scraping)
        self.assertFalse(any(item["local_path"].endswith("poster.jpg") for item in without_poster))

        excluded = core.collect_upload_items(
            self.title_dir,
            self.rule,
            exclude_local_paths=[self.video.resolve().as_posix()],
        )
        self.assertFalse(any(item["local_path"].endswith("episode.mkv") for item in excluded))

    def test_collect_upload_items_ignores_files_outside_media_dir(self):
        outside = self.root / "elsewhere.mkv"
        outside.write_bytes(b"x")
        self.assertEqual(core.collect_upload_items(outside, self.rule), [])

    def _task(self, rows, on_skipped=False):
        task = core.new_task(
            rule=self.rule,
            source_dir=self.title_dir.as_posix(),
            display_name="示例电影",
            files=rows,
        )
        task["rule"]["smartstrm_on_skipped"] = on_skipped
        return task

    def test_notify_eligibility(self):
        success = {"local_path": "/a.mkv", "remote_path": "/a.mkv", "is_media": True, "status": "success"}
        skipped = {"local_path": "/b.mkv", "remote_path": "/b.mkv", "is_media": True, "status": "skipped"}
        failed = {"local_path": "/c.mkv", "remote_path": "/c.mkv", "is_media": True, "status": "failed"}
        subtitle = {"local_path": "/a.srt", "remote_path": "/a.srt", "is_media": False, "status": "success"}

        task = self._task([success, skipped, subtitle])
        task["status"] = "success"
        self.assertTrue(core.should_notify_smartstrm(task))

        task = self._task([success, failed])
        task["status"] = "failed"
        self.assertFalse(core.should_notify_smartstrm(task))

        task = self._task([skipped])
        task["status"] = "skipped"
        self.assertFalse(core.should_notify_smartstrm(task))
        task["rule"]["smartstrm_on_skipped"] = True
        self.assertTrue(core.should_notify_smartstrm(task))

        task = self._task([subtitle])
        task["status"] = "success"
        self.assertFalse(core.should_notify_smartstrm(task))

        task = self._task([subtitle, skipped], on_skipped=True)
        task["status"] = "success"
        self.assertTrue(core.should_notify_smartstrm(task))

    def test_task_counts(self):
        task = self._task(
            [
                {"local_path": "/a", "is_media": True, "status": "success"},
                {"local_path": "/b", "is_media": True, "status": "skipped"},
                {"local_path": "/c", "is_media": True, "status": "failed"},
            ]
        )
        core.refresh_task_counts(task)
        self.assertEqual(task["file_count"], 3)
        self.assertEqual(task["success_count"], 1)
        self.assertEqual(task["skipped_count"], 1)
        self.assertEqual(task["failed_count"], 1)


class TransferTests(unittest.TestCase):
    def test_extract_v3_transfer_targets_and_prune_ancestor(self):
        payload = {
            "transferinfo": {
                "success": True,
                "overwrite_skipped": False,
                "target_item": {"path": "/media/tv/Show/Season 1/ep1.mkv", "storage": "local"},
                "target_diritem": {"path": "/media/tv/Show", "storage": "local"},
                "file_list_new": ["/media/tv/Show/Season 1/ep1.mkv"],
            },
            "mediainfo": {"title": "Show"},
        }
        targets = transfer.extract_transfer_targets(payload)
        self.assertEqual(targets.paths, ("/media/tv/Show/Season 1/ep1.mkv",))
        self.assertEqual(targets.title, "Show")

    def test_extract_ignores_failed_or_skipped_transfer(self):
        base = {"transferinfo": {"target_item": {"path": "/media/movie/a.mkv"}}}
        failed = {"transferinfo": {**base["transferinfo"], "success": False}}
        skipped = {"transferinfo": {**base["transferinfo"], "overwrite_skipped": True}}
        self.assertEqual(transfer.extract_transfer_targets(failed).paths, ())
        self.assertEqual(transfer.extract_transfer_targets(skipped).paths, ())

    def test_extract_ignores_remote_target(self):
        payload = {
            "transferinfo": {
                "target_item": {"path": "/media/movie/a.mkv", "storage": "remote-account"},
                "file_list_new": ["/media/movie/a.mkv"],
            }
        }
        self.assertEqual(transfer.extract_transfer_targets(payload).paths, ())

    def test_extract_supports_attribute_models_and_target_directory(self):
        from types import SimpleNamespace

        payload = SimpleNamespace(
            transferinfo=SimpleNamespace(
                success=True,
                target_item=None,
                target_diritem=SimpleNamespace(path="/media/movies/Film", storage="local"),
                file_list_new=[],
            ),
            mediainfo=SimpleNamespace(title="影片"),
            meta=None,
        )
        targets = transfer.extract_transfer_targets(payload)
        self.assertEqual(targets.paths, ("/media/movies/Film",))
        self.assertEqual(targets.title, "影片")

    def test_derive_display_name(self):
        self.assertEqual(transfer.derive_display_name("/media/movies/Some Movie", "/media/movies"), "Some Movie")
        self.assertEqual(
            transfer.derive_display_name("/media/tv/Show/Season 1", "/media/tv"),
            "Show",
        )
        self.assertEqual(
            transfer.derive_display_name("/media/movies/Raw Name", "/media/movies", "影片"),
            "影片",
        )


class SmartStrmContractTests(unittest.TestCase):
    def test_payload_only_contains_documented_task_name_fields(self):
        self.assertEqual(
            smartstrm.build_payload("movie_task"),
            {"event": "a_task", "task": {"name": "movie_task"}},
        )

    def test_transport_error_decisions(self):
        from mediaopenlistbridge_under_test.transport import TransportError

        retry = TransportError("HTTP 500", status_code=500, retryable=True)
        first = smartstrm.decide_after_error(retry, 1)
        self.assertEqual((first.status, first.next_delay), ("retry_wait", 30))
        second = smartstrm.decide_after_error(retry, 2)
        self.assertEqual((second.status, second.next_delay), ("retry_wait", 120))
        final = smartstrm.decide_after_error(retry, 3)
        self.assertEqual(final.status, "failed")
        self.assertIsNone(final.next_delay)

        permanent = TransportError("HTTP 404", status_code=404)
        self.assertEqual(smartstrm.decide_after_error(permanent, 1).status, "failed")
        unknown = TransportError("timeout", outcome_unknown=True)
        decision = smartstrm.decide_after_error(unknown, 1)
        self.assertEqual(decision.status, "unknown")
        self.assertIsNone(decision.next_delay)


class UploadIndexTests(unittest.TestCase):
    def _rule(self, **overrides):
        rule = {
            "id": "rule-1",
            "storage_id": "storage-1",
            "target_dir": "/Remote/Movies",
            "overwrite": "skip",
        }
        rule.update(overrides)
        return rule

    def _item(self, **overrides):
        item = {
            "local_path": "/media/movie.mkv",
            "remote_path": "/Remote/Movies/movie.mkv",
            "size": 123,
            "mtime_ns": 456789,
            "is_media": True,
        }
        item.update(overrides)
        return item

    def _record(self, rule=None, scope="scope-1"):
        rule = rule or self._rule()
        return {
            "rule_id": rule["id"],
            "storage_id": rule["storage_id"],
            "scope": scope,
            "local_path": "/media/movie.mkv",
            "target_dir": rule["target_dir"],
            "overwrite": rule["overwrite"],
            "remote_path": "/Remote/Movies/movie.mkv",
            "size": 123,
            "mtime_ns": 456789,
        }

    def test_index_match_requires_same_scope_rule_target_mode_and_fingerprint(self):
        self.assertTrue(
            core.upload_index_matches(
                self._record(), rule=self._rule(), scope="scope-1", item=self._item()
            )
        )
        self.assertFalse(
            core.upload_index_matches(
                self._record(), rule=self._rule(), scope="scope-2", item=self._item()
            )
        )
        self.assertFalse(
            core.upload_index_matches(
                self._record(), rule=self._rule(), scope="", item=self._item()
            )
        )
        self.assertFalse(
            core.upload_index_matches(
                self._record(), rule=self._rule(), scope="scope-1", item=self._item(size=124)
            )
        )
        self.assertFalse(
            core.upload_index_matches(
                self._record(),
                rule=self._rule(),
                scope="scope-1",
                item=self._item(mtime_ns=456790),
            )
        )
        self.assertFalse(
            core.upload_index_matches(
                self._record(),
                rule=self._rule(target_dir="/Remote/TV"),
                scope="scope-1",
                item=self._item(),
            )
        )
        self.assertFalse(
            core.upload_index_matches(
                self._record(),
                rule=self._rule(overwrite="overwrite"),
                scope="scope-1",
                item=self._item(),
            )
        )
        self.assertFalse(
            core.upload_index_matches(
                self._record(),
                rule=self._rule(storage_id="storage-2"),
                scope="scope-1",
                item=self._item(),
            )
        )
        self.assertFalse(
            core.upload_index_matches(
                self._record(),
                rule=self._rule(),
                scope="scope-1",
                item=self._item(mtime_ns=0),
            )
        )

    def test_index_key_is_stable_and_distinguishes_identity_fields(self):
        first = core.upload_index_key("rule-1", "storage-1", "/media/movie.mkv")
        self.assertEqual(
            first,
            core.upload_index_key("rule-1", "storage-1", "/media/movie.mkv"),
        )
        self.assertNotEqual(
            first,
            core.upload_index_key("rule-2", "storage-1", "/media/movie.mkv"),
        )
        self.assertNotEqual(
            first,
            core.upload_index_key("rule-1", "storage-2", "/media/movie.mkv"),
        )
        self.assertNotEqual(
            first,
            core.upload_index_key("rule-1", "storage-1", "/media/other.mkv"),
        )
        self.assertIsInstance(core.upload_index_key("a", "b", "c"), str)


class UploadSummaryTests(unittest.TestCase):
    def _task(self, **overrides):
        task = {
            "status": "skipped",
            "rule_name": "蜗居",
            "display_name": "[立即运行] 蜗居",
            "source_dir": "/vol2/1000/HHD2/links/电视剧/蜗居 (2009)",
            "target_dir": "/云盘/移动云盘139/video/电视剧/蜗居 (2009)",
            "finished_at": "2026-12-19T11:20:28+08:00",
            "updated_at": "2026-12-19T11:20:28+08:00",
            "file_count": 71,
            "success_count": 0,
            "skipped_count": 71,
            "failed_count": 0,
            "cancelled_count": 0,
            "error": "",
            "files": [],
            "rule": {
                "smartstrm_tasks": ["移动云盘139"],
                "smartstrm_on_skipped": False,
            },
        }
        task.update(overrides)
        if "files" not in overrides:
            task["files"] = [
                {"is_media": True, "status": status_name}
                for status_name, count_key in (
                    ("success", "success_count"),
                    ("skipped", "skipped_count"),
                    ("failed", "failed_count"),
                    ("cancelled", "cancelled_count"),
                )
                for _ in range(task.get(count_key, 0))
            ]
        return task

    def test_all_skipped_summary_is_concise_and_has_normal_time(self):
        title, text = core.build_task_summary(self._task())
        self.assertEqual(title, "媒体上传已跳过：蜗居（立即运行）")
        self.assertIn("71 个文件均已存在，本次无需上传。", text)
        self.assertNotIn("规则：", text)
        self.assertNotIn("来源：", text)
        self.assertNotIn("结果：", text)
        self.assertIn("OpenList 目标：/云盘/移动云盘139/video/电视剧/蜗居 (2009)", text)
        self.assertIn("SmartStrm：未触发（任务：移动云盘139）", text)
        self.assertRegex(text, r"时间：\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
        self.assertNotIn("T11:20:28", text)
        self.assertNotIn("+08:00", text)

    def test_success_summary_highlights_result_and_queued_tasks(self):
        task = self._task(
            status="success",
            rule_name="电影规则",
            display_name="示例电影",
            file_count=3,
            success_count=2,
            skipped_count=1,
            files=[
                {"is_media": True, "status": "success"},
                {"is_media": True, "status": "success"},
                {"is_media": False, "status": "skipped"},
            ],
            rule={"smartstrm_tasks": ["movie_task", "tv_task"], "smartstrm_on_skipped": False},
        )
        title, text = core.build_task_summary(task)
        self.assertEqual(title, "媒体上传成功：示例电影")
        self.assertTrue(text.startswith("成功上传 2 个文件（跳过 1 个已存在文件）。\n\n"))
        self.assertIn("规则：电影规则", text)
        self.assertIn("SmartStrm：已排队（movie_task、tv_task）", text)

    def test_failed_summary_includes_error_and_truncates_long_text(self):
        task = self._task(
            status="failed",
            rule_name="电影规则",
            display_name="示例电影",
            file_count=5,
            success_count=2,
            skipped_count=1,
            failed_count=2,
            error="上传失败：" + "x" * 300,
            rule={"smartstrm_tasks": [], "smartstrm_on_skipped": False},
        )
        title, text = core.build_task_summary(task)
        self.assertEqual(title, "媒体上传失败：示例电影")
        self.assertTrue(
            text.startswith("上传失败 2 个文件（成功 2 个，跳过 1 个已存在文件）。\n\n")
        )
        self.assertIn("错误：上传失败：" + "x" * 100, text)
        self.assertIn("…", text)
        self.assertNotIn("SmartStrm：", text)
        self.assertNotIn("x" * 250, text)

    def test_format_display_time_handles_iso_and_empty_values(self):
        stamp = "2026-12-19T11:20:28+08:00"
        from datetime import datetime

        expected = datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        self.assertEqual(core.format_display_time(stamp), expected)
        self.assertEqual(core.format_display_time(""), "-")
        self.assertEqual(core.format_display_time(None), "-")
        self.assertEqual(core.format_display_time("not-a-time"), "not-a-time")

    def test_full_verify_display_tag_uses_clean_title_suffix(self):
        task = self._task(
            status="success",
            rule_name="蜗居",
            display_name="[全量校验] 蜗居",
            files=[{"is_media": True, "status": "success"}],
            success_count=1,
            skipped_count=0,
            file_count=1,
        )
        title, _text = core.build_task_summary(task)
        self.assertEqual(title, "媒体上传成功：蜗居（全量校验）")


if __name__ == "__main__":
    unittest.main()
