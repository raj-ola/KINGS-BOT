# KINGS Edge Refiner — Backup Manifest

**Created:** 2027-01-02T11:25:00+01:00
**Primary:** `C:\Users\user\Documents\Codex\_backups\KINGS_EDGE_PEIR_FULL_20270102_1125`
**Secondary:** `C:\Users\user\Documents\Codex\_preserved-artifacts\KINGS_EDGE_PEIR_FULL_20270102_1125`

## Contents

- KINGS Edge repository, including committed source and evidence files;
- PEIR repository, excluding secret files and local virtual environment/cache
  directories;
- KINGS local runtime data bind directory;
- PEIR named volume `peir-data` as a compressed archive;
- committed, verified, and rollback Docker images;
- Edge evidence output package;
- SHA-256 manifest covering 379 source, runtime, image, and evidence files.

## Key hashes

| Artifact | SHA-256 |
|---|---|
| `docker-images/peir-data-volume-final3.tar.gz` | `F5B5B63736D2385A145BD3C69A8136C1D221E0BB63FB7A340173DA0FFCC1DA8A` |
| `docker-images/verified-images-final3.tar` | `696403205C94FBC719EA7A46C6FDC4E0C01998E465DA354A55401DF2A40920DB` |
| `BACKUP_SHA256_MANIFEST.csv` | `0167B686D95E1FAE2A6DBFCA1AB9C339CDEF9A21633AFFB96707E4E9715B1C9C` |

## Protection limits

The backup is verified and duplicated locally, but both copies are on the same
host. This is not protection against host-disk failure, ransomware, or account
compromise. The remaining recovery action is to copy the manifest and backup to
an encrypted offline or separately managed target and perform a restore drill.
Portable backup archives intentionally exclude credentials and secret files;
those require a separately managed secret-store backup procedure.

The final images archive includes `peir:dev` from the pushed PEIR release,
`peir:release-final7-20270102`, `kings:local`, and the tested but inactive
`kings-edge:full-audit-20270102` artifact. The PEIR volume archive was created
from the live named volume after the final readiness check. A read-only archive
listing and restore check passed: the archive restored into a temporary volume
and SQLite returned `integrity_check=ok`; the temporary volume was removed.
No off-device target was configured by this task.

The CSV intentionally excludes this narrative manifest document and the CSV
itself to avoid a self-referential hash cycle; the excluded narrative remains
present in both backup copies.
