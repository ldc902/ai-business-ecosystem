# Stage 09C — Local SQLite backup and verification

**Status:** merged through PR #75 as commit `c62114e5ce41bf888555445e5f05fa5c1069795a`. PR and post-merge checks passed on Python 3.11 and 3.12 (504 tests per version) plus Cloudflare Pages. The command is local-only and does not upload, publish, or schedule backups.

## Objective

Provide a safe on-demand snapshot format for the complete application SQLite database, including task history, queue/scheduler state, evidence, claims, human reviews, and approval records stored in that database.

## Commands

Create a snapshot:

```bash
ai-ecosystem-db-backup create \
  --source ./data/ai_company.sqlite3 \
  --output /secure/off-volume/path/ai-ecosystem-backup.zip
```

Verify it:

```bash
ai-ecosystem-db-backup verify /secure/off-volume/path/ai-ecosystem-backup.zip
```

The `--source` default is `DATABASE_PATH` (or `./data/ai_company.sqlite3` when unset). The output must be an explicit path. Existing archives are not overwritten unless the operator passes `--force`.

## Integrity guarantees

- Uses SQLite's online backup API to create a consistent snapshot while the application database may be open.
- Packages only `database.sqlite3` and a small JSON manifest in a ZIP archive.
- Manifest records format/version, UTC creation time, database byte size, SHA-256 digest, and the successful SQLite integrity-check marker. It does not include the source path or application data.
- Verifies ZIP CRC, exact archive member names, manifest metadata, database size, SHA-256, SQLite file header, and `PRAGMA integrity_check`.
- Uses temporary files and an atomic destination commit; overwrite is opt-in.
- Supports database snapshots up to 2 GiB.
- No LLM, network, Railway API, cloud artifact, or third-party backup service is used.

## Data handling and limitations

The ZIP contains the **entire application database** and may therefore include prompts, task results, audit records, research evidence, or owner-entered information. Treat it as sensitive. Store it outside the live database volume, restrict filesystem access, and transfer it only through an approved secure process. Do not commit it to Git, attach it to public issues, or upload it as a general CI artifact.

The verify command does not restore a database, decrypt archives, encrypt archives, or prove the backup can be restored into a production environment. Stage 09D adds a separate local restore-to-new-path command for isolated recovery drills; it never overwrites an existing database or changes the live application's database path. A production cutover remains a separate change-control operation and must be performed against a copy with the application stopped. Railway volume backups should still be configured in the dashboard after infrastructure is provisioned; this CLI is an additional operator-controlled snapshot, not a replacement for offsite backup policy.

The command does not run automatically. It does not add a scheduler job that copies sensitive database content to another service.

## Validation

Tests cover a snapshot with committed WAL data, archive verification, digest mismatch, unexpected ZIP members, invalid/missing source files, overwrite protection, and CLI behavior. CI must pass on supported Python versions before the stage is marked complete.