# KubeTEE attestation specification — `kubetee.attestation.v1` (legacy) + `kubetee.attestation.v2` (current)

> **Scope as of 2026-12-03; TLS possession updated 2026-12-07; release
> admission and verifier checks updated 2026-12-08; gateway headers, proof
> recipes, published documents and backend registry updated 2026-12-15;
> gateway release, proof routes and backend registry re-checked 2026-12-19
> (gateway `1.112.9-kubetee.1`).** The gateway
> serves the **`kubetee.attestation.v2` quote-bound key binding** (§3.4) as its
> current request binding; the `v1` `keyset_digest ‖ zero-tail` binding
> documented in §3 is the **legacy** form,
> retained here for existing clients and for historical continuity of this
> contract. New gateway integrators verify **v2**, including the keyset-bound
> context. Since 2026-12-07 the quote-bound per-boot key is also the gateway's
> TLS serving key, so `tls_possession` is satisfied by `key_possession` plus
> the client's check that the leaf of its own TLS connection, the one that
> fetched the evidence, carries that key (§3.4, §6 step 7). The separate
> TLS-serving-key nonce signature was retired that day.
> PR #430 is still an incomplete consumer gate. The bindings share the evidence
> framing (§1) and measurement composition (§2); v2 adds the §3.4 keyset member
> and dedicated-key possession proof. The backend epoch/fresh construction in
> §3 remains the distinct backend contract. "v1" in this document's title refers
> to the legacy gateway binding and that backend construction, not to this
> document's revision.

