# Changelog

All notable changes to this project are documented here. The project follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) conventions; release
and versioning policy lives in
[RELEASE-AND-VERSIONING.md](./RELEASE-AND-VERSIONING.md).

## [Unreleased]

### Documentation

- `TOKENOMICS.md` is rewritten as a short explanation of how SN90 tokenomics
  works. It keeps the emission split and drops block numbers, totals, earlier
  vectors and code references; its three diagrams are simple top-down flows.
- `TOKENOMICS.md`: the corporate structure names no miner operator. Miners are
  external operators who compete for the miner pool under identical rules; the
  subnet owner runs no miner. The concentration, mitigation and
  wash-consumption sections state the same rules for every miner.
- `TOKENOMICS.md`: the "Why the recycle comparison is retained" subsection is
  removed; SN90 burns both service revenue and unused miner emission.
- `TOKENOMICS.md`: the Cross-Subnet Consumption Loop describes Gamma as it
  runs under runtime 600 (mint for SN90 buys and burns SN90 Alpha, credited
  TAO inflow, USD-valued credit spent at SN90's service). The recycle model
  is rewritten for burn: the spend leg, the DePIN crossover (now circulating
  supply) and a burn coverage ratio. "TAO on Base" becomes "Payments from
  Base", which waits for the Subtensor bridge; the README and
  `COMPETITIVE-PRICING.md` say the same.
- `TOKENOMICS.md` revised as a whole to the state on 2026-12-20: Gamma
  mechanics read against runtime 600, SN90 on root's gamma whitelist, the
  gamma credit deposits (no daily spend cap since 2026-12-09, spent at those
  subnets' services), current Gamma totals, and corporate structure headings
  that name no miner operator.

## [1.7.2] - 2026-12-21

### Changed

- SDK: bittensor 11.3.16 and bittensor-core 0.1.23 (from 11.3.15 /
  0.1.22), the pair for runtime spec 601. Prices, weights and the
  validator's chain calls are unchanged from 1.7.1.

## [1.7.1] - 2026-12-20

### Fixed

- The validator dashboard and the `kubetee_pricing_source` metric label name
  the rule `shared-three-provider-average-floor`. They said
  `shared-three-provider-110-floor`, a name left from an earlier rule. The
  price rule and the weights are unchanged from 1.7.0.

## [1.7.0] - 2026-12-20

A 1.6.x validator and a 1.7.0 validator set different weights from the same
snapshot; Watchtower on the v1 tag upgrades a validator within the hour.

### Changed

- SDK: `bittensor` 11.3.15 and `bittensor-core` 0.1.22 (from 11.3.12 and
  0.1.19), the newest stable releases, paired with runtime 509 and 600.
- GPU price rule: each class is now priced at
  `max(floor, average(targon, lium, chutes))` instead of
  `max(floor, 1.05 x highest(targon, lium, chutes))`. No premium is added. A
  provider with no value for the class, or a value of zero, is left out of
  the average, so one or two providers still give a price. The manual floor
  stays and there is still no card ceiling. The legacy `lium_pricing` rule
  (`max(static floor, 1.10 x highest(Lium, Targon))`) is unchanged.
- Log lines, the dashboard and comments call the withheld miner emission
  burned: SN90's `RecycleOrBurn` setting is `Burn` since 2026-12-20 (read at
  block 9,765,271). The validator still sets everything miners do not earn as
  weight on the owner UID; the chain now burns it instead of recycling it.

### Documentation

- The average price rule, SN90's 2026-12-20 emission split (owner 18%,
  validators 50%, miners 32%, no gamma emission share; root stakers paid
  about 17.7% of emission from the validator slot) and the burn of withheld
  miner emission are documented in `COMPETITIVE-PRICING.md`, `TOKENOMICS.md`,
  `README.md`, `CONTRIBUTING.md` and `validator/README.md`. KubeTEE made
  these three changes to favor the stakers of the SN90 token and improve the
  economics of the subnet. `TOKENOMICS.md` states what burning means under
  subtensor `v600`: burned alpha is destroyed and still counts toward SN90's
  alpha issuance, so the halving schedule is not delayed and that alpha is
  never minted again; neither setting changes SN90's share of TAO emission,
  and withheld miner emission carries no emission penalty. The miner pool
  share is now 32 / 82. `COMPETITIVE-PRICING.md` gains a worked example from
  the live snapshot of epoch 27125.
- Phase 1 docs no longer mention a subnet-owner miner: only external miners
  are onboarded and scored, and the owner runs the control plane and no miner.
  `TOKENOMICS.md` gains "What the subnet owner pays for" (the AMD SEV-SNP CPU
  confidential cluster, production and staging: gateway, MCP servers, Skills
  Hub and CoCo Trustee / KBS today, A2A planned; and a separate Rancher /
  Fleet management cluster), linked from the README.
