"""Tests for changing Kobo validation statuses (fake HTTP only, no network)."""

from __future__ import annotations

from dataclasses import replace

import pytest
import requests

from evaluate_kobo_form_images.kobo_auth import (
    EU_SERVER,
    GLOBAL_SERVER,
    KoboServer,
    KoboSession,
    SignInMethod,
)
from evaluate_kobo_form_images.kobo_validation import (
    EXPIRED_MESSAGE,
    NO_PERMISSION_MESSAGE,
    NOT_SIGNED_IN_MESSAGE,
    KoboProject,
    KoboValidationClient,
    StatusUpdateError,
    StatusUpdateErrorKind,
    asset_uid_from_url,
    project_from_records,
    project_from_text,
)
from evaluate_kobo_form_images.validation import ValidationStatus
from tests.fake_http import FakeHttp, FakeResponse
from tests.test_validation import _record

TOKEN = "0123456789abcdef0123456789abcdef01234567"
PROJECT = KoboProject(server=GLOBAL_SERVER, asset_uid="aBc123")
URL = "https://kf.kobotoolbox.org/api/v2/assets/aBc123/data/42/validation_status/"
Kind = StatusUpdateErrorKind


def _session(server: KoboServer = GLOBAL_SERVER) -> KoboSession:
    return KoboSession(
        server=server,
        username="jdoe",
        token=TOKEN,
        method=SignInMethod.PASSWORD,
        signed_in_at="2026-12-14T10:00:00+00:00",
    )


def _client(*responses: FakeResponse | Exception) -> tuple[KoboValidationClient, FakeHttp]:
    http = FakeHttp(queue=list(responses))
    return KoboValidationClient(_session(), http=http), http


# --------------------------------------------------------------------------- project
def test_asset_uid_from_url() -> None:
    assert (
        asset_uid_from_url("https://kf.kobotoolbox.org/api/v2/assets/aBc123/data/5/attachments/x/")
        == "aBc123"
    )
    assert asset_uid_from_url("https://kc.kobotoolbox.org/media/original?media_file=a.jpg") is None


def test_project_from_records_uses_first_link_with_asset() -> None:
    legacy = replace(_record("a"), image_url="https://kc.kobotoolbox.org/media/x")

    project = project_from_records([legacy, _record("b")])

    assert project == PROJECT


def test_project_from_text_accepts_links_and_bare_uid() -> None:
    assert project_from_text("https://kf.kobotoolbox.org/#/forms/aBc123/data/table", None) == (
        PROJECT
    )
    assert project_from_text(" aBc123 ", GLOBAL_SERVER) == PROJECT
    with pytest.raises(StatusUpdateError) as info:
        project_from_text("not a project!", GLOBAL_SERVER)
    assert info.value.kind is Kind.NO_PROJECT


# --------------------------------------------------------------------------- set_status
def test_set_status_sends_one_patch_and_returns_applied_status() -> None:
    # Arrange
    client, http = _client(
        FakeResponse(
            200,
            {"uid": "validation_status_approved", "by_whom": "rev", "timestamp": 1765724531},
        )
    )

    # Act
    applied = client.set_status(PROJECT, "42", ValidationStatus.APPROVED)

    # Assert
    assert len(http.calls) == 1
    call = http.calls[0]
    assert (call.method, call.url) == ("PATCH", URL)
    assert call.headers["Authorization"] == f"Token {TOKEN}"
    assert call.json == {"validation_status.uid": "validation_status_approved"}
    assert applied.status is ValidationStatus.APPROVED
    assert applied.kobo_user == "rev"
    assert applied.changed_at == "2025-12-14T15:02:11+00:00"


def test_set_status_falls_back_to_session_user() -> None:
    client, _ = _client(FakeResponse(200, {"uid": "validation_status_on_hold"}))

    applied = client.set_status(PROJECT, "42", ValidationStatus.ON_HOLD)

    assert applied.kobo_user == "jdoe"


@pytest.mark.parametrize(
    ("response", "kind"),
    [
        (FakeResponse(401), Kind.ACCESS_EXPIRED),
        (FakeResponse(403), Kind.NO_PERMISSION),
        (FakeResponse(404), Kind.NOT_FOUND),
        (FakeResponse(400), Kind.REJECTED),
        (FakeResponse(503), Kind.UNREACHABLE),
        (requests.ConnectionError("boom"), Kind.UNREACHABLE),
        (requests.Timeout("slow"), Kind.UNREACHABLE),
        (FakeResponse(200, {"uid": "validation_status_on_hold"}), Kind.UNEXPECTED),
        (FakeResponse(200), Kind.UNEXPECTED),
    ],
)
def test_set_status_maps_failures(response: FakeResponse | Exception, kind: Kind) -> None:
    client, _ = _client(response)

    with pytest.raises(StatusUpdateError) as info:
        client.set_status(PROJECT, "42", ValidationStatus.APPROVED)

    assert info.value.kind is kind
    assert TOKEN not in info.value.message


def test_failure_messages() -> None:
    for response, message in (
        (FakeResponse(401), EXPIRED_MESSAGE),
        (FakeResponse(403), NO_PERMISSION_MESSAGE),
    ):
        client, _ = _client(response)
        with pytest.raises(StatusUpdateError) as info:
            client.set_status(PROJECT, "42", ValidationStatus.APPROVED)
        assert info.value.message == message


@pytest.mark.parametrize(
    ("session", "project", "submission_id", "kind"),
    [
        (None, PROJECT, "42", Kind.NOT_SIGNED_IN),
        (_session(EU_SERVER), PROJECT, "42", Kind.WRONG_SERVER),
        (_session(), PROJECT, "", Kind.NO_SUBMISSION_ID),
        (_session(), PROJECT, "uuid:x", Kind.NO_SUBMISSION_ID),
        (_session(), None, "42", Kind.NO_PROJECT),
    ],
)
def test_no_request_when_prechecks_fail(
    session: KoboSession | None, project: KoboProject | None, submission_id: str, kind: Kind
) -> None:
    http = FakeHttp()
    client = KoboValidationClient(session, http=http)

    with pytest.raises(StatusUpdateError) as info:
        client.set_status(project, submission_id, ValidationStatus.APPROVED)

    assert info.value.kind is kind
    assert http.calls == []
    if kind is Kind.NOT_SIGNED_IN:
        assert info.value.message == NOT_SIGNED_IN_MESSAGE


def test_none_status_cannot_be_set() -> None:
    client, _ = _client()

    with pytest.raises(ValueError):
        client.set_status(PROJECT, "42", ValidationStatus.NONE)
