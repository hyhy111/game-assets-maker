"""Tests for platform layer split adapter and platform_process_frame (task 6.2)."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image

from backend.api.frame_visibility import set_frame_hidden
from backend.api.project_api import ProjectAPI
from backend.platform.client import PlatformError
from backend.platform.layer_split import (
    PlatformLayerSplitError,
    platform_process_frame,
    platform_split_frame,
)
from backend.seedream.project_layers import LayerProjectStore, _active_batches, _batch_lock

PNG_PRICE_QUOTE = 47  # 故意取非 90/60 的价格，证明计费完全来自服务端 quote


def _project_store(tmp_path, count: int = 1, project_name: str = "proj"):
    """Frames must live in <project>/output/01_frames and match source_frames() per store.begin."""
    project = tmp_path / project_name
    frames_dir = project / "output" / "01_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for index in range(1, count + 1):
        path = frames_dir / f"frame_{index:03d}.png"
        frames.append(_make_source_frame(path))
    return LayerProjectStore(project), frames


def _rgba_png(color=(0, 0, 0, 0), size=(64, 64)) -> bytes:
    img = Image.new("RGBA", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _layer_png_bytes(kind: str) -> bytes:
    if kind == "fg":
        # 半透明人物块（中间实心、四周透明），满足 restore_layers 的 RGBA 非全透明/非全不透明校验
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        for x in range(16, 48):
            for y in range(16, 48):
                img.putpixel((x, y), (30, 180, 90, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    return _rgba_png((40, 80, 160, 255))


def _make_source_frame(path: Path) -> Path:
    Image.new("RGB", (128, 128), (40, 80, 160)).save(path, format="PNG")
    return path


class FakeDownloader:
    def __init__(self, mapping: dict[str, bytes] | None = None):
        self.mapping = mapping or {}
        self.downloaded: list[str] = []

    def download(self, url: str) -> bytes:
        self.downloaded.append(url)
        if url in self.mapping:
            return self.mapping[url]
        return _layer_png_bytes("fg" if "fg" in url else "base")


class FakePlatformClient:
    def __init__(self, script: list):
        self.script = list(script)
        self.split_calls: list[dict] = []
        self.uploaded: list[Path] = []

    def upload_asset(self, path: Path) -> dict:
        self.uploaded.append(Path(path))
        return {"assetId": "asset-7788"}

    def split_layer(self, payload: dict) -> dict:
        self.split_calls.append(dict(payload))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _ok_response(quote: int = PNG_PRICE_QUOTE) -> dict:
    return {
        "jobId": "555001",
        "status": "SUCCEEDED",
        "quote": quote,
        "error": None,
        "layers": [
            {
                "url": "https://cdn.test/fg.png",
                "size": "64x64",
                "zIndex": 1,
                "boundingBox": {"normalized": [250, 250, 750, 750]},
            },
            {
                "url": "https://cdn.test/bg.png",
                "size": "64x64",
                "zIndex": 0,
            },
        ],
    }


def test_platform_split_frame_success_saves_summary_and_sorts_z_index(tmp_path):
    frame = _make_source_frame(tmp_path / "frame.png")
    out_dir = tmp_path / "out"
    client = FakePlatformClient([_ok_response()])
    downloader = FakeDownloader()

    result = platform_split_frame(
        client,
        frame,
        model="doubao-test-5-5",
        size="1K",
        prompt="拆分人物",
        out_dir=out_dir,
        idem_key="fixed-idem-1",
        download_transport=downloader,
        sleep=lambda _: None,
    )

    assert [row["z_index"] for row in result["summary"]["layers"]] == [0, 1]
    assert (out_dir / "layer-00.png").is_file()
    assert (out_dir / "layer-01.png").is_file()
    summary_json = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary_json["layers"][0]["z_index"] == 0
    assert summary_json["layers"][1]["bounding_box"] == {"normalized": [250, 250, 750, 750]}
    assert client.split_calls == [
        {
            "idemKey": "fixed-idem-1",
            "model": "doubao-test-5-5",
            "size": "1K",
            "prompt": "拆分人物",
            "image": "asset-7788",
        }
    ]
    assert result["quote"] == PNG_PRICE_QUOTE


def test_platform_process_frame_real_restore_foreground_and_quote_billing(tmp_path):
    store, [frame] = _project_store(tmp_path)
    batch = store.begin([str(frame)], "拆出干净底图与人物")
    client = FakePlatformClient([_ok_response(quote=73)])

    out = platform_process_frame(
        store,
        batch["batch_id"],
        frame,
        client,
        model="doubao-test-5-5",
        size="1K",
        download_transport=FakeDownloader(),
        sleep=lambda _: None,
    )

    # settled_credits 必须等于服务端 quote，而不是像素公式（64x64 像素公式算出来是 90）
    assert out["billing"] == {"source": "platform", "settled_credits": 73, "charged_credits": 73}
    assert (tmp_path / "proj" / "output" / "02_layers" / ".staging" / batch["batch_id"] / "frame_001.png").is_file()
    restored_dir = store.staging / batch["batch_id"] / "layers" / "frame_001"
    report = json.loads((restored_dir / "report.json").read_text(encoding="utf-8"))
    assert report["size"] == [128, 128]
    fg = Image.open(store.staging / batch["batch_id"] / "frame_001.png")
    assert fg.size == (128, 128)
    assert fg.mode == "RGBA"
    # 中间区域被前景覆盖、四角保留透明，证明真实 restore_layers 生效
    assert fg.getpixel((64, 64))[3] > 0
    assert fg.getpixel((2, 2))[3] == 0
    manifest = json.loads((store.batches / batch["batch_id"] / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["completed_frames"] == ["frame_001.png"]
    assert manifest["pending_request"] is None
    assert UUID(manifest["batch_uuid"]).version == 4
    assert manifest["batch_uuid"] == batch["batch_uuid"]
    expected_key = "gam-" + hashlib.sha256(f"{batch['batch_uuid']}:frame_001.png".encode()).hexdigest()[:32]
    assert client.split_calls[0]["idemKey"] == expected_key

    published = store.publish(batch["batch_id"])
    assert published["status"] == "complete"


def test_same_frame_name_in_different_batches_and_projects_has_distinct_keys(tmp_path):
    client = FakePlatformClient([_ok_response() for _ in range(3)])
    ids = []
    for project in ("Mira/Idle", "Mira/Run", "Mira/Idle"):
        store, [frame] = _project_store(tmp_path, project_name=project)
        batch = store.begin([str(frame)], "p")
        ids.append(batch["batch_id"])
        platform_process_frame(
            store, batch["batch_id"], frame, client, model="m", size="1K", download_transport=FakeDownloader()
        )
    assert ids == ["batch-001", "batch-001", "batch-002"]
    assert len({call["idemKey"] for call in client.split_calls}) == 3


def test_flat_legacy_project_can_start_cloud_batch_without_changing_project_metadata(tmp_path):
    store, [frame] = _project_store(tmp_path, project_name="旧动画 Idle")
    params = store.project / "cache" / "global_params.json"
    params.parent.mkdir()
    original = json.dumps({"project_name": store.project.name, "frame_interval": 2}).encode()
    params.write_bytes(original)
    projects = ProjectAPI(tmp_path)
    [project] = projects.get_projects()
    assert project["legacy"] is True
    opened = LayerProjectStore(project["path"])
    batch = opened.begin([str(frame)], "p")
    assert batch["batch_id"] == "batch-001"
    assert UUID(batch["batch_uuid"]).version == 4
    assert params.read_bytes() == original
    assert projects.get_project(project["id"])["frame_interval"] == 2


def test_legacy_batch_gets_stable_uuid_only_on_safe_cloud_resume(tmp_path):
    store, frames = _project_store(tmp_path, count=2)
    batch_id = store.begin(list(map(str, frames)), "p")["batch_id"]
    client = FakePlatformClient([_ok_response(), PlatformError(400, "INVALID_PARAM", "bad size"), _ok_response()])
    platform_process_frame(
        store, batch_id, frames[0], client, model="m", size="1K", download_transport=FakeDownloader()
    )
    path = store.batches / batch_id / "manifest.json"
    legacy = json.loads(path.read_text(encoding="utf-8"))
    legacy.pop("batch_uuid", None)
    path.write_text(json.dumps(legacy), encoding="utf-8")

    assert store.list_results()["pending_batches"][0]["remaining"] == [frames[1].name]
    assert json.loads(path.read_text(encoding="utf-8")) == legacy
    with pytest.raises(PlatformError):
        platform_process_frame(store, batch_id, frames[1], client, model="m", size="1K", resume=True)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert UUID(saved["batch_uuid"]).version == 4
    assert saved["completed_frames"] == [frames[0].name]

    reopened = LayerProjectStore(store.project)
    platform_process_frame(
        reopened, batch_id, frames[1], client, model="m", size="1K", resume=True, download_transport=FakeDownloader()
    )
    assert client.split_calls[1]["idemKey"] == client.split_calls[2]["idemKey"]
    assert client.uploaded == [frames[0], frames[1], frames[1]]
    assert reopened.publish(batch_id)["status"] == "complete"


@pytest.mark.parametrize("has_pending_request", [True, False])
def test_unknown_legacy_submission_is_not_rekeyed_or_resubmitted(tmp_path, has_pending_request):
    store, [frame] = _project_store(tmp_path)
    batch_id = store.begin([str(frame)], "p")["batch_id"]
    path = store.batches / batch_id / "manifest.json"
    legacy = json.loads(path.read_text(encoding="utf-8"))
    legacy.pop("batch_uuid", None)
    if has_pending_request:
        legacy["pending_request"] = frame.name
    else:
        del legacy["pending_request"]
    path.write_text(json.dumps(legacy), encoding="utf-8")
    client = FakePlatformClient([])
    with pytest.raises(ValueError, match="Previous submission outcome unknown"):
        platform_process_frame(store, batch_id, frame, client, model="m", size="1K", resume=True)
    assert client.uploaded == []
    assert json.loads(path.read_text(encoding="utf-8")) == legacy


def test_platform_cutout_uploads_only_visible_frames_without_renumbering(tmp_path):
    store, frames = _project_store(tmp_path, count=3)
    set_frame_hidden(store.project, frames[1].name, True)
    visible = [frames[0], frames[2]]
    batch = store.begin(list(map(str, visible)), "cutout")
    client = FakePlatformClient([_ok_response(), _ok_response()])
    for path in visible:
        platform_process_frame(
            store, batch["batch_id"], path, client, model="m", size="1K", download_transport=FakeDownloader()
        )
    result = store.publish(batch["batch_id"])
    assert result["frames"] == [p.name for p in visible]
    assert client.uploaded == visible
    assert len(client.split_calls) == 2
    assert client.split_calls[0]["idemKey"] != client.split_calls[1]["idemKey"]


def test_retry_uploads_one_visible_original_with_a_new_key_and_checks_the_selected_version(tmp_path):
    store, frames = _project_store(tmp_path, count=3)
    set_frame_hidden(store.project, frames[0].name, True)
    client = FakePlatformClient([_ok_response() for _ in range(3)])

    def process(batch, frame):
        return platform_process_frame(
            store, batch["batch_id"], frame, client, model="m", size="1K", download_transport=FakeDownloader()
        )

    original = store.begin(list(map(str, frames[1:])), "cutout")
    for frame in frames[1:]:
        process(original, frame)
    base = store.publish(original["batch_id"])
    target = frames[2]
    first = store.begin([str(target)], "retry", base_result_id=base["result_id"])
    other = store.begin([str(frames[1])], "retry", base_result_id=base["result_id"])
    assert process(first, target)["billing"]["charged_credits"] == PNG_PRICE_QUOTE
    updated = store.publish(first["batch_id"])
    assert updated["frames"] == base["frames"]
    assert updated["skipped_frames"] == [frames[0].name]
    assert updated["source_matches"]
    with pytest.raises(ValueError, match="selected cutout"):
        process(other, frames[1])
    assert client.uploaded == [*frames[1:], target]
    assert client.split_calls[-1]["idemKey"] != client.split_calls[-2]["idemKey"]
    assert client.split_calls[-1]["prompt"] == "cutout"


def test_failed_split_leaves_no_frame_raw_and_cleans_temp(tmp_path):
    store, [frame] = _project_store(tmp_path)
    batch = store.begin([str(frame)], "p")
    client = FakePlatformClient(
        [
            {
                "jobId": "1",
                "status": "FAILED",
                "quote": 0,
                "layers": [],
                "error": {"message": "上游参数拒绝（已全额退还）"},
            }
        ]
    )

    with pytest.raises(PlatformLayerSplitError, match="已全额退还"):
        platform_process_frame(store, batch["batch_id"], frame, client, model="m", size="1K", sleep=lambda _: None)

    batch_dir = store.batches / batch["batch_id"]
    assert not (batch_dir / "frame_001").exists(), "失败不得留下半成品 frame_raw"
    assert list(batch_dir.glob(".*-split-*")) == [], "临时目录也必须清理干净"
    manifest = json.loads((batch_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["completed_frames"] == []
    assert manifest["pending_request"] is None, "服务端明确 FAILED（已退款）应清除 pending_request 允许重试"


def test_timeout_retries_reuse_same_idem_key_and_replay_after_submitting(tmp_path):
    frame = _make_source_frame(tmp_path / "frame.png")
    client = FakePlatformClient(
        [
            TimeoutError("read timed out"),
            {"jobId": "7", "status": "SUBMITTING", "quote": 60, "layers": []},
            _ok_response(quote=61),
        ]
    )
    out_dir = tmp_path / "out"

    result = platform_split_frame(
        client,
        frame,
        model="m",
        size="1.5K",
        prompt="p",
        out_dir=out_dir,
        download_transport=FakeDownloader(),
        max_attempts=4,
        sleep=lambda _: None,
    )

    assert len(client.split_calls) == 3
    keys = {c["idemKey"] for c in client.split_calls}
    assert len(keys) == 1, "超时/SUBMITTING 重试必须复用同一个 idemKey"
    assert result["quote"] == 61
    # 上传素材只做一次，不为重试重复上传
    assert len(client.uploaded) == 1


def test_all_attempts_timeout_message_does_not_claim_refunded(tmp_path):
    frame = _make_source_frame(tmp_path / "frame.png")
    client = FakePlatformClient([TimeoutError("t1"), TimeoutError("t2"), TimeoutError("t3")])

    with pytest.raises(PlatformLayerSplitError) as info:
        platform_split_frame(
            client,
            frame,
            model="m",
            size="1K",
            prompt="p",
            out_dir=tmp_path / "out",
            download_transport=FakeDownloader(),
            max_attempts=3,
            sleep=lambda _: None,
        )
    assert "不等于平台已退款" in str(info.value)
    assert not (tmp_path / "out" / "summary.json").exists()


def test_succeeded_with_empty_layers_reports_expired_or_empty_and_charge_state(tmp_path):
    frame = _make_source_frame(tmp_path / "frame.png")
    client = FakePlatformClient([{"jobId": "9", "status": "SUCCEEDED", "quote": 50, "layers": [], "error": None}])

    with pytest.raises(PlatformLayerSplitError) as info:
        platform_split_frame(
            client,
            frame,
            model="m",
            size="1K",
            prompt="p",
            out_dir=tmp_path / "out",
            download_transport=FakeDownloader(),
        )
    msg = str(info.value)
    assert "为空或已过期" in msg
    assert "计费状态" in msg


def test_platform_process_frame_preserves_existing_validation(tmp_path):
    store, [frame] = _project_store(tmp_path)
    batch = store.begin([str(frame)], "p")
    client = FakePlatformClient([])

    # 不属于批次的帧（也不属于 output/01_frames）
    other = _make_source_frame(tmp_path / "other.png")
    with pytest.raises(ValueError):
        platform_process_frame(store, batch["batch_id"], other, client, model="m", size="1K")
    assert client.split_calls == []


def test_platform_process_frame_duplicate_and_sha_mismatch_rejected(tmp_path):
    store, [frame1, frame2] = _project_store(tmp_path, count=2)
    batch = store.begin([str(frame1), str(frame2)], "p")
    client = FakePlatformClient([_ok_response()])

    platform_process_frame(
        store,
        batch["batch_id"],
        frame1,
        client,
        model="m",
        size="1K",
        download_transport=FakeDownloader(),
        sleep=lambda _: None,
    )
    with pytest.raises(ValueError):
        platform_process_frame(
            store,
            batch["batch_id"],
            frame1,
            client,
            model="m",
            size="1K",
            download_transport=FakeDownloader(),
            sleep=lambda _: None,
        )

    # 内容被改动（对批次内下一张未完成帧做哈希校验）
    Image.new("RGB", (128, 128), (200, 20, 20)).save(frame2, format="PNG")
    with pytest.raises(ValueError, match="changed"):
        platform_process_frame(store, batch["batch_id"], frame2, client, model="m", size="1K")
    assert len(client.split_calls) == 1


def test_platform_process_frame_resume_fingerprint_guard(tmp_path):
    store, [frame1, frame2] = _project_store(tmp_path, count=2)
    batch = store.begin([str(frame1), str(frame2)], "p")
    Image.new("RGB", (128, 128), (200, 20, 20)).save(frame2, format="PNG")
    client = FakePlatformClient([_ok_response()])

    with pytest.raises(ValueError, match="Refresh before resuming"):
        platform_process_frame(store, batch["batch_id"], frame1, client, model="m", size="1K", resume=True)
    assert client.split_calls == []


def test_platform_process_frame_timeout_keeps_unknown_pending_request(tmp_path):
    store, [frame] = _project_store(tmp_path)
    batch = store.begin([str(frame)], "p")
    # SUBMISSION_UNKNOWN 服务端明确未确认结果 -> 不能视为已退款，不可盲目重试
    client = FakePlatformClient(
        [
            {
                "jobId": "88",
                "status": "SUBMISSION_UNKNOWN",
                "quote": 60,
                "layers": [],
                "error": {"message": "上游状态未确认"},
            }
        ]
    )

    with pytest.raises(PlatformLayerSplitError, match="结果未知"):
        platform_process_frame(store, batch["batch_id"], frame, client, model="m", size="1K", sleep=lambda _: None)

    raw = store.batches / batch["batch_id"]
    manifest = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["pending_request"] == "frame_001.png"
    pending_list = store.list_results()["pending_batches"]
    assert pending_list[0]["unknown_frame"] == "frame_001.png"

    # 盲目重试被拦截，不再发起新的扣费请求
    with pytest.raises(ValueError, match="Previous submission outcome unknown"):
        platform_process_frame(store, batch["batch_id"], frame, client, model="m", size="1K")
    assert len(client.split_calls) == 1

    # 4xx 明确拒绝则允许修正后重试（清掉 pending_request）
    store2, [frame2] = _project_store(tmp_path, project_name="proj2")
    batch2 = store2.begin([str(frame2)], "p")
    client2 = FakePlatformClient(
        [
            PlatformError(400, "INVALID_PARAM", "bad size"),
            _ok_response(quote=55),
        ]
    )
    with pytest.raises(PlatformError):
        platform_process_frame(store2, batch2["batch_id"], frame2, client2, model="m", size="1K")
    assert store2.list_results()["pending_batches"][0]["unknown_frame"] is None
    retried = platform_process_frame(
        store2,
        batch2["batch_id"],
        frame2,
        client2,
        model="m",
        size="1K",
        download_transport=FakeDownloader(),
        sleep=lambda _: None,
    )
    assert retried["billing"]["settled_credits"] == 55


def test_platform_process_frame_local_only_reuses_saved_raw_without_recharge(tmp_path, monkeypatch):
    import backend.platform.layer_split as mod

    store, [frame1, frame2] = _project_store(tmp_path, count=2)
    batch = store.begin([str(frame1), str(frame2)], "p")
    raw = store.batches / batch["batch_id"]

    # 未产生本地图层前 local_only 拒绝
    with pytest.raises(ValueError, match="Saved layers unavailable"):
        platform_process_frame(
            store, batch["batch_id"], frame1, FakePlatformClient([]), model="m", size="1K", local_only=True
        )

    # 模拟原始图层已落盘、但 restore 阶段崩溃
    real_restore = mod.restore_layers
    calls = {"count": 0}

    def flaky_restore(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("simulated crash after raw saved")
        return real_restore(*args, **kwargs)

    monkeypatch.setattr(mod, "restore_layers", flaky_restore)
    client = FakePlatformClient([_ok_response(quote=65)])
    with pytest.raises(RuntimeError, match="simulated crash"):
        platform_process_frame(
            store,
            batch["batch_id"],
            frame1,
            client,
            model="m",
            size="1K",
            download_transport=FakeDownloader(),
            sleep=lambda _: None,
        )
    assert (raw / "frame_001" / "request.json").is_file()
    listed = store.list_results()["pending_batches"][0]
    assert listed["unknown_frame"] is None, "本地原始图层已完整落盘时不应标记为结果未知"
    assert listed["local_frames"] == ["frame_001.png"]
    assert len(client.split_calls) == 1

    # local_only 本地重还原：不再上传、不再发起拆层请求、不再计费
    reused = platform_process_frame(
        store,
        batch["batch_id"],
        frame1,
        client,
        model="m",
        size="1K",
        local_only=True,
        box_only=True,
        download_transport=FakeDownloader(),
    )
    assert reused["billing"] == {"source": "platform", "settled_credits": 0, "charged_credits": 0}
    assert len(client.split_calls) == 1
    assert len(client.uploaded) == 1
    manifest = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["completed_frames"] == ["frame_001.png"]
    assert manifest["pending_request"] is None


def test_platform_process_frame_uses_exclusive_batch_lock(tmp_path):
    store, [frame] = _project_store(tmp_path)
    batch = store.begin([str(frame)], "p")
    key = (store.batches / batch["batch_id"]).resolve()
    with _batch_lock:
        _active_batches.add(key)
    try:
        with pytest.raises(ValueError, match="Layer batch is busy"):
            platform_process_frame(store, batch["batch_id"], frame, FakePlatformClient([]), model="m", size="1K")
    finally:
        with _batch_lock:
            _active_batches.discard(key)