**Deployment described:** KubeTEE's public gateway at `https://llm.kubetee.ai`
on the Subnet-Owner-controlled `kubetee` cluster — **AMD SEV-SNP** Kata
replicas (`kata-qemu-snp-runtime-rs`), routing to **Intel TDX** SGLang backends
(`kata-qemu-nvidia-gpu-tdx-runtime-rs`); the staging gateway is
`https://staging-llm.kubetee.ai`. The release the replicas run is the one the
signed document
[`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json)
names in `provenance` and admits in `release_measurements` (§5 "Release
admission"); a verifier's PASS line names the matched `image_ref`. That
document changes with every release, including config-only releases, so this
text names no image tag, document version or `host_data` as current.
On 2026-12-14 the production and staging gateways each ran three replicas of
`ghcr.io/kubetee-ai/litellm-database:1.112.2-kubetee.28@sha256:bd3a204437d9776b6e869eaa5b529b56d116c244a4d140eae2ce3373cdacf717`
in ACME mode (§4), which `1.112.2-kubetee.7` introduced on 2026-12-07; the
signed SNP document (version 144 on 2026-12-15) names that image in
`provenance`. On 2026-12-19 the signed SNP document (version 170) names
`ghcr.io/kubetee-ai/litellm-database:1.112.9-kubetee.1@sha256:66e88aca70a6a3028cc73b695f9f293bb89d01fa6f9909a78cc9834b1579bd79`
in `provenance`, and the published configurations of both the production and
the staging gateway name that image. On 2026-12-07 13:50Z production ran `1.112.2-kubetee.8`
(`sha256:ecc4e81af28bee50363e9b68753feac89e44504a4c69307545e5d553a48384ed`).
The SNP **v17** values in §2
and §5 (primary `1.110.2-kubetee.22` provenance, three measured `.22`/`.24`
release tuples) are the 2026-12-03 read-back, kept as a historical record. The
SNP publication schema/version and AMD report versions 3–5 are separate
version domains from the backend registry version.

**Audience:** clients and partner verifiers integrating with
`https://llm.kubetee.ai`. This document is the protocol contract: roles and
evidence framing, measurement composition, request binding, key custody, the
published reference documents, and the required verification.
The [evidence reference](https://kubetee.ai/docs/evidence-reference/) is the endpoint
how-to, [ATTESTATION-REFERENCE-MEASURES-SGLANG.md](./ATTESTATION-REFERENCE-MEASURES-SGLANG.md)
holds the backend reference values, and
[EAST-WEST-ATTESTED-MTLS.md](./EAST-WEST-ATTESTED-MTLS.md) describes the
backend hop.

---

## 1. Roles, TEEs and evidence framing

| Role | Guest | TEE | Populated evidence |
|---|---|---|---|
| `litellm` | public gateway | AMD SEV-SNP | `evidence.snp` (native `attestation_report` + `cert_chain`) |
| `nim-terminator` | SGLang model backend | Intel TDX | `quote` (Intel DCAP) + `event_log` (TCC) + `evidence.tdx` |

Roles and TEEs are independent; the evidence half is **disjoint per TEE**. An
SNP report is not an Intel quote and an Intel quote is not an SNP report: AMD
evidence is verified through AMD's VCEK certificate path, TDX evidence through
Intel DCAP. Never apply one TEE's image or measurement fields to the other, and
reject any response whose `tee` / `tee_type` / `runtime_class` disagree with the
populated half.

The gateway evidence endpoint is
`GET https://llm.kubetee.ai/v1/attestation?nonce=<64 lowercase hex>` and needs
no API key. The signed reference document also names `X-KubeTEE-Nonce` as a
header form of the nonce for `GET /v1/attestation`. The live envelope's
top-level keys are `nonce`, `report_data_input`, `quote`, `cc_eventlog`, `tee`,
`runtime_class`, `key_possession`, `pod`, `spec_version`, `tee_type`, `keyset`,
`bindings` and `evidence`. On 2026-12-08, and again on 2026-12-15, the public
gateway envelope carried no TDX backend relay (top-level `quote` and
`cc_eventlog` are null) and no EAR `appraisal`.

The optional `appraisal` object carries a Trustee EAR with AR4SI
trustworthiness claims. It is **boot appraisal**, supplementary to the fresh
report for the caller's nonce, never request freshness or resource
authorization. Its absence is compatible with independent hardware appraisal
and does not prove that the producer cannot supply an EAR. For any claimed
complete full-bundle EAR-inclusive acceptance, a present EAR must be evaluated
against the verifier's pinned trust roots and appraisal policy; if it is
present but cannot be appraised, that acceptance fails rather than silently
skipping it. PR #430 does not claim EAR appraisal.

The production confidentiality boundary has two hops:

1. The public request terminates in an SNP LiteLLM guest. Its live v2 report
   commits a per-boot key that, since 2026-12-07, is also the guest's TLS
   serving key; the client checks that the leaf of the connection that
   fetched the evidence carries that key (§3.4).
2. The gateway calls the TDX backend over strict mTLS. That backend is
   appraised at boot before Trustee releases its identity (for TDX that
   appraisal compares no launch measurement; §7), and serves its own
   fresh in-guest evidence envelope (§3.2). A composite **CPU + GPU** mint
   (all GPUs of the guest: eight on a Kimi K3.1 Pro pod, four on DeepSeek V4.1
   Flash 1214, one on each other Dallas backend) with the caller's nonce bound
   into the CPU quote's `report_data` is **deployed** on the
   `X-KubeTEE-Nonce` tier, rate-limited to 1 per minute per key; the unlimited `X-KubeTEE-Proof` tier attaches the routed pod's cached
   evidence plus a gateway signature binding it to the response (§3.3, and
   [CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md) §3A).

Some model rows are served by an outside provider rather than a KubeTEE TDX
backend, and a failed request may be retried on one. Since
`1.112.2-kubetee.28` every response that a model row served carries
`X-KubeTEE-Provider` (`kubetee`, the name of an outside provider such as
`redpill` or `chutes`, or `unknown`),
decided from the row that served it; `kubetee` is named only when the row's
`api_base` host ends in `.inference.kubetee.ai` and the row carries no other
provider tag. When a nonce or proof request is served by any other provider,
the gateway sends `X-KubeTEE-Backend` (the row) and
`X-KubeTEE-Backend-Attested: not available (provider: <provider>)`, fetches
no backend evidence, and its own SNP evidence is unchanged. An error response
that no row served carries no provider header and
`X-KubeTEE-Backend-Attested: not available (no served backend)`. On a stream
that fails over after its first chunk, the headers describe the first attempt;
a verified stream is not continued on another provider (§3.3).

The gateway also calls the Skills Hub scanner (`skill-scanner`, static scan
only), a separate AMD SEV-SNP Kata guest with its own measured InitData and KBS
grants, over east-west TLS 1.3 with the gateway's client certificate. It has
run in staging and production since 2026-12-08. The
gateway attestation does not cover the scanner guest.

CoCo, Trustee and KBS remain standard upstream components in their own evidence
formats. The gateway is not presented as a miner or as a replacement for either
party's independent hardware appraisal.

---

## 2. Measurement composition

### 2.1 SNP report fields (gateway)

| SNP report field | Contract |
|---|---|
| `measurement` | 48-byte SHA-384 launch measurement covering the declared guest composition. Compare against the independent published reference, not a value supplied only by the serving guest. |
| `host_data` | 32-byte prefix of the SHA-384 digest of the exact **uncompressed InitData TOML**. Kata 4.4 computes that digest and truncates it to 32 bytes for `HOST_DATA`. It is not a SHA-256 digest. The document itself is served verbatim as `evidence.vm_config.initdata_toml`, so the verifier recomputes this digest from the served bytes (§2.3). |
| `report_data` | The exact 64-byte **current v2** request binding defined in §3.4. The v1 construction in §3 applies only to retained legacy artifacts. |
| `policy` | Compare the **exact signed tuple** component by component: `debug_allowed`, `migrate_ma_allowed`, `smt_allowed`, guest ABI major/minor and exact `guest_policy`; also require VMPL0. In the 2026-12-03 SNP v17 read-back the signed tuple was false, false, true, 0, 0 and `0x0000000000030000`; take the current tuple from the signed document. Structural report versions 3, 4 and 5 are supported; that is separate from any effective v5-only mitigation requirement. |
| `tcb` | Validate the AMD VCEK chip/TCB relationship. Apply signed `bootloader`, `tee`, `snp` and `microcode` values as **minimum floors component by component**, never exact-equality ceilings; a newer component is not rejected merely for being higher. |
| `cert_chain` | Cryptographically validate ARK/ASK/VCEK by certificate roles, AMD roots and processor generation and check required intermediate revocation material. The ASK/intermediate CRL normally comes from the authenticated parent ARK chain, not an assumed ASK self-CRL. CoCo `cert_type` strings are serialization labels, not trust decisions. |
| `signature` | Verify the report using the processor's verified VCEK. VLEK is not supported by this release contract. |

These are **appraisal requirements**, not a claim that every current live report
has already passed every check. When the applicable AMD bulletin requires a
v5 mitigation vector, require effective report v5 and evaluate the required
bits in both launch and current mitigation vectors. `ALIAS_CHECK_COMPLETE` is
authenticated `PLATFORM_INFO` **bit 5**, not SMT or `guest_policy`; where the
applicable policy requires it, missing information or a zero bit fails closed.
Do not infer any of these checks from chain validity alone.

In the 2026-12-03 SNP v17 read-back (historical) the published launch
measurement for the gateway was:

`20f0e183b7844cc835118d804699ab8b6cdab297414d8f54d70331378ff0d7fdd8a7548a0253ba561bec21e13a0dcc67`

and the primary `.22` full uncompressed InitData digest was:

`sha384:89e2e8860783dfb5d9469df4f82549c7d0bdb8f3cc92a99fb7bdae376c94e9ff1aa061b30b09b06f45ee2795f9b49aed`

Its first 32 bytes, `89e2e8860783dfb5d9469df4f82549c7d0bdb8f3cc92a99fb7bdae376c94e9ff`,
had to equal the authenticated report's `HOST_DATA`. The launch measurement is
the same for staging and production; `host_data` differs between them and
changes with every InitData change, including config-only releases. Take the
tuple for a report from the matching signed `release_measurements` entry (§5
"Release admission"), never from this text; do not rewrite the shared launch
measurement merely to freshen provenance.

### 2.2 TDX launch registers (backend)

| TDX register | Contract |
|---|---|
| `MRTD` | 48-byte SHA-384 measured by the TDX module over the initial TD (OVMF + kernel + initrd + cmdline). Captured from the quote's TDINFO and cross-checked by CC event-log replay. |
| `MRCONFIGID` | 48-byte SHA-384 of the exact **uncompressed InitData TOML** — the TDX sibling of SNP `host_data` at full digest length. Served verbatim as `evidence.vm_config.initdata_toml` (gateway and backend), so the verifier recomputes `sha384(initdata_toml)` and compares it to the quote's `tdinfo.mrconfigid` directly. |
| `RTMR0` | Firmware / CCEL measurement. **Node-specific**: it legitimately differs per host and is one reason matching is any-active-record (§5). |
| `RTMR1` | Kernel command line. |
| `RTMR2` | Initrd / OS. |
| `RTMR3` | Unused (zero) in this deployment. |
| `MROWNER` / `MROWNERCONFIG` | Unset (zero), as expected. |

Launch registers measure firmware + kernel + initrd + cmdline and InitData, **not
application code**: an image roll that changes only application code keeps the
same registers. The reference values for the deployed backends are in
[ATTESTATION-REFERENCE-MEASURES-SGLANG.md](./ATTESTATION-REFERENCE-MEASURES-SGLANG.md)
§2–3 and in the registry records (§5).

The measured **agent policy** is inside InitData: changing it changes
`MRCONFIGID`, so enabling a denied capability is a measurement change a verifier
rejects. The deployed posture denies `ExecProcessRequest` and
`WriteStreamRequest` (the host cannot exec into the guest or write to its
processes) while allowing the standard container-lifecycle and read surface.

### 2.3 Deployment configuration (InitData) delivery

The **exact, uncompressed InitData TOML document** is served verbatim inside
`evidence.vm_config.initdata_toml` on the **full evidence bundles** — the
gateway SNP bundle, the backend's own bundle, and the backend bundle relayed
through the gateway. This makes the composition-hash check executable on the
client — the deployment configuration is sent with the evidence:

```python
d = hashlib.sha384(vm_config["initdata_toml"].encode("utf-8")).digest()
# TDX:  d       == vm_config.mrconfigid             (full 48 bytes)
# SNP:  d[:32]  == vm_config.host_data              (truncated to 32 bytes)
```

The `vm_config` shape follows the TEE (a TDX bundle has no SNP `host_data`
field and vice versa):

| Field | SNP bundle | TDX bundle |
|---|---|---|
| `initdata_toml` | verbatim document | verbatim document |
| `initdata_sha384` | `sha384(initdata_toml)` mirror | `sha384(initdata_toml)` mirror |
| `host_data` | `sha384(initdata_toml)[:32]` | — (absent) |
| `host_data_semantics` | `kata4initdataSha384Truncated32` | — (absent) |
| `mrconfigid` | — (absent) | `sha384(initdata_toml)`, full 48 bytes |
| `files` / `agent_policy_claims` | readability aid | readability aid (`files`) |

Rules:

* `initdata_toml` is **verbatim** — the exact bytes the firmware consumed at
  launch. The hash is computed over the served document, never over the
  served `initdata_sha384` value (which is a convenience mirror only).
* One byte of difference breaks the equality — that is the point. The
  recomputed full SHA-384 must equal `initdata_sha384` exactly; on SNP its
  first 32 bytes must also equal the authenticated hardware report's
  `HOST_DATA`, and on TDX the full digest must equal authenticated
  `MRCONFIGID`. Consequently, a configuration change is a measurement change
  and requires a new signed reference. Since 2026-12-08 a gateway
  config-only release (same image, new `host_data`) is signed as its own
  release entry (§5 "Release admission").
* A claimed **full** bundle without `vm_config` or `initdata_toml` is malformed
  and MUST be rejected; it must not become a silent **SKIP**. Only an envelope
  explicitly represented as the compact inline form may omit that check.
* `files` (the parsed `data` keys: `aa.toml`, `cdh.toml`, `policy.rego`) and
  `agent_policy_claims` are a readability aid; the normative binding is over
  `initdata_toml` alone.
* `host_data_semantics` is `kata4initdataSha384Truncated32` on SNP — the
  runtime truncates SHA-384 to 32 bytes for `HOST_DATA`; it is not a SHA-256
  digest and must not be compared to one.
* The **compact inline envelope** (`X-KubeTEE-Backend-Evidence`) is the
  exception: it carries no `vm_config`. Fetch the full bundle to run this
  check (see [CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md) §4).

---

## 3. Request binding — legacy gateway v1 and backend epoch/fresh v1

> The **current gateway** request binding is §3.4
> (`kubetee.attestation.v2`). The gateway portions below are **legacy-only**.
> The backend epoch/fresh construction remains the current demonstrated backend
> contract; it is not promoted to the gateway's v2 per-boot-key construction.

Both evidence formats use one 64-byte `report_data` convention whose **head**
is always the statement digest and whose **tail** is form-dependent:

```text
SHA256(exact bindings.report_data_statement bytes)  ||  tail(32 bytes)
```

| Form | Tail (last 32 bytes) |
|---|---|
| Gateway nonce-bound (§3.1) | 32 zero bytes |
| Backend shared epoch (§3.2) | 32 zero bytes |
| Backend **fresh composite** (`X-KubeTEE-Nonce`, §3.2) | the caller's 32-byte nonce (raw bytes of the 64-hex nonce) |

Do not assume the zero-pad on the fresh composite: it is `digest ‖ nonce`,
verified live (2026-11-27, MiMo lu-b300-40). A verifier keys the check off the
served statement + nonce it sent: `report_data[:32] == SHA-256(statement)` and
`report_data[32:]` must equal either 32 zero bytes or the nonce bytes.

Three statement forms exist. Each is RFC 8785 JCS; `bindings.report_data_statement`
carries the exact string to hash — do not substitute or reserialize it.

### 3.1 Nonce-bound form (gateway, and direct backend requests)

```json
{"keyset_digest":"sha256:<hex>","nonce":"<64-hex>","purpose":"kubetee.attestation.v1"}
```

- `nonce` is the caller's 64 lowercase hexadecimal characters.
- `keyset_digest` is SHA-256 over the served `keyset` after RFC 8785
  canonicalization, written as `sha256:<hex>`.
- `purpose` is the literal `kubetee.attestation.v1`.

**Legacy v1 conformance vector (not the current gateway).** For fixture keyset:

```json
{"not_after":"2030-01-01T00:00:00Z","subject":"kubetee.attestation.v1/test-vector","tls_public_keys":[{"domain":"llm.kubetee.ai","spki_sha256":"0000000000000000000000000000000000000000000000000000000000000000"}]}
```

the keyset digest must be:

`sha256:693868b5f94f4dad208e8e37fe93ebf1be212f3451462b079dc9ba828b8d33ea`

For the nonce made by repeating `0123456789abcdef` four times, the complete
statement is

`{"keyset_digest":"sha256:693868b5f94f4dad208e8e37fe93ebf1be212f3451462b079dc9ba828b8d33ea","nonce":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","purpose":"kubetee.attestation.v1"}`

The statement digest must be
`755d36ae1b2ea98e9bdb32350b7356b75515e4ecae711a198ade29ec325b14f4`. Its 32
bytes followed by 32 zero bytes must equal the report's 64-byte `report_data`
(zero-padded tail — this is the gateway form).

### 3.2 Epoch form (backend, shared across callers)

A hardware report is sealed at mint, so one quote cannot bind many callers'
nonces. The backend therefore mints **one quote per epoch** (≤ 1 per 5 minutes
per replica) whose `report_data` binds an epoch statement:

```json
{"epoch_id":"<id>","issued_at":"<RFC3339>","valid_until":"<RFC3339>","keyset_digest":"sha256:<hex>","purpose":"kubetee.attestation.v1"}
```

Two epochs (current + previous) are retained so a caller can resolve its
`epoch_id` across rotation. Freshness is layered:

1. **Hardware freshness (epoch)** — always present, always enforced: the epoch
   window bounds freshness in time.
2. **Caller freshness (per-request, optional)** — when the backend mints one,
   `signature` is the backend's per-epoch Ed25519 evidence-signing key
   (`tee-pubkey`) over
   `SHA-256(quote) ‖ SHA-256(nonce) ‖ epoch_id ‖ counter`, where `counter` is a
   monotonic per-epoch request counter. The nonce defeats quote reuse at a
   different caller; the counter defeats within-epoch replay. The `tee-pubkey`
   public half is committed via the epoch statement's `keyset_digest`, so it is
   covered by the hardware quote. Verify Layer 2 strictly when present; a
   missing Layer 2 is a weaker binding, not an invalid envelope.

**Fresh nonce-bound mint.** `X-KubeTEE-Nonce: <64-hex>` (one of the two client
opt-in headers) requests a **fresh CPU + 8-GPU composite** and bypasses the
epoch cache. The CPU quote's statement binds the caller's nonce directly and
adds epoch context (a third statement form — the nonce form of §3.1 plus
`epoch_id`/`issued_at`):

```json
{"epoch_id":"<epoch>-fresh","issued_at":"<RFC3339>","keyset_digest":"sha256:<hex>","nonce":"<64-hex>","purpose":"kubetee.attestation.v1"}
```

and its `report_data` is `SHA-256(statement) ‖ nonce bytes` — the zero-pad tail
becomes the caller's nonce (verified live 2026-11-27). Each of the 8 GPU SPDM
`GET_MEASUREMENTS` frames echoes the same nonce. The envelope carries a compact
`gpu` summary (count / arch / `evidence_digest` / timing / `nonce_echoed`); the
full per-GPU reports + certificate chains stay on the backend's own
east-west-mTLS evidence service (operator surface), with `evidence_digest` the
commitment to the full set. The mint is sealed to one nonce — deliberately
uncacheable — and rate-limited to **1 per minute per API key** (`429` with `Retry-After` and a
message naming `X-KubeTEE-Proof: 1` beyond that). A second
opt-in header, `X-KubeTEE-Proof`, is the unlimited proof-of-inference tier
(§3.3); a request that carries it and no nonce gets the cached epoch evidence.
A completion with neither header gets no backend evidence.

**Residual limit (backend).** A hardware report carries no timestamp, and this
section's backend per-epoch evidence signing key is not a per-boot-generated
construction. The gateway's separate dedicated v2 evidence
key closes only the analogous gateway-side slice (§3.4); a backend per-boot
evidence key named in the backend quote remains open. Since 2026-12-07 the
gateway's TLS serving key is the §3.4 per-boot key (§4); the backend TLS
serving identities remain KBS-released. The epoch window bounds freshness in
time, not per boot.

### 3.3 Proof statement — `kubetee.proof.v1` (gateway signature over response)

`X-KubeTEE-Proof` is the unlimited proof-of-inference tier. The gateway signs a
canonical (RFC 8785 JCS) statement with its **serving key** — the TLS key of
the connection; since 2026-12-07 that is the §3.4 per-boot key, which the SNP
quote commits and `tls_possession` checks:

```json
{"backend_evidence_digest":"<hex>","backend_endpoint":"https://<routed-backend>/v1","issued_at":"<RFC3339>","keyset_digest":"sha256:<hex>","purpose":"kubetee.proof.v1","request_anchor":{...},"response_digest":"sha256:<hex>","response_input":"sha256(utf8(jcs({content,model})))","response_mode":"response-bound","version":"kubetee.proof.v1"}
```

The proof's `keyset_digest` is **not** the value in the SNP evidence. It is
`sha256(JCS(keyset))` over the keyset derived from the serving certificate
alone, before the `phase6_key_attestation` member is added; the evidence's
`bindings.keyset_digest` (§3.4, `X-KubeTEE-Binding-Keyset-Digest`) is computed
over the full served keyset, so the two values differ by construction. To
relate them, remove `phase6_key_attestation` from the served `keyset`, recompute
the digest and compare it with `X-KubeTEE-Proof-Keyset-Digest`. What ties a
proof to the attested gateway is its signature: verify it under the TLS leaf
key of the connection, the key the quote binds as `pkix_pubkey_b64url`.

`response_mode` is `response-bound` (non-streaming, binds the assembled output)
or `request-bound` (streaming fallback, binds the request). `response_input` is
the **recipe**, emitted verbatim so a verifier never guesses the byte layout:
`sha256(utf8(jcs({content,model})))` for `response-bound`, and
`sha256(utf8(jcs({messages,model})))` for `request-bound` (over a
JSON-stable `{messages, model}` — sorted keys, compact separators). The exact
statement text is also served in `X-KubeTEE-Proof-Statement`; hash it as
received. `request_anchor` is
`{"kind":"nonce","value":"<64-hex>"}` when the client sends `X-KubeTEE-Proof:
<64-hex>`, or `{"kind":"request-digest","value":"sha256:<hex>"}` when it sends
`X-KubeTEE-Proof: 1`. `backend_evidence_digest` is the SHA-256 of the attached
routed-pod evidence bytes (per-row cache — each LiteLLM row surfaces its own
pod's evidence, not a gateway-global blob), written as **bare lowercase hex**
(no `sha256:` prefix), the same value as `X-KubeTEE-Backend-Evidence-Digest`.
`backend_endpoint` is the served row's `api_base`. When an outside provider
served the request (§1), `backend_evidence_digest` is the empty string and
`backend_endpoint` is that provider's URL; the statement is still signed.

**Decision routes.** Since `1.112.2-kubetee.18` (2026-12-10) the proof also
covers `/v1/systemone` and `/v1/decisions`, whose requests carry no
`messages`. There `response_input` is `sha256(utf8(jcs({answers,model})))`
over the parsed response body (RFC 8785, numbers serialized in full), and the
request digest uses the recipe
`sha256(utf8(jcs(pick(request,[assets,audio,images,model,questions,state,videos]))))`
on `/v1/systemone` or
`sha256(utf8(jcs(pick(request,[audio,input,model,questions,videos]))))` on
`/v1/decisions`, over the fields the request carries. A response without
`answers`, or a streaming request, is `request-bound` on that request digest.
On these routes a `request-digest` anchor carries a third member, `input`
(the request recipe), also served as `X-KubeTEE-Proof-Anchor-Input`; chat
anchors keep two members.

**Routes without a recipe.** Since 2026-12-17 the request path, not the body
shape, selects the recipe: chat completions (under every prefix the proxy
serves) and `/v1/messages` use the chat recipes when the request has a chat
`messages` list; `/v1/systemone` and `/v1/decisions` use the decision recipes;
every other route (image generation and edits, video create, status and
download, `/v1/responses`, embeddings, text completions) has none. On those
routes `X-KubeTEE-Proof` returns
`X-KubeTEE-Proof-Error: proof unavailable: no proof recipe for this route`
and no statement, digest or signature; the gateway and backend evidence
headers are unchanged. Before that change such a request was signed over
`{messages: null, model}`, one digest per model that bound nothing about the
request.

**Verified streams.** Since `1.112.2-kubetee.28` a streaming request that
carries a non-empty `X-KubeTEE-Proof` or a valid `X-KubeTEE-Nonce` is not
continued on another provider once the stream has been handed to the client:
the gateway refuses, before the call, a recovery hop from a KubeTEE-served
stream to any row that is not KubeTEE, and between two known, different
providers. The same deployment is never refused. If no hop is left, the stream
ends with a service-unavailable (503) error under the stable code
`kubetee_verified_stream_not_continued` (on chat completions, an SSE error
frame carrying it in `provider_specific_fields.kubetee_error_code` and in the
message, then `[DONE]`; on `/v1/messages`, an Anthropic error body naming it in
the message). A hop between two KubeTEE pods is still continued, and the proof
then names the first pod. Requests without either header keep the normal
fallback.

The chain is `gateway-sig(response+nonce+evidence) → evidence(quote) →
backend-L2(quote+nonce)`. Linking the routed backend evidence to a completion
**explicitly trusts the gateway and its east-west mTLS hop**. This is **not** a
quote whose `REPORTDATA` covers model-output bytes, nor hardware proof that the
backend generated those bytes: the gateway assembles the response, and its
response-bound signature covers the served bytes only. The algorithm is
reported, not assumed (`EdDSA`, `ES256` raw `r‖s`, or `RS256`), and verifying it
is a **separate trust operation** from
the hardware-report signature and the registry signature. Signature verification
is fail-closed: no key ⇒ `X-KubeTEE-Proof-Error` and no signature. The full header
set is in [CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md) §3A; a
runnable check is in the [evidence reference](https://kubetee.ai/docs/evidence-reference/#connection).

### 3.4 Current binding — `kubetee.attestation.v2` (quote-bound per-boot key)

**This is the binding the gateway serves today** (`spec_version` and
`bindings.version` are both `kubetee.attestation.v2`). It replaces the §3
`keyset_digest ‖ tail` binding with a **per-boot, in-guest generated** dedicated
evidence key bound into the hardware report. This closes only the **gateway-side
analogue** of the §3.2 residual: the backend per-boot evidence-key slice remains
open. Since 2026-12-07 the same key is also the gateway's TLS serving key
(below and §4), so per-boot generation of the gateway serving key is
delivered; backend serving keys remain KBS-released.

**Construction.** The AMD `report_data` (64 bytes at `0x0050..0x0090`) is:

```text
SHA-384( tag ‖ framed(pkix) ‖ framed(nonce) ‖ framed(context) )  ‖  16 zero bytes
```

- `tag` is the raw ASCII bytes of
  `kubetee.attestation.v2/ReportDataForKeyWithContext` (the domain-separation
  tag; changing it is a contract change).
- Each of `pkix`, `nonce`, `context` is **length-framed** as
  `u64-be length ‖ bytes`, so no two distinct tuples share a preimage.
- `pkix` is the DER `SubjectPublicKeyInfo` of the per-boot key; `nonce` is 32
  raw bytes; `context` is exactly
  `llm.kubetee.ai/tls-possession/sha256:<64 lowercase hex>`, where the final
  `sha256:` component is the independently recomputed `sha256(JCS(keyset))`.
  No weaker arbitrary or fixed context is conformant.
- The digest is 48 bytes (SHA-384) **zero-padded to 64** — 16 zero bytes, not a
  second digest.

**Statement (served verbatim as `bindings.report_data_statement`).** The
response carries the binding inputs as one canonical (RFC 8785 JCS) JSON
string; hash **exactly the served bytes**, never a reserialization:

```json
{"context":"llm.kubetee.ai/tls-possession/sha256:<64 lowercase hex>","keyset_digest":"sha256:<the same 64 lowercase hex>","nonce":"<64-hex>","pkix_pubkey_b64url":"<base64url(DER SPKI)>","purpose":"kubetee.attestation.v2"}
```

`keyset_digest` is `sha256(JCS(keyset))` over the served keyset (§4), and the
same digest is appended to the context verbatim. The
`pkix_pubkey_b64url` in the statement must equal the `pkix_pubkey_b64url` of the
`keyset.phase6_key_attestation` entry for the same `domain` — the statement is
never trusted alone.

**Keyset addition (`phase6_key_attestation`).** The keyset gains an array
naming the bound key's class and identity (the live `subject` string is
`kubetee.attestation.v2/llm.kubetee.ai`; it is a subject label, not the binding
version):

```json
"phase6_key_attestation": [
  {"domain": "llm.kubetee.ai",
   "key_type": "tls-ephemeral",
   "pkix_pubkey_b64url": "<base64url(DER SPKI)>",
   "purpose": "kubetee.attestation.v2"}
]
```

**Since 2026-12-07 the bound key is the TLS serving key** on both gateways: the
guest generates it in memory at each container start and its CSR carries it, so
the SPKI of the TLS leaf equals `pkix_pubkey_b64url`, and the keyset's
`tls_public_keys[]` entry names the same key. Before that, in the static
layout, it was a distinct dedicated evidence key: in the retained 2026-11-29
capture the bound key's SPKI SHA-256 (`58689378…`) was not
`tls_public_keys[0].spki_sha256` (`e49027e3…`). Current per-boot values must be
read from their own evidence, and each replica has its own key. The
`…/tls-possession` context prefix now matches what the key does; the mandatory
digest-bearing context still commits the exact keyset independently, rather
than serving as a free-form label.

**Key possession (single v2 evidence-key proof; binder-8 class, NOT EAT model
M2).** The response carries `key_possession`:

```json
{"input":"quote_report_data","alg":"ecdsa-secp256r1-sha256","signature_b64":"<base64(DER ECDSA P-256/SHA-256)>"}
```

The signature is over the report's **64-byte `report_data` verbatim**, made by
the per-boot private half, and verified under the `pkix` bound into that same
`report_data`. This proves the bound key's holder saw the report contents; it
does not prove possession of a host Silicon-LTK, and it is not RFC 9261
exported-authenticator binding.

**TLS possession (`tls_possession`), since 2026-12-07.** The bound key is the
gateway's TLS serving key (§4), so `key_possession` is the TLS-possession proof
and no wire field is added. The client adds one check per connection: the SPKI
of the leaf certificate on the TLS connection that fetched the evidence MUST
equal the bound `pkix` (step 5 below; §6 step 7). The leaf must be captured on
that same connection, because each replica has its own key. Together with the
client's own nonce comparison (step 2), this meets both requirements:

1. **No replay.** The fresh 32-byte nonce, the per-boot key and the keyset
   digest are bound into `report_data`. The client's comparison of the
   envelope's `nonce` with the nonce it sent makes the evidence fresh for this
   request, and the same-connection custody check means the evidence cannot be
   presented on a connection that the attested guest does not terminate.
2. **The operator does not possess the TLS key.** The key is generated inside
   the measured guest and never leaves it, no KBS release of a serving key
   remains, and the client checks that the connection key is the quote-bound
   key.

Both hold per attesting session, not for every certificate that exists for the
name (§7). `key_possession` without the leaf comparison, the leaf comparison
without the client's nonce comparison, or an ordinary TLS handshake alone is
not this proof. The independent verifier (`kubetee-attestation-verifier`) has
no caller-nonce input: it checks that the statement's nonce equals the
envelope's own `nonce` field and that `report_data` binds that statement, but
it does not know the nonce the client sent, so it does not by itself prove
freshness for the caller. The client skill's helper makes that comparison
(`guard`) and refuses a reused nonce (`accept`); see
[CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md#what-a-verifier-pass-consists-of).

**Retired 2026-12-07: the separate serving-key nonce signature.** Earlier
revisions of this contract also required the TLS serving key to sign
`sha256(nonce)`: the `tls_possession` response block (`tls_signature`,
`tls_signature_alg`, `tls_signature_input`, `tls_cert_sha256`) and the
`X-KubeTEE-TLS-Signature`, `X-KubeTEE-TLS-Signature-Alg`,
`X-KubeTEE-TLS-Signature-Input` and `X-KubeTEE-TLS-Cert-SHA256` headers. That
requirement is superseded (KubeTEE-AI/litellm PR #49, closed 2026-12-07): once
the serving key is the quote-bound key, a nonce signed by it proves nothing
beyond the client's own handshake against the attested SPKI. Clients MUST NOT
require those fields or headers.

**Required verification (in addition to §6's evidence checks).** Fail closed —
any mismatch is a reject:

1. Require `spec_version`, `bindings.version` and the statement's `purpose` all
   equal `kubetee.attestation.v2` (the only accepted binding version).
2. Re-derive every statement field from the served keyset / the nonce you sent
   (anti-downgrade: nothing is trusted as served). Require the statement's
   `nonce` and the envelope's `nonce` to equal the nonce you sent: that
   comparison is the freshness check for your request. Require
   `bindings.keyset_digest == statement.keyset_digest == sha256(JCS(keyset))`
   in the literal `sha256:` + 64-lowercase-hex representation, require
   `statement.context == "llm.kubetee.ai/tls-possession/" + statement.keyset_digest`
   byte for byte, reject every other context, and require
   `statement.pkix_pubkey_b64url` equals the matching
   `keyset.phase6_key_attestation` entry.
3. Recompute `report_data` from those fields with the construction above and
   require the report's 64 bytes to equal `SHA-384(…) ‖ 16 zero bytes` exactly
   (compare all 64 bytes — the trailing 16 must be zero).
4. Verify `key_possession.signature_b64` (ECDSA P-256 / SHA-256) over that
   `report_data` under the bound `pkix`, and require
   `key_possession.input == "quote_report_data"` and
   `key_possession.alg == "ecdsa-secp256r1-sha256"`.
5. Capture the leaf certificate on the same TLS connection that fetched the
   evidence and require its DER `SubjectPublicKeyInfo` to equal the bound
   `pkix` (TLS possession; the independent verifier's `tls-key-custody`
   check). A leaf captured on a separate connection can come from another
   replica and fails.

**Reference implementation and conformance vector.** The producer overlay at
`tools/kubetee-litellm-overlay/kubetee_binding.py` constructs the binding with
`report_data_statement_v2` and `build_binding_v2`, committing the digest-bearing
context. The consumer verifier at
`gm-miner/attestd/src/kubetee_verify/binding.rs`, used by
`gm-kubetee-verify-proxy`, derives and requires that same context through
`keyset_context`, with its test vectors pinning the tag, `u64-be` framing and
16-byte zero pad. An independent **AMD SEV-SNP consumer appraisal** of this binding —
VCEK chain anchored to the builtin AMD roots, report signature over the signed
region, and this `report_data` derivation against a live report — is under
review as [SayGM/gm-miner PR #430](https://github.com/taostat/gm-miner/pull/430)
(its predecessor #419 was closed unmerged and superseded); on 2026-12-15 it was
still open and unmerged, awaiting review. PR #430 is not a
claim of an already-merged worker migration, a TLS-possession consumer, EAR
appraisal, or a backend/GPU verifier.

---

## 4. Keyset and key custody

The gateway endpoint serves this keyset shape:

```json
{
  "subject": "kubetee.attestation.v2/llm.kubetee.ai",
  "not_after": "RFC3339 timestamp",
  "tls_public_keys": [{"spki_sha256": "hex:64", "domain": "llm.kubetee.ai"}],
  "signing_keys": [],
  "e2ee_keys": [],
  "phase6_key_attestation": [{
    "domain": "llm.kubetee.ai",
    "key_type": "tls-ephemeral",
    "pkix_pubkey_b64url": "base64url(DER SPKI)",
    "purpose": "kubetee.attestation.v2"
  }]
}
```

The current keyset **includes `phase6_key_attestation`**. Its entry and the v2
statement must match as specified in §3.4. The live `subject` is
`kubetee.attestation.v2/llm.kubetee.ai` (2026-12-08); a `kubetee.attestation.v1/…`
subject appears only in legacy v1 artifacts such as the §3.1 conformance
vector. Examples labeled legacy without this member apply
only to historical v1 artifacts, never to the current gateway.

The SPKI digest is SHA-256 of the TLS leaf certificate's DER
SubjectPublicKeyInfo. A client compares it with the leaf of **its own TLS
connection**, the one that fetched the evidence, never with a certificate
supplied only inside a response. Since 2026-12-07 that leaf's key is also the
quote-bound `phase6_key_attestation` key, and `tls_possession` is satisfied by
`key_possession` plus that comparison (§3.4); the separate serving-key nonce
signature is retired.

| Key | Production custody | Trust boundary |
|---|---|---|
| Public gateway TLS key (`llm.kubetee.ai`; `staging-llm.kubetee.ai` likewise) | **Generated in guest memory at each container start** (ACME mode, both gateways since 2026-12-07). The guest's CSR carries the key; Google Trust Services (issuer `CN=WR1`, 90 days) certifies it over ACME dns-persist-01, where a static `_validation-persist.<name>` TXT record authorizes that environment's ACME account, so the guest holds no DNS credential. LiteLLM serves `:4000`; Traefik TLS passthrough and DNS-only Cloudflare do not terminate it. | The serving key is the §3.4 quote-bound key and is never KBS-released, so a client checks its custody per connection. Non-possession holds per attesting session, not name-wide (§7). Until 2026-12-07 the measured bootstrap instead retrieved a static KBS-released pair, `default/litellm-confidential/{tls.crt,tls.key}`, into Memory `emptyDir` `/etc/tls`; that pair could persist across boots. The layout is retired: its certificates were revoked, and the KBS copies, the sealed bundles that carried them and a Kubernetes copy were deleted. |
| Gateway ACME account key (one per environment) | A KBS resource released only to that environment's measured gateway role, inside its sealed bundle. The startup deletes the key file after loading it. CAA on the gateway name pins issuance to this account (RFC 8657 `accounturi`). | Authorizes certificates for the gateway name. Trustee/KBS administration can read it, so the CAA pin limits issuance to an account whose key the operator can read, not to attested guests (§7). |
| Gateway east-west identity | `kubetee_bootstrap` retrieves the approved CA and gateway leaf over CDH loopback into container-local `/run/kubetee-eastwest`. Startup fails closed if unavailable. This path is not a declared pod-shared host-visible volume. | Protected by guest/policy custody and role-scoped key release, not a claim that privileged KBS administrators cannot access escrowed identity material. |
| TDX backend identities (Kimi K3.1 Pro, REAX-1.4, MiniMax H3-Image, MiniMax H3 video) | Since 2026-12-10 each backend pod receives its role-specific cert/key, CA and HF resource as one CoCo **sealed bundle** in the KBS. The measured container environment carries only a signed pointer to it; the Kata agent has the in-guest CDH unseal it at container creation (each fetch is a KBS attestation), and the measured startup writes the leaves to Memory `emptyDir` volumes, removes the pointer and starts the server, which terminates strict mTLS. Until 2026-12-10 a measured CDH-fetch init container wrote them to a disk-backed `emptyDir` `/certs`; that layout and the MiMo backends are retired. | The volumes are in-sandbox guest memory, not a mounted ordinary Kubernetes TLS Secret. The backend key is released to an appraised guest, not proved generated only inside it; for TDX that appraisal compares no launch measurement (§7). |
| Backend per-epoch evidence key (`tee-pubkey`) | Ed25519 key held by the backend guest; public half committed in the epoch statement's `keyset_digest` and therefore bound into the hardware `report_data`. Distinct from the backend TLS key and from all gateway keys. | Proves caller-binding of a relayed envelope; it does not sign model-output bytes. |
| Gateway per-boot key (v2 `tls-ephemeral`) | **Generated in-guest per boot** (not KBS-released), per §3.4: its `pkix` is bound into the gateway SNP `report_data` and named in `keyset.phase6_key_attestation`. Its `key_possession` signature is over the report's `report_data`. Since 2026-12-07 it is also the TLS serving key (first row). | Before 2026-12-07 it was distinct from the TLS serving key (its SPKI was not `tls_public_keys[0]`). It closes the gateway's dedicated-evidence-key and serving-key slices of the old residual; it is binder-8 class, not EAT M2, and is not complete zero-operator trust. |
| Measurement signing key | Offline Ed25519 private key. Only its public document is served over HTTPS; it is separate from the gateway keyset. | Compromise of that public document/HTTPS publication path is a distinct reference-distribution risk from compromise of a serving guest. |

`signing_keys: []` is intentional for this deployment: the offline measurement
public key is not embedded in the keyset. The gateway processes requests and
responses in its confidential guest.

**What stops TLS termination outside the guest.** The gateway's TLS private key
is generated in the guest and never leaves it; the other private halves above
are never mounted as conventional Kubernetes Secrets and are released by KBS to
an appraised guest over CDH loopback. On the ordinary path nothing outside the
guest can terminate public TLS: Cloudflare is DNS-only, Traefik is L4
passthrough and LiteLLM binds the TLS files inside the CVM. If anything did
terminate with a foreign key, an attesting client detects it: the leaf of the
connection that fetched the evidence must carry the quote-bound key (§3.4,
§6 step 7), so a different key fails the check, and a replayed report fails
the client's comparison with the fresh nonce it sent. For the gateway serving
key the named residual has narrowed (2026-12-07): the contract shows, per
attesting session, that the connection key is the key bound into a fresh
report from a genuine measured guest, which holds it; that the key was
generated in that guest and never leaves it rests on the measured code. It
does not show that no other valid certificate exists for the name (§7), and
KBS-released escrow remains for the east-west identities, the backend
identities and the ACME account keys, so a
privileged Trustee/KBS storage administrator is still inside the trust
boundary (see §7). Backend per-boot evidence-key and serving-key generation
remain open. These are deliberately narrower statements than the retired
blanket "in-guest keygen is unimplemented" caveat.

---

## 5. Published reference documents

The publication surface consists of these public documents at
`https://kubetee.ai/.well-known/`:

| Document | Schema | Purpose |
|---|---|---|
| [`tee-measurements-registry.json`](https://kubetee.ai/.well-known/tee-measurements-registry.json) | `kubetee.tee-measurements-registry/1` | **Authoritative signed allowlist** of backend (`nim-terminator`, TDX) reference records — the matching surface for backend evidence and the gateway circuit breaker. |
| [`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json) | `kubetee.tee-measurements/2` | Signed SNP role record for `litellm`: `provenance` of the current release, `snp` (launch measurement, `host_data`, policy, TCB), `attestation` (endpoint, machine identity, observed pods), `previous`, the `release_measurements` admission list (see "Release admission" below) and `signature`. Its `version` moves with every release. It has no `chain` and no `not_after`. |
| [`tee-gateway-configs.json`](https://kubetee.ai/.well-known/tee-gateway-configs.json) (+ [`tee-gateway-configs.schema.json`](https://kubetee.ai/.well-known/tee-gateway-configs.schema.json)) | `kubetee.tee-gateway-configs/1` | Signed append-only index (same Ed25519 key) of the attested gateway configuration, published since 2026-12-14. For each signed gateway tuple (`environment`, `role`, `host_data`, `image_ref`) it serves the exact InitData at `tee-gateway-configs/<host_data>/initdata.toml` and the LiteLLM configuration at `tee-gateway-configs/<host_data>/config.yaml`, with their digests. The chain it states: the SNP report's `HOST_DATA` is `sha384(initdata.toml)[:32]`, and the agent policy in that InitData pins the container environment value `KUBETEE_CONFIG_SHA256 = sha256(config.yaml)`, which the gateway checks against its configuration at startup. |
| `tee-measurements-sglang.tdx.json` (no longer published; the URL returns 404 since its withdrawal) | `kubetee.tee-measurements/1` | Historical single-record TDX projection. Matching consumers use the multi-record backend registry. |
| [`tee-measurements-signing-key-2026.json`](https://kubetee.ai/.well-known/tee-measurements-signing-key-2026.json) | — | Independently published Ed25519 public verification key. |
| [`tee-measurements.schema.json`](https://kubetee.ai/.well-known/tee-measurements.schema.json) | `kubetee.tee-measurements/2` | Authoritative public **SNP-only** schema. Do not validate TDX or the backend registry against it. |

A detached-signed CoRIM twin of one registry record, `tee-reference-values.cbor`
(+ `.sig`, `.sha256`, human `.json`; schema `kubetee.tee-reference-values/1`),
was also published until 2026-12-15, when it was withdrawn: it carried a record
that registry version 5 marks `retired`, and nothing consumed it. No CoRIM is
published today.

The repository-local
[`tee-measurements-sglang.tdx.schema.json`](./tee-measurements-sglang.tdx.schema.json)
is instead the historical TDX `/1` projection schema, identified by a URN
without asserting a new public HTTP endpoint.
[`tee-measurements-sglang.tdx.draft.json`](./tee-measurements-sglang.tdx.draft.json)
is explicitly unsigned historical capture/provenance, not production matching
evidence; it validates against the separately scoped
[`tee-capture-provenance.schema.json`](./tee-capture-provenance.schema.json).
Its placeholder signature remains an unsigned marker, and neither schema makes a
current-deployment, application/model-identity or raw-GPU-verification claim.

**SNP and backend versions are independent.** The SNP document uses schema
`kubetee.tee-measurements/2`, carries the AMD gateway `CHIP_ID`s in
`attestation.machine_identity` (`active[]`, `revoked[]`, policy `required`),
and has **no transition chain and no `not_after`**; a returning verifier keeps
the highest SNP `version` it accepted as a floor (`reference-anti-rollback`).
On 2026-12-03 (v17) `active[]` held three `CHIP_ID`s and `revoked` was empty;
on 2026-12-15 (version 144) it still held three and `revoked` was still empty.
The separately signed backend **registry** (version 7 since 2026-12-16) remains schema
`kubetee.tee-measurements-registry/1` and owns its valid transition chain; never
apply that chain or its version numbering to SNP. AMD structural report versions
3–5 are a third version domain, with any effective v5 mitigation appraisal
applied separately. Any successor SNP schema remains **proposed** until its wire
format and fresh-head design are reviewed; `/1` is history, not that successor.

The signed AMD active/revoked identity publication and separate custody metadata
are live (first published in v17, 2026-12-03), but signed metadata is not
exclusive physical custody. The independent verifier enforces the identity
list: its `snp-machine-identity` check requires the report's `CHIP_ID` to be
allowlisted. The standalone matcher's revocation-first/active-second selection
is at `registry.rs:722-744`; PR #430 consumer enforcement is distinct from
signed publication. Vendor custody, co-located relay and the lack
of an exclusive-instance guarantee remain explicit limits. There is still **no
live TDX PIID publication**. Strict standalone production matching also needs
per-record TDX `machine_identity` and `machine_custody`, which the public backend
registry (version 7 on 2026-12-19) lacks, so no successful strict live TDX identity read-back is claimed.

CoRIM was a bounded Kimi-only format twin, not a general matcher or Veraison
SEV-SNP appraisal. Its single-record publication was withdrawn on 2026-12-15: it
carried the Kimi K3.1 Pro record with `MRCONFIGID` `0484a58e…`, which registry
version 5 marks `retired`, and had no consumer. No CoRIM is published today. Safe multi-record CoRIM-set and RVPS ingest work is prepared
`RegisterReferenceValue` material only, with no live RVPS registration and no
stock-policy appraisal inferred. The signed multi-record JSON backend registry
remains the matching authority.

### Release admission (`release_measurements`)

The SNP document `tee-measurements.json` carries `release_measurements`, a
signed allowlist of gateway release entries. Each entry names one
`(image_ref, measurement, host_data)` tuple with `measured_at` and `pods`. A
production entry signed before its rollout also carries a `derivation` block
(`production-initdata-from-staging-measurement`).

Admission rules for a verifier:

- Verify the document's Ed25519 signature (`reference-signature`) and reject a
  `version` below the highest one you have accepted (`reference-anti-rollback`)
  before using any entry.
- When `release_measurements` is present, a report is admitted only if its
  launch measurement, `HOST_DATA` and report version match one entry
  (`reference-measurement`; the PASS line names the matched `image_ref`).
- The top-level current record, `previous`, status, current or previous labels
  and document version numbers are not admission gates. Staging entries and
  both generations of a production rollout are entries, so each verifies
  during and after the rollout.

How a gateway release is signed:

1. **Staging.** Staging InitData uses role `staging-litellm`. The staging
   release is measured and signed as an entry.
2. **Production, before rollout.** Production InitData uses role `litellm`, so
   its `host_data` differs from staging. The launch measurement is the same in
   both. The production `host_data` is recomputed from the production Fleet
   configuration and the production entry is signed before the rollout, with
   the `derivation` block.
3. **Production, after rollout.** `verify-release.py` authenticates every
   production replica's report against the signed entry. Then
   `promote-production-release` makes that release the top-level current
   record.
4. **Config-only releases.** Since 2026-12-08 an InitData-only change (same
   `image_ref`, new `host_data`) is signed the same way, as its own entry.

**Publisher rule for the TCB minimum.** The verifier compares the launch TCB,
not only the reported TCB, with the signed minimum (`snp.tcb`). After a host
firmware update, relaunch the gateway guests before raising the signed
minimum; a guest launched before the update still reports its old launch TCB
and would fail `snp-tcb-minimum`.

The document version and the number of entries change several times a day;
this specification names none of them as current. An admitted entry shows that
a report matches a signed release composition. It does not show that the
replica is uncompromised after launch. The KBS does not compare `host_data`
with these entries; it releases secrets against its own RVPS references (§7).

### Registry matching policy

The registry's own `policy` block is authoritative:

```json
"policy": {
  "match": "any-active-record",
  "retention": {
    "generations_per_chain": 2,
    "chain": "model + role + tee (a chain rolls versions together)",
    "generation": "one immutable image_ref (content-addressed)",
    "note": "current + previous generation per chain stay ACTIVE so BOTH verify during AND after a rollout ... there is no time-based re-capture."
  },
  "hard_expiry": "valid_until is OPTIONAL and manual-only (e.g. throwaway canaries); absent = no expiry. A record past valid_until, or with status in {deprecated, revoked, retired}, never matches."
}
```

Observed TDX evidence is **eligible under the matching policy** only if its
registers match a record with `status: "active"` and, when `valid_until` is
set, `now < valid_until` as RFC3339 **instants**, not lexicographic strings,
for the same `tee`. `active` does not assert that the pod is currently online.
Equality is
expired. All active matching records are then evaluated for identity and custody;
conflicting metadata must reject as ambiguous rather than selecting the first.
There is no per-model or per-image pin on the verifier. This is what
accommodates node-specific `RTMR0` (§2.2) and multiple concurrent models: each
measured (model × node) launch is one record.

**Record lifecycle (current + previous per chain).** A record's *generation* is
its immutable `image_ref`; its *chain* is (model, role, tee). The newest **two**
generations per chain — the current and the previous — stay active so **both**
verify during and after a rollout: the outgoing generation keeps matching until
the rollout completes and doubles as the rollback window. A record leaves the
allowlist only when a third newer generation lands in its chain (housekeeping
`--prune`), or it is hard-expired / `status: "deprecated"` / `"revoked"` /
`"retired"`. A `retired` record (since registry version 5, 2026-12-10) stays
listed with a `retired` member (`on`, `reason`) for the record, and never
matches.
Measurements change only at a rollout, so there is no time-based re-capture and
no fixed validity window: `valid_until` is optional and reserved for manual
hard-expiry (for example throwaway canaries). `supersedes` names the record a
new record replaces. Rotation is a re-capture plus a new record (append-only);
a prior immutable record is not silently reused or rewritten. Retention lets a
verifier establish that a measured release is approved; it does not establish
that a different live replica has the same identity without appraisal.

### TDX platform-instance identity (local source contract; not live)

**Status (2026-12-03): source implementation and conformance tests only.** No
production PIIDs, signed TDX identity publication, live verification or read-back
is claimed. The source schema is
`kubetee-website/public/.well-known/tdx-instance-identities.schema.json`;
identity matching is in `kubetee-attestation-verifier/src/tdx_identity.rs`.
This is not a new live requirement on clients until a separately signed TDX
identity publication and verification notice exists.

**Update (2026-12-15).** Since 2026-12-08 (verifier PR #16, `e9c0b91`) the
verifier's `main` branch verifies a relayed TDX quote against Intel collateral
(`tdx-quote`, Intel DCAP through `dcap-qvl`) and, when the selected registry
record carries `machine_identity`, matches the PIID of the quote's PCK
certificate (`tdx-machine-identity`). No record of the published registry
(version 5) carries `machine_identity`, so every TDX record is still
`UNPINNED`, and there is still no signed TDX identity publication. The client
skill pins an earlier verifier commit without these checks (§6).

A TDX record's direct `machine_identity` and `machine_custody` members use schema
`kubetee.tdx-instance-identities/1` and must appear together. Identity type is
`intel-tdx-platform-instance-id`; `platform_instance_id` is exactly the raw 16
bytes as 32 lowercase hexadecimal characters. Capture requires an RFC3339
`captured_at`, source `verified-intel-pck-collateral`, CA class `platform-ca` or
`processor-ca`, `sha256:<64 lowercase hex>` for the presented quote, and verifier
`intel-dcap` or `intel-trust-authority`. Separate custody contains nonempty
`custodian` and a strict absolute-URI `inventory_ref`. Obsolete nested
`attestation.machine_identity` placement is malformed, not a legacy record.

| Policy | Verified Platform CA collateral | Verified Processor CA collateral with no PIID |
|---|---|---|
| `required` | A nonempty active allowlist and a matching, unrevoked PIID are mandatory. | Reject. |
| `optional` | A nonempty active allowlist and matching, unrevoked PIID remain mandatory when present. | With `active: []`, emit explicit **`UNAVAILABLE`**, not identity PASS or UNPINNED. |

Processor CA with a PIID, Platform CA without one, a nonempty Processor CA active
allowlist, or malformed/inconsistent capture is rejected under every policy. A
revoked PIID always rejects. Legacy absence of both identity and custody is
explicitly **`UNPINNED`**, not an identity pass or an approval of hardware
ownership or custody.

Intel authentication and the typed identity-match boundary are separate. The
locally implemented native paths in `gm-miner/attestd/src/tee_evidence.rs` and
`gm-miner/attestd/src/tdx_pck_metadata.rs` authenticate Intel quotes and PCK
chains in-process with `dcap-qvl`. By contrast, the separate policy matcher in
`kubetee-attestation-verifier/src/tdx_identity.rs` does not itself perform that
cryptography: its typed `VerifiedTdxCollateral` boundary accepts only
caller-supplied output of an already-successful Intel DCAP or Trust Authority
flow, whether native in-process or external; a boolean, host label or JSON claim
alone is insufficient. Before any identity decision it decodes the actual raw
TDX quote bytes from evidence and requires
`sha256(decoded_raw_quote) == collateral.quote_sha256`, binding each fresh
presented quote to its own appraised collateral. The signed identity record's
`capture.quote_sha256` is discovery provenance for the original authenticated
capture, not an equality pin on a distinct later caller-nonce quote; current
verification validates its format but does not compare it with current
collateral. A collateral digest for another quote, missing/ambiguous raw quote
bytes, malformed raw-quote encoding, a PCK CA-class mismatch, a
missing/nonallowlisted/revoked PIID, or absent verified collateral fails closed
when an identity policy is present.

A locally implemented native producer of authenticated metadata for that
boundary exists in `gm-miner/attestd/src/tdx_pck_metadata.rs`
([gm-miner #4](https://github.com/KubeTEE-AI/gm-miner/pull/4), `6f0dc68f`). Its
export is gated on the same `dcap-qvl` signature verification and appraisal used
by the consumer path, then exact CA classification and PIID consistency checks.
Genuine offline fixtures produce a nonempty Platform CA PIID; tampered inputs
produce no metadata. This proves capture mechanics only: fresh per-replica
capture and signed identity publication have not occurred, and no genuine
signed Processor CA absence vector has been end-to-end tested.

Ordering and lifecycle checks also fail closed before identity appraisal:

1. Authenticate history and require the selected registry to be the verified
   **latest** history member by equal version, recomputed content hash and
   transition hash; verify its Ed25519 signature against the pinned key.
2. Strictly parse every record before lifecycle filtering or selection. Missing,
   non-string or empty IDs, non-TDX tee, invalid/missing status or timestamps,
   missing/non-object/empty measurements, and non-string, blank or normalized
   empty hardware expectations reject. Equality-to-now is expired; offsets are
   compared as actual RFC3339 instants.
3. Evaluate **all** active measurement-matching records order-independently.
   Identical identity/custody metadata is acceptable; any differing metadata
   rejects as ambiguous. Legacy-before-required or revoked-after-legacy order
   cannot downgrade to UNPINNED.
4. Only then compare the imported verified collateral with active/revoked PIIDs.

### Registry anti-rollback — transition-hash chain (Phase 6 §3.2)

Beyond `any-active-record`, each published **backend registry** — not the SNP
`/2` document — carries a `chain` member binding it to the previous revision's
transition hash (Contrast-style manifest history), and a returning verifier
keeps the highest `version` it has ever accepted as a monotonic **floor**. For
such a returning verifier the chain/local floor narrows the "serve a stale
pre-revocation registry" hole: that stale document has a valid Ed25519
signature *and* a self-consistent chain, so only the persisted floor catches
it. On **first contact**, however, a supplied chain and local floor do not prove
the globally newest revision or a complete history. First-contact
newest-revocation/complete-history remains **OPEN** until a separately reviewed
witness exists; this contract does not invent an epoch or witness format.

```text
content_hash                 = lowerhex64(SHA-256(JCS(doc minus signature and chain)))
previous_transition_hash     = previous revision's lowerhex64 transition_hash;
                               genesis = 64 ASCII "0" characters
content_hash_ascii           = ASCII(content_hash)                 # exactly 64 bytes
previous_transition_hash_ascii = ASCII(previous_transition_hash)   # exactly 64 bytes
transition_hash = lowerhex64(SHA-256(
    TAG || u64be(64) || content_hash_ascii
        || u64be(64) || previous_transition_hash_ascii))
```

- `TAG` is the raw ASCII `kubetee.registry.transition/1`. Both input hash
  fields must match `^[0-9a-f]{64}$` **before** their literal strings are
  encoded as ASCII operands. `u64be(64)` is the eight-byte big-endian encoding
  of 64. The transition preimage therefore frames **64 ASCII bytes per
  operand**, not the 32 bytes obtained by hex-decoding a digest. In particular,
  `bytes.fromhex(content_hash)` and `bytes.fromhex(previous_transition_hash)`
  are forbidden here; that raw-32-byte transcript hashes differently and is not
  this protocol. This definition documents the existing signed backend
  representation; it does not change signed bytes or announce a live schema
  change.
- `content_hash` excludes `signature` and `chain`; the Ed25519 `signature`
  covers the doc **including** `chain` (RFC 8785 over the doc minus `signature`
  only), so history cannot be spliced onto a signed record-set.
- **Fail closed.** A present-but-malformed `chain` is rejected — never silently
  treated as "no chain" (that is a downgrade, CVE-2026-100833 class). A revision
  below the verifier's accepted floor is rejected outright. Verify the chain of
  every served revision end-to-end and terminate at the newest one — and use
  **only that exact newest document** for measurement and identity decisions.
  The independently supplied registry must match its version, recomputed content
  hash and transition hash; merely authenticating an unrelated newer history
  does not authenticate decisions made from an older pre-revocation registry.
- **Construction is byte-identical across the publisher**
  (`kubetee-website/scripts/build-tee-measurements-registry.py`),
  **the reference verifier** (`kubetee-attestation-verifier/src/registry.rs`),
  **and the gateway matcher** (`litellm/.../kubetee_attestation.py`) — a shared
  known-answer vector pins the cross-language agreement.

*Publication status (2026-12-19): chained backend version 7 is live.* The
reference verifier (`verify()` — chain + `--min-revision` floor, fail-closed)
and gateway matcher (`_load_registry` — downgrade-aware and
`KUBETEE_REGISTRY_MIN_REVISION`-floored across restarts) have their own
returning-client floor enforcement. This is distinct from actual PR #430
consumer enforcement, which remains incomplete. The published backend registry
is **version 7** (issued 2026-12-16), transition hash `f5ef9e61…`, chained from
version 6 (transition hash `abc34e65…`). Version 5 (issued 2026-12-10,
transition hash `5cebce18…`) chained from
version 4 (2026-12-10, transition hash `45aec84e…`), which chains from version 3
(2026-11-28, transition hash `d1af6b46…`) and so back to the v2 genesis
revision (v2 transition hash `095e5996…`); there is no pending first-chained-v1
rollout. Version 7 has ten records: six `active` (Kimi K3.1 Pro, DeepSeek V4.1
Flash 1214, REAX-1.4, REAX-1.5, MiniMax H3-Image and MiniMax H3 video) and four
`retired` (an earlier Kimi K3.1 Pro InitData and the three MiMo records).
REAX-1.4 is no longer served on the gateway; its record is still `active`. Historical chain-less documents explain matcher compatibility only;
current verification must follow the chain and floor rules above without
claiming a first-contact newest-history proof. Cross-language KAT plus
`tests/anti_rollback.rs` and `test_registry_chain_enforce.py` are the
conformance checks.

### Provenance and signature

Every record links source → signed build → digest. The gateway record
identifies the current release in its signed `provenance` member; a verifier's
PASS line names the matched `image_ref`. The values in the last column are the
2026-12-03 SNP v17 read-back, kept as a historical record:

| Field | Signed member | 2026-12-03 SNP v17 primary (historical) |
|---|---|---|
| Source | `provenance.source_repo`, `provenance.source_commit` | `KubeTEE-AI/litellm`, `kubetee-prod@ab5e9056b76471d9ad9839879f28112389495951` |
| Image | `provenance.image_ref`, `provenance.amd64_manifest_digest` | `ghcr.io/kubetee-ai/litellm-database:1.110.2-kubetee.22@sha256:2229f0f967c3a09789bc3e31dfa04b36285f3390e79d5629d6c36bb598b224e4` |
| GitHub build | `provenance.build_run`; signing `provenance.cosign_bundle`, `cosign_identity`, `cosign_oidc_issuer` | [run `46728933559`](https://github.com/KubeTEE-AI/litellm/actions/runs/46728933559) |
| Guest | `snp` (Kata 4.4.0, `exec_process_allowed: false`) | Kata 4.4.0, AMD EPYC-v4, 9 effective vCPUs; measured agent policy denies `ExecProcessRequest` and guest evidence write streams. |
| Measurement derivation | `snp.launch_measurement` (recomputed with `sev-snp-measure` 0.0.13) | Independently recomputed with `sev-snp-measure` and compared with live signed reports. |

Backend record provenance (fork commit, CI run, image digest, validation node)
is carried per record in the registry and reproduced in
[ATTESTATION-REFERENCE-MEASURES-SGLANG.md](./ATTESTATION-REFERENCE-MEASURES-SGLANG.md)
§1. The exact image is digest-pinned in the deployment and in the measured
InitData policy. Provenance links source, signed build and digest; it does **not**
by itself promise bit-for-bit reproducibility of every upstream base image or
build dependency. Verifiers use the signed reference and the live hardware
report to establish the running composition.

Verify `signature.sig` as **Ed25519 over RFC 8785 (JCS) canonicalized JSON with
the `signature` member removed**. The record's `key_id` and `key_url` identify
the independent HTTPS public key.

**Canonical-number scope: a deliberately bounded input class.** Where an SNP or
backend signed-document schema defines a scalar as an integer, the parser MUST
accept only nonnegative exact integers from **0 through 9007199254740991**
(`2^53-1`) inclusive, and only when the original JSON number lexeme matches
`^(0|[1-9][0-9]*)$`. Thus `0`, `1`, `3` and `9007199254740991` are in this
numeric class; additional field rules still apply independently, including
`version > 0` and any scalar-specific bounds. Parse while preserving the
original number lexeme and rejecting duplicate object keys: a generic `f64`
parse, lossy integer conversion, or coercion of the original lexeme is not a
conforming front end.

`-0`, `-1`, fractional forms such as `0.0` and `1.0`, exponent forms such as
`1e0` and `2e3`, positive-sign forms such as `+0`/`+1`, and leading-zero forms
`00`/`01` (already invalid JSON) are outside this class even if a library could numerically equate
them with an accepted integer. So are `9007199254740992`,
`18446744073709551615`, `NaN`, positive or negative infinity, and JSON strings
presented instead of integer values. Canonical JCS MUST NOT silently normalize
any of those rejected inputs into an accepted integer. Rejecting negative zero
avoids two lexical/semantic zero forms; rejecting values above `2^53-1` avoids
precision loss and cross-language disagreement around the IEEE-754 / JavaScript
safe-integer boundary. Canonical output for an accepted value is ordinary base
10 with no exponent, fraction or leading zeros (`0` is the sole spelling of
numeric zero), and parse/canonicalize/compare MUST preserve its exact integer
value.

This is intentionally **not** a statement of general JSON, RFC 8785/JCS,
I-JSON or evidence-wide numeric support, and does not change AR4SI integer
semantics such as `-128..127` elsewhere. Publishers and every consumer language
MUST share matching acceptance/rejection KATs for both regex boundaries, the
`0`/`9007199254740991` inclusive endpoints, the first out-of-range integer,
every rejected representation above, duplicate keys and canonical round-trip
output, failing closed on any divergence. Defining these required KATs is not a
claim that new Rust/Python tests have already been implemented, and this prose
clarification does not change the signed registry.

The publication is signed JSON (the detached-signed CoRIM was withdrawn on
2026-12-15) — not a claim that CoRIM/COSE ingestion is required of any consumer. The optional
`attestation.observed_pod_identities` block records which running replicas were
verified, at what time and against which verifier reference; verifier
[PR #430](https://github.com/taostat/gm-miner/pull/430) is the separate SayGM
consumer contribution (AMD SEV-SNP appraisal of the §3.4 v2 binding; its
predecessor #419 was closed unmerged and superseded) awaiting its maintainers'
review, not a merged worker release.

---

## 6. Required client verification

Accept a gateway session only after all of these succeed on the caller's
connection:

1. Require explicit `tee` and `tee_type` equal to `snp`,
   `runtime_class=kata-qemu-snp-runtime-rs` and
   `evidence.snp.schema=kubetee.snp-evidence/1`. AMD evidence is SEV-SNP
   only: reject legacy SEV and SEV-ES evidence, and VLEK-signed reports (VCEK
   only).
2. Decode CoCo's unsigned-byte JSON fields with their native sizes. Require a
   supported structural report version (3–5), VMPL0 and valid certificate
   roles. Keep structural support separate from an effective v5 mitigation
   requirement where one applies.
3. Verify the AMD ARK/ASK/VCEK chain, processor/chip identity and report
   signature independently. The reviewed Rust implementations use the `sev`
   **library at 9.0.0** with `default-features = false` and
   `features = ["snp", "crypto_nossl"]`, the pure-Rust P-384/SHA-2 path that
   does not require OpenSSL. Their integration pins the authentic AMD root,
   verifies the VCEK-issued report and enforces the current-TCB/mitigation
   checks below separately from structural SNP report-version support. This is
   a library-support statement, not a claim that a stock `sev` CLI performs
   the whole §6 end-to-end policy; an equivalent independent implementation is
   also permitted. Check appropriate intermediate revocation material from the
   authenticated parent-ARK chain rather than assuming an ASK self-CRL.
4. Verify the signed SNP document and reject a `version` below your saved
   floor, then compare against the matching `release_measurements` entry (§5
   "Release admission"): exact measurement and `HOST_DATA`. Require the
   report's `CHIP_ID` in the signed `attestation.machine_identity` active list.
   Compare the exact debug/migration/SMT/ABI/`guest_policy` tuple and
   component-wise TCB minimum floors. Validate the full served InitData TOML
   digest and mirror, v5 mitigation bits where required, and authenticated
   `PLATFORM_INFO.ALIAS_CHECK_COMPLETE` (bit 5) where required. Higher TCB
   components are not rejected merely for being higher.
5. Require the current **v2** binding and run the complete §3.4 checklist:
   require the statement's and the envelope's `nonce` to equal the nonce you
   sent (your freshness check; the independent verifier cannot make it, since
   it has no caller-nonce input), independently recompute
   `sha256(JCS(keyset))`, require literal
   `context = llm.kubetee.ai/tls-possession/ + keyset_digest`, then require
   `report_data = SHA-384(tag ‖ framed(pkix) ‖ framed(nonce) ‖ framed(context))
   ‖ 16 zero bytes`, plus the `key_possession` signature and the matching
   `keyset.phase6_key_attestation` entry. The §3 SHA-256/statement-plus-zero-tail
   procedure is **legacy-only**, for retained v1 artifacts; it is not an
   accepted downgrade path for the current gateway.
6. Require keyset validity, correct `llm.kubetee.ai` scope and match of the
   keyset's `tls_public_keys[]` SPKI digest to the leaf of the caller's own
   TLS session.
7. **TLS possession.** Capture the leaf certificate on the same TLS connection
   that fetched the evidence, and require its SPKI to equal the quote-bound
   `pkix_pubkey_b64url` (§3.4 step 5; the independent verifier's
   `tls-key-custody` check). Each replica has its own key: a leaf captured on a
   separate connection can come from another replica and fails, and a valid
   WebPKI certificate whose key is not the quote-bound key fails. With step 5
   this is `tls_possession`. It is separate from the AMD report signature and
   any optional boot EAR. The separate TLS-serving-key nonce signature that
   this step required before 2026-12-07 is retired (§3.4); its absence is not a
   failure. A runnable same-connection capture is in
   [Check KubeTEE yourself](https://kubetee.ai/docs/evidence/#run), step 2.
8. A complete full-bundle EAR-inclusive acceptance must evaluate any present
   `appraisal` against pinned AS trust roots and the verifier's appraisal
   policy, and fail if it is present but unappraisable. Absence remains
   optional and compatible with independent hardware appraisal; never infer
   producer EAR unavailability from absence or substitute a boot EAR for
   current request binding/TLS possession.

The independent verifier
([`KubeTEE-AI/kubetee-attestation-verifier`](https://github.com/KubeTEE-AI/kubetee-attestation-verifier))
runs the gateway steps as fifteen named checks: `protocol-label`, `amd-chain`,
`request-binding`, `deployment-config`, `reference-signature`,
`reference-anti-rollback`, `reference-measurement`, `snp-machine-identity`,
`snp-guest-policy`, `snp-vmpl`, `snp-tcb-minimum`, `registry-signature`,
`registry-anti-rollback`, `key-possession` and `tls-key-custody`. On the public
SNP envelope it reports `trustee-ear` and `registry-match` as SKIP. What each
check proves, the two floors a returning client keeps, and the client skill
that collects the evidence and the leaf on one connection are in
[CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md#what-a-verifier-pass-consists-of).
Skill version 0.4.0 was merged to `main` of
[KubeTEE-AI/kubetee-skills](https://github.com/KubeTEE-AI/kubetee-skills) on
2026-12-14 and, like 0.3.0 (2026-12-08) and 0.3.1, pins verifier commit
`9f286f1` (read 2026-12-19). It adds a
`config` command: after a passing verdict it takes `HOST_DATA` from the
verified report, fetches the InitData and `config.yaml` published for it (§5,
`tee-gateway-configs.json`), requires the InitData digest to equal `HOST_DATA`
and the `config.yaml` digest to equal the `KUBETEE_CONFIG_SHA256` the agent
policy pins, and then reports the settings it reads from that file; settings
stored in the gateway database at run time are not covered. The command also
accepts only startup arguments and agent policy rules that its version
reviewed; on 2026-12-19 version 0.4.0 does not accept the startup arguments of
the current production release and prints `CONFIG NOT VERIFIED` for it, while
the digest chain itself holds. An installed
version 0.2.0 captures the
TLS leaf on a separate connection and performs fewer checks: update it. Hub
skills are scanned statically before release; a clean static scan is not a
proof of behaviour, and the gateway attestation does not cover the scanner.
The verifier compares the reported, committed, launch and current TCB with
the signed minimum. At the pinned commit `9f286f1` it does not check VCEK revocation (no CRL), does not support VLEK-signed reports,
and does not compare `family_id`, `image_id`, `guest_svn` or `platform_info`
(SMT, TSME and the other platform flags). It refuses a report with an FMC TCB
component, for which the reference has no minimum. The verifier's `main`
branch (2026-12-08, PRs #15 and #16; not yet pinned by the skill) adds
`amd-revocation` (AMD's product CRL, signed by the ARK, must be current and
must not list the ARK or the ASK/ASVK; AMD's CRL does not cover an individual
VCEK), an opt-in VLEK path (`amd-signing-key`; VCEK only by default, tested
against sample evidence only, never against live KubeTEE hardware), and the
TDX checks `tdx-quote`, `tdx-evidence-binding` and `tdx-machine-identity`
(§5, §7). This contract still accepts VCEK-signed reports only (step 1).
This section's requirements still apply where the verifier does not check
them.

Accept backend evidence only after the TDX counterpart succeeds:

1. Require the populated half to agree with `tee` / `schema`
   (`kubetee.tdx-evidence/1` → `quote` + `event_log`).
2. Verify the Intel DCAP quote signature and certificate chain; read the TDINFO
   registers and replay the CC event log (`RTMR[i] = SHA-384(RTMR[i] ‖ digest)`)
   to reproduce `RTMR0–3`.
3. Check the 64-byte `report_data` against the exact epoch (or nonce-bound)
   statement: the first 32 bytes must equal `SHA-256(statement)` and the tail
   must be 32 zero bytes (epoch form) or the caller's nonce bytes (fresh
   composite form, §3.2). Check `MRCONFIGID` against the published InitData
   digest — and, since the InitData document is served verbatim in
   `evidence.vm_config.initdata_toml`, recompute `sha384(initdata_toml)` and
   require it to equal `MRCONFIGID` exactly (§2.3). Since `1.112.2-kubetee.16`
   (2026-12-10) the gateway configuration can list several accepted
   `MRCONFIGID` values per backend host; a host not listed is compared with a
   single default value. A response that carries backend evidence can then
   name the value that matched, in `X-KubeTEE-Backend-Mrconfigid` (96 lowercase
   hex), and where it sits in the accepted set, in
   `X-KubeTEE-Backend-Mrconfigid-Accepted` (`per-backend; <i> of <n>`, or
   `default; 1 of 1`). These headers are gateway labels; this step and step 4
   remain the client's own checks.
4. Match the registers against the **signed registry** (any active record) —
   never against a value the serving guest supplies. **Before matching**, verify
   the registry's anti-rollback `chain` and reject any revision below your
   accepted `version` floor (§5 "Registry anti-rollback"); a chain-less or
   rolled-back registry must not be used.
5. Verify Layer 2 (`tee-pubkey` per-request signature) when present. It is
   emitted on a fresh `X-KubeTEE-Nonce` mint and **absent on the cached epoch
   path** (`X-KubeTEE-Backend-Evidence-Layer2: absent`); a missing Layer 2 is a
   weaker binding, not an invalid envelope. The `X-KubeTEE-Proof` statement
   (§3.3) is a separate gateway-level signature and is verified separately.
6. If a boot EAR is present, verify it with the Trustee AS JWKS — and never let
   it clear a circuit-breaker trip or replace the request binding.

A response declaring "attested", an ordinary HTTP 200, image text, pod name or
permitted API route is not evidence of any of those checks. The runnable form of
this checklist is in [CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md)
§5.

---

## 7. Deployment boundaries

| Question | Current answer |
|---|---|
| Is the public TLS session inside the confidential gateway? | **Yes.** TLS passthrough reaches LiteLLM in the SNP guest; neither Traefik nor Cloudflare terminates the payload. |
| Is client-to-gateway evidence fresh and nonce-bound? | **Yes, when the client makes both of its checks (2026-12-07).** The report binds the caller nonce, keyset and per-boot key, and that key is the TLS serving key. The client's comparison of the envelope's `nonce` with the nonce it sent makes the evidence fresh for its request (the independent verifier has no caller-nonce input), and the same-connection leaf check means the evidence cannot be presented on a connection the attested guest does not terminate (§3.4). This is not RFC 9261 connection binding, and an ordinary handshake alone substitutes for neither check. |
| Does anyone outside the guest hold the gateway's TLS key? | **Not for an attesting client's session (2026-12-07).** The key is generated in the guest at each container start and never leaves it, no KBS-released serving key remains, and the client checks that the key of the connection that fetched the evidence is the quote-bound key. This holds per attesting session, not name-wide: see the boundaries below. |
| Is backend evidence fresh? | **Yes, on two tiers.** `X-KubeTEE-Nonce` mints a fresh CPU + 8-GPU composite per caller nonce (rate-limited 1/min/key); `X-KubeTEE-Proof` returns the routed pod's cached evidence plus a gateway signature binding it to the response (unlimited). Without either header: one hardware quote per epoch (≤ 1 per 5 minutes per replica) with an optional per-request caller binding. |
| Are measurements publicly available? | **Yes.** The signed registry (authoritative backend allowlist), the SNP record, schema and independent Ed25519 public key are live at the links in §5, and since 2026-12-14 so are the gateway's InitData and `config.yaml` for each signed gateway release (`tee-gateway-configs.json`). |
| Are all gateway instances exactly a released image? | No continuous all-replica or full-contract acceptance is claimed. The signed SNP document admits the entries in `release_measurements` (§5 "Release admission"); verification selects the entry that matches each report. Before a production release becomes the current record, `verify-release.py` authenticates every replica's report. The signed document also carries `attestation.all_replicas_verified` and `observed_pod_identities`; these record a verification at a recorded time, not continuous status. On 2026-12-03 SNP v17 signed primary `.22` provenance and three measured `.22`/`.24` release tuples. Earlier captured replicas were independently verified at their recorded times; that is historical. On 2026-12-07 every production and staging replica (3/3 each) passed the independent verifier with `tls-key-custody` PASS and VERDICT PASS; that is a dated observation, not continuous status or full-contract acceptance. Each session still requires its own possession check. |
| Does this establish zero-operator trust? | **No.** Trustee/KBS release authority, protected administration/storage, infrastructure control and reusable identities remain explicit trust boundaries. |
| Is the served model's identity (image, flags, weights) attested? | **No.** Backend launch registers and InitData are shared across models; the measured agent policy does not pin the serving image or arguments; no weights digest is measured. |
| Is the model output itself marked or bound to the backend guest? | **No.** A KBS-keyed SGLang text watermark is designed ([Phase 6 §3.6](./ATTESTATION-PHASE6-TRUST-BOOTSTRAP.md)) but not enabled. When enabled it identifies a holder of the watermark key; it is not a weights or model proof. |
| What does the gateway attestation cover? | **The SNP gateway guest and the TLS key of the checked connection only.** It does not cover backend GPU guests, model weights, a given prompt or completion, the Skills Hub scanner guest, or Trustee. The scanner is a separate AMD SEV-SNP guest with its own InitData and KBS grants (§1). |
| Is every request hardware-verified? | **No.** A client verifies one evidence fetch on one connection; the gateway does not attest per request. An HTTP 200 or an unsigned summary is not verification. |
| Does the public gateway envelope carry backend evidence or an EAR? | **No (2026-12-08; unchanged 2026-12-15).** Top-level `quote` and `cc_eventlog` are null and no `appraisal` is present, so the verifier reports `registry-match` and `trustee-ear` as SKIP. |
| What does the KBS compare before releasing secrets? | Trustee v0.23.0 compares SNP guests to RVPS launch-measurement and TCB references. It compares TDX guests to no measurement (a genuine quote, TCB `UpToDate` and debug off suffice), so release only to approved measurements holds for SNP, not TDX. On neither TEE does it compare InitData or a machine identity; the launcher declares the role that selects secrets in InitData. The RVPS `snp_*` references lapse 2027-11-19/20 unless re-registered. |

Further boundaries are normative, not optional cautions:

- **Quote/PCK authentication is not, by itself, full-bundle conformance.** The
  locally reviewed standalone verifier now verifies the Intel quote/PCK path
  in-process and derives the six registry-selection registers from authenticated
  claims. Since 2026-12-08 its `main` branch also replays the CC event-log
  digests to RTMR0–3 (`tdx-evidence-binding`; event payloads are not hashed
  against their digests), which the commit pinned by the client skill does not
  include. Canonical-list TDX
  deployment configuration is explicitly reported as **SKIP** rather than as an
  unperformed PASS. Full evidence bundles still require Intel authentication,
  CC event-log replay, the exact `initdata_toml` digest comparison, signed
  registry/floor validation and the applicable binding check. Local Intel/PCK
  and ambiguity-rejection tests do not relax those client obligations.
- **InitData is a bounded deployment document.** On the full gateway SNP and
  backend TDX bundles, the exact uncompressed TOML is provided as
  `evidence.vm_config.initdata_toml`; hash it and compare it as specified in
  §2.3. The compact inline envelope omits it. That document is not a
  NEAR-style full compose or a weights commitment, and by itself it is not a
  serving-image or launch-argument pin. For the gateway, on 2026-12-19 the
  agent policy inside it pins the `litellm` container's image, its startup
  argv and the environment value `KUBETEE_CONFIG_SHA256`, the SHA-256 of the
  `config.yaml` the gateway checks at startup; both documents are published
  per `host_data` (§5, `tee-gateway-configs.json`), and the client skill's
  `config` command checks that chain (§6; version 0.4.0 does not accept the
  current release's startup argv). Settings an operator stores in the
  gateway database at run time are not in that file and are not measured.
  Canonical-list configuration coverage remains an
  implementation gate in the standalone verifier, not an alternate accepted
  digest-only representation.
- **GPU evidence has separate freshness and availability surfaces.** The
  documented fresh nonce mint binds the caller in the CPU quote and each of the
  eight GPU SPDM `GET_MEASUREMENTS` frames. The public response carries only a
  compact summary + `evidence_digest`; the complete GPU reports and certificate
  chains are fetched separately through the authorized backend east-west-mTLS
  evidence service. A compact public summary alone does not independently
  authenticate every raw GPU report. An authorized partner read-back of that
  full set remains distinct from the public protocol claim.
- The locally reviewed exact-registry-byte/floor and publication-generation
  safeguards are preparation, not approval for a new deployment or
  publication. On 2026-12-08 the live signed registry was still **v3**;
  versions 4 and 5 were signed and published on 2026-12-10, and on 2026-12-15
  the live signed registry was **version 5**; on 2026-12-19 it was
  **version 7** (issued 2026-12-16). Separate legacy HTTP compatibility sidecars must
  not be described as one atomically visible generation.

- Launch measurement and boot appraisal do not rule out **runtime compromise**
  after measurement. The measured policy and KBS release gate are containment,
  not proof that a live guest is uncompromised.
- **Gateway TLS-key non-possession is per attesting session, not name-wide.**
  The verifier compares the connection key with the quote-bound key. A client
  that checks only WebPKI also accepts other valid certificates for the name
  until they expire: Cloudflare's four `*.kubetee.ai` wildcards (issued by
  Google Trust Services under Cloudflare's own account, valid to 2027-01-31; no
  longer served and unable to renew since Universal SSL is off; only Cloudflare
  Support can revoke them), and revoked certificates if the client ignores
  revocation.
- **Trustee (KBS, AS, RVPS) runs outside a TEE and is administered by the
  operator.** The operator can read every KBS resource, including the
  gateways' ACME account keys, and can change the release policy. The CAA
  account pin therefore limits issuance to an account whose key the operator
  can read; it does not limit issuance to attested guests. Attesting clients
  reject any certificate whose key is not quote-bound. Trustee's EAR signing
  key is a Kubernetes Secret.
- **Whoever controls the DNS zone (the operator) can change CAA** and obtain a
  certificate from another CA or account. This cannot be prevented, only
  detected through Certificate Transparency; attesting clients reject such a
  certificate. CT monitoring of the gateway names is not yet automated; it is
  planned together with running Trustee in a TEE.
- **The KBS release policy pins the gateway role, not each guest's InitData.**
  The KBS releases the gateway's secrets by InitData role with an affirming
  launch measurement; it does not pin each guest's exact InitData digest
  (`HOST_DATA`). That pin is planned once the KBS itself runs confidentially.
  The same holds on TDX (`MRCONFIGID`), and on neither TEE does the KBS
  compare a machine identity (see the table above).
- A genuine co-located guest can relay evidence. There is **no exclusive
  physical-instance guarantee and no deployed TDX PIID pin**. The SNP document
  publishes signed active/revoked AMD `CHIP_ID` metadata for the gateway
  replicas, and the independent verifier enforces it (`snp-machine-identity`).
  PR #430 consumer enforcement is separate, and signed custody metadata
  remains vendor-supplied, not exclusive custody. Strict live TDX
  identity read-back remains unavailable because the backend registry (v3 on
  2026-12-08) has no per-record
  `machine_identity`/`machine_custody`.
- The signed Kimi CoRIM, withdrawn on 2026-12-15, was a **format twin**. It did not supply a general
  matcher or actual Veraison SEV-SNP appraisal; the signed JSON registry is the
  normative matching surface.
- The public unauthenticated post-handshake evidence endpoint is visible to its
  requester. HTTPS does not imply receiver confidentiality from that requester.

This contract does not invent per-request GPU freshness beyond the deployed
`X-KubeTEE-Nonce` composite (rate-limited, raw GPU reports fetched separately),
encrypted weights, in-guest-only generation of the **backend** TLS serving
identities (the gateway's serving key has been generated in-guest since
2026-12-07 — §3.4/§4), name-wide exclusivity of the gateway's TLS key, caller
freshness proven by the independent verifier alone, a completed consumer
rollout or full reproducible-build equivalence.
