import pytest
from PIL import Image

from backend.api.seedance_api import SeedanceAPI
from backend.api.seedream_api import SeedreamAPI
from backend.platform.config import PlatformConfig
from backend.seedance.models import SeedanceRequest
from backend.seedance.repository import TaskRepository
from backend.seedream.models import SeedreamRequest
from backend.seedream.repository import BatchRepository

CN = "https://ffnapp.forfunerai.com"
CURRENT_CN = "https://cn.forfunerai.com/api"
US = "https://us.forfunerai.com/api"


@pytest.mark.parametrize("api_type", [SeedanceAPI, SeedreamAPI])
def test_switch_retires_old_platform_client(api_type, isolated_workspace):
    api = api_type(platform_config=PlatformConfig())
    api.update_platform(CN, "first", "7")
    old = api._ensure_manager()
    client = api._platform_client
    api.update_platform(CN, "refreshed", "7")
    assert api._ensure_manager() is old
    assert client.token == "refreshed"
    api.update_platform(US, "second", "7")
    assert api._ensure_manager() is not old
    assert client.token is None
    assert api._platform_client.base_url == US
    assert api._platform_client.token == "second"
    api.update_platform(US, None)
    assert not api._platform_config.configured()


@pytest.mark.parametrize("repository", [TaskRepository, BatchRepository])
def test_account_history_preserves_local_work_and_old_readers(tmp_path, repository):
    image = tmp_path / "first.png"
    Image.new("RGB", (300, 300)).save(image)

    def create(repo, source):
        if repository is TaskRepository:
            return repo.create_draft(SeedanceRequest(first_frame=image, source=source)).local_id
        return repo.create_batch(SeedreamRequest(source=source)).local_id

    legacy = repository(tmp_path)
    cn = repository(tmp_path, account=CN + ":7")
    us = repository(tmp_path, account=US + ":7", domestic=False)
    other = repository(tmp_path, account=US + ":8", domestic=False)
    local = create(legacy, "api-key")
    old = create(legacy, "forfuner-ai")
    first = create(cn, "forfuner-ai")
    second = create(us, "forfuner-ai")
    assert {row.local_id for row in cn.list()} == {local, old, first}
    assert {row.local_id for row in us.list()} == {local, second}
    assert {row.local_id for row in other.list()} == {local}
    assert {row.local_id for row in legacy.list()} == {local, old}
    with pytest.raises(FileNotFoundError):
        us.get(first)
    with pytest.raises(FileNotFoundError):
        us.get(old)


@pytest.mark.installed
def test_cn_endpoint_change_keeps_same_owner_images_and_videos(tmp_path, monkeypatch):
    from backend.main import API

    root = tmp_path / "用户 目录" / ".gam"
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    monkeypatch.setenv("GAM_DATA_ROOT", str(root))
    monkeypatch.setenv("GAM_CONFIG", str(root / "config.json"))
    api = API()
    image = tmp_path / "first.png"
    Image.new("RGB", (300, 300)).save(image)
    ids = {}
    for endpoint in (CN, CURRENT_CN):
        images = BatchRepository(api.storage_locations.ai_pic_cache_root, account=endpoint + ":7")
        videos = TaskRepository(api.storage_locations.ai_video_cache_root, account=endpoint + ":7")
        batch = images.create_batch(SeedreamRequest(source="forfuner-ai", reference_image=str(image)))
        task = videos.create_draft(SeedanceRequest(first_frame=image, source="forfuner-ai"))
        ids[endpoint] = (batch.local_id, task.local_id)

    for endpoint, owner in ((CURRENT_CN, "7"), (CN, "7"), (CURRENT_CN, "8"), (US, "7"), (CURRENT_CN, "")):
        assert api.set_platform_config(endpoint, "fixture" if owner else None, owner)["success"]
        batches = api.seedream_list_batches()["batches"]
        tasks = api.seedance_list_tasks()["tasks"]
        if owner == "7" and endpoint in (CN, CURRENT_CN):
            assert {item["local_id"] for item in batches} == {pair[0] for pair in ids.values()}
            assert {item["local_id"] for item in tasks} == {pair[1] for pair in ids.values()}
            for batch_id, task_id in ids.values():
                assert api.seedream_media_resolver.resolve(batch_id, "reference").read_bytes() == image.read_bytes()
                assert api.seedance_media_resolver.resolve(task_id, "first_frame").read_bytes() == image.read_bytes()
        else:
            assert batches == tasks == []
            with pytest.raises(FileNotFoundError):
                api.seedream_media_resolver.resolve(ids[CN][0], "reference")
            with pytest.raises(FileNotFoundError):
                api.seedance_media_resolver.resolve(ids[CN][1], "first_frame")
