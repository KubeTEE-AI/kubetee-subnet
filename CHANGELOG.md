# Changelog

All notable changes to this project are documented here. The project follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) conventions; release
and versioning policy lives in
[RELEASE-AND-VERSIONING.md](./RELEASE-AND-VERSIONING.md).

## [Unreleased]

### Added

- CI: ruff correctness gate (undefined names / syntax class) alongside the
  existing black format check.
- CI: pytest coverage gate (`--cov-fail-under=80`; baseline ~84% at adoption).
- CI: `zizmor` workflow-security job (scoped to this repo's workflows).
- CI/release: all GitHub Actions pinned to full commit SHAs.
- Release image: SLSA build provenance + SBOM attestation
  (`actions/attest-build-provenance`), verify with
  `gh attestation verify oci://ghcr.io/kubetee-ai/kubetee-validator:<tag>`.
- Dependabot root entry moved to the `uv` ecosystem so `uv.lock` regenerates
  with manifest bumps (2026-11-27).
- Dependabot security updates + secret scanning + push protection enabled
  (2026-11-27).
- Branch protection on `main` (required checks, linear history, no force
  push).
- Stale issue/PR bot and `dependencies` / `submodule` labels.

### Fixed

- `chain_state.py` / `validator.py`: the miner emission pool is the miner
  slot's part of the combined metagraph emission, `miner / (validator +
  miner)` from the live emission weight vector, read every cycle (last good
  value kept on a failed read). The fixed `0.5` was only right while the two
  slots are equal; moving part of the miner slot to gamma shares (validator
  41% / miner 39%) would have paid every miner 2.5% under its USD target.
  No change while SN90 runs 41/41 (live read 2026-12-05: `0.5`).
- `validator.py`: import `resolve_card` from `price_card` — the non-hippius
  card-resolution path raised `NameError` at runtime (latent bug found by the
  new ruff gate).

### Documentation

- Attestation docs: Phase 6 rollout **step 6 contract reconciliation** —
  `ATTESTATION-PHASE6-TRUST-BOOTSTRAP.md` (delivery matrix + blocked step 2),
  `ATTESTATION-SPEC-v2.md`, `CLIENT-FACING-ATTESTATION.md`,
  `EAST-WEST-ATTESTED-MTLS.md` and `ATTESTATION-REFERENCE-MEASURES-SGLANG.md`
  now state the exact current contract: live v2 gateway per-boot **evidence-key**
  binding and chained registry v3, with the KBS-released TLS serving identity,
  backend per-boot evidence keys, RA-TLS `TEEAttestation` step 2 (blocked — no
  authoritative SNP-capable CCC encoding; Intel-only tags/OID, c8s armTLS vendor
  OID and gm-miner dstack are mutually incompatible), RFC 9261 / Silicon-LTK
  binding, and AMD `CHIP_ID` pinning all explicitly **open**. Legacy v1
  examples are labeled historical, stale LiteLLM release claims corrected to
  `1.110.2-kubetee.8`, and duplicate section identifiers resolved. **This is
  documentation completion of step 6 only** — it does not mark Phase 6 (or
  steps 2/4) implemented, does not substitute for signed `CHIP_ID` publication,
  deployment or live read-back, and does not claim zero-operator trust.
- CoRIM reference values: safe multi-record CoRIM **set** publication
  (schema `kubetee.tee-reference-values-set/1`, per-record generation bound to
  one registry revision) and RVPS ingest **preparation** in
  `scripts/build-tee-reference-values-corim.py` with
  `tests/test_reference_values_ingest.py` (detached Ed25519 signature verified
  before any message exists, sidecar digests, registry revision/transition-hash
  binding, active-record coverage). AMD `CHIP_ID`/custody schema
  (`active[]`/`revoked[]`/`capture`, separate `machine_custody`) and verifier
  `CHIP_ID` matching are likewise local implementation + tests (website
  publisher + Rust verifier). **All of this is local code and tests only**:
  prepared `RegisterReferenceValue` messages (no live RVPS registration
  performed or claimed), no signed production identity publication, no
  deployment and no live read-back.

## [1.3.3] and earlier

See git history and [RELEASE-AND-VERSIONING.md](./RELEASE-AND-VERSIONING.md).
