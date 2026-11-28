# Stage 09D — Safe SQLite restore to a new path

**Status:** merged through PR #76 as commit `6d9ff417b0500376063b38f789460e419deae6e8`. PR and post-merge checks passed on Python 3.11 and 3.12 (509 tests per version) plus Cloudflare Pages. This is a local recovery utility, not an automatic database cutover.

## Objective

Prove that a verified backup can be reconstructed as a usable SQLite database without replacing any existing database.

## Command

```bash
ai-ecosystem-db-backup restore \
  --archive /secure/off-volume/path/ai-ecosystem-backup.zip \
  --output ./recovery/ai_company-restored.sqlite3
```

The destination parent directory is created when needed. The destination database file itself must not exist. The command refuses an existing file, a symlink destination, or a destination identical to the backup archive. There is no `--force` option for restore.

## Safety and integrity behavior

- Reuses the same exact-member, size-bound, ZIP CRC, manifest, SHA-256, SQLite-header, and `PRAGMA integrity_check` verification path as `verify`.
- Reads the archive once, stages the database into a private temporary directory located on the destination filesystem, and rechecks its integrity.
- Commits the staged database to the requested path with an atomic no-overwrite hard-link operation. If another process creates the destination first, the command refuses to replace it.
- Never edits, deletes, attaches, or replaces the live application database. It does not rewrite `DATABASE_PATH`, change Railway variables, or restart a process.
- Reports `live_database_overwritten=false` in its result.

## Recovery procedure

1. Keep the live application stopped before any operator-managed recovery or cutover exercise.
2. Restore into a new, separate path.
3. Independently inspect the restored copy and application-specific tables before using it.
4. Treat switching `DATABASE_PATH`, replacing an existing database, deploying, or restarting services as a separate change-controlled operation requiring an explicit owner decision and a fresh verified backup.
5. Keep the original archive and original database untouched until recovery has been checked.

The command is intentionally not an in-place restore tool. It is suitable for a safe restore drill to an isolated file, but passing its integrity checks does not prove business-level correctness, complete application compatibility, or a production cutover.

## Validation

Tests cover successful restore of real table rows, SQLite integrity on the recovered copy, corrupt archive rejection before destination creation, refusal to overwrite an existing file, archive/destination path collision, and the CLI entry point. CI must pass on Python 3.11 and 3.12 before this stage is marked complete.