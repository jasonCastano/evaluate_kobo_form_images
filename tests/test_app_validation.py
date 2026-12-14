"""UI tests for Kobo validation statuses and image downloads (AppTest, fake HTTP, no network)."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook
from PIL import Image
from streamlit.testing.v1 import AppTest

from evaluate_kobo_form_images.evaluation import Evaluation, EvaluationStore, Verdict
from evaluate_kobo_form_images.kobo_auth import GLOBAL_SERVER, KoboSession, SignInMethod
from evaluate_kobo_form_images.kobo_client import KoboImageClient
from evaluate_kobo_form_images.kobo_export import scan_export
from evaluate_kobo_form_images.kobo_validation import KoboValidationClient
from evaluate_kobo_form_images.xlsform import parse_xlsform
from tests.fake_http import FakeHttp, FakeResponse

APP = Path(__file__).resolve().parents[1] / "src" / "evaluate_kobo_form_images" / "app.py"
URL = "https://kf.kobotoolbox.org/api/v2/assets/aBc123/data/{sub}/attachments/att{n}/"
LEGACY = "https://kf.kobotoolbox.org/media/original?media_file=u/att{sub}_{n}.jpg"
DATA = "status_export.xlsx"
TOKEN = "0123456789abcdef0123456789abcdef01234567"
# submission id, validation status, number of images (C first so the viewer starts there)
ROWS = [(3, "", 2), (1, "Approved", 1), (2, "On Hold", 1), (4, "validation_status_not_approved", 1)]


def _jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (0, 128, 0)).save(buffer, format="JPEG")
    return buffer.getvalue()


def _session() -> KoboSession:
    return KoboSession(
        server=GLOBAL_SERVER,
        username="jdoe",
        token=TOKEN,
        method=SignInMethod.PASSWORD,
        signed_in_at="2026-12-14T10:00:00+00:00",
    )


def _export(path: Path, with_status: bool = True, url: str = URL) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Test Yield Form"
    header = ["farm", "farm_photo", "farm_photo_URL", "_id", "_uuid", "_index"]
    sheet.append([*header, "_validation_status"] if with_status else header)
    index = 0
    for sub, status, images in ROWS:
        for n in range(images):
            index += 1
            row = [f"F{sub}", f"p{sub}_{n}.jpg", url.format(sub=sub, n=n), sub, f"u{sub}", index]
            sheet.append([*row, status] if with_status else row)
    workbook.save(path)
    return path


@pytest.fixture
def http() -> FakeHttp:
    return FakeHttp()


@pytest.fixture
def app_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form_path: Path, http: FakeHttp
) -> Path:
    """Isolated folders with a synthetic export of 4 submissions with mixed statuses."""
    (tmp_path / "forms").mkdir()
    shutil.copy(form_path, tmp_path / "forms" / form_path.name)
    (tmp_path / "data").mkdir()
    _export(tmp_path / "data" / DATA)
    _export(tmp_path / "data" / "no_status.xlsx", with_status=False)
    _export(tmp_path / "data" / "legacy.xlsx", url=LEGACY)
    monkeypatch.chdir(tmp_path)
    for name, value in {
        "KOBO_FORMS_DIR": tmp_path / "forms",
        "KOBO_DATA_DIR": tmp_path / "data",
        "EVALUATIONS_DIR": tmp_path / "evaluations",
        "CUSTOM_REASONS_FILE": tmp_path / "evaluations" / "custom_reasons.json",
        "IMAGE_CACHE_DIR": tmp_path / "cache",
        "REPORTS_DIR": tmp_path / "reports",
        "IMAGE_DOWNLOAD_DIR": tmp_path / "downloads",
    }.items():
        monkeypatch.setenv(name, str(value))
    monkeypatch.setenv("KOBO_API_TOKEN", "")
    monkeypatch.setattr(KoboImageClient, "fetch", lambda self, url: _jpeg())
    monkeypatch.setattr(KoboImageClient, "is_cached", lambda self, url: True)
    monkeypatch.setattr(KoboImageClient, "fetch_original", lambda self, url: url.encode())
    original_init = KoboValidationClient.__init__

    def fake_init(self: KoboValidationClient, session: Any, *args: Any, **kwargs: Any) -> None:
        original_init(self, session, http=http)

    monkeypatch.setattr(KoboValidationClient, "__init__", fake_init)
    return tmp_path


def _evaluate(app_env: Path, verdicts: dict[int, Verdict], data: str = DATA) -> None:
    """Pre-save evaluations of submission 3's images (index → verdict)."""
    records = scan_export(
        app_env / "data" / data, parse_xlsform(app_env / "forms" / "test_form.xlsx")
    )
    store = EvaluationStore(app_env / "evaluations", "test_form.xlsx", data)
    for index, verdict in verdicts.items():
        reasons = ["Low lighting"] if verdict is Verdict.INVALID else []
        store.put(
            Evaluation(record_key=records.records[index].key, verdict=verdict, reasons=reasons)
        )