- Corrections: Rancher / Fleet runs on a separate management cluster that is
  not a TEE today (a confidential cluster is planned, now a Phase 2 roadmap
  item), and the README no longer says it runs in a TEE. MCP is live on the
  gateway; only `/a2a` and Armada-backed jobs remain future work.
- Roadmap: Confidential model catalogue, Agent Skills Hub and the Desearch
  SN22 search tool are ticked; the catalogue's per-model sub-items are
  replaced by a link to the public Model Hub. Removed: the Armada
  carry-over item, the binary infrastructure validator gate, permissionless
  no-KYC token usage and Phase 1 Alpha / TAO paid jobs (paid jobs stay
  Phase 2); links that pointed at them now point at Phase 2.
- `COMPETITIVE-PRICING.md` rewritten to match validator v1.5.0: the shared
  three-provider `market.json` (Targon PAYOUT/h, Lium Earned p75, Chutes
  24 h payout median) and `max(floor, 1.05 x highest)` with no card
  ceiling. Lium and Chutes are documented as live; only the demand-driven
  target price and price-competitiveness scoring remain design. Hopper
  classes (H100, H200) are removed: SN90 is Blackwell-only.
- `NEMO-AND-SUBNETS-INTEGRATIONS.md`: the Agent Skills Hub is
  described as live (subnet skill sources stay planned); the dated SN11 /
  SN121 emission-status sentence is removed; new candidate rows for Vidaio
  (SN85, hosted MCP video tools, planned) and Yanez (SN54, MIID identity
  and Pulse human approval, planned with the agent harness gateway).
- Emission vector and Gamma docs match the 2026-12-08 on-chain change
  (Finney block 9679905, runtime 499). `TOKENOMICS.md` gains a "Current
  emission vector and gamma emission shares" section: owner 18%, validator
  41%, miner 33% (the chain minimum), gamma emission shares 8% (SN28 3.75%,
  SN64 3.75%, SN22 0.50%), owner-configurable and changeable; 18/41/41 is kept
  as the chain default. It states what a gamma share does (sells SN90 alpha
  into SN90's pool, buys and burns the target subnet's alpha, credits the
  owner's non-redeemable deposit there; deposits paused, nothing spent yet),
  that SN90 is not on root's gamma whitelist, and the miner-pay effect at the
  33% floor (pool share 0.4459; when miners' USD targets exceed the pool,
  each is paid pro rata under target and the unused remainder falls toward
  zero).
- The Gamma rail is documented as a live service-revenue burn path: a
  customer's Gamma mint for SN90 burns SN90 Alpha (`do_mint_gamma`,
  `do_mint_gamma_with_stake`), and SN90's Gamma service is published at
  `llm.kubetee.ai/gamma/services.json`. Other payment rails stay not
  implemented. Inbound Gamma (a burn of SN90 Alpha) and the outbound gamma
  emission shares (an emission-funded sale of SN90 Alpha) are kept separate.
- `README.md` and `validator/README.md`: the owner's emission is its
  configured owner slot plus the gamma shares, not a protocol-fixed 18%; the
  miner pool and fresh-vector skip from v1.5.0; the UID 56 code exception is
  recorded as removed in v1.5.0.
- `TOKENOMICS.md` mechanics corrected against runtime 499: Gamma is
  transferable between coldkeys (`do_transfer_gamma`) but not redeemable;
  `RecycleOrBurn` does not change `MinerBurned` or SN90's emission share;
  burn and recycle have the same immediate liquid-supply effect and differ
  only in restored issuance capacity; the emission vector carries gamma
  shares besides its five slots.
- Gamma service credit is disclosed in one place (`TOKENOMICS.md`,
  "Disclosure: gamma service credit": 8% of new emission, SN28/SN64/SN22,
  held in the owner coldkey's deposits, funded by selling emission-minted
  SN90 Alpha into SN90's pool, non-redeemable, transferable under v499, no
  expiry, no ceiling today). The no-treasury claims are narrowed to what
  stays true (no treasury funded by unused miner emission, no customer
  deposit or wallet custody, no token sales against promises); the broad
  "nothing accumulates" claims are removed, and fact pattern 3 states the
  gamma conversion as a protocol-executed sale whose characterization is for
  counsel.
- Recycle stays the `RecycleOrBurn` setting; the docs say it only delays the
  issuance-driven halving and that burn is the terminal alternative.
- README roadmap: the Gamma integration item is ticked.

## [1.6.2] - 2026-12-13

### Changed

