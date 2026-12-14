"""Download original Kobo images into a local folder, traceably and without overwriting.

Layout: ``<destination>/<form>/<submission>/<question>[__r<repeat index>]__<file name>``.
Planning is pure and deterministic, so a re-run produces the same names and skips the files
already saved. Files are written to a temporary ``.part-<hex>`` name and moved into place
only if the final name is free; existing files are never overwritten or deleted.
"""

from __future__ import annotations

import os
import re
import uuid
from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from evaluate_kobo_form_images.evaluation import EvaluationStore, Verdict, _slug
from evaluate_kobo_form_images.kobo_client import (
    EXPIRED_MESSAGE,
    FetchFailure,
    ImageFetchError,
)
from evaluate_kobo_form_images.kobo_export import ImageRecord
from evaluate_kobo_form_images.validation import submission_key

MAX_COMPONENT = 100
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


class DownloadScope(StrEnum):
    """Which images a download covers."""

    CURRENT_SUBMISSION = "Current submission"
    ALL = "All images"
    VALID_ONLY = "Only Valid images"


class DownloadError(Exception):
    """The destination folder cannot be used; nothing was downloaded."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class DownloadItem:
    """One image to save and its path relative to the destination."""

    record: ImageRecord
    relative_path: PurePosixPath


@dataclass
class DownloadPlan:
    """The images a download will save."""

    destination: Path
    items: list[DownloadItem]
    submissions: int


@dataclass
class DownloadResult:
    """Outcome of a download run."""

    saved: int = 0
    skipped: int = 0
    failed: list[tuple[DownloadItem, str]] = field(default_factory=list)

    @property
    def summary(self) -> str:
        """One-line summary for the UI."""
        return (
            f"Saved {self.saved}, skipped {self.skipped} (already in the folder), "
            f"failed {len(self.failed)}."
        )


def safe_component(text: str, max_length: int = MAX_COMPONENT) -> str:
    """Make one path component safe on Windows, macOS and Linux."""
    cleaned = _UNSAFE.sub("_", text).rstrip(" .")
    if not cleaned:
        cleaned = "_"
    stem, dot, ext = cleaned.rpartition(".")
    if not dot or not stem or len(ext) > 10:
        stem, ext = cleaned, ""
    if stem.upper() in _RESERVED:
        stem = f"{stem}_"
    suffix = f".{ext}" if ext else ""
    stem = stem[: max(1, max_length - len(suffix))].rstrip(" .") or "_"
    return f"{stem}{suffix}"


def _file_name(record: ImageRecord) -> str:
    name = record.image_file_name.strip()
    if not name:
        segment = unquote(urlsplit(record.image_url).path.rstrip("/").rsplit("/", 1)[-1])
        name = segment.strip()
    return name or f"{record.key}.jpg"


def _submission_folder(record: ImageRecord) -> str:
    if record.submission_id:
        return record.submission_id
    if record.submission_uuid:
        return f"uuid-{record.submission_uuid}"
    return f"record-{record.key}"


def _relative_path(record: ImageRecord, first_sheet: str) -> PurePosixPath:
    question = record.question_name
    if record.sheet != first_sheet and record.row_index:
        question = f"{question}__r{record.row_index}"
    name = safe_component(f"{question}__{_file_name(record)}")
    return PurePosixPath(
        safe_component(_slug(Path(record.form_file).stem)),
        safe_component(_submission_folder(record)),
        name,
    )


def _with_key(path: PurePosixPath, key: str) -> PurePosixPath:
    suffix = path.suffix
    stem = path.name[: -len(suffix)] if suffix else path.name
    return path.with_name(safe_component(f"{stem}__{key[:8]}{suffix}"))


def plan_download(
    records: Sequence[ImageRecord],
    scope: DownloadScope,
    store: EvaluationStore,
    destination: Path,
    current_submission: str | None = None,
) -> DownloadPlan:
    """Choose the images of ``scope`` and their target paths (no I/O)."""
    if scope is DownloadScope.CURRENT_SUBMISSION:
        chosen = [r for r in records if submission_key(r) == current_submission]
    elif scope is DownloadScope.VALID_ONLY:
        chosen = [
            r
            for r in records
            if (evaluation := store.get(r.key)) is not None and evaluation.verdict is Verdict.VALID
        ]
    else:
        chosen = list(records)
    first_sheet = records[0].sheet if records else ""
    used: set[str] = set()
    items: list[DownloadItem] = []
    for record in chosen:
        path = _relative_path(record, first_sheet)
        if str(path).casefold() in used:
            path = _with_key(path, record.key)
        used.add(str(path).casefold())
        items.append(DownloadItem(record=record, relative_path=path))
    submissions = len({submission_key(item.record) for item in items})
    return DownloadPlan(destination=destination, items=items, submissions=submissions)


def check_destination(path: Path) -> Path:
    """Create the folder if needed and check it is writable.

    Raises:
        DownloadError: with a plain-English message when the folder cannot be used.
    """
    folder = Path(os.path.expanduser(str(path)))
    if not str(path).strip():
        raise DownloadError("Enter a destination folder.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / f".write-test-{uuid.uuid4().hex}"
        probe.write_bytes(b"")
        probe.unlink()
    except FileExistsError:
        raise DownloadError(f"The folder '{folder}' cannot be used: it is a file.") from None
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise DownloadError(f"The folder '{folder}' cannot be used: {reason}.") from None
    return folder


def _save(target: Path, data: bytes) -> bool:
    """Write ``data`` to ``target`` unless it exists; return whether it was saved."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.part-{uuid.uuid4().hex}")
    try:
        tmp.write_bytes(data)
        if target.exists():
            return False
        os.replace(tmp, target)
        return True
    finally:
        tmp.unlink(missing_ok=True)


def run_download(
    plan: DownloadPlan,
    fetch: Callable[[str], bytes],
    progress: Callable[[int, int], None] | None = None,
    workers: int = 4,
) -> DownloadResult:
    """Download and save every item of ``plan``; never overwrite existing files."""
    result = DownloadResult()
    total = len(plan.items)
    done = 0

    def tick() -> None:
        nonlocal done
        done += 1
        if progress is not None:
            progress(done, total)

    pending: list[DownloadItem] = []
    for item in plan.items:
        if (plan.destination / item.relative_path).exists():
            result.skipped += 1
            tick()
        else:
            pending.append(item)

    def task(item: DownloadItem) -> bool:
        return _save(plan.destination / item.relative_path, fetch(item.record.image_url))

    expired = False
    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futures: dict[Future[bool], DownloadItem] = {
            executor.submit(task, item): item for item in pending
        }
        for future in as_completed(futures):
            item = futures[future]
            if future.cancelled():
                continue
            try:
                saved = future.result()
            except ImageFetchError as exc:
                result.failed.append((item, str(exc)))
                if exc.reason is FetchFailure.ACCESS_EXPIRED and not expired:
                    expired = True
                    for other in futures:
                        other.cancel()
            except OSError as exc:
                result.failed.append((item, f"Could not save the file: {exc.strerror or exc}."))
            else:
                if saved:
                    result.saved += 1
                else:
                    result.skipped += 1
            tick()
        for future, item in futures.items():
            if future.cancelled():
                result.failed.append((item, EXPIRED_MESSAGE))
                tick()
    return result
