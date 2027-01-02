# KINGS Edge Refiner — Backup Manifest

**Created:** 2027-01-02T10:34:20+01:00  
**Primary:** `C:\Users\user\Documents\Codex\_backups\KINGS_EDGE_PEIR_FULL_20270102_1015`  
**Secondary:** `C:\Users\user\Documents\Codex\_preserved-artifacts\KINGS_EDGE_PEIR_FULL_20270102_1015`

## Contents

- KINGS Edge repository, including uncommitted source and evidence files;
- PEIR repository, excluding secret files and local virtual environment/cache
  directories;
- KINGS local runtime data bind directory;
- PEIR named volume `peir-data` as a compressed archive;
- verified and rollback Docker images;
- Edge evidence output package;
- SHA-256 manifest covering 1,691 portable backup files.

## Key hashes

| Artifact | SHA-256 |
|---|---|
| `docker-images/peir-data-volume.tar.gz` | `EC9F59FBE1EECA20229A67A9069DA121D9685FFED3BF941C0CE6E73D110EC534` |
| `docker-images/verified-images.tar` | `BE2ECFC52F8D056CCA852482E45871CBF12B8BB96C751861AE1C95335AF9004C` |
| `BACKUP_SHA256_MANIFEST.csv` | `66FE6D1211AFA06BD55B80E3BA27CDDCAD75CC224C6412EFB9668CEB459AB727` |

## Protection limits

The backup is verified and duplicated locally, but both copies are on the same
host. This is not protection against host-disk failure, ransomware, or account
compromise. The remaining recovery action is to copy the manifest and backup to
an encrypted offline or separately managed target and perform a restore drill.
Portable backup archives intentionally exclude credentials and secret files;
those require a separately managed secret-store backup procedure.