- Lium is read through the saved query of its public dashboard ("Price your
  GPUs", panel "Utilisation and earnings by GPU type, last 7 days"). Lium no
  longer runs other queries without signing in. The statistic is unchanged:
  Earned p75 per GPU type, B300 from the SXM6 AC row only.
- If Lium changes that query, or its answer lacks the expected columns, has
  a GPU type with fewer than 3 nodes or a rate that is not a number between
  0 and 100 USD per GPU-hour, the read stops and the last rates are carried
  as in 1.6.1. Only the publishing validator is affected.

## [1.6.1] - 2026-12-13

### Fixed

- The publishing validator no longer stops when Lium is unreachable and it
  has no accepted previous snapshot (a new pod after an upgrade, or after an
  outage of more than one epoch). It carries Lium's last rates from the
  published `market.json`, with their true source epoch, or publishes
  without Lium.
- `market.json` written by 1.6.0 kept Hopper rows in `targon_raw`, so
  validators on 1.4.x and 1.5.0 rejected it. 1.6.1 publishes rewarded
  classes only. Do not run 1.6.0 as the publisher.

### Added

- Lium rates older than 140 epochs (7 days) are no longer carried; the class
  is then priced from Targon, Chutes and the floor
  (`KUBETEE_LIUM_MAX_AGE_EPOCHS`).
- A WARNING and three gauges per provider when an observation is older than
  3 epochs or the provider is absent: `kubetee_market_source_age_epochs`,
  `kubetee_market_source_classes`, `kubetee_market_source_stale`
  (`KUBETEE_MARKET_STALE_WARN_EPOCHS`).

## [1.6.0] - 2026-12-13 (withdrawn; use 1.6.1 or later)

### Changed

- Hopper GPUs (H100, H200) are no longer rewarded. They are not counted, have
  no price and earn no weight; a cluster needs a B200, B300 or RTX6000 worker
  to be ready. `market.json`, `price-card.json`, `payout.json` and the
  dashboard carry no Hopper entry.
- Targon input: when no node is paid for a class (no positive `PAYOUT/h`), the
  validator uses the Target price (`targetPrice`) of the class's TDX VM row.
  With no Target price either, Targon gives no price for that class. Maximum
  is no longer a fallback. The legacy v1.3.x `payout.json` stays Maximum-only.
- `market.json` stays version 3.
- SDK: bittensor 11.3.11 and bittensor-core 0.1.18 (from 11.3.8 / 0.1.15).
  This is the pair published with subtensor v501 (runtime 500 and 501:
  `transaction_version` 3).
- Base image: `python:3.14.11-slim-trixie`, pinned by digest.

## [1.5.0] - 2026-12-08

### Added

- Validator metrics, exported every cycle: `kubetee_validator_miner_burned_ratio`
  (`MinerBurned(90)` from chain storage), `kubetee_validator_miner_emission_share`,
  `kubetee_validator_emission_slot_share{slot}`, `kubetee_validator_gamma_share{target_netuid}`,
  `kubetee_validator_gamma_share_total`,
  `kubetee_validator_emission_vector_reads_total{outcome}`,
  `kubetee_validator_emission_vector_last_success_timestamp_seconds`,
  `kubetee_validator_miner_pool_usd`, `kubetee_validator_miner_owed_usd` and
  `kubetee_validator_miner_underpayment_ratio` (owed / pool; above 1 every
  miner is paid pro rata under its USD target).
- The whole emission vector is read every cycle (five slots and every gamma
  share, in exact parts) and checked to sum to u64::MAX, as the chain
  requires; a read that does not is discarded and the last good vector kept
  (`kubetee_validator_emission_vector_parts_deviation`).
- A slot change between cycles is logged (`emission vector changed …`) and
  counted (`kubetee_validator_emission_vector_changes_total{slot}`,
  `…_last_change_timestamp_seconds`, `…_chain_last_change_block`).
- Miner-pool cross-check: miner slot x alpha emitted per epoch, against the
  payout pool (`kubetee_validator_miner_pool_alpha{method}`,
  `kubetee_validator_miner_pool_crosscheck_ratio`). The payout formula is
  unchanged.
- Two log lines per cycle: `emission vector: …` (every slot, gamma shares,
  both pools) and `miner pool: owed … (underpayment_ratio=…)`.
- CI: import smoke test inside the built image; tests that keep the Dockerfile
  SDK pins equal to `pyproject.toml` and the base image pinned by digest.

### Changed

- SDK: bittensor 11.3.8 and bittensor-core 0.1.15 (from 11.3.7 / 0.1.14), in
  `pyproject.toml`, `uv.lock` and the image. The emission vector is now read
  through the `get_subnet_emission_weights_v2` runtime API (runtime 498), with
  the same result.
- Base image: `python:3.14.10-slim-trixie`, pinned by digest. Python 3.15 waits
  for bittensor (`Requires-Python <3.15`) and a cp315 wheel of `ckzg`.

### Removed

- The UID 56 owner-staging-miner exception (`OWNER_MINER_UID`): it was forced
  ready and its CC-off TDX GPUs counted. UID 56 now follows the same readiness
  and GPU policy as every miner. No on-chain change: it had no qualifying GPUs
  and earned no weight under v1.4.6.

### Fixed

- The miner-pool fix listed below (`miner / (validator + miner)` from the live
  vector) ships in this release; v1.4.6 still priced the pool at 0.5.
- Weights are set only after a good emission vector read since start and while it is at most 12960 s (three tempos) old; otherwise the cycle is skipped (`skip_total{reason="emission_vector"}`).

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
