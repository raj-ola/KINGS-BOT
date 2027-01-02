# KINGS EDGE REFINER — STAGE 04 IMPLEMENTATION BASELINE

**Status:** `STAGE 04 COMPLETE — BASELINE RECORDED; STAGE 05 NOT STARTED`  
**Scope:** KINGS Edge Refiner only  
**Approval:** Owner approval recorded for this bounded Stage 04 package at 2027-01-01T23:07:38+01:00  
**Verification:** 2027-01-01T23:11:26+01:00

## 1. Approval boundary

The current owner instruction approves getting through Stage 04. It is recorded
against the exact bounded scope in
`KINGS_EDGE_REFINER_IMPLEMENTATION_APPROVAL_REQUEST.md`:

- preserve and baseline the existing KINGS Edge worktree;
- verify the implementation file boundary and source hashes;
- run/document static, unit, replay, preflight, and no-write verification only
  when permitted by the next stage;
- keep PEIR export input read-only and Edge evidence storage separate;
- maintain five-minute bounded single-flight collection and 30-day retention
  constraints in the design/configuration contract;
- preserve rollback and disablement evidence.

This baseline does not authorize Stage 05 implementation changes, Docker or
container start, deployment, service start, runtime activation, continuous
ingestion, baseline measurement, orders, credentials, or PEIR/KINGS runtime
changes.

## 2. Repository state

| Item | Recorded value |
|---|---|
| Repository | `C:\Users\user\Documents\KINGS BOT\KINGS-edge-engine-implementation` |
| Branch | `codex/independent-edge-refinement` |
| HEAD | `edcf1c72242c3dbcd25f841efb8a6d8ac5e07139` |
| Remote relation | `origin/codex/independent-edge-refinement` at the same HEAD |
| Worktree | Dirty with pre-existing Edge changes and untracked Edge reports; preserved |
| Unrelated artifact directory | `work/` identified and excluded from the backup archive; not modified |
| PEIR repository | Not modified |

## 3. Permitted and protected scope

### Permitted Edge implementation boundary

The approved file boundary is limited to the Edge contract, collector,
validator, worker, service, preflight, example configuration, runbook, Edge
image definition, dependency declaration, and dedicated Edge tests/fixture:

```text
kings/edge_contract.py
kings/edge_refiner.py
kings/edge_service.py
kings/edge_worker.py
scripts/edge_preflight.py
scripts/run_edge_refiner.py
EDGE_REFINER_INTERFACE.md
EDGE_REFINER_RUNBOOK.md
config.example.json
.env.example
.dockerignore
Dockerfile.edge
docker-entrypoint-edge.sh
requirements-edge.txt
tests/test_edge_contract.py
tests/test_edge_preflight.py
tests/test_edge_service.py
tests/test_edge_worker.py
tests/fixtures/peir_edge_export.synthetic.jsonl
```

### Protected scope

The following remain protected and outside this Stage 04 action:

- all PEIR source, schema, configuration, data, credentials, and runtime;
- KINGS strategy, signal generation, risk, order, execution, credentials, and
  runtime;
- live exchanges/endpoints and all order operations;
- every other bot/project and any shared or cross-bot architecture;
- deployment targets, running services, Docker/container runtime, and host
  infrastructure;
- existing unrelated dirty/untracked files, including `work/` artifacts.

## 4. Source hashes

SHA-256 hashes were recorded from the current worktree. They are evidence of
the baseline only; they do not imply review or deployment.

