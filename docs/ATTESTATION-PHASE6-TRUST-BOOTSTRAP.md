# Phase 6 trust bootstrap — design note (delivery status updated 2026-12-15; release, registry and skill status re-checked 2026-12-19)

**Status:** the dedicated gateway per-boot **evidence-key v2 slice is live**, and
since 2026-12-07 that key is also the gateway's TLS serving key, so gateway
`tls_possession` is **delivered** (status block below); PR #430 consumer work
remains incomplete. The backend
registry is separately live at chained **revision 7** (issued 2026-12-16;
six active and four retired records) with returning-verifier floors;
first-contact newest-revocation/complete-history is **OPEN**. Signed AMD active/
revoked identity publication exists in the signed SNP document, separate from standalone
matching and actual consumer enforcement. §3.3 CoRIM/EAR delivery is partial and
bounded; TDX PIID publication and strict live TDX identity read-back are absent;
RFC 9261 is deferred and Silicon-LTK blocked. §3.5's local fail-closed invariants
do not make Phase 6 complete. The website/Rust/LiteLLM work mentioned as local
below is reviewed source implementation with conformance tests, not signed
publication, deployment, or live read-back. Since 2026-12-08 the verifier's
`main` also carries a merged Intel TDX quote path and an AMD CRL check (§3.4,
§4); the client skill's pinned verifier does not include them.