def _open(data: str = DATA, signed_in: bool = False) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=60)
    if signed_in:
        at.session_state["kobo_session"] = _session()
    at.run()
    at.selectbox(key="form_choice").select("test_form.xlsx").run()
    at.selectbox(key="data_choice").select(data).run()
    return at


def _captions(at: AppTest) -> list[str]:
    return [str(c.value) for c in at.caption]


def _markdown(at: AppTest) -> str:
    return "\n".join(str(m.value) for m in at.markdown)


def _image_count(at: AppTest) -> int:
    maximum = at.number_input[0].max
    assert maximum is not None
    return int(maximum)


def _status_file(app_env: Path) -> dict[str, Any]:
    path = app_env / "evaluations" / "validation" / "test_form__status_export.json"
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- US1 filter
def test_validation_filter_shows_matching_submissions(app_env: Path) -> None:
    # Arrange
    at = _open()
    assert at.selectbox(key="filter_validation").value == "All"
    assert "4 submissions · 5 images match the filters." in _captions(at)

    # Act / Assert
    at.selectbox(key="filter_validation").select("Pending approval").run()
    assert "3 submissions · 4 images match the filters." in _captions(at)
    assert _image_count(at) == 4

    at.selectbox(key="filter_validation").select("Approved").run()
    assert "1 submissions · 1 images match the filters." in _captions(at)
    assert "Kobo validation:** Approved" in _markdown(at)


def test_validation_filter_combines_with_evaluation_status(app_env: Path) -> None:
    _evaluate(app_env, {0: Verdict.VALID})
    at = _open()

    at.selectbox(key="filter_status").select("Valid").run()
    at.selectbox(key="filter_validation").select("Pending approval").run()

    assert "1 submissions · 1 images match the filters." in _captions(at)


def test_export_without_validation_column_is_all_pending(app_env: Path) -> None:
    at = _open("no_status.xlsx")

    at.selectbox(key="filter_validation").select("Pending approval").run()

    assert any("no validation status column" in str(i.value) for i in at.info)
    assert "4 submissions · 5 images match the filters." in _captions(at)


def test_details_show_no_status(app_env: Path) -> None:
    at = _open()

    assert "Kobo validation:** No status" in _markdown(at)


# --------------------------------------------------------------------------- US2 statuses
def _button(at: AppTest, key: str) -> Any:
    return at.button(key=key)


def test_status_buttons_need_sign_in(app_env: Path) -> None:
    at = _open()

    assert _button(at, "status_APPROVED_3").disabled
    assert _button(at, "status_ON_HOLD_3").disabled
    assert "Sign in to your Kobo account to change validation statuses." in _captions(at)


def test_approve_needs_every_image_evaluated(app_env: Path) -> None:
    _evaluate(app_env, {0: Verdict.VALID})
    at = _open(signed_in=True)

    assert "Review: 1/2 images evaluated · 0 Invalid" in _captions(at)
    assert _button(at, "status_APPROVED_3").disabled
    assert "1 image(s) of this submission are not evaluated yet." in _captions(at)
    assert not _button(at, "status_ON_HOLD_3").disabled


def test_approve_is_blocked_by_invalid_images(app_env: Path) -> None:
    _evaluate(app_env, {0: Verdict.VALID, 1: Verdict.INVALID})
    at = _open(signed_in=True)

    assert _button(at, "status_APPROVED_3").disabled
    assert "Approval needs every image Valid; Invalid: Farm photo." in _captions(at)
    assert not _button(at, "status_NOT_APPROVED_3").disabled


