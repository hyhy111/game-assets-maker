"""Atomic downloads for Seedream candidate images."""

import os
from typing import Protocol

from PIL import Image

from backend.seedream.repository import BatchRepository
from src.utils.diagnostics import logged_urlopen


class DownloadTransport(Protocol):
    def download(self, url: str) -> bytes: ...


class UrllibDownloadTransport:
    def download(self, url: str) -> bytes:
        with logged_urlopen(url, timeout=60.0) as response:
            return response.read()


class ImageDownloader:
    def __init__(self, repository: BatchRepository, transport: DownloadTransport | None = None) -> None:
        self._repository = repository
        self._transport = transport or UrllibDownloadTransport()

    def download_image(self, batch_id: str, attempt_index: int, url: str) -> str:
        content = self._transport.download(url)
        if not content:
            raise ValueError("Downloaded image is empty")
        temporary_path = self._repository.resolve_asset(batch_id, f"images/{attempt_index}.part")
        with temporary_path.open("wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        with Image.open(temporary_path) as image:
            extension = "png" if image.format == "PNG" else "jpg"
            image.verify()
        relative_path = f"images/{attempt_index}.{extension}"
        destination = self._repository.resolve_asset(batch_id, relative_path)
        os.replace(temporary_path, destination)
        return relative_path
