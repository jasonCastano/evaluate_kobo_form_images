"""Tests for planning and saving original image downloads (tmp_path, fake fetch only)."""

from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path, PurePosixPath

import pytest

from evaluate_kobo_form_images.evaluation import Evaluation, EvaluationStore, Verdict
from evaluate_kobo_form_images.image_download import (
    DownloadError,
    DownloadScope,
    check_destination,
    plan_download,
    run_download,
    safe_component,
)
from evaluate_kobo_form_images.kobo_client import (
    EXPIRED_MESSAGE,
    NO_ACCESS_MESSAGE,
    FetchFailure,
    ImageFetchError,
)
from tests.test_validation import _record


def _records() -> list:
    return [
        _record("aaaa1111", "1", question="farm_photo"),
        _record("bbbb2222", "1", sheet="tree", question="tree_photo"),
        _record("cccc3333", "2", uuid="uuid-2", question="farm_photo"),
    ]


@pytest.fixture
def store(tmp_path: Path) -> EvaluationStore:
    return EvaluationStore(tmp_path / "ev", "form.xlsx", "data.xlsx")


# --------------------------------------------------------------------------- names
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('a<b>:c"d/e\\f|g?h*', "a_b__c_d_e_f_g_h_"),
        ("tab\there", "tab_here"),
        ("name. ", "name"),
        ("CON", "CON_"),
        ("nul.jpg", "nul_.jpg"),
    ],
)
def test_safe_component(text: str, expected: str) -> None:
    assert safe_component(text) == expected


def test_safe_component_caps_length_and_keeps_extension() -> None:
    name = safe_component("x" * 150 + ".jpg")

    assert name.endswith(".jpg")
    assert len(name) <= 100


# --------------------------------------------------------------------------- planning
def test_plan_paths_are_traceable(store: EvaluationStore, tmp_path: Path) -> None:
    records = _records()
    records[2] = replace(records[2], submission_id="")

    plan = plan_download(records, DownloadScope.ALL, store, tmp_path)

    assert [item.relative_path for item in plan.items] == [
        PurePosixPath("form/1/farm_photo__aaaa1111.jpg"),
        PurePosixPath("form/1/tree_photo__r1__bbbb2222.jpg"),
        PurePosixPath("form/uuid-uuid-2/farm_photo__cccc3333.jpg"),
    ]
    assert plan.submissions == 2


def test_plan_scopes(store: EvaluationStore, tmp_path: Path) -> None:
    # Arrange
    records = _records()
    store.put(Evaluation(record_key="aaaa1111", verdict=Verdict.VALID))
    store.put(Evaluation(record_key="cccc3333", verdict=Verdict.INVALID, reasons=["Low lighting"]))

    # Act
    valid = plan_download(records, DownloadScope.VALID_ONLY, store, tmp_path)
    current = plan_download(
        records, DownloadScope.CURRENT_SUBMISSION, store, tmp_path, current_submission="1"
    )

    # Assert
    assert [i.record.key for i in valid.items] == ["aaaa1111"]
    assert [i.record.key for i in current.items] == ["aaaa1111", "bbbb2222"]
    assert len(plan_download(records, DownloadScope.ALL, store, tmp_path).items) == 3


def test_plan_file_name_fallbacks_and_collisions(store: EvaluationStore, tmp_path: Path) -> None:
    # Arrange
    base = _record("k1", "5")
    records = [
        replace(base, key="k1aaaaaa", image_file_name="same.jpg"),
        replace(base, key="k2bbbbbb", image_file_name="SAME.jpg"),
        replace(base, key="k3cccccc", image_file_name="", image_url="https://x.org/a/photo.png"),
        replace(base, key="k4dddddd", image_file_name="", image_url="https://x.org/"),
    ]

    # Act
    plan = plan_download(records, DownloadScope.ALL, store, tmp_path)
    again = plan_download(records, DownloadScope.ALL, store, tmp_path)

    # Assert
    names = [item.relative_path.name for item in plan.items]
    assert names == [
        "photo__same.jpg",
        "photo__SAME__k2bbbbbb.jpg",
        "photo__photo.png",
        "photo__k4dddddd.jpg",
    ]
    assert [i.relative_path for i in again.items] == [i.relative_path for i in plan.items]


# --------------------------------------------------------------------------- destination
def test_check_destination_creates_folder(tmp_path: Path) -> None:
    target = tmp_path / "a" / "b"

    assert check_destination(target) == target
    assert target.is_dir()
    assert list(target.iterdir()) == []


def test_check_destination_rejects_a_file(tmp_path: Path) -> None:
    file = tmp_path / "file.txt"
    file.write_text("x", encoding="utf-8")

    with pytest.raises(DownloadError) as info:
        check_destination(file)

    assert "cannot be used" in info.value.message


# --------------------------------------------------------------------------- running
def _bytes_for(url: str) -> bytes:
    return url.encode("utf-8")


def test_run_download_saves_then_skips(store: EvaluationStore, tmp_path: Path) -> None:
    # Arrange
    out = tmp_path / "out"
    plan = plan_download(_records(), DownloadScope.ALL, store, out)
    calls: list[str] = []
    lock = threading.Lock()

    def fetch(url: str) -> bytes:
        with lock:
            calls.append(url)
        return _bytes_for(url)

    steps: list[tuple[int, int]] = []

    # Act
    first = run_download(plan, fetch, progress=lambda d, t: steps.append((d, t)))
    calls.clear()
    second = run_download(plan, fetch)

    # Assert
    assert (first.saved, first.skipped, first.failed) == (3, 0, [])
    item = plan.items[0]
    assert (out / item.relative_path).read_bytes() == _bytes_for(item.record.image_url)
    assert steps[-1] == (3, 3)
    assert (second.saved, second.skipped) == (0, 3)
    assert calls == []
    assert not list(out.rglob("*.part-*"))


def test_run_download_never_overwrites(store: EvaluationStore, tmp_path: Path) -> None:
    plan = plan_download(_records()[:1], DownloadScope.ALL, store, tmp_path)
    target = tmp_path / plan.items[0].relative_path
    target.parent.mkdir(parents=True)
    target.write_bytes(b"mine")

    result = run_download(plan, _bytes_for)

    assert result.skipped == 1
    assert target.read_bytes() == b"mine"


def test_run_download_reports_failures_and_keeps_others(
    store: EvaluationStore, tmp_path: Path
) -> None:
    plan = plan_download(_records(), DownloadScope.ALL, store, tmp_path)
    broken = plan.items[1].record.image_url

    def fetch(url: str) -> bytes:
        if url == broken:
            raise ImageFetchError(FetchFailure.NO_ACCESS, NO_ACCESS_MESSAGE)
        return b"ok"

    result = run_download(plan, fetch)

    assert result.saved == 2
    assert result.failed == [(plan.items[1], NO_ACCESS_MESSAGE)]
    assert not (tmp_path / plan.items[1].relative_path).exists()
    assert not list(tmp_path.rglob("*.part-*"))


def test_run_download_stops_when_access_expires(store: EvaluationStore, tmp_path: Path) -> None:
    plan = plan_download(_records(), DownloadScope.ALL, store, tmp_path)

    def fetch(url: str) -> bytes:
        raise ImageFetchError(FetchFailure.ACCESS_EXPIRED, EXPIRED_MESSAGE)

    result = run_download(plan, fetch, workers=1)

    assert result.saved == 0
    assert len(result.failed) == 3
    assert {message for _, message in result.failed} == {EXPIRED_MESSAGE}
