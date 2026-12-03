from __future__ import annotations

from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ARCHIVE_TIMESTAMP = (2020, 1, 1, 0, 0, 0)


def write_archive_entry(bundle: ZipFile, arcname: str, data: bytes) -> None:
    """Write one file with stable ZIP metadata for reproducible archive assembly."""
    info = ZipInfo(arcname, date_time=ARCHIVE_TIMESTAMP)
    info.compress_type = ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.flag_bits = 0
    bundle.writestr(
        info,
        data,
        compress_type=ZIP_DEFLATED,
        compresslevel=9,
    )
