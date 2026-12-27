import pytest
from fastapi.testclient import TestClient

from fpl_draft import storage


def test_hosted_database_uses_mount_and_persists_across_connections(
    tmp_path,
    monkeypatch,
):
    mount = tmp_path / "volume"
    mount.mkdir()
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(mount))

    storage.save_league_expected_points(
        55,
        7,
        101,
        1001,
        12.5,
        "2026-10-01T12:00:00Z",
    )

    db_path = mount / "league_history.sqlite"
    assert db_path.is_file()
    assert storage.load_league_expected_points(55, 7) == {101: 12.5}

    storage.save_league_expected_points(
        55,
        7,
        101,
        1001,
        99.0,
        "2026-10-02T12:00:00Z",
    )
    assert storage.load_league_expected_points(55, 7) == {101: 12.5}


def test_hosted_database_starts_empty_separate_from_local_history(
    tmp_path,
    monkeypatch,
):
    local_db = tmp_path / "local.sqlite"
    mount = tmp_path / "volume"
    mount.mkdir()
    storage.save_league_expected_points(
        55,
        7,
        101,
        1001,
        12.5,
        None,
        str(local_db),
    )

    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(mount))

    assert storage.load_league_expected_points(55, 7) == {}
    assert local_db.is_file()
    assert storage.load_league_expected_points(55, 7, str(local_db)) == {101: 12.5}


@pytest.mark.parametrize(
    "env",
    [
        {"RAILWAY_VOLUME_MOUNT_PATH": "/definitely/missing/fpl-volume"},
        {"RAILWAY_ENVIRONMENT": "production"},
    ],
)
def test_hosted_database_failure_does_not_fallback_to_local_storage(
    env,
    monkeypatch,
):
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    with pytest.raises(RuntimeError, match="persistent"):
        storage.save_league_expected_points(
            55,
            7,
            101,
            1001,
            12.5,
            None,
        )


def test_hosted_app_startup_fails_when_persistent_mount_is_missing(monkeypatch):
    monkeypatch.setenv("FPL_RAILWAY_CLIENT_IP_VERIFIED", "true")
    monkeypatch.setenv("FPL_TRUSTED_PROXY_CIDRS", "127.0.0.1/32")
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", "/definitely/missing/fpl-volume")

    from webapi import app as app_module

    with pytest.raises(RuntimeError, match="persistent"):
        with TestClient(app_module.app):
            pass


def test_bench_points_summary_loads_through_storage_api(tmp_path):
    db_path = tmp_path / "league_history.sqlite"
    storage.save_league_bench_points(
        55,
        7,
        101,
        1001,
        18.0,
        "2026-10-01T12:00:00Z",
        db_path,
    )

    assert storage.load_league_bench_points_summary(55, db_path) == [
        {
            "league_id": 55,
            "gameweek": 7,
            "league_entry_id": 101,
            "bench_points": 18.0,
        }
    ]
