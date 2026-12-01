from __future__ import annotations

import csv
import io
import os
import re
import subprocess
from pathlib import Path


_SID_PATTERN = re.compile(r"^S-\d+(?:-\d+)+$")


def restrict_windows_directory_to_test_principals(path: Path) -> None:
    """Give a fresh test directory a private NTFS DACL on Windows.

    chmod(mode=0o700) does not configure NTFS permissions. Remove inherited
    entries and grant access only to the current process user, SYSTEM, and
    local Administrators. OWNER RIGHTS applies only to the verified directory owner;
    CREATOR OWNER is inherit-only for child entries.
    """
    if os.name != "nt":
        return

    identity = subprocess.run(
        ["whoami", "/user", "/fo", "csv", "/nh"],
        check=True,
        capture_output=True,
        text=True,
    )
    records = list(csv.reader(io.StringIO(identity.stdout)))
    if not records or len(records[0]) != 2:
        raise RuntimeError("Could not determine the Windows test user's SID.")
    owner_sid = records[0][1].strip()
    if not _SID_PATTERN.fullmatch(owner_sid):
        raise RuntimeError("Windows returned an invalid test-user SID.")

    # Hosted Windows runners can create test directories with an owner SID
    # different from the process token's user (notably their built-in admin account).
    # Bind this fresh test-only directory's owner explicitly before validating it.
    subprocess.run(
        ["icacls", str(path), "/setowner", f"*{owner_sid}"],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [
            "icacls",
            str(path),
            "/inheritance:r",
            "/grant:r",
            f"*{owner_sid}:(OI)(CI)(F)",
            "*S-1-5-18:(OI)(CI)(F)",
            "*S-1-5-32-544:(OI)(CI)(F)",
            "*S-1-3-0:(OI)(CI)(IO)(F)",
            "*S-1-3-4:(F)",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
