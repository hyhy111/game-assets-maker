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