**Gateway `tls_possession` delivered (2026-12-07).** Both gateways
(`llm.kubetee.ai` production, `staging-llm.kubetee.ai` staging; three replicas
each on 2026-12-07, ACME mode since image `1.112.2-kubetee.7`, then `1.112.2-kubetee.8` that day) serve TLS with the per-boot v2 key:
the guest generates it in memory at each container start, its SPKI is the
quote-bound `pkix_pubkey_b64url`, and Google Trust Services certifies it over
ACME dns-persist-01. `key_possession` is therefore the TLS-possession proof,
with no new wire field, and the client adds one check per connection: the TLS
leaf, captured on the same connection that fetched the evidence, must carry the
quote-bound key. The separate serving-key nonce signature is retired. The
independent verifier enforces the check as `tls-key-custody` (`77bb4b52`,
PR #11), and every replica of both gateways passed it on 2026-12-07; it has no
caller-nonce input, so freshness for a caller also needs the caller's own nonce
comparison. Both gateways run `1.112.9-kubetee.1` (the release the signed SNP
document v170 names, read 2026-12-19), with the same layout. Non-possession holds per attesting session, not name-wide, and
Trustee remains operator-administered outside a TEE (§4). Backend serving keys
are not covered. Details: §3.1 delivery note (2026-12-07).

**Release admission and client verification (2026-12-08).** The current
release is whatever the signed
[`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json)
names (`provenance`, `release_measurements`), and a verifier's PASS line names
the matched `image_ref`. When `release_measurements` is present only its
signed entries admit a gateway report, including config-only releases (same
image, new `host_data`); version numbers and status labels are not gates
([ATTESTATION-SPEC-v2.md, release admission](./ATTESTATION-SPEC-v2.md#release-admission-release_measurements)).
The checks a client PASS consists of are listed in
[CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md#what-a-verifier-pass-consists-of).
Skill version 0.3.0 was merged to `main` of
[KubeTEE-AI/kubetee-skills](https://github.com/KubeTEE-AI/kubetee-skills) on
2026-12-08 and pins verifier commit `9f286f1`. Version 0.4.0 (kubetee-skills
PR #10, merged 2026-12-14) pins the same verifier commit and adds a `config`
command that checks the published gateway configuration against the report's
`HOST_DATA` (§4); on 2026-12-19 that command does not accept the current
production release (`CONFIG NOT VERIFIED`, §4). An installed version 0.2.0 captures the
TLS leaf on a separate connection and performs fewer checks: update it. Hub
skills are scanned statically before release; a clean static scan is not a
proof of behaviour, and the gateway attestation does not cover the scanner.
Verifier source:
[kubetee-attestation-verifier](https://github.com/KubeTEE-AI/kubetee-attestation-verifier).

**Verified public read-back (2026-11-29):** registry v3, the gateway SNP
measurement document, the public Ed25519 key and the Kimi CoRIM/detached
signature were fetched directly over TLS 1.3 with no redirects. Registry
version/signature and chain self-consistency, the SNP signature, public-key
pin/fingerprint and CoRIM detached signature were independently checked; a
modified registry and modified CoRIM were rejected. The served registry bytes
matched the protected v3 artifact. This authenticates those publications, **not**
current per-replica quotes, exclusive machine custody, byte-reproducible builds
or every model release. *(2026-12-15 read-back: registry revision 5, SNP
document v144 and the gateway-configuration index version 3 were fetched over
HTTPS without redirects; each Ed25519 signature verified against the published
key, and the served registry bytes equal the file on `main` of
`kubetee-website`. The same limits apply.)*

**Publication authority (2026-12-03).** *(2026-12-07: the SNP document was
then **v57**, published for `1.112.2-kubetee.8`; on 2026-12-15 it was **v144**,
published 2026-12-14 for `1.112.2-kubetee.28`; on 2026-12-19 it is **v170**
(`not_before` 2026-12-18T23:10:23Z) for `1.112.9-kubetee.1`. Its version moves with every
release, including config-only releases, so this note does not restate its
contents; the v17 statements here and below describe the 2026-12-03
read-back.)* The SNP document was **v17**,
schema `kubetee.tee-measurements/2`: primary `.22` provenance plus three
measured `.22`/`.24` release tuples, three active AMD `CHIP_ID`s and `revoked:
[]`, with **no chain and no `not_after`**. The backend registry (v3 then,
revision 7 since 2026-12-16) remains the
separate signed schema `kubetee.tee-measurements-registry/1` artifact and owns
its valid chain; AMD structural report versions 3–5 are a third version domain.
Do not apply backend versions/chains to SNP or invent a gateway
`kubetee.attestation.v3`. Any SNP schema successor remains proposed. The
separate bounded fresh-head witness design in §3.2 is **reviewed/proposed**, not
deployed, and does not endorse or create a schema successor. Signed SNP custody
metadata is not exclusive physical custody. The standalone matcher's
revocation-first/active-second selection path is `registry.rs:722-744`; source
code, signed publication and actual PR #430 enforcement remain separate gates.

Optional boot EAR is supplementary, never request freshness or resource
authorization. Its absence is compatible with independent hardware appraisal
and does not prove producer EAR unavailability. Any complete full-bundle
EAR-inclusive acceptance requires a present EAR to be appraised under pinned
trust roots and policy, failing if present but unappraisable. PR #430 does not
claim EAR appraisal, backend identity selection, or GPU verification. On
2026-12-08 the public gateway envelope carried no EAR token and no TDX backend
relay; the verifier reported both as SKIP, and the EAR-present path has not
been exercised live.

**Reviewed local work, not delivery:** the standalone Rust verifier now performs
Intel quote/PCK authentication in-process; rejects ambiguous TDX evidence and
active-record selection; verifies collateral over authenticated TLS 1.3 without
redirects; and sanitizes human-readable output. Its genuine Intel singleton and
fail-closed tests plus independent review passed **265 tests across 25
harnesses**. The unique-active-match read-back tool passed **28 isolated
tests**. These do **not** implement CC event-log/RTMR replay or canonical-list
TDX InitData/MRCONFIGID verification; canonical-list evidence is explicitly
reported as **SKIP** for that check. Website publisher/authenticated-floor and
publication-generation hardening also remains local. Registry revisions 4 and 5
were signed and published on 2026-12-10 through their own capture-based tools
(`kubetee-website` PRs #50 and #54). The gm-miner adapter authenticates Platform CA PIIDs for two
genuine offline quote/collateral fixtures; a signed TDX PIID record remains
outstanding (revision 5's captures carry fresh per-pod Intel collateral, §3.4).
The AMD/v2 SayGM consumer remains
open and incomplete in upstream PR #430. Gateway OpenAPI comparison also remains
unfinished. Strict standalone production TDX matching additionally requires
per-record `machine_identity` and `machine_custody`; public backend revision 7 has
neither, so no successful strict live TDX identity read-back is claimed. A
separate Intel TDX quote path was merged to the verifier's `main` on 2026-12-08
(PR #16, §3.4); it is not in the verifier commit the client skill pins.

§3.6 (output-bound provenance through the SGLang keyed text watermark) is
**design only**: the code is in the deployed fork revision but is not enabled on
any backend. **Phase 6 as a whole is not complete.** This note is not the live
contract; [ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) §3.4 is (v2
binding).

**Scope:** Phase 6 of the zero-operator-trust program — initially a **dedicated,
per-boot in-guest evidence key with its public half bound into hardware-signed
evidence**, followed by registry, reference-value and instance-identity work.
Since 2026-12-07 that per-boot key is also the gateway's **TLS serving key**
(§3.1); KBS-released TLS identities remain on the east-west and backend hops,
and backend per-boot key generation is still open. This note surveys candidate
upstream approaches and records the composed design without promoting local
code to live behavior.

---

## 1. The bar

Phase 6 must bootstrap trust with **no new hidden trust anchor**:

1. Every trust decision is verifiable **offline** against hardware endorsement
   chains (AMD ARK→ASK→VCEK / Intel PCK chain) and **publicly auditable
   reference values** — a buyer re-running verification must not need to trust
   a KubeTEE-operated CA, key, or service at verification time.
2. The dedicated evidence key is **generated in the guest at each boot**, never
   persisted, and its public half is bound into hardware-signed evidence
   (`REPORTDATA = H(pubkey ‖ nonce)`). Since 2026-12-07 the gateway's TLS
   serving key is this key (the guest's CSR carries it; §3.1), so no
   KBS-released serving identity remains on the gateway; per-boot backend
   serving keys remain future work.
3. The wire format is **standardized** where an interoperable standard exists,
   so third-party verifiers can consume our evidence without KubeTEE-specific
   code.
4. The backend registry lifecycle is **anti-rollback for returning verifiers**: a
   persisted authenticated revision floor prevents downgrade below the newest
   revision that verifier has accepted. A supplied chain and a first-contact
   local floor cannot prove globally newest revocation state or complete
   history. First-contact newest-head assurance remains **OPEN operationally**;
   §3.2 records a **reviewed/proposed** KubeTEE-specific bounded witness design,
   not a deployed witness, an IETF epoch implementation, a selected wire format,
   or a complete-history/latest-forever guarantee.

Anything that introduces a long-lived signing key held outside a TEE (an
"admissions CA", "policy key", "coordinator root") fails bar 1 unless the
relying party verifies it themselves end-to-end and the alternative is worse.

### Delivery matrix (2026-12-03; §3.1 row updated 2026-12-07; §3.1, §3.3 EAR and §3.4 AMD rows updated 2026-12-08; §3.1, §3.2, §3.4 and direct-TDX rows updated 2026-12-15)

“Live” requires the producer, independent verification, required signed
publication, conformance evidence and live read-back appropriate to that row.
“Local” is source implementation and tests alone, whether on a branch or
merged; producer implementation alone is never end-to-end delivery. “Design” and
“blocked” claim no implementation.

| Contract element | Normative standard / revision | Producer | Independent verifier | Signed publication | Conformance test | Live read-back |
|---|---|---|---|---|---|---|
| §3.1 gateway per-boot **evidence** key, possession and **TLS serving key** | KubeTEE `kubetee.attestation.v2`; AMD SNP report v3–5 structural versions; single-key binder-8, not EAT M2; exact keyset-digest-bearing context; since 2026-12-07 TLS possession is `key_possession` plus the client's leaf-SPKI equality on the evidence connection | **Live** LiteLLM gateway from `1.112.2-kubetee.7` (then `.8` on 2026-12-07; later releases are named in the signed document; `.28` on both, read 2026-12-14), production and staging, ACME mode (2026-12-07): the per-boot key is the TLS serving key, certified by Google Trust Services over ACME dns-persist-01; no KBS-released serving key remains; the separate serving-key nonce signature is retired | `kubetee-attestation-verifier` `77bb4b52` (PR #11) requires `tls-key-custody` whenever `--tls-leaf` is given; it has no caller-nonce input. On 2026-12-15 the skill (0.4.0) still pins `9f286f1`, which performs more checks ([CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md#what-a-verifier-pass-consists-of)). SayGM consumer PR #430 incomplete and no EAR appraisal | **SNP `/2` signed** (v17 at the 2026-12-03 read-back, v57 on 2026-12-07, v144 on 2026-12-15; the version moves with every release; independent from AMD versions); keyset includes `phase6_key_attestation` | v2 KAT and phase-6 fail-closed tests; present-EAR pinned policy required | **Yes for the gateway TLS key (2026-12-07):** every production and staging replica (3/3 each) passed `tls-key-custody` with VERDICT PASS; per attesting session, not name-wide (§4); no complete sha384/InitData claim that day. On 2026-12-08 the client verifier also passed `deployment-config` and `reference-measurement` against a signed release entry. On 2026-12-19 skill 0.4.0's `config` check stops on the current production release ("the pinned litellm startup argv is not one this version reviewed"), so it prints `CONFIG NOT VERIFIED`; the published InitData and `config.yaml` still match the release's `host_data` and pinned digest |
| §3.2 transition-hash anti-rollback | KubeTEE `kubetee.registry.transition/1`, **backend** chained registry; not SNP | **Live revision 7** website publisher (revisions 4 and 5 on 2026-12-10, revision 7 on 2026-12-16) | Rust verifier and gateway matcher for returning clients | **Live backend revision 7**, Ed25519-signed, chained from revision 6; retired records stay listed and never match | `anti_rollback.rs`; registry chain-enforcement and KAT tests; revision 5's own generator mutation, gateway-compatibility and Rust verifier runs (`captures/registry-v5/` in `kubetee-website`) | **Partial scope:** revision floors reject downgrade for returning clients; first-contact newest-revocation/complete-history **OPEN**. The bounded witness is reviewed/proposed, not deployed |
| §3.3 Kimi reference values | CoRIM tags 501/506 + canonical CBOR RFC 8949; JSON registry remains normative | Kimi-only CoRIM twin **withdrawn on 2026-12-15** (it carried a retired record and had no consumer); the publisher can still produce one on a manual TDX canary run; broader coverage open | RVPS ingestion is bounded and inert to stock policy (namespaced URIs); multi-record ingest preparation is local and prepared-only (no live RVPS registration); **no general CoRIM matcher or Veraison SNP appraisal claimed** | **None since 2026-12-15:** the detached-signed Kimi CoRIM and human twin were withdrawn; the signed JSON registry is the source of backend measurements | Existing build/cross-checks; broader matcher coverage open | **No:** nothing to read back since 2026-12-15 (the Kimi artifacts were read back on 2026-11-29); namespaced values are inert to stock policy |
| §3.3 supplementary boot appraisal | Trustee v0.23.0 EAR draft-04 / AR4SI | Optional boot-time EAR in full bundles; **not** request freshness. Absent from the public gateway envelope on 2026-12-08 | Client verifies AS JWS/JWKS independently | Supplement to evidence, not a registry replacement | Parse/display checks; uncommitted LiteLLM hardening is local-only | **No on 2026-12-08:** the public gateway envelope carried no EAR token (verifier `SKIP trustee-ear`); the EAR-present path has not been exercised live |
| §3.4 AMD `CHIP_ID` signed publication + local matching + custody | `kubetee.snp-instance-identities/1`; signed vendor-custody metadata is not exclusive physical custody | **Signed SNP `/2` publication** (v17 at the 2026-12-03 read-back, with three active IDs and `revoked: []`; v144 on 2026-12-15, the same three IDs, `revoked: []`, `policy: "required"`, capture from an authenticated report on 2026-12-14); raw authenticated-report capture/extraction is a separate step | **Local/source Rust matching:** revocation-first, active-second, plus custody policy. Historical 2026-11-29 v10 all-three-replica read-back. On 2026-12-08 the client verifier passed `snp-machine-identity` for the replicas it checked; no PR #430 PASS | **Yes, signature-verified:** [`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json) (v17 on 2026-12-03: three active IDs, `revoked: []`, no chain and no `not_after`; v144 signature verified on 2026-12-15, still no chain and no `not_after`) | Historical v10 batch: `capture.report_sha256` records its first authenticated report and `observed_pod_identities` names its three verified pods; that is not current all-replica conformance or admission | **Publication verification plus client matching:** signature/schema verification (v17 on 2026-12-03) authenticates publication; on 2026-12-08 the client verifier matched `CHIP_ID` for the replicas it checked; strict PR #430 admission remains incomplete |
| §3.4 TDX PIID pin + custody | `kubetee.tdx-instance-identities/1`; caller-imported, post-verification Intel PCK collateral or the direct in-process Intel path below | Website schema and record normalization; **no production PIIDs** | Rust raw-quote binding, signed-history selection and returning-verifier floors, now with direct Intel quote/PCK authentication. gm-miner adapter authenticates the same path for existing genuine fixtures; standalone read-back requires exactly one active measurement match. Verifier `main` (PR #16, 2026-12-08) verifies a relayed quote against Intel collateral and matches the PIID when the selected record carries `machine_identity`; not in the skill's pinned verifier | **None:** no live signed TDX PIID record; no registry revision 5 record carries `machine_identity` | Verifier **265/265**; read-back **28/28**; publisher **172 passed + 1 optional-fixture skip**, including producer/consumer and rollback tests. CC event-log replay and canonical-list configuration remain uncovered in that local work; PR #16 tests three real captures from two machines offline | **No:** signed TDX PIID publication and live read-back remain outstanding. Revision 5's captures (2026-12-10) carry fresh Intel collateral for each of the five backend pods, and the two Kimi pods show distinct PIIDs, but no record publishes them |
| Direct TDX quote/PCK authentication, register and publication policy (local) | Intel DCAP/PCK chain; the six registry-selection registers from the authenticated quote; KubeTEE v2 binding and registry revision floors | Reviewed local Rust verifier, website publisher and standalone read-back; **not a production deployment** | Independent re-review: **READY for the reviewed local fixes only**, with redirect refusal, multiplicity rejection, output escaping and a genuine Intel singleton reproduced | The live v3 publication was unchanged by this work. Publisher requires exact signed-registry bytes for authenticated manifest/floor decisions. Revisions 4 and 5 were later signed and published (2026-12-10) through their own capture-based tools | 265 verifier tests and 28 read-back tests passed; Clippy/format/diff checks passed. 6/6 website mutation controls were reproduced in its focused review. **No CC event-log replay; canonical-list deployment configuration is SKIP** (this local work; the merged PR #16 path replays event-log digests, §3.4) | **No:** no new signed generation, production capture, gateway rollout or full-bundle live read-back is claimed |
| §3.4 RFC 9261 connection binding | RFC 9261 exported authenticators over **current connection state / negotiated TLS messages** | **Deferred pending an upstream exporter seam; client core and gateway response contract implemented and tested** | `kubetee-ea` + verifier loopback/relay/replay tests pass; gateway emits `X-KubeTEE-Exported-Authenticator` / `X-KubeTEE-EA-Context` only for a complete minted binding | n/a | No live minting or custom frontend is deployed; resume with an upstream Granian exporter seam or a later LiteLLM Rust-forwarding TLS hook | **Deferred:** no live connection-bound evidence yet; current responses are unchanged |
| §3.4 Silicon-LTK dual possession | EAT M2 proposal; requires enrolled hardware LTK and signing ABI | **Blocked / design** | No enrolled-hardware verifier | n/a | Not available until enrollment + ABI exist | **No**; current v2 single-key proof is not this |
| Rollout step 2 RA-TLS `TEEAttestation` envelope | **Blocked by authoritative-format preflight** at pinned sources (§5 step 2); no SNP SIG schema/tag selected | Not implemented | Not implemented | No | No authoritative cross-TEE vector | **No encoding claimed** |
| §3.6 output-bound provenance (keyed text watermark) | SGLang Aaronson-Gumbel watermark; statistical test, no interoperable standard; also the EU AI Act Art. 50(2) marking layer | **Design.** Source present in fork commit `b25fafc964cd` (`--enable-watermark`, `--watermark-config`, `enforce_all`); enabled in no manifest, no key provisioned | Upstream standalone detector exists; no KubeTEE detector deployed | None | Upstream tests only; our launch configurations untested | **No** |

## 2. Candidate survey (2026-11-27)

| Approach | Trust anchor | Key binding | Standardized? | Verdict |
|---|---|---|---|---|
| **Interoperable RA-TLS** (Gramine RA-TLS, RATS-TLS, Open Enclave Attested TLS; CCC Attestation SIG harmonization) | Hardware chain + reference values; certificate binding alone does not solve relay/diversion | Project proposals bind a certificate SPKI through evidence; **our pinned-source preflight found no usable merged SNP+TDX encoding contract** (§5 step 2) | **Not for our SNP+TDX use at the pinned revisions** — Intel-only SIG proposal and fixtures; RATS-TLS SNP tag is project-specific | **Blocked pending an authoritative format; do not implement an invented encoding.** Any eventual in-handshake delivery is also the EarlyAttestationBleed class (§3.1), so delivery would remain post-handshake |
| **Contrast** (Edgeless Systems) | User-verified Coordinator CA (CLI carries embedded reference values); manifest signed by a workload-owner key | Mesh certs carry attestation-derived X.509 extensions; `REPORTDATA = hash(pubkey ‖ nonce)` | No (project-specific) | **Borrow the manifest history design.** Note its early attestation carries `GHSA-m2qg-wrxv-h898` / `CVE-2026-100833` (9.6, policy no-match-accepts) and `CVE-2026-100835` (machine-ID); do not import its delivery or policy-generation paths |
| **Veraison + CoRIM/EAR** (Linux Foundation) | Provisioned endorsements/reference values (CoRIM/CoMID — standard, signed, supply-chain-shaped) | n/a (it is a verifier, not a channel) | Yes — IETF RATS (RFC 9334, EAR, AR4SI, CoRIM) | **Adopt the reference-value and result formats** |
| **Certifier Framework** (CCC) | **Domain policy key** — the Certifier Service holds the private half and signs Admissions Certificates | Attestation names the auth key; short-lived X.509 admissions cert thereafter | No (SDSI/SPKI policy language, project-specific) | **Pass** — centralizes trust in a KubeTEE-held key (fails bar 1); useful ideas (proof artifacts) already covered by our signed registry + offline verification |
| Current application-layer evidence (`X-KubeTEE-Proof`, v2 + signed registry) | Hardware chain + Ed25519-signed registry | Response signature uses the gateway serving key, which since 2026-12-07 is the **per-boot v2 key generated in the guest** (when this survey was written it was the KBS-released serving identity, beside a separate per-boot evidence key); backend per-boot evidence-key generation remains open | No (KubeTEE-specific headers) | Baseline to harden into connection and hardware-identity binding |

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
application-layer** routes (`GET /v1/attestation?nonce=` on the gateway,
`/kubetee/evidence` on a backend's own evidence service, `X-KubeTEE-Proof` /
`X-KubeTEE-Nonce` response headers) — **not** inside the TLS handshake.

For current v2, `pkix` is the DER `SubjectPublicKeyInfo`, `nonce` is exactly 32
raw bytes, and `context` is **not generic**. It MUST be the literal
`llm.kubetee.ai/tls-possession/` + `sha256:` + exactly 64 lowercase hexadecimal
characters. The digest is independently computed as
`SHA-256(RFC 8785 JCS(served keyset))` and MUST equal the statement's
`keyset_digest`; the same digest is appended to the prefix verbatim. An old fixed
context, an arbitrary context, or a digest supplied without independent
recomputation rejects. The statement binds those exact inputs and the full
64-byte report value is `SHA-384(transcript) ‖ 16 zero bytes`, as specified in
[ATTESTATION-SPEC-v2.md §3.4](./ATTESTATION-SPEC-v2.md); this does not define a
v3.

**Delivery note (2026-11-27): LIVE as `kubetee.attestation.v2`.** The binding
above is the deployed wire format (`bindings.report_data_statement` carries the
JCS statement; `key_possession` proves ECDSA P-256 possession of the bound key
over `report_data`). That single evidence-key proof is **binder-8 class**, not
EAT model M2 or a current-connection proof. Normative contract + conformance:
[ATTESTATION-SPEC-v2.md §3.4](./ATTESTATION-SPEC-v2.md). At that delivery the
KBS-released serving identity was still the TLS terminator and the v2 bound key
was a dedicated per-boot evidence key, distinct from the TLS serving key; the
contract then also required a separate serving-TLS-key nonce proof, which the
sampled `.22` producer/consumer path lacked, so client acceptance stayed
partial until the 2026-12-07 delivery below.

**Delivery note (2026-12-07): TLS possession delivered for the gateway.** As
decided on 2026-12-06, the per-boot key above is also the gateway's TLS serving
key: the guest generates it in memory at each container start, the
v2 statement already commits its SPKI as `pkix_pubkey_b64url`, and the guest's
CSR carries it. `key_possession` is therefore the TLS-possession proof, with no
new wire field, and the client adds one check per connection: the SPKI of the
TLS leaf, captured on the same connection that fetched the evidence, must equal
the quote-bound key. This meets both requirements of `tls_possession`:

1. *The attestation cannot be replayed.* The fresh 32-byte client nonce, the
   per-boot key and the keyset digest are bound into `report_data`. The
   client's comparison of the envelope's `nonce` with the nonce it sent makes
   the evidence fresh for this request, and the same-connection custody check
   means the evidence cannot be presented on a connection that the attested
   guest does not terminate.
2. *The operator does not possess the TLS key.* The key is generated inside
   the measured guest and never leaves it, no KBS release of a serving key
   remains, and the client checks that the connection key is the quote-bound
   key.

Both hold per attesting session (§4). The evidence is bound to the key that
terminates the connection, not to that connection's handshake; RFC 9261
binding (§3.4) remains deferred.

Both gateways run this layout on the `kubetee` SNP cluster (three replicas
each on 2026-12-07). It shipped in
`ghcr.io/kubetee-ai/litellm-database:1.112.2-kubetee.7@sha256:353628d8…`;
from 13:50Z the same day both ran
`ghcr.io/kubetee-ai/litellm-database:1.112.2-kubetee.8@sha256:ecc4e81a…`, the
same layout with a fix to the gateway's API description (later releases are
named in the signed `tee-measurements.json`):
`llm.kubetee.ai` (production, cut over 2026-12-07) and `staging-llm.kubetee.ai`
(staging, earlier the same day). Each container start obtains a publicly
trusted certificate from Google Trust Services (issuer `CN=WR1`, 90 days) over
ACME dns-persist-01: a static `_validation-persist.<name>` TXT record
authorizes that environment's ACME account, so the guest holds no DNS
credential. Each environment has its own account; its key is a KBS resource
released only to that environment's measured gateway role inside its sealed
bundle, and the startup deletes the key file after loading it. CAA pins
issuance for each gateway name to its account, wildcards are refused at the
apex, the zone is DNSSEC-signed and Cloudflare Universal SSL is off (records
and tests: [CLIENT-FACING-ATTESTATION.md §7A](./CLIENT-FACING-ATTESTATION.md)).

The independent verifier, `kubetee-attestation-verifier` from `77bb4b52`
(PR #11), requires `tls-key-custody` whenever `--tls-leaf` is given;
`--allow-kbs-tls-key` reports the key UNPROVEN instead and only applies to
historical static-layout evidence (PR #10, `ca93ac1`, added the check; earlier
builds needed `--require-guest-tls-key`). It has no caller-nonce input: it
checks that the statement's nonce equals the envelope's own `nonce` and that
`report_data` binds that statement, so the caller's own comparison remains
necessary. With the default verifier every replica passed `tls-key-custody`
and VERDICT PASS on 2026-12-07: production 3/3 (runs in the 10:00Z hour and at
12:27Z) and staging 3/3 (11:22Z, six attestations; 12:02Z after an in-place
container restart; 12:27Z), and again on `1.112.2-kubetee.8` at 13:58Z (3/3 on
each gateway). Each replica has its own key, so the leaf must come
from the evidence connection: fetching the evidence with `curl` and the leaf
with a separate `openssl s_client` failed `tls-key-custody` in 2 of 3 runs on
`llm.kubetee.ai`, while a same-connection capture passed 6/6 on both gateways.

Retired the same day: the static KBS-released TLS layout (its Let's Encrypt
certificates revoked; the KBS copies of the static pairs, the sealed bundles
v1/v2 that carried them and a Kubernetes copy deleted) and the separate
serving-key signature over `sha256(nonce)` (`tls_possession` block,
`X-KubeTEE-TLS-Signature` headers; KubeTEE-AI/litellm PR #49, closed
2026-12-07): once the serving key is bound into the quote, a nonce signed by it
proves nothing beyond the client's own handshake against the attested SPKI.
Renewal is by container restart: the gateway's `GET /kubetee/tls-renewal`
answers 503 once the certificate is due (between 2/3 and 7/9 of its lifetime,
at a per-key offset), and the liveness probe asks it. Staging exercised it twice
on 2026-12-07 by stopping one gateway container in place; the restarted
container unsealed its KBS values, got a new key and GTS certificate and passed
`tls-key-custody`. The first production renewal is due about 2027-02-05 (every
rollout restarts the replicas and moves it). This
is delivered for the gateway only: backend serving keys remain KBS-released.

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
- Since 2026-12-07 no KBS-released **TLS serving identity** remains on the
  gateway's public serving path: the per-boot key serves TLS and is new at each
  container start. The old client caveat is narrowed to the backend keys and
  to the KBS-released identities that remain (east-west identities, the
  gateways' ACME account keys), not deleted. Backend per-boot evidence-key and
  serving-key generation remain open.
- Post-handshake delivery keeps runtime claims and re-attestation possible
  (`X-KubeTEE-Nonce` mint-per-request already demonstrates this).
- Binding hygiene: domain-separate the report-data derivation (the
  `ReportDataForKeyWithContext` length-framed transcript pattern —
  `SHA-384(tag ‖ framed(pubkey) ‖ framed(nonce) ‖ framed(context))`) so no two
  distinct (pubkey, nonce, context) triples share a preimage. For the
  connection-binding upgrade see §3.4 (RFC 9261 exported authenticators).

### 3.2 Registry anti-rollback (Contrast's manifest history)

Our signed registry gains a **transition-hash chain**: each transition hashes
the tagged, length-framed **ASCII strings** `content_hash` and
`previous_transition_hash` (exactly 64 lowercase hex characters and 64 bytes
per operand), never their decoded 32-byte digests; the complete document,
including `chain`, is then Ed25519-signed. See
[ATTESTATION-SPEC-v2.md §5](./ATTESTATION-SPEC-v2.md) for the exact preimage.
Verifiers that have ever seen revision *N*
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

*(2026-12-15: revisions 4 and 5 were signed and published on 2026-12-10.
Revision 5, `issued_at` 2026-12-10T19:34:09Z, chains from revision 4
(`previous_transition_hash 45aec84e…`, `transition_hash 5cebce18…`), is
Ed25519-signed over RFC 8785 without its `signature` member under key
`kubetee-measurements-2026-11-25`, and lists four active records (Kimi K3.1 Pro,
one record for both Luxembourg pods; REAX-1.4; MiniMax H3-Image; MiniMax H3
video) and four retired ones (three MiMo records and the earlier Kimi record).
A retired record stays in the document with `status: "retired"` and a dated
reason, and neither matcher selects it. Policy is still `any-active-record`, with
no per-model or per-image pin for a verifier. A returning verifier that persisted
revision 5 rejects any older revision; a first-contact verifier can check the
signature and the chain it is given, not that revision 5 is the newest. Since
2026-12-10 the gateway's measured configuration also lists, per backend host,
the MRCONFIGIDs that backend may report; the gateway's backend check reports drift
unless the backend's registers match an active record and its MRCONFIGID is one
of its own listed values.)*

**Bounded fresh-head witness — REVIEWED design, not delivery (2026-12-03).**
The live chain above belongs only to the **backend registry**. The SNP `/2`
document (v17 at the 2026-12-03 read-back) has no chain or `not_after`; neither
the backend floor nor this proposal invents those fields or changes the SNP
schema. On 2026-12-15 the client verifier also
keeps a saved version floor for the SNP document (`reference-anti-rollback`,
`--min-reference-version`); that is a returning-verifier floor, not a chain. A returning verifier's persisted
floor rejects older accepted history, but a first-contact verifier still lacks
a global latest-history proof. RFC 9334 §§10, 10.1 and 10.4 permit timestamp
freshness without globally guaranteeing the latest history; an RFC 3161 timestamp
proves existence before its timestamp, not that the reference head is currently
the newest approved head.

The reviewed proposal is a **KubeTEE-specific, bounded signed fresh-head
witness**, not a global epoch, an append-only ledger, or an implementation of the
IETF epoch-markers draft. It is not deployed: no witness has been published, no
KMS/endpoint is operational, and no wire format, ordered CBOR/CWT grammar or wire
prefix has been selected. Its reviewed semantic constraints are:

- Pin a separate, role-scoped witness public key in explicit verifier trust
  configuration. A fetched witness cannot discover or rotate its own trust; the
  existing release-signing key remains offline.
- Bind the exact SNP role, TEE, runtime, supported document schema and version,
  content and transition hashes, and the already-pinned expected document
  signing key. A chain/head mismatch rejects; these semantics do not lend a
  chain to the SNP document.
- Require a fresh issuance/start time and `now < valid_until` on the witness
  under explicitly bounded verified lifetime/cap and clock-skew rules. Failed
  fetch, malformed or stale data, and signature or other validation failure
  reject, with no stale fallback. Old-document, current-document and freshness
  checks remain fail closed.
- Persist the local floor and carry the selected head identity in retained
  authenticated state; a lower head rejects. Renewal of the same head may refresh
  validity without creating a new document version.
- Before rollout, specify the publication cap, skew and replacement-window
  values. Renewal with a nonexportable KMS key must use one head writer;
  automated key trust/rotation and witness availability remain explicit delivery
  gates.

On first contact this would authenticate only **bounded recency of the reference
head**, bounded by the witness lifetime. It would not prove complete history or
latest-approved-head-forever, and would not authenticate backend, application,
image or GPU identity. First-contact newest/complete-history therefore remains
**OPEN operationally** until an implementation and those gates are independently
verified; the WG epoch-marker document in §3.3's map is separate standards work,
not this proposal's selected protocol.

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
  as the appraisal layer and align the verifier's result envelope). The public
  gateway envelope carried no `appraisal` EAR token on 2026-12-08.

**Delivery note (2026-11-29): PARTIAL.** The detached-signed **Kimi-only**
CoRIM and supplementary boot EAR exist; the JSON registry remains the
normative matching contract. Broader model coverage, a general CoRIM matcher,
and Veraison SEV-SNP appraisal are **not claimed**. Safe **multi-record CoRIM
set** publication (per-record generation bound to one registry revision) and
its RVPS ingest **preparation** (`kubetee-subnet/scripts/build-tee-reference-values-corim.py`
+ `tests/test_reference_values_ingest.py`) are **local implementation +
tests** (committed to this repository since 2026-11-29, not run against a live
service): prepared `RegisterReferenceValue` messages only —
**no live RVPS registration has been performed or is claimed**. The website
manifest/generation-pointer publication behavior and stricter LiteLLM EAR
display parsing are likewise local, not deployments or new live URLs.
*(2026-12-15: the single-record Kimi CoRIM publication was withdrawn; it
carried the record that registry revision 5 marks `retired` and nothing
consumed it. No CoRIM is published; the signed JSON registry is the source of
backend measurements.)*

**Publisher and reader safeguards (local, 2026-11-29):** the strict
single-CoRIM path and generation replacements require the exact signed registry
bytes, verify its signature and current records, and bind the authenticated
version/transition floor to the generation. An unkeyed manifest, forged floor,
missing/partial previous state, mismatched signed snapshot or malformed current
record cannot authorize replacement. Exact prior manifest state and named
artifacts are required on read and write; rollback restores the previous output
on injected failures. The root registry itself uses a flushed/fsynced
same-directory atomic rename. The focused publisher suite passed **34/34**,
then **172 passed with one optional-fixture skip**; no live public artifact was
changed. This is not a claim that independently fetched legacy HTTP sidecars
are one atomically visible generation. *(2026-12-15: registry revision 4,
whose added records come from verified 2026-12-08 backend captures, and revision
5, whose added records are read from fresh nonce-bound captures of each backend,
were signed offline and published on 2026-12-10 through their own tools in
`kubetee-website` (PRs #50 and #54). Revision 5 is the authoritative
publication.)*

**WG-document map (ietf-rats-wg, 2026-11) — each KubeTEE artifact has a
standards-track home; adopt the mature ones now:**

| KubeTEE artifact | WG document | Status / note |
|---|---|---|
| Evidence envelope | **EAT — RFC 9711** + **CMW — RFC 9999** | Published RFCs — adopt now (alongside the JSON) |
| Per-boot key binding (§3.1, §3.4 M2) | [`draft-ietf-rats-pkix-key-attestation`](https://github.com/ietf-rats-wg/key-attestation) | WG std-track; ASN.1 + **Go reference verifier** + sample data — buyers can verify with a non-KubeTEE verifier |
| Freshness + registry head (§3.2 anti-rollback) | [`draft-ietf-rats-epoch-markers-09`](https://datatracker.ietf.org/doc/html/draft-ietf-rats-epoch-markers-09) | **Active WG Internet Draft, not an RFC**; candidate standards work only. KubeTEE has neither selected nor implemented it. §3.2's bounded KubeTEE signed-head witness is a separate reviewed proposal, not an epoch-marker implementation |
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
  verifiable provenance. The backend registry is signed and hash-chained; the
  current SNP identity document is separately signed and unchained. Per-node
  records and documented custody make the allowlist auditable, but the same
  refutation applies unless buyers can **independently assess ownership, custody,
  and compromise status**: publishing IDs does not by itself remove KubeTEE from
  the TCB. Record the open questions EAT names — who supplies the IDs, how a
  relying party verifies they belong to the intended machines, and how they are
  retired on hardware replacement/decommission/compromise (signed active/revoked
  updates and, only for the backend registry, the §3.2 transition chain and
  floors) — in the contract's threat model section.

**Signed AMD publication; historical capture/read-back (updated
2026-12-03).** `tee-measurements.json` was then SNP schema
`kubetee.tee-measurements/2` **v17**, independently signature-verified over RFC
8785 and valid against the public schema, with three active `CHIP_ID`s,
`revoked: []`, no chain and no `not_after`. This authenticates the signed
publication only. Signed vendor-custody metadata does not establish exclusive
physical custody or client admission, and raw hardware-identity extraction is a
separate step from signed publication and actual gateway admission. *(2026-12-15:
the document is v144, signature-verified that day, with the same three active
`CHIP_ID`s, `revoked: []`, `policy: "required"`, a capture taken from an
authenticated SNP report on 2026-12-14, `observed_pod_identities` naming the
three production replicas of 2026-12-14, and still no chain and no `not_after`.
The same limits apply.)*

In the **historical 2026-11-29 v10 batch**, the website publisher authenticated
each AMD report before extracting its `CHIP_ID`; the singular
`capture.report_sha256` records that batch's first authenticated report and
`observed_pod_identities` names its three verified pods. Those dated v10 capture
and read-back results are not fresh v17 evidence and do not establish that a
strict consumer accepts current samples now. Current Rust behavior is local/
source revocation-first, active-second and custody matching, not a claimed live
all-replica consumer PASS; upstream PR #430 admission remains incomplete.
On 2026-12-08 the client verifier at the commit the skill pins (`9f286f1`)
passed `snp-machine-identity` for the replicas it checked; that is a client
verifier result, not PR #430 admission.

The local TDX `kubetee.tdx-instance-identities/1` schema is defined in
`kubetee-website/public/.well-known/tdx-instance-identities.schema.json` and
enforced by the registry normalizer and `kubetee-attestation-verifier/src/tdx_identity.rs`.
The `tdx_identity` policy consumes **post-verification Intel PCK collateral**;
a `verified: true` flag, host label, or unvalidated JSON cannot establish identity.
Externally verified collateral is an explicit separate trust boundary. For the
presented fresh quote, strict binding requires
`sha256(base64-decoded raw TDX quote bytes) == collateral.quote_sha256` from the
appraised collateral. By contrast, `capture.quote_sha256` is discovery provenance
for the **original authenticated capture** used to establish the signed identity,
not an equality pin requiring every later caller-nonce quote to have that unique
capture digest. Fresh quote bytes instead bind to their own appraised collateral
hash; capture provenance, PIID and custody policy remain strict and fail closed.
No live TDX PIID publication or strict live TDX identity read-back is claimed.

**Standalone Intel authentication now implemented locally (2026-11-29).** The
following supersedes this file's earlier statement that the verifier crate does
not verify Intel itself. The current reviewed verifier verifies the Intel
quote/PCK path in-process, reads the six registry-selection registers from the
authenticated quote rather than operator-controlled JSON assertions, and accepts
a legitimate Intel-authenticated singleton. It counts every recognized direct TDX
alias and TEE-tagged collection member before deployment-configuration or
collateral processing, rejects ambiguous evidence, and applies an ordinary
TLS-1.3-only collateral client with redirects disabled. Output and failure
metadata is escaped into one physical line. These improvements are local source
changes, not a new Intel certificate authority or an Intel Trust Authority
service.

The independent re-review reproduced **265 passing tests across 25 harnesses**,
a genuine Intel singleton control, ordinary collateral retrieval and the
same-origin HTTPS redirect refusal, and returned **READY for the reviewed local
fixes only**. It did not approve signing, publication, deployment or live
identity capture. **Full TDX verification is not complete:** no CC event-log /
RTMR replay is implemented by this verifier, and canonical-list TDX evidence
reports an explicit **SKIP** for deployment configuration rather than falsely
claiming an InitData/MRCONFIGID PASS. `UpToDate` is relative to the selected Intel
collateral, not an independent latest-revocation or freshness proof. These gaps
remain required before a full-bundle conformance claim; they are not a reason to
weaken the normative client checks.

The standalone read-back additionally requires exactly one active
measurement-matching record before returning a selected name, even if duplicate
records have identical identity/custody metadata. Both record orders reject, a
single legitimate match still succeeds, and record/model/diagnostic text is
escaped. The isolated suite passed **28/28**; this does not alter the shared
verifier's ordinary `any-active-record` launch-class policy.

**Intel TDX path merged to the verifier's `main` (2026-12-08, PR #16,
`e9c0b91`).** A separate implementation landed in `kubetee-attestation-verifier`:
it verifies a relayed backend quote in-process with `dcap-qvl` 0.7.1 against the
Intel SGX Root CA built into the verifier, fetches collateral from Intel PCS
(TLS 1.3, no redirects) or reads a file, and accepts TCB status `UpToDate` only
unless the caller names more. It then binds the evidence to the quote
(`report_data`, the v1 statement and its nonce, the keyset digest, the relayed
registers) and replays the event log's digests to RTMR0–3; it reads no event
payload, so that PASS says nothing about what the measured events were. When the
selected registry record carries `machine_identity`, it matches the PIID from
the quote's PCK certificate; `capture.quote_sha256` is provenance and need not
equal a fresh quote. Its own README records the limits: no published record
carries `machine_identity`, so TDX identity reports `UNPINNED`; no gateway
envelope relaying a backend quote was available to test the default nonce path;
there is no end-to-end VERDICT PASS test with TDX identity; GPU evidence is not
verified. This path is merged but not in the verifier commit the client skill
pins (`9f286f1`), so it is not a client-side delivery.

**Revision 5 captures (2026-12-10).** Each record added in registry revision 5
was read from a live, caller-nonce-bound quote taken through a public gateway,
one per backend pod (five pods, both Kimi pods included), with Intel collateral
fetched for it. The website's capture verifier reported 34 PASS, 3 INFO and
0 FAIL for each, including the Intel PCK chain, CRLs, event-log replay of
RTMR0–3 and MRCONFIGID = SHA-384(InitData) (`captures/registry-v5/` in
`kubetee-website`). The two Kimi pods show two distinct PIIDs in their PCK
certificates. No record publishes a PIID as `machine_identity`, so this is
capture evidence, not a TDX identity publication.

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
The selected backend registry must be the newest verified member of the supplied
authenticated history by version, content and transition hash and satisfy the
returning-verifier floor; §3.2's first-contact latest-history limitation remains.
Signed TDX PIID publication and live read-back remain outstanding; fresh
per-pod Intel collateral exists only as revision 5's capture evidence (above). Custody remains vendor-supplied provenance, not an
exclusive-physical-instance proof.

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

### 3.6 Output-bound provenance — SGLang keyed text watermark (design; not enabled)

**Status (2026-11-29): design only.** Verified at source level in the deployed
fork revision; enabled on no backend, no key provisioned, no detector deployed,
not runtime-tested against our launch configurations.

**Why it belongs here.** Every evidence tier we ship today is *adjacent* to the
response: the hardware quote covers the guest, and `X-KubeTEE-Proof` is a
gateway signature over the response digest. Nothing rooted in the backend guest
covers the model-output tokens themselves
([CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md) §1 and §3A).
The SGLang watermark is the only mechanism in the stack that writes a signal
*into the output tokens*, from inside the backend TDX guest, at token-selection
time. The same mechanism is the machine-readable marking layer for EU AI Act
Art. 50(2) (compliance plan Task 2.2), so one deployment serves both purposes.

**What the code does** (KubeTEE fork `b25fafc964cd`,
`python/sglang/srt/sampling/watermarking/`; upstream has since moved it behind
an algorithm-neutral interface and added SynthID Text, read at `2800baa29705`).
At each sampled position the engine computes the usual
distribution `p` (after penalties, grammar mask, temperature, top-k/top-p/min-p),
then replaces the random draw with a keyed deterministic choice:

```text
context_hash = H(last h token IDs)             # h = context window, default 4
u_i          = H(key, context_hash, token i)   # uniform in (0,1)
pick argmax over p_i > 0 of log(u_i) / p_i
```

Detection needs only the key and the token IDs (plus the tokenizer when starting
from text); it does not load the model and needs no GPU. The result is a
p-value, not a signature.

**Where the watermark gets its information — and what follows.** It has exactly
three inputs: the secret key, the preceding token IDs, and the distribution the
engine was about to sample. The weights influence the output only through that
distribution. **No weights digest, model name, image digest or quote enters the
hash.** A positive detection therefore proves one thing: *these tokens were
selected by something that held the key*. Any sampler holding the key — another
model, a different engine, or a script with no model at all — produces text
that detects identically. **The watermark does not certify which weights ran.**

**What it can carry in our trust model.** The claim is a chain, and each link
is only as strong as the measured surface behind it:

1. `detect(text, K)` is positive → the tokens were selected by a holder of `K`.
2. `K` exists only where the KBS released it → inside a guest that passed
   appraisal for that release path.
3. That guest's composition is whatever the release policy and the measured
   launch inputs pin.

For link 2, the KBS compares no `MRTD` or RTMR for TDX guests (a genuine quote,
TCB `UpToDate` and debug off suffice). Since 2026-12-10 it releases each TDX
backend's sealed secret bundle only to a guest that presents that backend's
InitData digest (MRCONFIGID) as well as its role; its other rules compare no
InitData, on either TEE. The role that selects a key is declared by the
launcher in InitData.

**Link 3 is weak today.** Since 2026-12-10 each backend model has its own
InitData and MRCONFIGID (registry revision 5; one Kimi record covers both Kimi
pods), and its measured agent policy denies by default and names the container
images (`tag@sha256`) and arguments the pod may start; the earlier shared
InitData's policy set `default CreateContainerRequest := true`. `MRTD` and
`RTMR1-3` are still identical across the backends; the registry still matches
any active record with no per-model or per-image pin for a verifier; and no
weights digest is among the measured launch inputs. With the surface as it
stands, an enabled watermark would support at most: *"sampled inside a TDX
guest that presented backend X's measured InitData and received the key"* — not
which weights, and nothing about the container beyond what that InitData's
policy names.

**Prerequisites before any "produced by model M" statement.** Each is a
measurement change (new registry records):

| # | Requirement | Why |
|---|---|---|
| P1 | Per-model watermark key **and** a per-model release identity the KBS can distinguish (per-model InitData role or claim) | Until 2026-12-10 every backend guest presented the same measured identity, so a per-model key path was separated only by what the pod spec asked for — operator-controlled. Each backend now has its own InitData digest, which the KBS pins for that backend's sealed bundle; no watermark key exists |
| P2 | Measured container pin: `tag@sha256` image and the launch arguments (`--enable-watermark`, `--watermark-config`, `enforce_all`) in the measured `policy.rego` (the gateway's `policy-litellm.rego` already pins its image this way) | Otherwise a guest of the right class can run another engine, or the same engine without the flags, and still receive the key |
| P3 | Measured weights: a weights digest verified in-guest before key release or serving, bound into the measured inputs | Without it the chain ends at "the approved engine", not "the approved weights" |
| P4 | Key custody in the KBS: generated and stored there, delivered through CDH to a guest-only file (mode 0600), never in a manifest or on the command line (upstream: inline JSON is visible in `/proc/*/cmdline`) | The key is the whole secret; KBS administration and storage stay in the TCB, as for every KBS-released key |
| P5 | Detector inside an attested guest, key from the same KBS gate, returning a signed result (content hash, detector identity, timestamp) | The detector holds the key and can therefore forge; a verdict is only as trustworthy as the detector's own attestation |

**Configuration notes (from the fork README at `b25fafc964cd`).**

- `enforce_all` rejects an explicit opt-out, but a request that supplies its own
  `watermark.key` still **replaces key A**. Use dual-key mode (`key_b`): key B
  stays server-owned on every watermarked request. Decide at the gateway whether
  client `watermark` fields are passed through or stripped.
- Greedy requests (`temperature=0`, `top_k=1`) carry **no** mark.
- Short and low-entropy outputs give weak statistical power; at most 4,096
  contexts per request are marked.
- Paraphrasing and translation erase the signal; re-tokenized text is weaker
  than the server's own token IDs.
- The hash is 32-bit MurmurHash3-derived with a 64-bit key. Upstream states it
  is not a cryptographic PRF and that a key holder can both detect and forge.
- Unsupported combinations fail closed at startup (upstream matrix: PD
  disaggregation, custom logit processors, the embedded Rust API server,
  non-CUDA devices; beam search per request). Our Granian mTLS transport and
  per-model speculative settings have not been tested with the flag.

**Client-keyed variant (candidate, unevaluated).** Because a request may carry
its own key, a client could send key A, receive the token IDs
(`return_token_ids`) and run the standalone detector itself, with no KubeTEE
detector in the path. That would show the returned tokens were selected *after*
the serving path learned the client's key — a freshness and non-substitution
signal against anything that never saw the request. It still says nothing about
weights, and it needs gateway pass-through of both fields, which is unchecked.

**What may be claimed once enabled (and no more).** "Text returned by model M's
endpoint carries a keyed statistical mark applied inside the backend guest;
KubeTEE's attested detector can test a text for it." Statements about the
specific image, flags or weights wait for P1–P3.

## 4. What this does not prove (additions to the client-facing list)

- **The gateway attestation is the gateway's.** It does not cover backend GPU
  guests, model weights, a given prompt or completion, the Skills Hub scanner
  guest, or Trustee. There is no per-request hardware verification, and an
  HTTP 200 or an unsigned summary is not verification.
- **The client verifier's coverage is bounded (2026-12-15).** The verifier
  commit the skill pins (`9f286f1`, unchanged in skill 0.4.0) accepts AMD
  SEV-SNP reports only, on the VCEK path (legacy SEV/SEV-ES are rejected; VLEK
  is not supported, and the signed SNP document says `vlek_supported: false`).
  It compares the reported, committed, launch and current
  TCB with the signed minimum. It does not check VCEK revocation or
  `family_id`/`image_id`/`guest_svn`/`platform_info`. The verifier's `main`
  (PR #15, 2026-12-08, not in the skill's pin) adds a fail-closed check of AMD's
  product CRL, which covers the ARK and the ASK or ASVK only; by that
  verifier's reading of AMD's documents, no AMD CRL covers an individual VCEK.
  Its opt-in VLEK path is tested against AMD sample
  evidence only; no VLEK-signed report has passed its full verification.
- Per-boot key rotation proves key freshness per boot; a *live* guest can still
  be compromised after measurement — runtime policy and KBS release gates
  remain the containment story (unchanged).
- **Gateway TLS-key non-possession is per attesting session, not name-wide
  (2026-12-07).** The verifier compares the connection key with the
  quote-bound key, so the claim covers a session whose leaf was checked on the
  evidence connection. A client that checks only WebPKI also accepts other
  valid certificates for the name until they expire: Cloudflare's four
  `*.kubetee.ai` wildcards (issued by Google Trust Services under Cloudflare's
  own account, valid to 2027-01-31; no longer served and unable to renew since
  Universal SSL is off; only Cloudflare Support can revoke them), and revoked
  certificates if the client ignores revocation.
- **The independent verifier does not prove freshness for the caller.** It has
  no caller-nonce input: it checks that the v2 statement's nonce equals the
  envelope's own `nonce` field and that `report_data` binds that statement,
  but it does not know the nonce the client sent. The client must compare the
  envelope's `nonce` with its own (the `kubetee-skills` helper does this with
  `--expected-nonce`).
- **Trustee (KBS, AS, RVPS) runs outside a TEE and is administered by the
  operator.** The operator can read every KBS resource, including the
  gateways' ACME account keys, and can change the release policy. The CAA
  account pin therefore limits issuance to an account whose key the operator
  can read; it does not limit issuance to attested guests. Attesting clients
  reject any certificate whose key is not quote-bound. Trustee's EAR signing
  key is a Kubernetes Secret, and the RVPS `snp_*` references lapse
  2027-11-19/20 unless re-registered.
- **DNS control overrides CAA.** Whoever controls the DNS zone (the operator)
  can change CAA and obtain a certificate from another CA or account. This
  cannot be prevented, only detected through Certificate Transparency;
  attesting clients reject such a certificate. CT monitoring of the gateway
  names is not yet automated; it is planned with the confidential-Trustee
  follow-up in §5.
- **The KBS release policy pins the gateway role, not each guest's InitData.**
  The KBS releases the gateway's secrets by InitData role with an affirming
  launch measurement; it does not pin each guest's exact InitData digest
  (`HOST_DATA`). That pin is planned once the KBS itself runs confidentially
  (§5). The only InitData pins are on the TDX backends' sealed bundles (since
  2026-12-10, each released only to a guest presenting that backend's
  MRCONFIGID); no other rule compares InitData, on either TEE, and no rule
  compares a machine identity. The role that selects secrets is declared by the
  launcher in InitData. For TDX guests the KBS compares no `MRTD` or RTMR (a
  genuine quote, TCB `UpToDate` and debug off suffice).
- A relayed handshake from a genuine co-located guest passes unless instance
  identity is pinned (§3.4). The signed SNP `/2` AMD publication (v17 on
  2026-12-03, v144 on 2026-12-15) carries three active `CHIP_ID`s and `revoked: []`; signed
  vendor-custody metadata is not an exclusive physical-instance guarantee.
  Matching was local/source behavior until the client verifier added
  `snp-machine-identity` (2026-12-08), and the historical 2026-11-29 v10
  capture/read-back does not establish complete current strict client/PR #430
  admission. There is
  **no live TDX PIID publication** or strict live TDX identity read-back. Local
  TDX implementation and the merged verifier path (§3.4) do not close this gap
  without signed publication and read-back.
- **Direct Intel quote/PCK authentication is not full-bundle verification.** The
  reviewed local verifier does not replay a CC event log to RTMR0–3. Canonical-list
  TDX deployment configuration is explicitly **SKIP**, not an unperformed PASS.
  The verifier path merged on 2026-12-08 (§3.4) replays the event log's digests
  to RTMR0–3 but reads no event payload, and it is not in the skill's pin.
  The exact full-bundle InitData TOML is delivered for the normative gateway and
  backend forms, but that document is not a full Docker Compose, image, launch
  flag or weights attestation. Compact
  inline envelopes do not carry it. These are coverage gaps in the local
  verifier, not relaxed client/verifier obligations.
- **The published gateway configuration covers one file (2026-12-14).** For
  every signed gateway tuple, the InitData and the `config.yaml` it pins (by
  SHA-256, through the agent policy) are published under
  `https://kubetee.ai/.well-known/tee-gateway-configs/<host_data>/`, with an
  Ed25519-signed index. Skill 0.4.0's `config` command checks the chain from the
  verified report's `HOST_DATA` to that file. It accepts only startup arguments
  and policy rules whose digests that skill version reviewed, so a release that
  changes either reports `CONFIG NOT VERIFIED` until a new skill version ships.
  That is the case for the production release of 2026-12-19
  (`1.112.9-kubetee.1`).
  The chain covers the configuration file the gateway starts with, not settings
  it holds elsewhere, backends or weights.
- **A compact GPU summary is not public verification of the complete raw GPU
  set.** The documented fresh composite binds the caller nonce in the CPU quote
  and eight GPU SPDM frames. Only the compact summary + `evidence_digest` are
  relayed publicly. Full GPU reports and certificate chains are available on the
  authorized backend east-west evidence path; actual partner extraction and
  verification of those bytes remains separate. The commitment does not attest
  model weights or prove that a public caller independently checked all eight
  reports. On 2026-12-08 the public gateway envelope carried no TDX backend
  relay at all (verifier `SKIP registry-match`). A backend's own evidence (TDX
  quote, event log and the compact GPU summary) can instead be returned with an
  inference response when the caller sends `X-KubeTEE-Nonce`; registry
  revision 5's captures were taken that way (§3.4).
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
- **An output watermark (§3.6) is not proof of weights.** It identifies a
  holder of the watermark key. It becomes evidence about the engine and the
  model only through KBS key custody plus measured image, launch-argument and
  weights pins that do not exist today (P1–P3). It is statistical, removable
  by paraphrase, absent on greedy requests, and forgeable by any key holder.

## 5. Execution order (2026-11-29, current work queue)

*(2026-12-07: the gateway TLS serving key, which this queue did not list
separately, is delivered — §3.1 delivery note. Its follow-up is recorded after
the list.)*

1. **Live signed AMD `CHIP_ID` machine-identity publication.** Capture only
   authenticated SNP reports, publish `active[]` + `revoked[]` + `capture` with
   separate `machine_custody`, sign the record, and prove independent live
   read-back. *(Historical v10 result, done 2026-11-29: three active gateway
   identities and read-back were verified then; the singular capture limitation
   is documented above. SNP `/2` publication status is in §3.4 and
   the delivery matrix. That dated result is not complete current strict client/
   PR #430 admission.)*
2. **RFC 9261 connection binding.** Bind the buyer-facing evidence to the
   negotiated TLS messages and current connection state using exported
   authenticators; add cross-connection relay and diversion tests. *(client
   core, verifier checks, and the fail-closed gateway response contract are
   implemented and tested. Live minting is **deferred pending upstream** — first
   a narrow Granian exporter-seam request, with LiteLLM Rust-forwarding as a
   possible follow-up. No custom frontend or live headers are deployed.)*
3. **TDX PIID pinning.** Define the TDX identity schema, accept PIID only from
   authenticated Intel/PCK input, and implement an explicit absent-identity
   policy. *(source implementation includes strict record and collateral
   handling, raw-quote binding, signed history selection, active/revocation
   policy and explicit Processor CA `UNAVAILABLE`. Direct in-process Intel
   quote/PCK authentication is now also locally implemented and independently
   reviewed. 2026-12-15: a separate Intel path with PIID matching is merged to
   the verifier's `main` (PR #16) but not in the skill's pin, and registry
   revision 5's captures carry fresh per-pod Intel collateral; signed PIID
   publication and read-back remain outstanding.)*
4. **Complete evidence-bundle configuration, replay and publication tests.**
   Implement CC event-log replay to RTMR0–3 and canonical-list TDX
   InitData/MRCONFIGID verification in the standalone verifier; keep
   canonical-list coverage reported as unverified until implemented. Prove the
   production-shaped full bundle with a genuine singleton, never by inventing a
   configuration digest or weakening acceptance. Finish the gateway head/base
   OpenAPI comparison in the correct project interpreter. Verify a raw GPU SPDM
   set's certificate chains, nonce echo and `evidence_digest` through the
   authorized partner path. Complete independent source review of the publisher
   hardening, then—only with authorization—sign/publish a generation and read
   its exact bytes plus the client's authenticated floor. Local tests by
   themselves do not close these operational gates. *(2026-12-15: the merged
   verifier path replays event-log digests to RTMR0–3 (§3.4); the other parts of
   this item are open.)*
5. **Silicon-LTK dual possession.** After hardware LTK enrollment and a
   guest-accessible signing ABI exist, prove possession of both the per-boot
   evidence key and the enrolled hardware identity key.
6. **Output watermark (§3.6).** Enable the SGLang keyed watermark with a
   KBS-released key and `enforce_all` + dual-key on one canary backend; verify
   detection on served token IDs and measure throughput; then stand up the
   attested detector. *(design only. The Art. 50(2) marking duty needs just
   this step. The "produced by model M" attestation claim additionally needs
   P1–P3: per-model release identity, measured image and argument pin,
   measured weights.)*

Item 3's verified Intel-PCK input path is implemented and proved against
existing genuine offline fixtures; its next gate is fresh vetted collateral for
every relevant replica (on 2026-12-10 for registry revision 5's five captures),
identity publication and independent read-back. Item 4
blocks a complete full-bundle conformance claim; the current passing local
suites do not substitute for it. Item 5 waits for hardware enrollment and the
signing ABI; item 2 waits for the upstream exporter seam. Offline Platform CA
proof does not imply current live identity, publication, or signed Processor CA
absence verification. The AMD/v2 SayGM consumer path remains an upstream review
and deployment gate, not a merged rollout.

**Follow-up to the gateway TLS delivery (planned, 2026-12-07).** Run Trustee
(KBS, AS, RVPS) in a TEE; once the KBS itself runs confidentially, pin each
gateway guest's exact InitData digest (`HOST_DATA`) in its release policy; and
automate Certificate Transparency monitoring of the gateway names. On
2026-12-15 none of these is deployed, so the §4 boundaries on Trustee
administration, the release policy and CT apply until then.

## 6. Rollout shape (proposal only — no dates)

**Progress (updated 2026-12-03; step 3 updated 2026-12-07; step 5 updated 2026-12-15):** step 1, the
**dedicated gateway evidence-key** slice of step 3 (and, since 2026-12-07, its
gateway TLS-serving-key slice), the backend transition-chain slice of step 5
(**live revision 7** since 2026-12-16), and
the SNP `/2` **signed AMD `CHIP_ID` publication** (v17 at 2026-12-03, v144 on 2026-12-15, v170 on 2026-12-19) are done only to those
stated scopes. Signed identity publication is not complete strict client/PR #430
admission. Returning-verifier floors work, while first-contact newest/complete
history remains open and the bounded witness is reviewed/proposed, not deployed.
The Kimi-only signed CoRIM was withdrawn on 2026-12-15 and was never broader delivery. Step 2 is
**blocked**, step 4 is **open**, and step 6 is the contract revision being made
now. **Overall Phase 6 is not complete.**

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
   binding in the shim/image line (GitHub Actions build). *(live as v2; since
   2026-12-07 the gateway also serves TLS with this key — §3.1 delivery note.
   Backend per-boot generation is not covered by this completion note.)*
4. Upgrade connection binding: RFC 9261 exported-authenticator evidence
   (binder-9 class) using current connection state/negotiated TLS messages for
   the buyer-facing tier, and Silicon-LTK dual proof-of-possession (EAT model
   M2) after enrolled hardware and its signing ABI exist (§3.4). *(open)*
5. Transition chaining is **done at live backend registry v3** for
   returning-verifier floors (revision 7 since 2026-12-16, chained from
   revision 6); that chain does not belong to the SNP document. First-contact
   newest/complete history remains **OPEN**: the separate bounded signed-head
   witness is reviewed/proposed, with no deployed witness, endpoint, KMS or
   selected wire format. The Kimi-only signed CoRIM was withdrawn on 2026-12-15. The signed AMD `CHIP_ID`
   publication is **live** in SNP `/2` `tee-measurements.json` (v17 at the
   2026-12-03 read-back, with three active IDs, `revoked: []`, separate
   `machine_custody`, no chain and no `not_after`; v144 on 2026-12-15 has the
   same IDs and shape). Local/source Rust matching enforces revocation-first,
   active-second and custody policy; the historical 2026-11-29 **v10** capture
   and read-back verified three gateway replicas then, with singular
   `capture.report_sha256` and `observed_pod_identities` recording that batch.
   Those historical results are not a current all-replica PASS or complete strict
   client/PR #430 admission. The local TDX PIID contract and absent-identity
   policy are implemented and independently reviewed; the gm-miner adapter proves
   real Intel-verified Platform CA metadata extraction offline, and registry
   revision 5's captures carry fresh per-pod collateral, while identity
   publication and read-back remain outstanding. The safe
   multi-record CoRIM set publication and RVPS ingest preparation are local
   (prepared messages only — no live RVPS registration), not a live URL or general
   matcher. Vendor custody remains in the TCB.
6. Revise
   [ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) /
   [CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md) to record the
   exact current contract, narrowed residuals and local-vs-live boundaries.
   *(documentation revision in this change; it does not mark Phase 6 complete
   or substitute for signed publication, deployment and read-back.)*

## 7. Sources (surveyed 2026-11-27 — verify before citing in the contract)

- **Local implementation and read-back evidence (2026-11-29):** direct Intel
  quote/PCK authentication and collateral retrieval are in
  `kubetee-attestation-verifier/src/tdx_dcap.rs` and `tdx_collateral.rs`;
  evidence selection/configuration coverage is in `registry.rs`; output escaping
  is tested through the real CLI. Independent review reproduced **265 verifier
  tests across 25 harnesses**, the genuine Intel singleton positive control,
  ordinary collateral retrieval over TLS 1.3 and no redirect following, and
  returned **READY for the reviewed local fixes only**. The read-back crate in
  `gm-miner/tools/tdx-piid-readback` passed **28/28** isolated tests; website
  publisher focused and complete suites passed **34/34** and **172 passed with
  one optional-fixture skip**. These gates do not establish CC event-log replay,
  canonical-list configuration coverage, a new signed generation, a gateway
  rollout or live per-replica identity. The raw-GPU evidence contract remains
  described by [ATTESTATION-SPEC-v2.md §3.2](./ATTESTATION-SPEC-v2.md), with full
  reports restricted to the east-west evidence service; this local review did
  not independently replay that partner extraction. Current-publication checks
  were read-only HTTPS reads with source-pinned public key verification and
  tampered-input negative controls, not signing or backend/model probing.
- **Gateway TLS possession (2026-12-07):** `kubetee-attestation-verifier`
  commit `77bb4b52c4c2595ed9c2191e4e4d31c2a07184b2` (PR #11; the
  `tls-key-custody` check came with PR #10, `ca93ac1`); that verifier's
  per-replica runs against both gateways on 2026-12-07, including the
  separate-connection versus same-connection leaf-capture comparison;
  KubeTEE-AI/litellm PR #49 (the separate nonce signature, closed 2026-12-07);
  the CAA read-back from the Cloudflare API, both authoritative servers,
  1.1.1.1 and 8.8.8.8 with DNSSEC validation, and the Let's Encrypt
  staging-directory refusal test. Standards: RFC 8555 (ACME) and RFC 8657 (CAA
  `accounturi`).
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
  [`draft-ietf-rats-epoch-markers-09`](https://datatracker.ietf.org/doc/html/draft-ietf-rats-epoch-markers-09)
  (**active WG Internet Draft, not an RFC**; KubeTEE has not selected or
  implemented it, and §3.2's bounded signed-head witness is separate),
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
- Output watermark (§3.6, read 2026-11-29): KubeTEE fork source at
  [`b25fafc964cd` `sampling/watermarking/`](https://github.com/KubeTEE-AI/sglang/tree/b25fafc964cda56ff7d8cf32f59a38f003a95abc/python/sglang/srt/sampling/watermarking)
  (README, `config.py`, `detector.py`) and
  [`examples/watermark/`](https://github.com/KubeTEE-AI/sglang/tree/b25fafc964cda56ff7d8cf32f59a38f003a95abc/examples/watermark)
  (reference detection server); upstream operator guide
  `docs/docs/advanced_features/text_watermarking.mdx` at `sgl-project/sglang`
  `2800baa29705` (hash contract, compatibility matrix, benchmarks); upstream
  origin PR [#37577](https://github.com/sgl-project/sglang/pull/37577).
  Regulatory context: Commission Guidelines on Art. 50
  ([C(2026) 7702](https://ec.europa.eu/newsroom/dae/redirection/document/131215))
  and the [Code of Practice](https://ec.europa.eu/newsroom/dae/redirection/document/129555)
  Section 1 (Sub-measure 1.1.2 watermark; Measure 2.1 detector).
