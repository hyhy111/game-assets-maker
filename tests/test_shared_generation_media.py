"""Downloaded platform results are local media, while the generating tasks stay account-scoped."""

import base64
import json
import re
import shutil
from pathlib import Path

import pytest
from PIL import Image

from backend.main import API
from backend.seedance.models import SeedanceRequest
from backend.seedance.repository import TaskRepository
from backend.seedream.models import SeedreamRequest
from backend.seedream.repository import BatchRepository
from src.utils.app_config import save_app_config

CN = "https://cn.forfunerai.com/api"
US = "https://us.forfunerai.com/api"
PROMPT = "private prompt"
REMOTE = "https://private.invalid/result"


@pytest.fixture
def inputs(tmp_path, test_assets):
    first = tmp_path / "first.png"
    Image.new("RGB", (32, 32), "red").save(first)
    return first, next((test_assets / "videos").glob("*/*.mp4"))


def _download_pair(api, account, inputs, count=1):
    first, clip = inputs
    images = BatchRepository(api.storage_locations.ai_pic_cache_root, account=account)
    videos = TaskRepository(api.storage_locations.ai_video_cache_root, account=account)
    batch = images.create_batch(
        SeedreamRequest(source="forfuner-ai", prompt=PROMPT, reference_image=str(first), count=count)
    )
    task = videos.create_draft(SeedanceRequest(source="forfuner-ai", prompt=PROMPT, first_frame=first))

    def finish_images(current):
        for attempt in current.attempts:
            attempt.local_path = f"images/{attempt.index}.png"
            attempt.status = "succeeded"
            attempt.response = {"data": [{"url": REMOTE}]}
            path = images.resolve_asset(current.local_id, attempt.local_path)
            Image.new("RGB", (32, 32), (0, attempt.index, 100)).save(path)

    def finish_video(current):
        current.remote_status = "succeeded"
        current.download_status = "downloaded"
        current.remote = {"content": {"video_url": REMOTE}}
        current.output_paths["video"] = "output/video.mp4"
        shutil.copyfile(clip, videos.resolve_asset(current.local_id, "output/video.mp4"))

    images.update(batch.local_id, finish_images)
    videos.update(task.local_id, finish_video)
    return batch.local_id, task.local_id


@pytest.mark.installed
def test_local_results_cross_regions_but_generation_history_stays_private(tmp_path, monkeypatch, inputs):
    root = tmp_path / ".gam"
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    monkeypatch.setenv("GAM_DATA_ROOT", str(root))
    monkeypatch.setenv("GAM_CONFIG", str(root / "config.json"))
    save_app_config({"seedance": {"cache_dir": str(tmp_path / "素材 缓存")}})
    api = API()
    legacy = _download_pair(api, "", inputs)
    cn = _download_pair(api, CN + ":7", inputs)
    us = _download_pair(api, US + ":7", inputs)
    expected = {*legacy, *cn, *us}
    ids = {}
    for endpoint, owner, visible in [(CN, "7", [legacy, cn]), (US, "7", [us]), (US, "8", []), (US, "", [])]:
        assert api.set_platform_config(endpoint, "fixture" if owner else None, owner)["success"]
        media = api.source_media_list()
        assert len(media) == len(expected)
        assert {item["generated_id"] for item in media} == expected
        for item in media:
            assert re.fullmatch("[0-9a-f]{32}", item["id"])
            assert ids.setdefault(item["generated_id"], item["id"]) == item["id"]
            private = {"request", "response", "prompt", "account", "owner", "status", "remote", "remote_status"}
            assert private.isdisjoint(item)
            asset = "image" if item["kind"] == "image" else "original"
            assert item["url"].endswith(f"/source-media/{item['id']}/{asset}")
            serialized = json.dumps(item)
            assert all(value not in serialized for value in (PROMPT, REMOTE, ".accounts"))
        assert {row["local_id"] for row in api.seedream_list_batches()["batches"]} == {pair[0] for pair in visible}
        assert {row["local_id"] for row in api.seedance_list_tasks()["tasks"]} == {pair[1] for pair in visible}
        for image_id, video_id in (legacy, cn, us):
            if (image_id, video_id) not in visible:
                with pytest.raises(FileNotFoundError):
                    api.seedream_media_resolver.resolve(image_id, "image")
                with pytest.raises(FileNotFoundError):
                    api.seedance_media_resolver.resolve(video_id, "video")
    restarted = API()
    assert restarted.source_media_get(ids[cn[0]])["generated_id"] == cn[0]
    assert {item["generated_id"]: item["id"] for item in restarted.source_media_list()} == ids


