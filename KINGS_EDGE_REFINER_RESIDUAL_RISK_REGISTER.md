# KINGS Edge Refiner — Residual Risk Register

**Reviewed:** 2027-01-02T10:34:20+01:00  
**Scope:** KINGS Edge Refiner only  
**Stage:** 10 bounded isolated operational-readiness verification

| ID | Severity | Residual risk | Evidence | Required disposition | Status |
|---|---|---|---|---|---|
| RR-08-001 | Medium | Development PEIR file is OS-writable by the local user; isolated Edge target mount control is now verified | ACL shows `RAJKUTA\\user FullControl`; isolated Edge inspect shows export bind `RW=false` and read-only root | Preserve the read-only source-mount evidence in any future deployment | PARTIAL — isolated target pass; production deployment control remains open |
| RR-08-002 | Medium | Sustained production capacity is not demonstrated; bounded isolated repeat evidence now exists | 10/10 isolated passes, 35.86s total, 2.25–5.31s each; 3.28% CPU and 35.62 MiB sample | Obtain target-specific sustained capacity approval if deployment is proposed | PARTIAL — bounded local capacity only |
| RR-08-003 | Medium | Target recovery/backup is not production evidence; isolated restart and restore now pass | Disposable Edge restart readiness 200; restored SQLite integrity `ok` | Retain isolated evidence and repeat in any approved target environment | PARTIAL — isolated recovery/backup pass |
| RR-08-004 | Low | Starlette/httpx TestClient deprecation warning remains | 27-test and 256-test runs each emitted one warning | Update test dependency/harness in a separate maintenance change | OPEN — non-blocking |
| RR-08-005 | Medium | Ruff, mypy and pip-audit are unavailable locally | Stage 06/08 tool availability checks | Install approved tools and rerun before release review | OPEN — tooling |
| RR-08-006 | Medium | Shared KINGS `.env.example` contains unrelated secret-name placeholders | No values exposed; Edge config does not consume them | Use an Edge-specific allowlisted env file; do not deploy the shared example | OPEN — documentation/deployment |
| RR-08-007 | High | PEIR formal acceptance and independent review remain open even though local runtime readiness now passes | PEIR acceptance reports; `/live`, `/ready`, `/health` 200 after replacement | PEIR owner/reviewer must close formal acceptance against the verified release and evidence | OPEN — external dependency |
| RR-08-008 | High | Live PEIR contains 21 closed KINGS execution fragments, with 8 lacking provider P&L; direct BloFin capture shows quantity scale and provider-identity mismatches | `KINGS_PROVIDER_OUTCOME_RECONCILIATION_REPORT_20270102.md`, `KINGS_BLOFIN_DEMO_POSITION_HISTORY_20270102.jsonl` | Resolve PEIR quantity/identity mapping and reconcile provider positions, fills, fees, funding, and P&L without double counting | OPEN — analytical dependency |
| RR-08-009 | Medium | Owner independent-review sign-off is recorded, but PEIR formal operational acceptance remains open | `PEIR_INDEPENDENT_REVIEWER_OWNER_ACCEPTANCE_20270102.md`; live PEIR readiness 200 after replacement | PEIR must close formal acceptance conditions | PARTIAL — owner sign-off recorded; PEIR acceptance open |
| RR-08-010 | High | Corrected PEIR residual-attribution runtime is now deployed locally, but historical closed-fragment reconciliation remains incomplete | EV-076; 21 closed fragments, 8 null P&L, 6 unmatched activity rows | Obtain stable provider IDs or owner-approved reconciliation artifact; do not freeze a baseline until exact joins pass | OPEN — analytical dependency |
| RR-10-001 | Medium | Backups are local to the same host; off-device recovery has not been proven | EV-078; primary and secondary local copies with hashes | Copy the verified backup to an encrypted off-device or offline target and perform a restore drill | OPEN — recovery boundary |
| RR-10-002 | Medium | PEIR checkout contains unrelated dirty UI/auth/runtime work beyond the verified netting fix | PEIR `git status`; full suite passed but scope is not independently release-reviewed | Keep unrelated changes out of the netting-fix release; audit and commit them separately | OPEN — change-control boundary |
| RR-09-001 | Medium | Cooperative cancellation cannot forcibly interrupt a genuinely blocked filesystem or SQLite operation | Stage 09 code review; cancellation checkpoints and bounded grace are implemented | Exercise in an approved target environment; retain degraded readiness and no-close-on-active-worker behavior | OPEN — target recovery evidence |
| RR-09-002 | Medium | The current artifact is reproducible only for the verified Linux/amd64 target; another architecture would need a separate lock and build | `requirements-edge.lock` passed pip `--require-hashes`; `kings-edge:stage9-locked` rebuilt successfully with manifest `sha256:0c51d0e41e013e01d00ea3e4e411f9231358e18ec4b7d20af9165dcc18558ffb` | Keep the lock and artifact digest with the release record; create a separate verified lock for any different target architecture | RESOLVED — local release evidence; not deployed |

## Risk conclusion

No unresolved local Critical/High Edge implementation defect remains after the
Stage 09 correction and independent re-review. The PEIR residual-attribution
recurrence defect and local runtime safety gate are resolved. RR-08-007,
RR-08-008, RR-08-010, RR-10-001, RR-10-002, and target-environment risks remain
material operational, analytical, recovery, or change-control gates.
No risk entry authorizes deployment, activation, trading, or automatic
recommendation application.

