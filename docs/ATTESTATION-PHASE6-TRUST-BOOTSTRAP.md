# Phase 6 trust bootstrap — design note (delivery status updated 2026-11-29)

**Status:** §3.1's **dedicated gateway per-boot evidence-key slice**, §3.2's
chained registry at **v3**, and §3.5's fail-closed invariants are **delivered**.
§3.3 is **partially delivered** (Kimi-only signed CoRIM and supplementary boot
EAR). §3.4 remains **open design**. The website/Rust/LiteLLM work mentioned as
local below is reviewed source implementation with conformance tests, not signed
publication, deployment, or live read-back. The TDX PIID schema, policy and
verifier are implemented locally. The gm-miner adapter authenticates Platform CA
PIIDs for two genuine offline quote/collateral fixtures; fresh per-replica
capture remains outstanding. Phase 6 as a whole is not complete.
This note is not the live contract;
[ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) §3.4 is (v2 binding).

**Scope:** Phase 6 of the zero-operator-trust program — initially a **dedicated,
per-boot in-guest evidence key with its public half bound into hardware-signed
evidence**, followed by registry, reference-value and instance-identity work.
The KBS-released **TLS serving identity remains**; per-boot generation of that
serving key is still open. This note surveys candidate upstream approaches and
records the composed design without promoting local code to live behavior.

---

## 1. The bar

Phase 6 must bootstrap trust with **no new hidden trust anchor**:

1. Every trust decision is verifiable **offline** against hardware endorsement
   chains (AMD ARK→ASK→VCEK / Intel PCK chain) and **publicly auditable
   reference values** — a buyer re-running verification must not need to trust
   a KubeTEE-operated CA, key, or service at verification time.
2. The dedicated evidence key is **generated in the guest at each boot**, never
   persisted, and its public half is bound into hardware-signed evidence
   (`REPORTDATA = H(pubkey ‖ nonce)`). Separately replacing the KBS-released TLS
   serving identity with a per-boot generated key remains future work.
3. The wire format is **standardized** where an interoperable standard exists,
   so third-party verifiers can consume our evidence without KubeTEE-specific
   code.
4. The registry lifecycle is **anti-rollback**: revoking a record must
   retroactively invalidate it, even to a verifier served stale registry bytes.

Anything that introduces a long-lived signing key held outside a TEE (an
"admissions CA", "policy key", "coordinator root") fails bar 1 unless the
relying party verifies it themselves end-to-end and the alternative is worse.

### Delivery matrix (2026-11-29)

“Live” requires the producer, independent verification, required signed
publication, conformance evidence and live read-back appropriate to that row.
“Local” is source implementation and tests alone, whether on a branch or
merged; producer implementation alone is never end-to-end delivery. “Design” and
“blocked” claim no implementation.