def test_approve_with_confirmation(app_env: Path, http: FakeHttp) -> None:
    # Arrange
    _evaluate(app_env, {0: Verdict.VALID, 1: Verdict.VALID})
    at = _open(signed_in=True)

    # Act: cancel first
    _button(at, "status_APPROVED_3").click().run()
    assert any("Set submission 3 to **Approved**" in str(w.value) for w in at.warning)
    _button(at, "status_cancel").click().run()
    assert http.calls == []

    # Act: confirm
    http.queue.append(
        FakeResponse(200, {"uid": "validation_status_approved", "by_whom": "rev", "timestamp": 1})
    )
    _button(at, "status_APPROVED_3").click().run()
    _button(at, "status_confirm").click().run()

    # Assert
    assert len(http.calls) == 1
    assert http.calls[0].json == {"validation_status.uid": "validation_status_approved"}
    assert http.calls[0].url.endswith("/assets/aBc123/data/3/validation_status/")
    assert any("Submission 3 set to Approved in Kobo." in str(s.value) for s in at.success)
    change = _status_file(app_env)["changes"][0]
    assert (change["submission_id"], change["status"], change["kobo_user"]) == (
        "3",
        "Approved",
        "rev",
    )
    assert "set in tool by rev" in _markdown(at)
    at.selectbox(key="filter_validation").select("Approved").run()
    assert "2 submissions · 3 images match the filters." in _captions(at)


def test_permission_error_changes_nothing(app_env: Path, http: FakeHttp) -> None:
    at = _open(signed_in=True)
    http.queue.append(FakeResponse(403))

    _button(at, "status_ON_HOLD_3").click().run()
    _button(at, "status_confirm").click().run()

    assert any("Validate submissions" in str(e.value) for e in at.error)
    assert not (app_env / "evaluations" / "validation" / "test_form__status_export.json").exists()


def test_expired_access_signs_out(app_env: Path, http: FakeHttp) -> None:
    at = _open(signed_in=True)
    http.queue.append(FakeResponse(401))

    _button(at, "status_ON_HOLD_3").click().run()
    _button(at, "status_confirm").click().run()

    assert "kobo_session" not in at.session_state


def test_project_can_be_typed_when_links_do_not_identify_it(app_env: Path) -> None:
    at = _open("legacy.xlsx", signed_in=True)
    assert _button(at, "status_ON_HOLD_3").disabled

    at.text_input(key="kobo_project").input("aBc123").run()

    assert not _button(at, "status_ON_HOLD_3").disabled


# --------------------------------------------------------------------------- US3 downloads
def test_download_needs_sign_in(app_env: Path) -> None:
    at = _open()

    assert _button(at, "download_current").disabled
    assert _button(at, "download_bulk").disabled
    assert "Sign in to Kobo to download images." in _captions(at)


def test_download_current_submission_and_valid_only(app_env: Path) -> None:
    # Arrange
    _evaluate(app_env, {2: Verdict.VALID})
    at = _open(signed_in=True)
    out = app_env / "out"
    at.text_input(key="download_dir").input(str(out)).run()

    # Act
    _button(at, "download_current").click().run()

    # Assert
    saved = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert saved == ["test_form/3/farm_photo__p3_0.jpg", "test_form/3/farm_photo__p3_1.jpg"]
    assert any(
        "Saved 2, skipped 0 (already in the folder), failed 0." in str(s.value) for s in at.success
    )

    at.radio(key="download_scope").set_value("Only Valid images").run()
    assert "1 submissions · 1 images" in _captions(at)
    _button(at, "download_bulk").click().run()
    assert (out / "test_form" / "1" / "farm_photo__p1_0.jpg").exists()
    assert len([p for p in out.rglob("*") if p.is_file()]) == 3


def test_download_to_unusable_folder_shows_error(app_env: Path) -> None:
    at = _open(signed_in=True)
    blocker = app_env / "a_file.txt"
    blocker.write_text("x", encoding="utf-8")
    at.text_input(key="download_dir").input(str(blocker)).run()

    _button(at, "download_current").click().run()

    assert any("cannot be used" in str(e.value) for e in at.error)
