# KINGS Edge Refiner — Backup Manifest

**Created:** 2027-01-02T10:46:46+01:00  
**Primary:** `C:\Users\user\Documents\Codex\_backups\KINGS_EDGE_PEIR_FULL_20270102_1015`  
**Secondary:** `C:\Users\user\Documents\Codex\_preserved-artifacts\KINGS_EDGE_PEIR_FULL_20270102_1015`

## Contents

- KINGS Edge repository, including committed source and evidence files;
- PEIR repository, excluding secret files and local virtual environment/cache
  directories;
- KINGS local runtime data bind directory;
- PEIR named volume `peir-data` as a compressed archive;
- committed, verified, and rollback Docker images;
- Edge evidence output package;
- SHA-256 manifest covering 1,736 portable backup files.

## Key hashes

| Artifact | SHA-256 |
|---|---|
| `docker-images/peir-data-volume-final.tar.gz` | `3ED873BA345E939D69D6941CBFE8F7C2DA576F2ED39E861F34C4BE03CD5E56A1` |
| `docker-images/verified-images-final.tar` | `D2F35E865C9E7FD8C3FDDA9625F66A2428B8551331F15A68DEABDA79A18C3968` |
| `BACKUP_SHA256_MANIFEST.csv` | `77714C0CF8ABA59D1CE4032AA5C29569241A4491396AD9497EAAF00DB42DC9B4` |

## Protection limits

The backup is verified and duplicated locally, but both copies are on the same
host. This is not protection against host-disk failure, ransomware, or account
compromise. The remaining recovery action is to copy the manifest and backup to
an encrypted offline or separately managed target and perform a restore drill.
Portable backup archives intentionally exclude credentials and secret files;
those require a separately managed secret-store backup procedure.