| Contract element | Normative standard / revision | Producer | Independent verifier | Signed publication | Conformance test | Live read-back |
|---|---|---|---|---|---|---|
| §3.1 gateway per-boot **evidence** key and possession | KubeTEE `kubetee.attestation.v2`; AMD SNP report v3–5; single-key binder-8, not EAT M2 | **Live** LiteLLM gateway; TLS serving key remains KBS-released | Rust reference verifier / native AMD checks; SayGM consumer PR #430 remains unmerged | **Live** signed SNP v2 record; keyset includes `phase6_key_attestation` | v2 KAT and phase-6 fail-closed tests | **Yes:** current v2 evidence and separate TLS possession |
| §3.2 transition-hash anti-rollback | KubeTEE `kubetee.registry.transition/1`, chained registry document | **Live** website publisher | Rust verifier and gateway matcher | **Live v3**, Ed25519-signed, chained from v2 | `anti_rollback.rs`; registry chain-enforcement and KAT tests | **Yes:** v3 registry and enforcement |
| §3.3 Kimi reference values | CoRIM tags 501/506 + canonical CBOR RFC 8949; JSON registry remains normative | **Live, Kimi-only** CoRIM twin; broader coverage open | RVPS ingestion is bounded and inert to stock policy (namespaced URIs); multi-record ingest preparation is local and prepared-only (no live RVPS registration); **no general CoRIM matcher or Veraison SNP appraisal claimed** | **Live:** detached-signed Kimi CoRIM and human twin | Existing build/cross-checks; broader matcher coverage open | **Yes, bounded:** published Kimi artifacts; namespaced values are inert to stock policy |
| §3.3 supplementary boot appraisal | Trustee v0.23.0 EAR draft-04 / AR4SI | **Live** boot-time EAR in full bundles; **not** request freshness | Client verifies AS JWS/JWKS independently | Supplement to evidence, not a registry replacement | Parse/display checks; uncommitted LiteLLM hardening is local-only | **Yes, supplementary:** optional full-bundle EAR |
| §3.4 AMD `CHIP_ID` pin + custody | `kubetee.snp-instance-identities/1`; vendor-custody caveat | **Live signed publication v10** for the three gateway SNP replicas, captured from authenticated reports | **Live** Rust matching — all three replicas PASS | **Yes:** signed [`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json) v10, live SHA `ee0c5e80bdeddb74dc68758d4388552eba7d7cabfd97fe85d92fc158fec38700` | Active-only `revoked: []` is valid. `capture.report_sha256` is singular and records the first authenticated report; `observed_pod_identities` names all three verified pods. |
| §3.4 TDX PIID pin + custody | `kubetee.tdx-instance-identities/1`; caller-imported, post-verification Intel PCK collateral | Website schema and record normalization; **no production PIIDs** | Rust raw-quote binding and signed latest-registry identity policy; policy crate does not verify Intel itself. gm-miner adapter verifies and appraises the same Intel PCK path for existing genuine fixtures | **None:** no live signed TDX PIID record | 194 Rust + 98 website tests, including producer-to-Rust signed-record conformance and independent security review | **No:** live capture and read-back require actual verified Intel collateral |
| §3.4 RFC 9261 connection binding | RFC 9261 exported authenticators over **current connection state / negotiated TLS messages** | **Deferred pending an upstream exporter seam; client core and gateway response contract implemented and tested** | `kubetee-ea` + verifier loopback/relay/replay tests pass; gateway emits `X-KubeTEE-Exported-Authenticator` / `X-KubeTEE-EA-Context` only for a complete minted binding | n/a | No live minting or custom frontend is deployed; resume with an upstream Granian exporter seam or a later LiteLLM Rust-forwarding TLS hook | **Deferred:** no live connection-bound evidence yet; current responses are unchanged |
| §3.4 Silicon-LTK dual possession | EAT M2 proposal; requires enrolled hardware LTK and signing ABI | **Blocked / design** | No enrolled-hardware verifier | n/a | Not available until enrollment + ABI exist | **No**; current v2 single-key proof is not this |
| Rollout step 2 RA-TLS `TEEAttestation` envelope | **Blocked by authoritative-format preflight** at pinned sources (§5 step 2); no SNP SIG schema/tag selected | Not implemented | Not implemented | No | No authoritative cross-TEE vector | **No encoding claimed** |

## 2. Candidate survey (2026-11-27)

| Approach | Trust anchor | Key binding | Standardized? | Verdict |
|---|---|---|---|---|
| **Interoperable RA-TLS** (Gramine RA-TLS, RATS-TLS, Open Enclave Attested TLS; CCC Attestation SIG harmonization) | Hardware chain + reference values; certificate binding alone does not solve relay/diversion | Project proposals bind a certificate SPKI through evidence; **our pinned-source preflight found no usable merged SNP+TDX encoding contract** (§5 step 2) | **Not for our SNP+TDX use at the pinned revisions** — Intel-only SIG proposal and fixtures; RATS-TLS SNP tag is project-specific | **Blocked pending an authoritative format; do not implement an invented encoding.** Any eventual in-handshake delivery is also the EarlyAttestationBleed class (§3.1), so delivery would remain post-handshake |
| **Contrast** (Edgeless Systems) | User-verified Coordinator CA (CLI carries embedded reference values); manifest signed by a workload-owner key | Mesh certs carry attestation-derived X.509 extensions; `REPORTDATA = hash(pubkey ‖ nonce)` | No (project-specific) | **Borrow the manifest history design.** Note its early attestation carries `GHSA-m2qg-wrxv-h898` / `CVE-2026-100833` (9.6, policy no-match-accepts) and `CVE-2026-100835` (machine-ID); do not import its delivery or policy-generation paths |
| **Veraison + CoRIM/EAR** (Linux Foundation) | Provisioned endorsements/reference values (CoRIM/CoMID — standard, signed, supply-chain-shaped) | n/a (it is a verifier, not a channel) | Yes — IETF RATS (RFC 9334, EAR, AR4SI, CoRIM) | **Adopt the reference-value and result formats** |
| **Certifier Framework** (CCC) | **Domain policy key** — the Certifier Service holds the private half and signs Admissions Certificates | Attestation names the auth key; short-lived X.509 admissions cert thereafter | No (SDSI/SPKI policy language, project-specific) | **Pass** — centralizes trust in a KubeTEE-held key (fails bar 1); useful ideas (proof artifacts) already covered by our signed registry + offline verification |
| Current application-layer evidence (`X-KubeTEE-Proof`, v2 + signed registry) | Hardware chain + Ed25519-signed registry | Response signature uses the KBS-released serving identity; a **separate dedicated v2 evidence key is per-boot generated**; backend per-boot evidence-key generation remains open | No (KubeTEE-specific headers) | Baseline to harden into connection and hardware-identity binding |

Support notes: RA-TLS implementations are uneven across TEEs. At the pinned
CCC revision the proposal and machine-readable interoperability fixtures are
Intel-only (including SGX-v3): the CCC `TEEAttestation` evidence carries only
the Intel tags `60000`/`60001`/`60002` under OID `2.23.133.5.4.9`, with no
SEV-SNP schema/tag and no TDX machine-readable certificate fixture there. The
only named `TEEAttestation` ASN.1 module found is the **c8s armTLS vendor
contract** at OID `1.3.6.1.4.1.66378.1.1`, and gm-miner's dstack binding is a
**third, mutually incompatible** scheme — three encodings, none SNP-capable for
our use, is the opposite of an authoritative cross-TEE contract. RATS-TLS does
contain an SNP tag, but it is that project's constant, not the claimed merged
CCC SIG contract.
Veraison's SEV-SNP scheme is **work in progress** (PSA, CCA, TPM, DICE
implemented), so we adopt its *formats*, not its verifier, for SNP. Verify each
support claim against the deployed release before use — source snippets and
blogs are hypotheses, not encoding authority.

## 3. Proposed composition

Phase 6 = **per-boot bound key (post-handshake) + Contrast-style registry
chain + CoRIM/EAR-shaped records + instance-identity pinning + fail-closed
verifier invariants**:

### 3.1 Dedicated gateway per-boot evidence key, hardware binding — delivered POST-handshake

At guest boot, the attesting component generates an ephemeral keypair in TEE
memory (never written to disk, never released by KBS), and mints evidence whose
AMD `report_data` (64 bytes at `0x0050..0x0090`) is
`SHA-384(tag ‖ framed(pkix) ‖ framed(nonce) ‖ framed(context)) ‖ 16 zero bytes` —
the `ReportDataForKeyWithContext` length-framed transcript (tag is the raw
ASCII `kubetee.attestation.v2/ReportDataForKeyWithContext`; each input is
`u64-be length ‖ bytes`; nonce mandatory on freshness-critical flows). Evidence
is served on our existing **post-handshake
application-layer** route (`/kubetee/evidence`, `X-KubeTEE-Proof` /
`X-KubeTEE-Nonce` response headers) — **not** inside the TLS handshake.

**Delivery note (2026-11-27): LIVE as `kubetee.attestation.v2`.** The binding
above is the deployed wire format (`bindings.report_data_statement` carries the
JCS statement; `key_possession` proves ECDSA P-256 possession of the bound key
over `report_data`). That single evidence-key proof is **binder-8 class**, not
EAT model M2 or a current-connection proof. Normative contract + conformance:
[ATTESTATION-SPEC-v2.md §3.4](./ATTESTATION-SPEC-v2.md). The KBS-released
serving identity is still the TLS terminator (the residual — see §4); the v2
bound key is a dedicated per-boot evidence key, distinct from the TLS serving
key.

**Delivery is deliberately NOT the RA-TLS in-cert pattern.** The
EarlyAttestationBleed line of research (§6) shows early/in-handshake
attestation is the class that keeps failing critically (`CVE-2026-92701`,
`CVE-2026-92702`, `CVE-2026-100833`, all ≥9.0), and its architectural flaws
stand regardless of implementation: evidence is exposed to a client the server
has not authenticated (harvested for replay/relay), handshake-time evidence
covers boot claims only, re-attestation needs post-handshake anyway, and it
adds handshake latency/failure modes. Cocos AI migrated to post-handshake
attestation; the remaining early-attestation implementations are documented as
still vulnerable in `draft-intra-handshake-fail`. An optional RA-TLS-shaped
interchange encoding is **blocked by the step-2 authoritative-format preflight**;
no `TEEAttestation` SNP/TDX encoding is claimed or emitted. Delivery stays in the
application layer where our nonce/rate-limit tiers already live.

Consequences:
- The KBS-released **TLS serving identity remains** on the serving path and can
  persist across boots. Only the dedicated gateway **evidence** key is generated
  per boot; the old client caveat is narrowed to serving and backend keys, not
  deleted. Backend per-boot evidence-key generation remains open.
- Post-handshake delivery keeps runtime claims and re-attestation possible
  (`X-KubeTEE-Nonce` mint-per-request already demonstrates this).
- Binding hygiene: domain-separate the report-data derivation (the
  `ReportDataForKeyWithContext` length-framed transcript pattern —
  `SHA-384(tag ‖ framed(pubkey) ‖ framed(nonce) ‖ framed(context))`) so no two
  distinct (pubkey, nonce, context) triples share a preimage. For the
  connection-binding upgrade see §3.4 (RFC 9261 exported authenticators).

### 3.2 Registry anti-rollback (Contrast's manifest history)

Our signed registry gains a **transition-hash chain**: each published record
set is signed over `content_hash ‖ previous_transition_hash`, history
content-addressed by SHA-256. Verifiers that have ever seen revision *N*
reject anything served below it — closing the "serve an old registry to a
revoked record's verifier" hole that `any-active-record` alone leaves open.
(Contrast applies the same construction to its Coordinator manifest history
and rotates its mesh CA on every update so pre-update workloads can't talk to
updated ones — worth mirroring for east-west
([EAST-WEST-ATTESTED-MTLS.md](./EAST-WEST-ATTESTED-MTLS.md)) key rotation.)

**Delivery note (2026-11-28): LIVE — chained registry published.** The
construction is implemented three times, byte-identical
and KAT-pinned across languages: publisher
(`kubetee-website/scripts/build-tee-measurements-registry.py`), reference
verifier (`kubetee-attestation-verifier/src/registry.rs`), and the gateway
matcher (`litellm/.../kubetee_attestation.py`). Anti-rollback is **enforced**
in both the verifier's `verify()` entry point (chain + monotonic `--min-revision`
floor, fail-closed on a chain-less registry) and the gateway matcher
(`_load_registry`, downgrade-aware: a chain-less doc is tolerated until the
first chained revision is accepted, then rejected as rollback;
`KUBETEE_REGISTRY_MIN_REVISION` pins the floor across restarts). The first
chained publish landed with the genesis chain (version 2, `transition_hash
095e5996…`) and the registry is now at **version 3** (`transition_hash
d1af6b46…`, chained from v2) on
`https://kubetee.ai/.well-known/tee-measurements-registry.json`. The rollback
floor is tested end-to-end (`tests/anti_rollback.rs`,
`test_registry_chain_enforce.py`); runbook:
`kubetee-website/scripts/PUBLISH-REGISTRY-CHAINED.md`.

### 3.3 Reference values and results as standards (Veraison-shaped)

- Publish reference measurements as **CoRIM/CoMID** alongside (not instead of)
  `tee-measurements-registry.json`, so supply-chain tooling can consume them.
  **Format-maturity caveat (2026-11):** `draft-ietf-rats-corim` is under a
  65-item static-review cycle ([#638](https://github.com/ietf-rats-wg/draft-ietf-rats-corim/issues/638)),
  with open normative gaps that hit exactly our planned use — `S-01`: seven
  `measurement-values-map` codepoints have **no comparison algorithm** (entries
  can never match), `S-06`: multiple ACS matches vs exactly-one assumption in
  Reference Value processing, `C-03`: authority semantics contradiction, `D-10`:
  float-equality with no encoding rule, plus 12 pseudocode defects
  (`P-01`…`P-12`). Twin-not-replacement is therefore deliberate: the JSON
  registry stays contract-of-record until those close and a published CoRIM
  matcher exists (see the Veraison gap below); our CoRIM twin must not be the
  only verifiable form.
- Express appraisal output in **EAR / AR4SI** trust-vector terms (the Trustee
  v0.23.0 `appraisal` object already carries EAR draft-04 claims — keep them
  as the appraisal layer and align the verifier's result envelope).

**Delivery note (2026-11-29): PARTIAL.** The detached-signed **Kimi-only**
CoRIM and supplementary boot EAR exist; the JSON registry remains the
normative matching contract. Broader model coverage, a general CoRIM matcher,
and Veraison SEV-SNP appraisal are **not claimed**. Safe **multi-record CoRIM
set** publication (per-record generation bound to one registry revision) and
its RVPS ingest **preparation** (`kubetee-subnet/scripts/build-tee-reference-values-corim.py`
+ `tests/test_reference_values_ingest.py`) are **uncommitted local
implementation + tests**: prepared `RegisterReferenceValue` messages only —
**no live RVPS registration has been performed or is claimed**. The website
manifest/generation-pointer publication behavior and stricter LiteLLM EAR
display parsing are likewise local, not deployments or new live URLs.

**WG-document map (ietf-rats-wg, 2026-11) — each KubeTEE artifact has a
standards-track home; adopt the mature ones now:**

| KubeTEE artifact | WG document | Status / note |
|---|---|---|
| Evidence envelope | **EAT — RFC 9711** + **CMW — RFC 9999** | Published RFCs — adopt now (alongside the JSON) |
| Per-boot key binding (§3.1, §3.4 M2) | [`draft-ietf-rats-pkix-key-attestation`](https://github.com/ietf-rats-wg/key-attestation) | WG std-track; ASN.1 + **Go reference verifier** + sample data — buyers can verify with a non-KubeTEE verifier |
| Freshness + registry head (§3.2 anti-rollback) | [`draft-ietf-rats-epoch-marker`](https://github.com/ietf-rats-wg/draft-ietf-rats-epoch-marker) | Epoch Bell = shared freshness without local clocks; pin the registry head hash in an epoch marker |
| Registry discovery/retrieval | [`draft-ietf-rats-coserv`](https://github.com/ietf-rats-wg/draft-ietf-rats-coserv) | `.well-known` + CBOR query + semver; semver ordering is weaker than our signed hash chain — compose, don't replace |
| Node location claims (per-region records) | [`geographicresult`](https://github.com/ietf-rats-wg/geographicresult) | Individual draft — AR4SI-shaped geographic results for sayGM buyers |
| Multi-verifier story (bar 1) | [`draft-ietf-rats-multi-verifier`](https://github.com/ietf-rats-wg/draft-ietf-rats-multi-verifier) | Align terminology for buyer-side independent verification |
| Flow naming (passport/background) | [`draft-ietf-rats-reference-interaction-models`](https://github.com/ietf-rats-wg/draft-ietf-rats-reference-interaction-models) | Name our flow per the taxonomy (RP-side appraisal; our freshness is tiered — cached epoch vs explicit nonce mint — not per-request) |

### 3.4 Relay/diversion resistance — OPEN design (empirically exploited, EAT taxonomy)

Fresh evidence + a bound key authenticates *a guest*, not *this machine*. The
EarlyAttestationTschüss (EAT) analysis (§6) formally defines three failure
classes, each with published CVEs at 9.1: **cross-connection relay** (evidence
bound to no connection-unique shared secret — `CVE-2026-33697` class),
**diversion** (no binding between Evidence and the host's Silicon identity
key → messages diverted to a different host that mints valid evidence —
`CVE-2026-100835`), and **relay under evidence-key compromise**. Mitigations,
strongest first:

- **Silicon-LTK binding (EAT's model M2 — the real fix):** proof of possession
  of **both** the evidence key and the host's hardware identity key (the
  TPM/HSM-held LTK) in the exchange. It requires **enrolled hardware plus a
  defined signing ABI**; neither is deployed. EAT's ProVerif results: this defeats
  diversion where all single-key binders fail. Carry this into the east-west
  mesh handshake ([EAST-WEST-ATTESTED-MTLS.md](./EAST-WEST-ATTESTED-MTLS.md))
  and Phase 6's per-boot key exchange — the per-boot key alone (binder-8 class)
  does **not** survive the compound-authentication goal.
- **Connection binding via RFC 9261 exported authenticators** for the
  buyer-facing evidence (the SEAT "standard attestation" direction): bind the
  evidence to the **negotiated TLS messages and current connection state** (not
  to a cached report or a context string), deriving from that connection's
  traffic secrets (EAT binder 9, the only
  mechanism reaching their binding level 2). This upgrades the current
  `X-KubeTEE-Proof` keyset statement — which is an application-layer binder —
  to a TLS-connection binder. Note EAT's argument that level 3 is likely
  unattainable for in-handshake delivery; post-handshake over exported
  authenticators is the supported route.
- **Machine-identity pinning (PIID / AMD `CHIP_ID`) — workaround only, with an
  explicit trust caveat.** EAT §9.2 refutes Edgeless's "out of TCB" claim
  precisely because *the vendor* supplied the pinned machine IDs with no
  verifiable provenance. Our registry version is strictly more transparent
  (signed, hash-chained, per-node records with documented custody), but the
  same refutation applies unless buyers can **independently assess ownership,
  custody, and compromise status**: publishing IDs does not by itself remove
  KubeTEE from the TCB. Record the open questions EAT names — who supplies the
  IDs, how a relying party verifies they belong to the intended machines, and
  how they are retired on hardware replacement/decommission/compromise (our
  answer: registry revocation + the §3.2 transition chain) — in the contract's
  threat model section.

**Live identity publication (2026-11-29):** the website publisher authenticates
each AMD report before extracting its `CHIP_ID`, and the Rust verifier enforces
active/revocation/custody matching. `tee-measurements.json` **v10** is signed and
live at `.well-known`, with all three gateway SNP replicas in `active[]` and
`revoked: []`. The singular `capture.report_sha256` records the first
authenticated report in the batch; `observed_pod_identities` names all three
verified pods. The local TDX `kubetee.tdx-instance-identities/1` schema is defined
in `kubetee-website/public/.well-known/tdx-instance-identities.schema.json` and
enforced by the registry normalizer and `kubetee-attestation-verifier/src/tdx_identity.rs`.
It consumes only caller-supplied **post-verification Intel PCK collateral**;
a `verified: true` flag, host label, or unvalidated JSON cannot establish identity.
The collateral is bound to the presented quote by
`sha256(base64-decoded raw TDX quote bytes)` and to the signed record capture.
This crate does **not** perform Intel DCAP or Trust Authority verification itself.

**Verified Intel-PCK input implemented (2026-11-29, [gm-miner #4](https://github.com/KubeTEE-AI/gm-miner/pull/4) / `6f0dc68f`).**
`gm-miner/attestd/src/tdx_pck_metadata.rs` retains the exact PCK chain selected
by `dcap-qvl` 0.6.3, runs the existing quote signature-chain verification and
`UpToDate`/debug-off appraisal, then returns only a private-field serializable
metadata descriptor. It strictly classifies Platform/Processor CA, requires
CA/PIID consistency, and hashes the exact verified quote. Both the genuine
public DCAP sample and the historical KubeTEE quote plus collateral verify
offline and produce a nonempty Platform CA PIID. Tampered quote or collateral
exports no metadata. No production PIID value is hard-coded in new tests.
The async live PCCS helper has not been exercised for fresh capture, and no
genuine signed Processor CA vector exists for an end-to-end absence proof;
that branch is covered only by explicitly synthetic classifier tests.

The TDX policy requires an active, unrevoked PIID when `policy: "required"`.
With `policy: "optional"`, verified Processor CA collateral whose platform
certificate class has no PIID reports explicit `UNAVAILABLE` and no identity
PASS; its active list must be empty. Platform CA policy requires a nonempty list
and a present PIID, matched against `active` without appearing in `revoked`.
Identity and separate custody metadata fail closed on malformed shapes, unknown
fields, invalid timestamps or URI, and mismatched verified-collateral capture.
Legacy absence is explicitly `UNPINNED`, not an identity PASS. All active
measurement-matching records are considered order-independently; conflicting
identity metadata or malformed records reject rather than selecting the first.
The selected registry must be the verified latest history member by version,
content and transition hash. Fresh current-replica Intel collateral, signed TDX
PIID publication and live read-back remain outstanding. Custody remains
vendor-supplied provenance, not an exclusive-physical-instance proof.

**RFC 9261 discovery (2026-11-29).** The buyer-facing TLS terminates inside the
SNP Kata guest at Granian/rustls on `:4000`; Traefik is TLS passthrough and
Cloudflare is DNS-only. The verifier clients are also rustls
(`gm-miner`/`kubetee-attestation-verifier`). None of these stacks exposes RFC
9261 exported authenticators — rustls only exposes RFC 5705/8446
`export_keying_material` (`rustls#876`), and the only known open-source EA
implementation is the WIP `tls-attestation/attestation-exported-authenticators`
Rust-on-rustls project. The client-side core, verifier checks, and a fail-closed
gateway response contract are now implemented and tested: the shared Rust
`kubetee-ea` crate plus a tokio-rustls loopback harness mint and verify a
spontaneous server authenticator against the current v2 `report_data_statement`,
with cross-connection relay and context-replay regressions. The gateway emits
`X-KubeTEE-Exported-Authenticator` and `X-KubeTEE-EA-Context` only when a
complete minted binding is supplied.

**Exporter seam (analyzed 2026-11-29, not yet built).** Two facts narrow the
problem. Granian is pinned at **2.8.5** (`uv.lock`), whose TLS stack is rustls
**0.23.46** — the same rustls version `kubetee-ea` builds against, so exporter
outputs are byte-compatible across the two stacks. And the raw TLS handshake
transcript hash is not needed: RFC 9261's "Handshake Context" is the exporter
output, and `kubetee-ea` hashes `Handshake Context ‖ request ‖ Certificate`
itself. What is missing is only the per-connection exporter call.

Granian 2.8.5's ASGI scope exposes no TLS state, exporter, or transport handle
(only `http.response.pathsend` and `websocket.http.response` extensions), so a
pure ASGI seam does not exist and the choice is between three code changes.
**Recommended: patch Granian** — derive the two exporter values once per
connection in the TLS accept path and thread them into the request extensions,
then the scope. One TLS stack, one hop, HTTP/2 and websockets untouched. Cost: a
maintained Granian fork compiled in the image pipeline and rebased on every
Granian bump. Alternatives: an in-guest tokio-rustls frontend (no vendor fork,
but a second process owns the public port and must replicate SNI/ALPN/h2/
websocket pass-through) and a Python terminator (rejected — CPython 3.13 has no
`export_keying_material`, so it needs a ctypes/OpenSSL binding and a second RFC
9261 codec implementation).

Two gaps are common to every option and are the real remaining work:

1. **No producer exists** for `kubetee_connection_binding` — only the consumer
   at `kubetee_attestation.py`. The scope/headers -> `litellm_call_info` ->
   hook plumbing must be built (`litellm/proxy/utils.py`
   `_build_litellm_call_info`).
2. **Minting is Rust-only.** `kubetee_ea.py` validates and emits headers; the
   message codecs and `mint_server_authenticator` live in `kubetee-ea`. Either
   expose them via a pyo3 wheel or re-implement them in Python pinned to the
   `kubetee-ea/tests/rfc9261_core.rs` vectors.

Per-connection state is mandatory: HTTP/2 and keep-alive multiplex many requests
over one TLS connection, so the exporter pair, a `certificate_request_context`
uniqueness counter (RFC 9261 §5.2), and mint-once semantics must be threaded per
connection. Every option changes the measured guest composition, so
`tee-measurements.json` and the measured policy/InitData pins must be re-captured
before deployment. Building the fork is a base-image trust decision and stays
human-approved.

**Deferred (2026-11-29).** Do not build a custom TLS frontend at this stage. The
safe request is upstream, not a full RFC 9261 implementation in LiteLLM: first ask
Granian for an opt-in per-connection exporter seam, captured after the handshake
and delivering only the two RFC 9261 exporter values to the application, with an
explicit sensitive-material trust boundary. Granian PR #854 shows the accept-path
pattern, but that PR exposes no key material and is unmerged. LiteLLM's stable
Rust-forwarding path (v1.111.1) currently rejects Granian and public TLS listeners
and uses plain TCP/HTTP/1 forwarding, so a native gateway request would be a larger
follow-up for TLS termination, per-connection exporter propagation, guaranteed
Python fallback for custom response hooks, and preserved `X-KubeTEE-*` headers.
No upstream request is posted yet; issue text requires review before posting.

This deferral is **not** a claim of live connection binding. Existing
`kubetee-ea` codecs, exporter derivation, cross-connection relay/replay tests,
verifier integration, and the gateway response contract remain merged and tested.
The deployed gateway emits no EA headers unless a complete binding is supplied,
so current behavior is unchanged. Resume when an upstream exporter interface or a
reviewed custom-frontend decision is available.

### 3.5 Verifier fail-closed invariants (regression-tested, CVE-shaped)

**Delivery note (2026-11-28): complete.** All three fixtures below are
implemented and passing in
`kubetee-attestation-verifier/tests/phase6_failclosed.rs` (plus enforcement in
`src/registry.rs`) and mirrored in the gateway matcher's
`test_registry_matcher.py` / `test_registry_chain_enforce.py`. They are
regression tests for the current verifier, not a new protocol element.

EarlyAttestationBleed's three CVEs are failure *shapes* our verifier's hot
paths share. Each gets an explicit reject-on-missing fixture in
`kubetee-attestation-verifier` (and the gateway matcher):
1. **Expectation absent** (CVE-2026-92701): `report_data` compared against an
   expected value that was never set → accepted. Fixture: missing keyset/nonce
   expectation MUST reject.
2. **Zero-length input skips the check** (CVE-2026-92702): empty
   `report_data`/expected value bypasses comparison (fail-open lower API).
   Fixture: zero-length on either side MUST reject.
3. **No-match-accepts** (CVE-2026-100833): authorization predicate returns
   allow when no policy entry applies. Fixture: registry matcher and
   `policy.rego` image gate MUST reject when zero records/rules match — never
   fall through.

## 4. What this does not prove (additions to the client-facing list)

- Per-boot key rotation proves key freshness per boot; a *live* guest can still
  be compromised after measurement — runtime policy and KBS release gates
  remain the containment story (unchanged).
- A relayed handshake from a genuine co-located guest passes unless instance
  identity is pinned (§3.4). The live AMD `CHIP_ID` pin covers the three gateway
  SNP replicas; there is **no live TDX PIID publication** and no exclusive
  physical-instance guarantee. Local TDX implementation does not close this gap
  without verified collateral, signed publication and read-back.
- CoRIM/EAR adoption is format-level; it does not import Veraison's (currently
  SNP-incomplete) appraisal as our verification path.
- **A future machine-identity pin would reduce the candidate set from "any
  machine in the world" to "the pinned machines", but KubeTEE remains in the TCB for
  machine custody** unless the buyer independently assesses ownership,
  protection, and compromise status of those machines (EAT §9.2's refutation
  applies to any vendor-supplied allowlist, including ours). The registry makes
  the allowlist auditable; it does not make the underlying custody
  independently verifiable.
- The standalone evidence endpoint is public and **unauthenticated after the
  TLS handshake**; HTTPS does not make its response receiver-confidential from
  the requesting caller. It exposes no private keys or protected model inputs,
  but it does reveal boot-time claim *shapes* to that caller. Rate-limited
  fresh-mint tiers bound expensive harvesting; public post-handshake delivery
  alone is not an information-disclosure defense.

## 5. Execution order (2026-11-29, current work queue)

1. **Live signed AMD `CHIP_ID` machine-identity publication.** Capture only
   authenticated SNP reports, publish `active[]` + `revoked[]` + `capture` with
   separate `machine_custody`, sign the record, and prove independent live
   read-back. *(done 2026-11-29: `tee-measurements.json` v10, three active
   gateway identities, live read-back verified; singular capture limitation is
   documented above.)*
2. **RFC 9261 connection binding.** Bind the buyer-facing evidence to the
   negotiated TLS messages and current connection state using exported
   authenticators; add cross-connection relay and diversion tests. *(client
   core, verifier checks, and the fail-closed gateway response contract are
   implemented and tested. Live minting is **deferred pending upstream** — first
   a narrow Granian exporter-seam request, with LiteLLM Rust-forwarding as a
   possible follow-up. No custom frontend or live headers are deployed.)*
3. **TDX PIID pinning.** Define the TDX identity schema, accept PIID only from
   post-verification PCK collateral, and implement an explicit absent-identity
   policy. *(source implementation complete: schema, strict record and
   collateral handling, raw-quote binding, signed latest-history selection,
   active/revocation policy, explicit Processor CA `UNAVAILABLE`, and
   cross-repository conformance tests passed independent review. Fresh TDX
   replica capture, publication and read-back remain outstanding.)*
4. **Silicon-LTK dual possession.** After hardware LTK enrollment and a
   guest-accessible signing ABI exist, prove possession of both the per-boot
   evidence key and the enrolled hardware identity key.

Item 3's verified Intel-PCK input path is implemented and proved against
existing genuine offline fixtures; its next gate is fresh vetted collateral for
every relevant replica, identity publication and independent read-back. Item 4
waits for hardware enrollment and the signing ABI; item 2 waits for the upstream
exporter seam. Offline Platform CA proof does not imply current live identity,
publication, or signed Processor CA absence verification.

## 6. Rollout shape (proposal only — no dates)

**Progress (2026-11-29):** step 1, the **dedicated gateway evidence-key** slice
of step 3, the transition-chain slice of step 5 (**live v3**), and the AMD
`CHIP_ID` machine-identity publication are done. The Kimi-only signed CoRIM
exists, but it is not broader delivery. Step 2 is **blocked**, step 4 is
**open**, and step 6 is the contract revision being made now. **Overall Phase 6
is not complete.**

1. Land the §3.5 fail-closed fixtures in `kubetee-attestation-verifier` and the
   gateway matcher first (no protocol change — hardens the current verifier
   against the CVE-shaped regressions). *(done 2026-11-28)*
2. **BLOCKED — authoritative-format preflight did not pass; not implemented.**
   Do not extend the backend/gateway envelope with a guessed RA-TLS
   `TEEAttestation` encoding. At CCC SIG commit
   `9710d9ff798ded371d1dc04045f97e8a1bbccad0`, the proposal and
   machine-readable interoperability certificates are Intel-only (SGX-v3
   fixtures), with no SEV-SNP schema/tag and no TDX machine-readable
   certificate fixture. RATS-TLS SNP tag `0x1a7504` at pinned
   inclavare-containers/rats-tls commit
   `4cbdc8f4b9e5d5b8f7ece8c1022a5d7891d08e41` is project-specific, not a merged
   multi-TEE SIG contract. The named `TEEAttestation` ASN.1 is the **c8s
   armTLS vendor contract** at OID `1.3.6.1.4.1.66378.1.1` (not a CCC SIG
   artifact), and gm-miner's dstack binding is a third, mutually incompatible
   scheme. CCC's own tags are Intel-only `60000`/`60001`/`60002` under OID
   `2.23.133.5.4.9`. An authoritative cross-TEE format and fixtures must
   exist before an additive post-handshake encoding can be specified.
3. Land the dedicated gateway per-boot evidence-key generation + `REPORTDATA`
   binding in the shim/image line (GitHub Actions build). *(live as v2; the
   KBS-released TLS serving identity and backend per-boot generation are not
   covered by this completion note.)*
4. Upgrade connection binding: RFC 9261 exported-authenticator evidence
   (binder-9 class) using current connection state/negotiated TLS messages for
   the buyer-facing tier, and Silicon-LTK dual proof-of-possession (EAT model
   M2) after enrolled hardware and its signing ABI exist (§3.4). *(open)*
5. Transition chaining is **done at live registry v3**. Kimi-only signed CoRIM
   exists. The signed AMD `CHIP_ID` publication is **live** as
   `tee-measurements.json` v10 (`active[]` + `revoked: []` + `capture`, separate
   `machine_custody`), with all three gateway replicas verified by the Rust
   matcher and independent live read-back. The singular `capture.report_sha256`
   records the first authenticated report; `observed_pod_identities` names all
   three. The local TDX PIID contract and absent-identity policy are implemented
   and independently reviewed; the gm-miner adapter proves real Intel-verified
   Platform CA metadata extraction offline, while fresh per-replica capture,
   publication and read-back remain outstanding. The safe
   multi-record CoRIM set publication and RVPS ingest
   preparation are local (prepared messages only — no live RVPS registration),
   not a live URL or general matcher. Vendor custody remains in the TCB.
6. Revise
   [ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) /
   [CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md) to record the
   exact current contract, narrowed residuals and local-vs-live boundaries.
   *(documentation revision in this change; it does not mark Phase 6 complete
   or substitute for signed publication, deployment and read-back.)*

## 7. Sources (surveyed 2026-11-27 — verify before citing in the contract)

- **EarlyAttestationBleed (the delivery-decision driver):** Sardar & Bu,
  [paper](https://www.researchgate.net/publication/414529199_EarlyAttestationBleed_Three_Critical-severity_Vulnerabilities_of_CVSS_90_in_Confidential_Computing);
  [IETF UFMRG announcement](https://mailarchive.ietf.org/arch/msg/ufmrg/ZQKdp07P4UeTushAC1q9eBBtp0s/)
  (2026-09-21);
  [`draft-intra-handshake-fail`](https://datatracker.ietf.org/doc/draft-intra-handshake-fail/)
  (quotes the paper's §7 architectural flaws);
  [LPC'26 aTLS BoF slides](https://lpc.events/event/20/contributions/2640/attachments/2049/4690/20261005_LPC_2026_BoF.pdf)
  and
  [IETF-127 hackathon slides](https://datatracker.ietf.org/meeting/127/materials/slides-127-hackathon-sessd-earlyattestationbleed-and-earlyattestationtschuss-00.pdf).
  Advisories: Cocos AI [GHSA-4px3-wj2x-xx47](https://github.com/ultravioletrs/cocos/security/advisories/GHSA-4px3-wj2x-xx47) /
  [GHSA-4r6g-mp48-j2rw](https://github.com/ultravioletrs/cocos/security/advisories/GHSA-4r6g-mp48-j2rw);
  Contrast [GHSA-m2qg-wrxv-h898](https://github.com/edgelesssys/contrast/security/advisories/GHSA-m2qg-wrxv-h898).
  CVEs: [CVE-2026-92701](https://www.cve.org/CVERecord?id=CVE-2026-92701),
  [CVE-2026-92702](https://www.cve.org/CVERecord?id=CVE-2026-92702),
  [CVE-2026-100833](https://www.cve.org/CVERecord?id=CVE-2026-100833),
  plus the companion `CVE-2026-33697` (weak binder → relay, 7.5) and
  `CVE-2026-100835` (machine-ID check missing, 9.1).
- **EarlyAttestationTschüss (EAT) — the binding/pinning decision driver:**
  Sardar & Bu, [paper](https://www.researchgate.net/publication/417343302_EarlyAttestationTschuss_EAT)
  (preprint v0.1, 2026-11-08 — 9 CVEs at 9.1 across Privasys/Cocos/CCC-ref/
  Contrast/Meta Private Processing; formal three-class taxonomy: cross-connection
  relay, diversion, relay-under-`privEK`-compromise; M2 Silicon-LTK
  mitigation; PIID/`CHIP_ID` allowlist workaround + the §9.2 vendor-in-TCB
  refutation; RFC 9261 exported authenticators as the post-handshake fix).
  Related: [`draft-intra-handshake-fail`](https://datatracker.ietf.org/doc/draft-intra-handshake-fail/)
  §1.6/§9 (Contrast `CVE-2026-33697`, `CVE-2026-100835`; the v1.16.0 pinning
  workaround keeps Edgeless in the TCB),
  [`draft-sardar-rats-sec-cons`](https://datatracker.ietf.org/doc/draft-sardar-rats-sec-cons),
  [IETF-127 hackathon slides](https://datatracker.ietf.org/meeting/127/materials/slides-127-hackathon-sessd-earlyattestationbleed-and-earlyattestationtschuss-00.pdf).
  **Contested status (cited honestly):** preprint; the `draft-fossati-tls-attestation`
  author reserved judgment pending ProVerif artifact release
  ([coverage](https://freenode.net/article/formal-analysis-early-attestation-broken-spec-author-says-prove-it)).
  The CVEs and the draft withdrawal are fact; the impossibility claims are
  under review.

- **IETF RATS WG documents (the standards-track homes in §3.3's map):**
  [`draft-ietf-rats-pkix-key-attestation`](https://github.com/ietf-rats-wg/key-attestation)
  (attested-key evidence encoding — ASN.1 + Go reference verifier + sample
  data),
  [`draft-ietf-rats-epoch-marker`](https://github.com/ietf-rats-wg/draft-ietf-rats-epoch-marker)
  (Epoch Bell shared freshness),
  [`draft-ietf-rats-coserv`](https://github.com/ietf-rats-wg/draft-ietf-rats-coserv)
  (endorsement/reference-value retrieval),
  [`geographicresult`](https://github.com/ietf-rats-wg/geographicresult)
  (geographic attestation results),
  [`draft-ietf-rats-multi-verifier`](https://github.com/ietf-rats-wg/draft-ietf-rats-multi-verifier),
  [`draft-ietf-rats-reference-interaction-models`](https://github.com/ietf-rats-wg/draft-ietf-rats-reference-interaction-models);
  published formats **RFC 9711 (EAT)** and **RFC 9999 (CMW)**.
- Interoperable RA-TLS preflight (**blocking sources, pinned 2026-11-29**):
  [CCC SIG Intel SGX/TDX evidence proposal at `9710d9ff…`](https://github.com/CCC-Attestation/interoperable-ra-tls/blob/9710d9ff798ded371d1dc04045f97e8a1bbccad0/docs/Interoperable-RA-TLS-SGX-TDX-evidence-formats.md),
  [its SGX-v3 certificate fixture at the same commit](https://github.com/CCC-Attestation/interoperable-ra-tls/blob/9710d9ff798ded371d1dc04045f97e8a1bbccad0/interoperability-tests/rats-tls-cert.pem),
  and [the X.509 extension proposal at that commit](https://github.com/CCC-Attestation/interoperable-ra-tls/blob/9710d9ff798ded371d1dc04045f97e8a1bbccad0/docs/Interoperable-RA-TLS-cert-edvidence-formats.md).
  The checked revision supplies no SEV-SNP schema/tag or TDX machine-readable
  certificate fixture; its evidence tags are Intel-only `60000`/`60001`/`60002`
  under OID `2.23.133.5.4.9`, the named `TEEAttestation` ASN.1 is the c8s
  armTLS vendor contract at OID `1.3.6.1.4.1.66378.1.1`, and gm-miner's dstack
  binding is a third mutually incompatible scheme. The blog
  [Unifying Remote Attestation Protocol Implementations](https://confidentialcomputing.io/2023/03/06/unifying-remote-attestation-protocol-implementations/)
  is background, not a contract. RATS-TLS's
  [`OCBR_TAG_EVIDENCE_SEV_SNP 0x1a7504` at `4cbdc8f4…`](https://github.com/inclavare-containers/rats-tls/blob/4cbdc8f4b9e5d5b8f7ece8c1022a5d7891d08e41/src/include/internal/dice.h)
  is a project constant; it does not supply the missing merged SIG SNP+TDX
  contract. No KubeTEE encoding is inferred from these sources.
- Contrast: [service mesh / PKI](https://docs.edgeless.systems/contrast/architecture/components/service-mesh),
  [Coordinator + manifest history](https://docs.edgeless.systems/contrast/architecture/components/coordinator),
  [attestation](https://docs.edgeless.systems/contrast/architecture/attestation/overview),
  [manifest update / signed transitions](https://docs.edgeless.systems/contrast/howto/manifest-update),
  [relay-attack advisory](https://docs.edgeless.systems/contrast/security).
- Veraison: [services overview](https://www.veraison-project.org/book/services/overview.html),
  [provisioning (CoRIM/CoMID)](https://www.veraison-project.org/book/provisioning.html),
  [attestation results (EAR/AR4SI)](https://www.veraison-project.org/book/attestation_result.html).
- Certifier Framework (evaluated, passed):
  [repo](https://github.com/ccc-certifier-framework/certifier-framework-for-confidential-computing),
  [VMware overview](https://blogs.vmware.com/opensource/2022/12/08/confidential-computing-part-3-the-certifier-framework/).