@pytest.mark.parametrize(("origin", "destination"), [(CN, US), (US, CN)])
def test_shared_video_card_has_a_thumbnail_after_switching_regions(api, inputs, origin, destination):
    _, task_id = _download_pair(api, origin + ":7", inputs)
    assert api.set_platform_config(destination, "fixture", "7")["success"]
    video = next(item for item in api.source_media_list() if item.get("generated_id") == task_id)
    original = api._source_media.resolve(video["id"], "original")
    assert original.is_file() and not original.with_name("thumbnail.png").exists()
    assert video["thumbnail_url"].endswith(f"/source-media/{video['id']}/thumbnail")
    poster = api._source_media.resolve(video["id"], "thumbnail")
    with Image.open(poster) as thumbnail:
        assert thumbnail.width <= 480 and thumbnail.height <= 360
        assert thumbnail.size != (32, 32)  # The private input is a 32x32 image.
    modified = poster.stat().st_mtime_ns
    assert api._source_media.resolve(video["id"], "thumbnail").stat().st_mtime_ns == modified
    poster.unlink()
    assert api._source_media.resolve(video["id"], "thumbnail").is_file()
    original.unlink()
    with pytest.raises(FileNotFoundError):
        api._source_media.resolve(video["id"], "thumbnail")


def test_each_candidate_and_video_is_read_only_and_coexists_with_imports(api, inputs):
    first, clip = inputs
    batch_id, task_id = _download_pair(api, US + ":7", inputs, count=2)
    imported = api._source_media.import_files((str(first),))["items"][0]
    media = api.source_media_list()
    assert len(media) == len({item["id"] for item in media}) == 4
    assert imported["id"] in {item["id"] for item in media}
    images = [item for item in media if item.get("generated_id") == batch_id]
    assert len(images) == 2
    paths = set()
    data = "data:image/png;base64," + base64.b64encode(first.read_bytes()).decode()
    for item in images:
        media_id = item["id"]
        assert item["kind"] == "image" and api.source_media_get(media_id) == item
        path = Path(api.source_media_image_input(media_id))
        assert path == api._source_media.resolve(media_id, "original") == api._source_media.resolve(media_id, "image")
        with pytest.raises(FileNotFoundError):
            api._source_media.resolve(media_id, "reference")
        paths.add(path.name)
        before = path.read_bytes()
        with pytest.raises((OSError, ValueError)):
            api.source_media_edit_image(media_id, data, data, None)
        with pytest.raises((OSError, ValueError)):
            api.source_media_restore_image(media_id)
        with pytest.raises((OSError, ValueError)):
            api.source_media_delete(media_id)
        assert path.read_bytes() == before
    assert paths == {"0.png", "1.png"}
    video = next(item for item in media if item.get("generated_id") == task_id)
    assert video["kind"] == "video" and api.source_media_get(video["id"]) == video
    with pytest.raises(FileNotFoundError):
        api._source_media.resolve(video["id"], "first_frame")
    with pytest.raises((OSError, ValueError)):
        api.source_media_delete(video["id"])
    assert api._source_media.resolve(video["id"], "original").read_bytes() == clip.read_bytes()
    assert api.source_media_delete(imported["id"])


def test_missing_corrupt_and_unfinished_records_do_not_hide_valid_results(api, inputs):
    expected = _download_pair(api, "", inputs)
    account = CN + ":9"
    images = BatchRepository(api.storage_locations.ai_pic_cache_root, account=account)
    videos = TaskRepository(api.storage_locations.ai_video_cache_root, account=account)
    images.create_batch(SeedreamRequest(source="forfuner-ai", reference_image=str(inputs[0])))
    videos.create_draft(SeedanceRequest(source="forfuner-ai", first_frame=inputs[0]))
    partial_image, partial_video = _download_pair(api, account, inputs)
    images.update(partial_image, lambda batch: setattr(batch.attempts[0], "status", "downloading"))
    videos.update(partial_video, lambda task: setattr(task, "download_status", "failed"))
    missing_image, missing_video = _download_pair(api, account, inputs)
    images.resolve_asset(missing_image, "images/0.png").unlink()
    videos.resolve_asset(missing_video, "output/video.mp4").unlink()
    bad_image, bad_video = _download_pair(api, account, inputs)
    images.resolve_asset(bad_image, "batch.json").write_text("{", encoding="utf-8")
    videos.resolve_asset(bad_video, "task.json").write_text("{", encoding="utf-8")
    wrong_image, wrong_video = _download_pair(api, account, inputs)
    images.update(wrong_image, lambda batch: setattr(batch.attempts[0], "local_path", batch.request["reference_image"]))
    videos.update(wrong_video, lambda task: task.output_paths.update(video=task.input_paths["first_frame"]))
    assert {item["generated_id"] for item in api.source_media_list()} == set(expected)