| Path | SHA-256 |
|---|---|
| `kings/edge_contract.py` | `991A344D8AB85F4F4A4D908DE80503C719A8243ECC0CF5EFFAAD206B60814D7F` |
| `kings/edge_refiner.py` | `AC4C77F1CC837C4A0D7613B80433F35E09F074AB79075EFDAC98D3989E402409` |
| `kings/edge_service.py` | `6C9CC1EAB57B1AFA8EFC39240D50BF9EB945ACF75DC920FC30150F069BF61666` |
| `kings/edge_worker.py` | `4FC2261DA17868B9F48003215F4EE9BC994F669E0696426C8E1BF10B168A76FC` |
| `scripts/edge_preflight.py` | `3EE29B4E71571212F03B5D53BCE910C4D906B62C239DC493B1A8075DB53BC5AD` |
| `scripts/run_edge_refiner.py` | `CF2BCE308B6829CA020104DC4E31AB38688E5F5D576297165FEF3B084C339D6C` |
| `EDGE_REFINER_INTERFACE.md` | `4E420A5B165378DEFE1248314A8E1F479CFAE4EFBC375C31995B98775E076767` |
| `EDGE_REFINER_RUNBOOK.md` | `30C6761781B4459F698D473914BE8700E5E323B592A418DC5140ED221DFFA52B` |
| `config.example.json` | `7F16AF3A9F348CEBA451D20B1DAF4586F978D01B7D58F067F8878E3FC5E6A5A0` |
| `.env.example` | `092FC0D5A714670BAFA2F1CD79665BE3EF58D788021BE6C0FFAA9EC869E88113` |
| `.dockerignore` | `082C50B1FD3C6235209C305A56B7BF5F4F406FE15425DD3F208DD18270E2836C` |
| `Dockerfile.edge` | `0B6A894B4D524652CDABC97C29D6808787C57A051E3573D7EED93279E0738B3A` |
| `docker-entrypoint-edge.sh` | `2566C1587A46D9EE995EBA4B903FAFB906A1933D579B966B02CFF68E8108E213` |
| `requirements-edge.txt` | `ED58F33BA0120A0986BDABD19A6BE0C75ECE9F7187ABAE199FADC122177A4879` |
| `tests/test_edge_contract.py` | `8DB902A839785AB194CA3957BCB27575DEF93AD56CD8205FC9281328428C3248` |
| `tests/test_edge_preflight.py` | `20E290B2866377D776A0D047B2A6FA14F85D1A0A6A4C0266A23F7623DB680895` |
| `tests/test_edge_service.py` | `7D35A41A19F9862A8F8D739D0EF096FF544224AE9535F8BC8D14D5837520BF09` |
| `tests/test_edge_worker.py` | `0A06EC1E3D4C6C6494D85D5BF3CEE1BCDE5F33EBBF46EE1DA251428FAA72FB4A` |
| `tests/fixtures/peir_edge_export.synthetic.jsonl` | `0D521EF85DD5EFC3B7FBB66BFA34D24307BCAADC2AAF9D54BBB4D58C35FFB8CD` |

## 5. Verified backup and rollback

No repository-specific backup script was found. A non-destructive snapshot was
created under:

`C:\Users\user\Documents\Codex\2027-01-01\commit-and-push-all-43-staged\outputs\stage4-baseline-20270101-230500`

| Artifact | Purpose | SHA-256 |
|---|---|---|
| `kings-edge-history.bundle` | Complete Git ref/history backup | `FD02C5F9CA3182E13C34E43223E0733ABFF74F37DD66FC758A6FD993A2B2F63A` |
| `kings-edge-worktree-changes-structured.zip` | Repository-relative snapshot of 40 changed/untracked Edge paths, excluding `work/` | `0AEF47EE25D57D522C5F771A6C440F902A3586FB20EEB567613363A4EA9FAD7` |

Rollback for this baseline is non-destructive: retain the current worktree,
restore from the structured snapshot if a file-level recovery is required, or
restore committed history from the Git bundle. No rollback action was needed.

## 6. Pre-change test baseline

The prior recorded baseline in `KINGS_EDGE_REFINER_TEST_EVIDENCE.md` is reused;
it was not rerun during Stage 04:

| Check | Prior result | Classification |
|---|---|---|
| Targeted Edge tests | `17 passed, 1 warning` | Tested local evidence |
| Full repository regression | `256 passed, 1 warning in 46.26s` | Tested local evidence |
| Synthetic preflight | PASS | Pipeline/synthetic evidence |
| Dedicated image build | PASS, digest recorded | Prior build evidence; no build in Stage 04 |
| Disposable synthetic smoke | PASS, four protected endpoints | Synthetic evidence; no runtime action in Stage 04 |
| Source mutation/no-write | Not run against PEIR/KINGS runtime | Correctly not authorized |
| Performance validation | BLOCKED | No genuine closed-outcome sample |

## 7. Required evidence for the next stage

Stage 05 may begin only under a separate explicit authorization or a decision
that clearly covers Stage 05’s exact implementation actions. It must use the
baseline hashes above, run the approved test set, record defects/fixes and
regression results, and preserve the no-write/read-only boundaries. It must not
be called operational or a pilot until the later PEIR, export, outcome,
independent-review, and activation gates are closed.

## Stage 04 result

`PASS — APPROVAL BOUNDARY, BASELINE, BACKUP, HASHES, ROLLBACK, AND TEST BASELINE
RECORDED.` Stage 05 implementation and all runtime actions remain outside this
completed Stage 04 package.

