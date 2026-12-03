from __future__ import annotations

import os
from pathlib import Path

import pytest

from ai_company import container_entrypoint


def configure_paths(monkeypatch, tmp_path):
    data_directory = tmp_path / "data"
    database_path = data_directory / "ai_company.sqlite3"
    monkeypatch.setattr(container_entrypoint, "DATA_DIRECTORY", data_directory)
    monkeypatch.setattr(container_entrypoint, "DATABASE_PATH", database_path)
    return data_directory, database_path


def test_root_handoff_changes_only_sqlite_directory_database_and_sidecars(
    monkeypatch, tmp_path
):
    data_directory, database_path = configure_paths(monkeypatch, tmp_path)
    data_directory.mkdir()
    selected_files = [
        database_path,
        Path(str(database_path) + "-journal"),
        Path(str(database_path) + "-wal"),
        Path(str(database_path) + "-shm"),
    ]
    for path in selected_files:
        path.write_bytes(b"sqlite fixture")
    unrelated = data_directory / "operator-backup.zip"
    unrelated.write_bytes(b"preserve")

    owner_changes = []
    mode_changes = []

    def change_owner(path, uid, gid):
        owner_changes.append((Path(path), uid, gid))

    def change_mode(path, mode):
        mode_changes.append((Path(path), mode))

    container_entrypoint.prepare_database_storage(
        database_path,
        effective_uid=0,
        change_owner=change_owner,
        change_mode=change_mode,
    )

    assert owner_changes == [
        (data_directory, container_entrypoint.APP_UID, container_entrypoint.APP_GID),
        *[
            (path, container_entrypoint.APP_UID, container_entrypoint.APP_GID)
            for path in selected_files
        ],
    ]
    assert mode_changes == [
        (data_directory, 0o750),
        *[(path, 0o640) for path in selected_files],
    ]
    assert unrelated.read_bytes() == b"preserve"
    assert unrelated not in [path for path, _uid, _gid in owner_changes]


def test_root_handoff_creates_empty_database_directory_without_touching_other_files(
    monkeypatch, tmp_path
):
    data_directory, database_path = configure_paths(monkeypatch, tmp_path)
    owners = []

    container_entrypoint.prepare_database_storage(
        database_path,
        effective_uid=0,
        change_owner=lambda path, uid, gid: owners.append((Path(path), uid, gid)),
        change_mode=lambda _path, _mode: None,
    )

    assert data_directory.is_dir()
    assert not database_path.exists()
    assert owners == [
        (data_directory, container_entrypoint.APP_UID, container_entrypoint.APP_GID)
    ]


def test_database_path_must_remain_inside_the_fixed_volume(monkeypatch, tmp_path):
    _data_directory, database_path = configure_paths(monkeypatch, tmp_path)
    rejected = tmp_path / "outside.sqlite3"

    with pytest.raises(container_entrypoint.ContainerEntrypointError, match="fixed persistent path"):
        container_entrypoint.prepare_database_storage(
            rejected,
            effective_uid=0,
            change_owner=lambda *_args: None,
            change_mode=lambda *_args: None,
        )

    assert not database_path.parent.exists()


def test_root_handoff_rejects_non_regular_sqlite_files(monkeypatch, tmp_path):
    data_directory, database_path = configure_paths(monkeypatch, tmp_path)
    data_directory.mkdir()
    database_path.mkdir()

    with pytest.raises(container_entrypoint.ContainerEntrypointError, match="regular file"):
        container_entrypoint.prepare_database_storage(
            database_path,
            effective_uid=0,
            change_owner=lambda *_args: None,
            change_mode=lambda *_args: None,
        )


def test_root_handoff_rejects_symlinked_data_directory(monkeypatch, tmp_path):
    data_directory, database_path = configure_paths(monkeypatch, tmp_path)
    target = tmp_path / "real-data"
    target.mkdir()
    try:
        data_directory.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("This platform does not permit creating directory symlinks in the test runner.")

    with pytest.raises(container_entrypoint.ContainerEntrypointError, match="symbolic link"):
        container_entrypoint.prepare_database_storage(
            database_path,
            effective_uid=0,
            change_owner=lambda *_args: None,
            change_mode=lambda *_args: None,
        )


def test_privilege_drop_clears_groups_then_sets_gid_and_uid():
    identity = {"uid": 0, "gid": 0}
    calls = []

    def set_groups(groups):
        calls.append(("groups", groups))

    def set_gid(gid):
        calls.append(("gid", gid))
        identity["gid"] = gid

    def set_uid(uid):
        calls.append(("uid", uid))
        identity["uid"] = uid

    container_entrypoint.drop_privileges(
        get_effective_uid=lambda: identity["uid"],
        get_effective_gid=lambda: identity["gid"],
        clear_supplementary_groups=set_groups,
        set_group_id=set_gid,
        set_user_id=set_uid,
    )

    assert calls == [
        ("groups", []),
        ("gid", container_entrypoint.APP_GID),
        ("uid", container_entrypoint.APP_UID),
    ]
    assert identity == {
        "uid": container_entrypoint.APP_UID,
        "gid": container_entrypoint.APP_GID,
    }


def test_privilege_drop_refuses_an_unexpected_non_root_identity():
    with pytest.raises(container_entrypoint.ContainerEntrypointError, match="unexpected user identity"):
        container_entrypoint.drop_privileges(
            get_effective_uid=lambda: 1234,
            get_effective_gid=lambda: 1234,
            clear_supplementary_groups=lambda _groups: None,
            set_group_id=lambda _gid: None,
            set_user_id=lambda _uid: None,
        )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, 8000),
        ("8000", 8000),
        ("1", 1),
        ("65535", 65535),
    ],
)
def test_port_parser_accepts_valid_ports(value, expected):
    assert container_entrypoint._port_from_environment(value) == expected


@pytest.mark.parametrize("value", ["", "0", "65536", "eight-thousand", "８０００", " 8000"])
def test_port_parser_rejects_invalid_ports(value):
    with pytest.raises(container_entrypoint.ContainerEntrypointError, match="PORT"):
        container_entrypoint._port_from_environment(value)
