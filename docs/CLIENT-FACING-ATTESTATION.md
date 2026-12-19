# Client attestation for `llm.kubetee.ai`

How to fetch evidence from `llm.kubetee.ai`, verify it, and compare it against
KubeTEE's published reference values. This is everything a client (Chutes,
SayGM, or any consumer) needs. Protocol details are in
[ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) (partner contract) and the
backend reference values are in
[ATTESTATION-REFERENCE-MEASURES-SGLANG.md](./ATTESTATION-REFERENCE-MEASURES-SGLANG.md).

**Deployment (2026-12-03; TLS possession 2026-12-07; release pointer
2026-12-08; re-checked 2026-12-19):** the gateway is
an **AMD SEV-SNP** Kata guest (`kata-qemu-snp-runtime-rs`); the model backend
hop (SGLang, vLLM-Omni or the REAX engine, §4) is **Intel TDX**
(`kata-qemu-nvidia-gpu-tdx-runtime-rs`). Evidence is
disjoint per TEE: the
gateway fills `evidence.snp`, the backend fills `quote` + `cc_eventlog` +
`evidence.tdx`. Reject any response whose `tee` disagrees with the populated
half. The public gateway envelope carries no TDX backend relay today (top-level
`quote` and `cc_eventlog` are null) and no EAR token.

The current gateway release is whatever the signed SNP document
[`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json)
(`kubetee.tee-measurements/2`) names in `provenance` and
`release_measurements`. Its version changes with every release, including
config-only releases, so this guide names no current tag, version or
`host_data`; a verifier PASS names the matched `image_ref`
([What a verifier PASS consists of](#what-a-verifier-pass-consists-of)). The
backend registry is a separate signed `/1` artifact and version domain. For the
record: on 2026-12-03 the SNP document was v17, with primary `.22` provenance,
three measured `.22`/`.24` release tuples, three active AMD `CHIP_ID`s and
`revoked: []`; on 2026-12-07 the gateways ran `1.112.2-kubetee.8`. On
2026-12-19 the SNP document was v170, its `provenance` naming
`1.112.9-kubetee.1`, which both gateways run; the backend registry was at
revision 7 (§6). The v2
per-boot key is live and, since 2026-12-07, is also the gateway's TLS serving
key: you check that the leaf of the connection that returned the evidence
carries it (§5 step 6; status and boundaries in §7A). PR #430 consumer work
remains incomplete.

---

## 1. The verification model in one page

| Claim | Evidence |
|---|---|
| The serving endpoint is a genuine AMD SNP confidential guest | Signed SNP report and ARK/ASK/VCEK chain, independently verified for the relevant processor generation. |
| The evidence is fresh for this request | The current **v2** report commits the caller nonce, keyset, per-boot public key and context; `key_possession` verifies under that quote-bound key. Freshness for your request also needs your own comparison of the envelope's `nonce` with the nonce you sent: the independent verifier has no input for it (§2). The legacy v1 statement is not the current contract. |
| The same guest terminates the caller's TLS connection | **Yes, checked per connection (since 2026-12-07):** the leaf on the TLS connection that returned the evidence must carry the quote-bound per-boot key, which the guest generates at each container start and proves with `key_possession`; no KBS-released serving key remains. Capture the leaf on that same connection (§2). This covers your attesting session, not every certificate that exists for the name (§7A). |
| The approved guest composition is running | Launch `MEASUREMENT`, `HOST_DATA`, guest policy and TCB compared with the independently signed SNP reference document; the report must match one of its signed `release_measurements` entries (§5 step 3). |
| The TDX model backend runs the approved composition | The backend's measures (MRTD/RTMR0-3/MRCONFIGID) live as records in the signed registry [`tee-measurements-registry.json`](https://kubetee.ai/.well-known/tee-measurements-registry.json); the evidence is legitimate iff its registers match **any active record** for the same `tee` (revision 5: §6). |
| The gateway started with the published configuration file | The InitData whose SHA-384 prefix is the report's `HOST_DATA` pins the gateway image and the SHA-256 of its `config.yaml`; both files are published per `host_data` under [`tee-gateway-configs/`](#checking-the-attested-gateway-configuration). This covers the file, not settings stored in the gateway database. |
| Who served the answer | `X-KubeTEE-Provider` (§3). It is the gateway's statement, not hardware evidence; backend evidence exists only when the provider is `kubetee`. |
| Which serving replica minted the report | The endpoint's `pod` field and the TLS-session binding. A standalone request is load-balanced; it does not identify a separate chat request's replica. |

### What this does not prove

- **The gateway attestation is the gateway's.** It does not cover backend GPU
  guests, model weights, a given prompt or completion, the Skills Hub scanner
  guest, or Trustee.
- **No per-request hardware verification is done for you.** An HTTP 200 or an
  unsigned summary is not verification; only your own verifier run on your own
  capture is.
- **The Skills Hub scanner is a separate guest.** It is its own AMD SEV-SNP
  guest with its own InitData and KBS grants, reached by the gateway over
  east-west TLS 1.3 with the gateway's client certificate, and it runs a static
  scan only. It has run in staging and production since 2026-12-08; a gateway
  PASS says nothing about it.
- **KBS (Trustee v0.23.0) does not pin InitData.** It compares SNP guests with
  RVPS launch-measurement and TCB references, and TDX guests with no
  measurement (a genuine quote, TCB UpToDate and debug off suffice). On neither
  TEE does it compare InitData or a machine identity: the role that selects
  secrets is declared by the launcher in InitData. One exception since
  2026-12-09: the resource policy releases each TDX model backend's sealed
  configuration bundle only when the appraised InitData digest equals that
  backend's own value (the `MRCONFIGID` of its registry record, §6); every
  other resource, including the gateway's, is still selected by role. Trustee runs outside a TEE,
  its EAR signing key is a Kubernetes Secret, and the RVPS `snp_*` references
  lapse 2027-11-19/20 unless re-registered.
- **AMD support is SEV-SNP only.** Legacy SEV and SEV-ES evidence is rejected.
  Reports must be VCEK-signed; VLEK is not supported.
- An SNP report is not an Intel quote; Intel DCAP/ITA does not verify it (and
  vice versa).
- It does not prove per-boot generation of **backend** keys. For the gateway,
  since 2026-12-07, the TLS serving key is the per-boot v2 key:
  `kubetee.attestation.v2` generates a P-256 key inside the guest at each
  container start, binds its public half into the hardware-signed
  `report_data`, and `key_possession` proves the guest holds the private half;
  the leaf of your evidence connection must carry that key (§5 step 6).
  Backend serving keys remain KBS-released, and backend per-boot evidence-key
  generation is still open. The v2 single-key proof is binder-8 class, not
  EAT M2, RFC 9261, or complete zero-operator trust.
- **The gateway TLS check covers your attesting session, not the name.** It
  shows that the key on your connection is the guest's quote-bound key; it
  does not show that no other valid certificate for `llm.kubetee.ai` exists.
  Clients that check only WebPKI also accept Cloudflare's `*.kubetee.ai`
  wildcards until 2027-01-31 and, if they ignore revocation, revoked
  certificates; the operator, who administers Trustee outside a TEE and
  controls DNS, can obtain certificates for the name with other keys. An
  attesting client rejects all of these. Details and remaining gaps: §7A.
- **The independent verifier alone does not prove freshness for you.** It has
  no input for the nonce you sent: compare the envelope's `nonce` with your
  own (§2).
- The signed SNP document publishes the active (and any revoked) AMD
  `CHIP_ID`s for the gateway, with signed custody metadata, but there is **no deployed TDX PIID
  pin** and no exclusive physical-instance guarantee. Signed metadata does not
  establish exclusive custody; PR #430 consumer enforcement is a separate gate.
  The singular `capture.report_sha256` records the first authenticated report
  while `observed_pod_identities` names the historical verified pods. Custody
  remains vendor-supplied and in the TCB. The public backend registry (revision 7) has no per-record
  TDX `machine_identity`/`machine_custody`, so no successful strict live TDX
  identity read-back is claimed. The standalone matcher applies revocation
  before active membership at `registry.rs:722-744`. Prepared or detached-signed
  CoRIM does not mean live RVPS registration; the signed multi-record JSON
  registry remains matching authority.
- KBS-released keys (the east-west and backend identities, and the gateways'
  ACME account keys) are not a zero-operator-trust claim; KBS administration
  and trusted storage remain in the trust boundary.
- The proof-of-inference tier (`X-KubeTEE-Proof`) attaches the serving pod's
  **most recent** attestation plus a gateway signature binding it to your
  response — it is **not** a hardware quote minted fresh for your request. For
  that, use the rate-limited `X-KubeTEE-Nonce` tier (see §3A).
- The circuit breaker catches **launch-composition drift** against the pinned
  reference — not runtime tampering inside an already-measured guest, and not
  model-output bytes. A drifted launch is caught; a compromised but
  identically-launched guest has the same launch measurement, so neither the
  breaker nor the KBS release gate detects it. Only the measured guest policy
  limits what can run inside it.
- The endpoint's hardware evidence is adjacent to the response identity; it is
  not a signature over the full model-output bytes.
- **Nothing here proves which model weights produced a response.** Backend
  launch registers and InitData are shared across models, the measured policy
  does not pin the serving image or its arguments, and no weights digest is
  measured. Which model a matched record serves is stated by the signed
  registry and the gateway's routing, not by a measurement.
- **No output watermark is live.** The planned keyed text watermark (§3B) will
  not change the previous point on its own: it identifies a holder of the
  watermark key, not the weights.

---

## 2. Standalone report endpoint (gateway)

Send exactly 64 lowercase hexadecimal characters as the caller's nonce (the
`nonce` query parameter; the signed reference document also names a header
form, `X-KubeTEE-Nonce`), and capture the TLS leaf on the **same TLS connection** that returns the evidence.
Each gateway replica has its own guest-generated key (§7A), so a second
connection can reach another replica: on 2026-12-07, fetching the evidence with
`curl` and the leaf with a separate `openssl s_client` connection failed
`tls-key-custody` in 2 of 3 runs on `llm.kubetee.ai`, while a same-connection
capture passed 6/6 on both gateways. This tested capture uses only the Python
standard library:

```python
import http.client, json, secrets, ssl
nonce = secrets.token_hex(32)
ctx = ssl.create_default_context()
ctx.minimum_version = ssl.TLSVersion.TLSv1_3
conn = http.client.HTTPSConnection("llm.kubetee.ai", context=ctx, timeout=60)
conn.request("GET", "/v1/attestation?nonce=" + nonce)
resp = conn.getresponse()
body = resp.read()
leaf = conn.sock.getpeercert(binary_form=True)  # same connection as the evidence
conn.close()
assert resp.status == 200
assert json.loads(body)["nonce"] == nonce, "evidence nonce is not ours"
open("evidence.json", "wb").write(body)
open("tls_leaf.der", "wb").write(leaf)
```

The second assertion is your freshness check. The independent verifier cannot
make it: it has no input for the nonce you sent, and checks only that the v2
statement's nonce equals the envelope's own `nonce` field and that
`report_data` binds that statement (the `kubetee-skills` helper makes the
comparison with `--expected-nonce`). Then run the
[verifier](https://github.com/KubeTEE-AI/kubetee-attestation-verifier) at the
commit the client skill pins (`9f286f1` in skill 0.4.0; omitting
`--signing-key` verifies the reference against its built-in pinned key):

```bash
curl --fail -sS -o tee-measurements.json https://kubetee.ai/.well-known/tee-measurements.json
curl --fail -sS -o tee-measurements-registry.json https://kubetee.ai/.well-known/tee-measurements-registry.json
kubetee-attestation-verifier verify --evidence evidence.json --kds=false \
  --reference tee-measurements.json \
  --registry tee-measurements-registry.json \
  --tls-leaf tls_leaf.der --tls-domain llm.kubetee.ai \
  --min-revision <saved registry floor> \
  --min-reference-version <saved reference floor>
```

Without `--registry` the run still exits 0, but it checks no registry
signature or chain. Without the two floors there is no rollback protection: an
older, validly signed reference or registry also passes. Keep the highest
registry revision and reference version you have accepted and pass them as the
floors (0 on first contact); the client skill keeps them for you
([What a verifier PASS consists of](#what-a-verifier-pass-consists-of)). Never
pass `--no-reference-signature` or `--allow-kbs-tls-key`.

Save the response only with the original exact byte strings; a verifier uses
`bindings.report_data_statement` exactly as received. The endpoint is public but
exposes no keys or protected model inputs. **Public, unauthenticated
post-handshake delivery does not imply receiver confidentiality**: the
requesting caller can read the returned boot-time claim shapes. Errors are
fail-closed: a malformed nonce returns 400, inability to obtain evidence returns
502.

### Response shape

> **The gateway serves the `kubetee.attestation.v2` binding.** Its
> `report_data_statement` is the v2 form (`context` / `keyset_digest` /
> `nonce` / `pkix_pubkey_b64url` / `purpose`), with
> `report_data = SHA-384(tag ‖ framed(…)) ‖ 16 zero bytes`. In v2 `context`,
> the literal `sha256:` + 64-lowercase-hex keyset digest independently
> recomputed from JCS(keyset) follows `llm.kubetee.ai/tls-possession/`; arbitrary
> or fixed context is not conformant. The legacy `tls_possession`
> nonce-signature block is retired (2026-12-07): TLS possession is now
> `key_possession` plus your own same-connection leaf check (§5 step 6). The
> binding contract and exact verification steps are in
> [ATTESTATION-SPEC-v2.md §3.4](./ATTESTATION-SPEC-v2.md#34-current-binding--kubeteeattestationv2-quote-bound-per-boot-key).

The following v2 illustration has the top-level keys of the envelope served on
2026-12-08 and again on 2026-12-15. Every value in angle brackets is a placeholder, not a real nonce,
key, signature, certificate or report. It shows the fields this guide relies
on; the contract is
[ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md):

```json
{
  "spec_version": "kubetee.attestation.v2",
  "report_data_input": "kubetee.attestation.v2",
  "tee": "snp",
  "tee_type": "snp",
  "runtime_class": "kata-qemu-snp-runtime-rs",
  "quote": null,
  "cc_eventlog": null,
  "nonce": "<64 hex>",
  "pod": "<serving-replica>",
  "keyset": {
    "subject": "kubetee.attestation.v2/llm.kubetee.ai",
    "not_after": "<RFC3339>",
    "tls_public_keys": [{"domain": "llm.kubetee.ai", "spki_sha256": "<64 hex>"}],
    "signing_keys": [],
    "e2ee_keys": [],
    "phase6_key_attestation": [{"domain": "llm.kubetee.ai", "key_type": "tls-ephemeral", "pkix_pubkey_b64url": "<base64url>", "purpose": "kubetee.attestation.v2"}]
  },
  "bindings": {
    "version": "kubetee.attestation.v2",
    "report_data_statement": "{\"context\":\"llm.kubetee.ai/tls-possession/sha256:<64 hex>\",\"keyset_digest\":\"sha256:<64 hex>\",\"nonce\":\"<64 hex>\",\"pkix_pubkey_b64url\":\"<base64url>\",\"purpose\":\"kubetee.attestation.v2\"}",
    "keyset_digest": "sha256:<64 hex>"
  },
  "key_possession": {
    "input": "quote_report_data",
    "alg": "ecdsa-secp256r1-sha256",
    "signature_b64": "<base64>"
  },
  "evidence": {
    "snp": {
      "schema": "kubetee.snp-evidence/1",
      "attestation_report": {
        "version": 5,
        "vmpl": 0,
        "policy": "<guest policy, unsigned integer>",
        "report_data": ["64 unsigned byte values"],
        "measurement": ["48 unsigned byte values"],
        "host_data": ["32 unsigned byte values"],
        "signature": {"r": ["72 unsigned byte values"], "s": ["72 unsigned byte values"]}
      },
      "raw_report": "<raw report, as served>",
      "raw_report_sha256": "<64 hex>",
      "cert_chain": [{"cert_type": "<CoCo serialization label>", "data": ["DER byte values"]}]
    },
    "vm_config": {
      "role": "litellm",
      "initdata_toml": "<the EXACT uncompressed InitData TOML document, verbatim>",
      "initdata_sha384": "<96 hex: sha384(initdata_toml), full 48 bytes>",
      "host_data": "<64 hex: sha384(initdata_toml)[:32]>",
      "host_data_semantics": "kata4initdataSha384Truncated32",
      "files": {"aa.toml": "…", "cdh.toml": "…", "policy.rego": "…"},
      "agent_policy_claims": {}
    }
  }
}
```

Numeric fields are JSON unsigned-byte arrays. A `cert_type` label is not proof
that a certificate is an ARK, ASK or VCEK; verify the actual chain and chip
relation. On 2026-12-15, as on 2026-12-08, the chain had three entries (ARK, ASK, VCEK). The v1
`tls_possession` block (a serving-key signature over `sha256(nonce)`, its
`RS256` algorithm and input, and the leaf's DER digest) belonged to the
retired static serving key: it was retired from the contract on 2026-12-07,
and clients must not require it (§5 step 6). The serving key is now the
per-boot P-256 key; never accept a mismatch between a declared algorithm and
the key's type. `appraisal` is omitted when no boot EAR is attached, as in the
public gateway envelope today (the verifier reports
`SKIP trustee-ear optional appraisal absent`); absence is compatible with
independent hardware appraisal and does not prove producer EAR unavailability.
It does not remove the report,
request-binding and TLS-possession requirements. For complete full-bundle
EAR-inclusive acceptance, a present EAR must be verified under pinned AS trust
roots and the verifier's policy; an unappraisable present EAR fails acceptance.
PR #430 does not claim EAR appraisal.

For an Intel TDX backend response, `quote` (Intel DCAP quote carrying TDINFO
`MRTD`, `RTMR0–3`, `MRCONFIGID`), `event_log` (TCC event log whose replay
reproduces `RTMR0–3`) and `evidence.tdx` are populated instead of `evidence.snp`.

`evidence.vm_config` carries the **deployment configuration (InitData)** and is
present on the **full evidence bundles** (this endpoint, and `GET /kubetee/evidence`
on the backend's own evidence service). Its shape
follows the TEE: the **SNP** shape carries `host_data` +
`host_data_semantics` (`kata4initdataSha384Truncated32`) + `agent_policy_claims`;
the **TDX** shape carries `mrconfigid` instead (it has no SNP `host_data`
field). Both carry `initdata_toml` (verbatim), `initdata_sha384`, `algorithm`,
`version`, `role`, `runtime_class`, `files`. The **compact inline envelope**
(`X-KubeTEE-Backend-Evidence`, §4) is the exception: it does **not** carry
`vm_config`. The backend's full bundle is served only by the backend's own
evidence service, which requires an east-west client certificate (§4), so a
public client cannot run the backend InitData check; it compares the quote's
`MRCONFIGID` with the signed registry record instead (§6).
A claimed full bundle without it MUST be rejected, not silently **SKIP** the
check. Recompute SHA-384 over the exact served TOML and require equality with
the full `initdata_sha384` mirror; for SNP the first 32 bytes must equal
authenticated `HOST_DATA`, and for TDX the full digest must equal authenticated
`MRCONFIGID`, per §2.3 of
[ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md).

---

## 3. Inline evidence on inference responses

Opt in by sending the **same nonce in the request**:

```bash
NONCE="$(openssl rand -hex 32)"  # any 32-byte CSPRNG output works; openssl is just one nonce source
curl --fail-with-body \
  'https://llm.kubetee.ai/v1/chat/completions' \
  -H "Authorization: Bearer ${KUBETEE_KEY}" \
  -H 'Content-Type: application/json' \
  -H "X-KubeTEE-Nonce: ${NONCE}" \
  --data '{
    "model": "moonshotai/kimi-k3.1-pro-tee",
    "messages": [{"role": "user", "content": "Reply with OK."}],
    "reasoning_effort": "low",
    "temperature": 0,
    "max_tokens": 20
  }' \
  --dump-header response-headers.txt \
  --output response-body.json
```

An API key is required for inference, not to fetch the public report. The inline
headers arrive on both streaming and non-streaming responses. Streaming carries
evidence in the initial SSE response headers, so capture headers before
consuming the event stream. The completion body remains ordinary
OpenAI-compatible JSON/SSE. Without `X-KubeTEE-Nonce`, the request is an ordinary
OpenAI call. To check TLS possession for inline evidence, take the leaf from
the connection that carried this response (as in §2); a leaf from another
connection can belong to another replica.

Model names on the gateway end in `-tee` (for example
`moonshotai/kimi-k3.1-pro-tee`); the signed registry records the model's own
name without the suffix (`moonshotai/kimi-k3.1-pro`, §6).

**Who served the answer (`X-KubeTEE-Provider`).** A response that a model
deployment served carries `X-KubeTEE-Provider`, decided by the gateway from the
deployment that served it, not from the model name you requested: `kubetee`
(a KubeTEE TDX backend), the name of an outside provider (`redpill`, `chutes`), or `unknown`. A
request that fails on a KubeTEE backend may be retried on RedPill, an outside
provider;
when that retry happens before the response starts, the response names that
provider. A response from an outside provider is not covered by KubeTEE
evidence and this guide does not describe it as verified. When an outside provider served a request that carried
`X-KubeTEE-Nonce` or `X-KubeTEE-Proof`, `X-KubeTEE-Backend-Attested` reads
`not available (provider: <provider>)`, no backend evidence is fetched or
attached, and a proof statement's `backend_evidence_digest` is empty; the
gateway's own SNP evidence is unchanged. An error response that no deployment
served carries no provider header (`not available (no served backend)` on a
verification request). The header is a statement of the attested gateway,
not hardware evidence about the provider.

**Streaming with a nonce or proof.** A streaming request that carries
`X-KubeTEE-Nonce` or a non-empty `X-KubeTEE-Proof` is not continued on another
provider once the stream has started: if its deployment fails, the stream ends
with an error carrying the code `kubetee_verified_stream_not_continued` (on
chat, an SSE `error` frame, then `[DONE]`). A fallback before the stream starts is still possible,
and the headers then name the provider that serves it. A continuation on
another KubeTEE pod of the same model is allowed; the backend headers and the
proof then still name the first pod. Requests without a nonce or proof keep
the normal fallback.

### Response headers

| Header | Meaning |
|---|---|
| `X-KubeTEE-Nonce` | 64-hex caller nonce, lowercased. |
| `X-KubeTEE-Attestation-Tee` / `X-KubeTEE-Runtime-Class` | `snp` / `kata-qemu-snp-runtime-rs` for this gateway. |
| `X-KubeTEE-Attestation-SNP` | Base64url(JSON) of exactly `evidence.snp`: native report plus certificate chain. Add required base64 padding, decode JSON, validate schema and field sizes. |
| `X-KubeTEE-Attestation-SNP-Encoding` | `base64url-json`. |
| `X-KubeTEE-Attestation-Report-Data` | Base64 of the 64-byte signed binding value. |
| `X-KubeTEE-Report-Data-Input` | `kubetee.attestation.v2` on the current gateway; v1 is legacy-only. |
| `X-KubeTEE-Binding-Version` | `kubetee.attestation.v2`; reject any downgrade. |
| `X-KubeTEE-Binding-Statement` | Exact v2 JCS statement (`context` / `keyset_digest` / `nonce` / `pkix_pubkey_b64url` / `purpose`) to parse and re-derive. |
| `X-KubeTEE-Binding-Keyset-Digest` | Served digest of the keyset; independently recompute it from that keyset, including `phase6_key_attestation`. |
| `X-KubeTEE-Key-Possession-Input`, `…-Alg`, `…-Signature` | Inputs, algorithm (`quote_report_data` / `ecdsa-secp256r1-sha256`) and signature for the single **binder-8-class** v2 key proof over `report_data`. Since 2026-12-07 the key is also the TLS serving key, so with your same-connection leaf check this is the TLS-possession proof. This is not EAT M2 or RFC 9261. |
| `X-KubeTEE-TLS-Signature`, `X-KubeTEE-TLS-Signature-Alg`, `X-KubeTEE-TLS-Signature-Input` | **Retired 2026-12-07.** Formerly the separate KBS-released TLS-serving-key nonce signature, algorithm and input. Superseded: the serving key is now the quote-bound per-boot key, so a nonce signed by it would prove nothing beyond your own handshake against the attested SPKI. Do not require these headers. |
| `X-KubeTEE-TLS-Cert-SHA256` | **Retired 2026-12-07** with the headers above (formerly the SHA-256 of the serving leaf's DER). Compare the leaf of your own evidence connection with the quote-bound key instead (§5 step 6). |
| `X-KubeTEE-Provider` | Who served the response: `kubetee`, the name of an outside provider, or `unknown` (see above). On every response a deployment served, with or without a nonce or proof. |
| `X-KubeTEE-Backend`, `X-KubeTEE-Backend-Endpoint` | Routed model/backend identity: the deployment that served, not the name requested. |
| `X-KubeTEE-Backend-Attested` | `boot-time (Trustee EAR; east-west mTLS)` (evidence gap), `hardware-evidence (shared epoch cache)`, `hardware-evidence (fresh cpu+gpu, nonce-bound)` (fresh `X-KubeTEE-Nonce` mint), `not available (provider: <provider>)` (an outside provider served) or `not available (no served backend)`. The label states the **evidence boundary**, not that model-output bytes are signed. |
| `X-KubeTEE-Backend-Evidence-Layer2` | `present` (a per-request caller-binding `signature` is included to verify) or `absent` (epoch freshness only). |
| `X-KubeTEE-Backend-Evidence-Source` | `cache` (shared epoch quote), `fetch` (the shared epoch quote, refreshed for this request) or `fresh-nonce` (fresh CPU+GPU mint). |
| `X-KubeTEE-Backend-Evidence` | Base64url (no padding) of one self-describing JSON envelope for the backend role (see §4). Decode once and branch on `schema`/`tee`. |
| `X-KubeTEE-Backend-Evidence-Location`, `…-Reason` | Sent instead of `X-KubeTEE-Backend-Evidence` when the envelope exceeds the inline header budget. `Location` names the backend's own evidence service, which requires an east-west client certificate (§4); a public client cannot fetch it, so treat the response as carrying no backend evidence. |
| `X-KubeTEE-Backend-Evidence-Subject`, `…-Schema`, `…-Tee`, `…-Runtime-Class`, `…-Digest`, `…-Source` | Flat discriminators so you can filter without decoding: whose evidence, what schema, which TEE and runtime class, the quote/`snp` digest, and `cache`/`fetch`/`fresh-nonce` provenance. |
| `X-KubeTEE-Backend-Epoch`, `…-Epoch-Issued-At`, `…-Epoch-Valid-Until` | The backend evidence epoch (§4), when the backend states one. |
| `X-KubeTEE-Backend-Evidence-Signature` | The backend's per-request Layer-2 signature, when present (also inside the envelope). |
| `X-KubeTEE-Backend-Mrconfigid`, `X-KubeTEE-Backend-Mrconfigid-Accepted` | The backend's `MRCONFIGID` as the gateway read it from the evidence, and which accepted value it matched: `per-backend; <i> of <n>` (the backend's own accepted set, §4) or `default; 1 of 1`. Absent when there is no match or the breaker is open. Gateway statements: check the quote yourself. |
| `X-KubeTEE-Backend-Evidence-Error` | Backend evidence unavailable — a freshness gap, not a breach. |
| `X-KubeTEE-Breaker-State` | `OPEN` (measurement drift — trip) or `DEGRADED` (freshness gap). Absent when healthy. |
| `X-KubeTEE-Breaker-Trip`, `X-KubeTEE-Breaker-Action` | On `OPEN`: the drift reason and `auto-block (HTTP 503)`. |
| `X-KubeTEE-Breaker-Reason` | On `DEGRADED`: the freshness-gap reason (still serving). |
| `X-KubeTEE-Attestation-Error` | Error when inline gateway evidence cannot be supplied; ordinary inference need not fail with it. |

If evidence cannot be framed safely within the header-size limit, the endpoint
instructs you to obtain the standalone bundle rather than silently accepting a
truncated report. A malformed nonce produces an inline evidence error rather
than fabricating a report.

---

## 3A. Two evidence tiers — `X-KubeTEE-Nonce` and `X-KubeTEE-Proof`

Two opt-in headers give you two different strengths of proof on any completion.
Both tell you which **serving pod** produced your response and attach that pod's
attested-hardware evidence, when a KubeTEE backend served it; when an outside
provider served it, they say so instead (§3, `X-KubeTEE-Provider`).

| Header you send | What you get back | Rate limit |
|---|---|---|
| `X-KubeTEE-Nonce: <64-hex>` | **Fresh attestation** — a new TDX quote whose report data binds your nonce, plus a GPU block for the backend guest's GPUs (count, architecture, a digest of the per-GPU reports and your nonce echoed), minted for your nonce; and fresh gateway SNP evidence | **1 per minute per key** (429, below) |
| `X-KubeTEE-Proof: <64-hex>` | **Proof-of-inference** — the serving pod's most recent attestation, plus a signature binding **this exact response** to it (using your nonce) | none |
| `X-KubeTEE-Proof: 1` | Same proof-of-inference, anchored to a digest of your request instead of a nonce | none |

**Which should I use?** Use `X-KubeTEE-Proof` for normal traffic — it is cheap,
unlimited, and gives a gateway-signed linkage between the response and the routed
pod's attestation, trusting the gateway + east-west hop. It is not hardware proof
of model-output bytes. Use `X-KubeTEE-Nonce` when you need the strongest
freshness (a hardware quote minted just for you) — it is expensive, so it is
limited to 1 per minute per key.

The attestation on the proof tier is the **serving pod's own** evidence (each
model row routes to its own pod), so two responses served by two different pods
show two different attestation digests — that is expected.

### What the proof looks like

The response carries `X-KubeTEE-Proof-*` headers: `X-KubeTEE-Proof-Spec`
(`kubetee.proof.v1`), `X-KubeTEE-Proof-Mode` (`response-bound` or
`request-bound` — on streaming the proof binds the **request** instead of the
response), `X-KubeTEE-Proof-Response-Input` (the digest recipe),
`X-KubeTEE-Proof-Response-Digest`, `X-KubeTEE-Proof-Anchor-Kind` /
`-Anchor-Value` (your nonce or a request digest),
`X-KubeTEE-Proof-Backend-Evidence-Digest`, `X-KubeTEE-Proof-Keyset-Digest`,
`X-KubeTEE-Proof-Issued-At`, and `X-KubeTEE-Proof-Statement` — the exact
canonical (RFC 8785 JCS) text covered by `X-KubeTEE-Proof-Signature` (with its
algorithm, `X-KubeTEE-Proof-Signature-Alg`: `EdDSA`, `ES256` raw `r‖s`, or
`RS256`; the per-boot P-256 serving key signs `ES256`). The statement format
is still `kubetee.proof.v1`. Verify the signature with the gateway's published key (the same one
that matches your TLS session) — a runnable check is in §5. Hash the statement
bytes as received; never re-serialize it.

**Trust boundary:** the `X-KubeTEE-Proof` backend/response linkage explicitly
trusts the gateway and its east-west mTLS hop. The gateway signature is not a
TEE/hardware signature and there is **no proof that the hardware signed the
model-output bytes**. `response-bound` proves that this gateway signed the
served response bytes and evidence digest; it does not independently prove the
backend generated them.

If the gateway cannot sign, you get `X-KubeTEE-Proof-Error` and no signature —
a proof is never fabricated.

**Routes with a proof recipe.** The request path decides the recipe: chat
completions and `/v1/messages` (with a chat `messages` list) bind
`{messages,model}`; `/v1/systemone` and `/v1/decisions` bind the answers
(`{answers,model}`, `response-bound`). Every other route (image generation and
edits, videos, `/v1/responses`, embeddings, text completions) has no recipe:
`X-KubeTEE-Proof` there returns
`X-KubeTEE-Proof-Error: proof unavailable: no proof recipe for this route` and
no statement, digest or signature (since 2026-12-17). The other evidence
headers of those responses are unchanged.

### Rate limiting (the 429)

Fresh mints (`X-KubeTEE-Nonce`) are limited to 1 per minute per API key. A request over
the limit returns **HTTP 429** with a `Retry-After` header and an error body
that explains what to do — use `X-KubeTEE-Proof: 1` for the same response instead,
and retry the fresh mint later. The body and headers are self-documenting
(`X-KubeTEE-RateLimit-Limit` / `-Window` / `-Policy` / `-Alternative` plus
`Retry-After`; body `error.type: rate_limit_error`, with an `error.message`
that names the proof header and the seconds to wait), so agents can recover
from the response alone, no external docs needed. On a route with no proof
recipe the alternative header says that no signed proof is returned there.

### Fresh-mint details

When a fresh mint runs (`X-KubeTEE-Nonce`), the response says so:
`X-KubeTEE-Backend-Evidence-Source: fresh-nonce` (epoch evidence shows another
value, for example `fetch`), with the GPU count
and architecture (`X-KubeTEE-Backend-GPU-Count` / `-GPU-Arch`, e.g. `8` /
`BLACKWELL`) and the per-leg mint timing (`X-KubeTEE-Backend-CPU-Mint-Ms`,
`-GPU-Collect-Ms`, `-Mint-Total-Ms` — ~1.3 s total on 8-GPU Blackwell). The
compact GPU summary + `evidence_digest` ride in the response envelope's `gpu`
block. The individual GPU attestations (SPDM `GET_MEASUREMENTS` NVAT blobs +
certificate chains, ~190 KB for eight GPUs) are **not** part of the `llm.kubetee.ai` response —
they are held on the model backend's own evidence service, which requires an
east-west client certificate (a KubeTEE operator surface, not a public
endpoint). Ordinary clients use the compact GPU summary + `evidence_digest` in
the response envelope (§4); an operator or partner with east-west material can
fetch the full set and check it against `evidence_digest`.

---

## 3B. Output watermark — planned, not live

**Status: not deployed.** No response from `llm.kubetee.ai` carries a watermark
today, and there is no detector to call. This section describes the intended
contract so partners can plan; nothing in §5 depends on it. Design and open
prerequisites:
[ATTESTATION-PHASE6-TRUST-BOOTSTRAP.md §3.6](./ATTESTATION-PHASE6-TRUST-BOOTSTRAP.md).

**What it is.** The SGLang serving engine can replace its random token draw
with a keyed, deterministic choice (Aaronson-Gumbel watermarking). The text
reads the same, but anyone holding the key can later run a statistical test on
the tokens and tell whether they were selected under that key. The key would be
released by the KBS only into an appraised backend guest, so the mark is applied
inside the TEE, in the output itself — unlike the §3A proof, which is a gateway
signature *about* the response. The backend is TDX, and KBS compares no launch
measurement for TDX guests (§1), so that release would not be limited to
approved measurements.

**What a positive detection will mean.**

| It will show | It will not show |
|---|---|
| The tokens were selected by something holding the watermark key | Which model weights produced the distribution — the mark has no weights input |
| With KBS custody: that holder was a backend guest that passed appraisal | Which serving image or flags ran in that guest, until those are pinned in the measured policy |
| The text was machine-generated by this service (EU AI Act Art. 50(2) marking) | Anything cryptographic: the result is a p-value, and a key holder can forge the mark |

**Limits you should plan for.** Requests with `temperature=0` carry no mark.
Short answers give weak evidence. Paraphrasing or translating the text removes
the mark. Detection is strongest on the exact token IDs the server returned and
needs the model's tokenizer when starting from text. Because the detector must
hold the key, verification would go through a KubeTEE-operated detector running
in its own attested guest, whose attestation you verify the same way you verify
the gateway's.

---

## 4. Backend evidence (`nim-terminator`)

The model backend's own in-guest evidence surface (`GET /kubetee/evidence` on
its strict-mTLS `:8443` listener) returns a `{quote, cc_eventlog, keyset,
bindings, tee_pubkey, signature}` envelope. The caller-facing contract relays it
through **one response header**.

**Backends (2026-12-19).** Every KubeTEE model backend is an Intel TDX guest
whose relayed evidence has `subject: nim-terminator` (its `role` is the
backend's InitData role, `image-gen` today); the active records of the
signed registry (revision 7, §6) cover all of them:

| Gateway model | Backend | GPUs per guest |
|---|---|---|
| `moonshotai/kimi-k3.1-pro-tee` | SGLang, two pods, one registry record | 8 × B300 |
| `deepseek/deepseek-v4.1-flash-1214-tee` | SGLang | 4 × B200 |
| `decisionmodels/reax-1.5-tee` (decisions on `/v1/systemone` and `/v1/decisions`, not chat) | REAX engine | 1 × B200 |
| `minimaxai/minimax-h3-image-tee` | vLLM-Omni | 1 × B200 |
| `minimaxai/minimax-h3-tee` (video) | vLLM-Omni | 1 × B200 |

REAX-1.4 is no longer on the gateway; its registry record is still `active`.
MiMo V2.6 Pro (retired 2026-12-10) and the GLM deployments are retired; no
backend serves them and their records no longer match. Models that an outside
provider serves have no KubeTEE backend evidence (§3, `X-KubeTEE-Provider`).

**Backend evidence is on request, with one of two headers.** A completion
that carries neither header gets no backend evidence, only `X-KubeTEE-Provider`.
`X-KubeTEE-Proof` (`1`, or a 64-hex anchor) attaches the routed backend's cached
epoch evidence together with the signed proof, and is not rate-limited. For
fresh backend evidence, send `X-KubeTEE-Nonce` (64 lowercase hex) on
`POST /v1/chat/completions` — the same header used for inline gateway
evidence — to request the fresh CPU+GPU nonce mint. No pre-flight call is
needed.

**Per-backend accepted InitData.** The gateway's measured configuration lists,
for each backend host, the `MRCONFIGID` values (SHA-384 of that backend's
InitData) it accepts; the list is in the published gateway InitData
([Checking the attested gateway configuration](#checking-the-attested-gateway-configuration)).
A backend's evidence matches only its own values: another backend's value, any
other value, or no readable `MRCONFIGID` is drift (circuit breaker below). On
a match the response names the value in `X-KubeTEE-Backend-Mrconfigid` and
`X-KubeTEE-Backend-Mrconfigid-Accepted` (§3).

**Response surface is one envelope.** `X-KubeTEE-Backend-Evidence` is
base64url (no padding) of a self-describing JSON envelope; decode one blob and
branch on its `schema` and `tee` fields — never on a header name — so a TDX
backend and an SNP backend share one client code path. When the envelope exceeds
the inline header budget, the gateway instead sends
`X-KubeTEE-Backend-Evidence-Location` (the bulk bundle URL) plus `…-Reason`.

The top-level `schema` is the **TEE-specific evidence schema** —
`kubetee.tdx-evidence/1` for a TDX backend, `kubetee.snp-evidence/1` for an SNP
backend (it matches the populated evidence half below). Accept either; never
hard-code one.

Envelope layout (base64url-decoded):

```json
{
  "subject": "nim-terminator",
  "schema": "kubetee.tdx-evidence/1",
  "tee": "tdx",
  "role": "<the backend's InitData role, image-gen today>",
  "runtime_class": "kata-qemu-nvidia-gpu-tdx-runtime-rs",
  "epoch": {"id": "<epoch_id>", "issued_at": "<RFC3339>", "valid_until": "<RFC3339; empty on a fresh nonce-bound mint>"},
  "digest": "<sha256 of `quote` or of the native `snp` bytes>",
  "report_data": "<base64 of the 64-byte REPORTDATA>",
  "report_data_statement": "<exact JCS statement hashed into report_data>",
  "cert_chain": [{"cert_type": "<label>", "data": ["DER byte values"]}],
  "signature": "<base64 per-request binding signature — optional, only when the backend attaches one>",
  "counter": "<used with `signature`; null when none>",
  "tee_pubkey": "<JWK-style public key that made `signature`; null when none>",
  "keyset": {"...": "keyset committing that key; null when none"},
  "keyset_digest": "sha256:<hex>, null when none",
  "signature_input": "<recipe describing the bytes `signature` signed; null when none>",
  "quote": "<base64 Intel DCAP quote, tee=tdx only>",
  "event_log": "<base64 TCC/CC event log, tee=tdx only>",
  "gpu": {"count": 8, "arch": "BLACKWELL", "evidence_digest": "sha256:<hex>", "timing": {"cpu_mint_ms": 1023.85, "gpu_collect_ms": 239.71, "total_ms": 1265.4}, "nonce_echoed": "<64-hex>"},
  "snp": {"schema": "kubetee.snp-evidence/1", "attestation_report": {}, "cert_chain": []}
}
```

Exactly one of `quote`/`event_log` (TDX) or `snp` (SNP) is populated. Reject a
response whose `tee` disagrees with the populated half. On the TDX backends
`cert_chain` is null: the quote carries its own PCK certificate chain. The `gpu` block appears
**only** on a fresh `X-KubeTEE-Nonce` mint (§3A): a short summary of the GPU
attestations plus an `evidence_digest` commitment to the full set. The full set
is held on the model backend's own evidence service (a KubeTEE operator surface
requiring an east-west client certificate), not on `llm.kubetee.ai`.

| Element | Value |
|---|---|
| Backend bundle | `GET /kubetee/evidence?role=nim-terminator[&nonce=<64-hex>]` on the model backend's own evidence service — the full envelope plus `vm_config` (which carries `initdata_toml`, the backend's deployment configuration document verbatim). With `nonce` the backend mints the fresh CPU+GPU composite (each GPU's SPDM frame echoes the nonce); without it, the cached epoch envelope. It needs an east-west client certificate (operator surface), not a public API-key call. |
| Report-data binding | `SHA-256(JCS(statement)) ‖ tail` where the tail is **32 zero bytes** on the epoch form or the **caller's 32-byte nonce** on the fresh composite form — check `report_data[:32] == SHA-256(statement)` and the tail against those two candidates. The fresh form's statement also carries `nonce` (yours) and `purpose: kubetee.attestation.v1`. |
| Backend signing key | `tee-pubkey` — the backend's **per-epoch evidence-signing key** (Ed25519), distinct from its TLS serving key and the gateway's keys. Its public half is bound into the epoch statement via `keyset_digest`, so it is covered by the hardware quote. |

**Two-layer freshness.** A hardware quote is sealed at mint: the caller's nonce
cannot go inside `report_data` if one quote is to serve many callers. Freshness
is therefore split:

1. **Hardware freshness (epoch)** — one quote per **epoch** (≤ 1 mint per 5
   minutes per replica), whose `report_data` binds the epoch statement. Two
   epochs (current + previous) are retained so you can resolve your `epoch_id`
   even if you fetched just before rotation.
2. **Caller freshness (per-request, optional)** — when the backend supports it,
   `signature` is the backend's `tee-pubkey` (Ed25519) over
   `SHA-256(quote) ‖ SHA-256(nonce) ‖ epoch_id ‖ counter`, where `counter` is a
   monotonic per-epoch request counter. The nonce defeats quote reuse at a
   different caller; the counter defeats within-epoch replay of the same
   caller's response.

   **Honest scope:** this per-request signature is minted by the **backend**, not
   the gateway (LiteLLM relays it and cannot re-sign — it does not hold the
   backend's key). It is therefore present only when the backend attaches one;
   an envelope may carry an empty `signature` and no `counter`. The freshness
   guarantee that is **always in force is Layer 1 (the epoch)**. Treat Layer 2 as
   an additional caller-binding when present — verify it strictly — but do not
   make a missing Layer 2 a rejection on its own.

Verify the signature with the `tee-pubkey` whose hash is committed in the epoch
statement's `keyset_digest` **when `signature` is non-empty**.

**Fresh nonce-bound mint.** `X-KubeTEE-Nonce: <64-hex>` (§3A) requests a
**fresh CPU quote + GPU evidence** whose `report_data` binds that caller's nonce
directly (statement form §3.1) and bypasses the epoch cache. Its `epoch.id`
ends in `-fresh` and its `valid_until` is empty: its freshness is your nonce in
`report_data`, not an epoch window. It is rate-limited to **1 per minute per API
key**
(exceeding the limit returns `429` with `Retry-After` and a message pointing at
`X-KubeTEE-Proof: 1`). A request that
carries `X-KubeTEE-Proof` and no `X-KubeTEE-Nonce` gets the cached epoch quote;
a request with neither header gets no backend evidence.
Fresh nonce-bound evidence was returned through the production gateway on
2026-12-19 for Kimi K3.1 Pro (8 GPUs, `BLACKWELL`) and DeepSeek V4.1 Flash 1214
(4 GPUs), with the nonce echoed in the GPU block. The public
[verifier](https://github.com/KubeTEE-AI/kubetee-attestation-verifier)'s
`verify-backend` command checks this header's TDX quote against Intel's root of
trust and the signed registry; it reports the GPU block as present and does not
verify it.

**Residual limit (backend).** A hardware report carries no timestamp. The
backend epoch evidence-signing and TLS serving identities are not proved
generated in-guest per boot, and **backend per-boot evidence-key generation
remains open**. The gateway's v2 key closes only the analogous gateway-side
slices (the evidence key and, since 2026-12-07, the TLS serving key). The
5-minute ordinary cached-epoch window bounds freshness *in time*, not *per
boot*: replay is bounded by `valid_until`, the
client's clock and any optional caller signature's nonce/counter, not by the
report itself. Use explicit `X-KubeTEE-Nonce` when a fresh caller-nonce mint is
required; that does not alter these per-boot custody residuals.

Also, the gateway is a relay here: the quote attests composition and freshness
of the backend guest; the linkage to a given completion is the east-west mTLS
hop plus `X-KubeTEE-Backend` — a trust-the-gateway statement, not a signature
over the model output.

### Boot Trustee EAR — bulk bundles only

The **boot-time Trustee EAR** (the appraisal over the guest's measured
composition, minted once at start) is **not** a per-request freshness proof and
is never presented as one:

| Boundary | Rule |
|---|---|
| Where it appears | **Full** evidence bundles only (`GET /v1/attestation` on the gateway; `GET /kubetee/evidence` on the backend's own evidence service), as `appraisal.ear_token` + `appraisal.ar4si`. Omitted from inline per-completion envelopes. The public gateway envelope carries none today (2026-12-15). |
| What it covers | Boot composition of the guest that minted it. Nothing about a later request, prompt, or model-output bytes. |
| Freshness | One EAR per **boot**, not per request. Always pair it with the per-request Layer-2 signature when one is present. |
| Breaker relationship | A fresh boot EAR **never clears a tripped circuit breaker** — otherwise a reboot would launder a drift trip. |

The EAR is a JWT signed by the Trustee Attestation Service (AS); verify it with
the **AS JWKS**. Three trust anchors cover the whole contract — do not collapse
them into one check:

| Trust anchor | Verifies | Key source |
|---|---|---|
| AMD root (ARK/ASK/VCEK) | the SNP report is genuine AMD hardware | AMD root material, per processor generation |
| Trustee AS JWKS | the boot EAR is a genuine Trustee appraisal | AS published JWKS |
| Registry Ed25519 key | the reference measures are our approved values | `key_url` in the registry, out-of-band |

A successful hardware appraisal (EAR `affirming`) is **not** by itself proof of
resource authorization or per-request freshness. Passing one anchor does not
imply the others. Trustee runs outside a TEE and its EAR signing key is a
Kubernetes Secret, so the AS JWKS anchor rests on operator custody, not on
hardware.

### Circuit breaker — what a client sees

The gateway runs a **measurement-drift circuit breaker** over the backend
envelope:

| Condition | Class | Client sees | Serving |
|---|---|---|---|
| **Measurement drift** (role / InitData `MRCONFIGID` / `MRTD` / `RTMR0-3` / OVMF changes vs the signed registry — no active record matches) | **TRIP** — breach signal | `X-KubeTEE-Breaker-State: OPEN`, `X-KubeTEE-Breaker-Trip: <reason>`, `X-KubeTEE-Breaker-Action: auto-block (HTTP 503)` | **Blocked** — the backend must not serve. |
| **Freshness gap** (epoch absent/expired, or hardware evidence momentarily unavailable) | **DEGRADE** — evidence gap, not drift | `X-KubeTEE-Breaker-State: DEGRADED`, `X-KubeTEE-Breaker-Reason: <reason>` | **Still serving**, downgraded to the boot boundary label. |

Behavior to rely on:

- **A TRIP is fail-closed and sticky.** Once OPEN it stays OPEN until an
  operator clears it; a later healthy sample or a fresh boot EAR does not
  auto-reset it. Treat `OPEN` as "this backend's composition changed — stop
  accepting its output" and surface it.
- **A DEGRADE is not a breach.** Keep the response, mark the evidence boundary
  (`boot-time (Trustee EAR; east-west mTLS)`) and carry the reason. Do not treat
  it as attested-with-fresh-backend-hardware-evidence.
- **Drift is measured against the signed registry** (matched against any active
  record), never against a value the serving guest supplies — the registers are
  read from the quote you verify.

---

## 5. Verification checklist

The full rules and exact reference contracts are in
[ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) §6. Use any native SNP
implementation. The reviewed Rust implementations use **`sev` 9.0.0 as a
library**, configured with `default-features = false` and
`features = ["snp", "crypto_nossl"]`; this is the pure-Rust P-384/SHA-2 path
and does not require OpenSSL. Their integration pins the authentic AMD root,
verifies the ARK/ASK/VCEK chain and VCEK-issued report, and applies
current-TCB/mitigation checks separately from structural SNP report-version
support. That library support is not a claim that an unextended stock `sev`
CLI executes the whole end-to-end checklist. An equivalent independent
verifier is permitted; no patch to CoCo, Trustee or KBS is needed to consume
this contract.

1. **Explicit type and framing.** Require `tee=snp`, `tee_type=snp`,
   `runtime_class=kata-qemu-snp-runtime-rs` and
   `evidence.snp.schema=kubetee.snp-evidence/1`.
2. **AMD authenticity.** Support structural report versions 3–5, separately
   from any effective v5 mitigation requirement; require VMPL0 and expected
   field lengths. Validate ARK/ASK/VCEK by cryptographic roles, AMD root and
   processor/chip generation. Verify the report signature and appropriate
   intermediate revocation status from the authenticated parent-ARK chain, not
   an assumed ASK self-CRL. Certificate labels alone are insufficient.
   Accept SEV-SNP only: reject legacy SEV and SEV-ES evidence. Require a
   VCEK-signed report; VLEK is not supported.
3. **Composition and policy.** Compare the signed report's 48-byte launch
   `measurement`, 32-byte `host_data` against the chosen SNP release tuple.
   When the signed document carries `release_measurements`, only its entries
   admit a report, and staging and both generations of a production rollout
   are entries; status labels and version numbers are not gates. A verifier
   PASS names the matched entry's `image_ref`: compare it with the release you
   expect. Rules, including config-only releases:
   [ATTESTATION-SPEC-v2.md, Release admission](./ATTESTATION-SPEC-v2.md#release-admission-release_measurements).
   Require the exact signed debug/migration/SMT/ABI/`guest_policy` tuple and
   apply signed `bootloader`/`tee`/`snp`/`microcode` values component by
   component as minimum TCB floors, not exact-equality ceilings. Where policy
   requires v5 mitigations, check both mitigation vectors; where required,
   check authenticated `PLATFORM_INFO.ALIAS_CHECK_COMPLETE` (bit 5), which is
   not SMT or guest policy. These are requirements, not a claim every captured
   report has passed every check.
4. **Keyset digest.** Canonicalize the served keyset using RFC 8785 JCS, compute
   its SHA-256, and check the resulting value in the statement. `signing_keys`
   is empty in this deployment. Since 2026-12-07 the TLS key named in the
   keyset is the guest-generated per-boot key (no KBS-released serving key
   remains); a client always compares the keyset's SPKI digest and the
   quote-bound key with the leaf of its **own** evidence connection (step 6),
   so an out-of-TEE terminator with any other key is detected
   (trust-boundary detail:
   [ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) §4 and §7A below).
5. **Current v2 binding and evidence-key possession.** Require v2 in
   `spec_version`, `bindings.version`, `report_data_input` and statement
   `purpose`; derive the binding and verify its mandatory single-key
   `key_possession` (binder-8 class):

   ```python
   import base64, hashlib, json
   V2 = "kubetee.attestation.v2"
   TAG = b"kubetee.attestation.v2/ReportDataForKeyWithContext"
   assert payload["spec_version"] == payload["report_data_input"] == V2
   assert payload["bindings"]["version"] == V2
   statement = payload["bindings"]["report_data_statement"]
   fields = json.loads(statement)
   assert set(fields) == {"context", "keyset_digest", "nonce",
                          "pkix_pubkey_b64url", "purpose"}
   assert fields["purpose"] == V2
   assert fields["nonce"] == caller_nonce_hex == payload["nonce"]  # your freshness check
   canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False).encode("utf-8")
   assert statement.encode("utf-8") == canonical  # exact served JCS bytes

   def jcs(value):
       return json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False).encode("utf-8")
   digest = "sha256:" + hashlib.sha256(jcs(payload["keyset"])).hexdigest()
   assert fields["keyset_digest"] == payload["bindings"]["keyset_digest"] == digest
   # Literal sha256:<64 lowercase hex>, independently recomputed (never supplied
   # as a separate context digest). The fixed prefix alone is not conformant.
   assert fields["context"] == "llm.kubetee.ai/tls-possession/" + digest
   p6 = [e for e in payload["keyset"]["phase6_key_attestation"]
         if e["domain"] == "llm.kubetee.ai" and e["purpose"] == V2]
   assert len(p6) == 1 and p6[0]["pkix_pubkey_b64url"] == fields["pkix_pubkey_b64url"]
   pkix = base64.urlsafe_b64decode(
       fields["pkix_pubkey_b64url"] + "=" * (-len(fields["pkix_pubkey_b64url"]) % 4)
   )
   frame = lambda b: len(b).to_bytes(8, "big") + b
   expected = hashlib.sha384(
       TAG + frame(pkix) + frame(bytes.fromhex(caller_nonce_hex))
       + frame(fields["context"].encode("utf-8"))
   ).digest() + bytes(16)
   actual = bytes(payload["evidence"]["snp"]["attestation_report"]["report_data"])
   assert actual == expected
   kp = payload["key_possession"]
   assert kp["input"] == "quote_report_data"
   assert kp["alg"] == "ecdsa-secp256r1-sha256"
   # VERIFY: ECDSA P-256/SHA-256, signature base64-decoded from kp["signature_b64"],
   # over all 64 `actual` bytes under the DER-SPKI key in `pkix`.
   ```

   This is deliberately a fragment, not a complete verifier: the report's AMD
   signature/provenance checks and that final ECDSA operation must precede
   acceptance. The old SHA-256(statement) ‖ 32-zero-byte snippet is **legacy v1
   only**, not an alternate current verification path. TLS possession (step 6)
   adds one comparison to this proof; neither is RFC 9261 or EAT M2.
6. **TLS possession, per connection (since 2026-12-07).** Read the leaf
   certificate from the socket of the connection that returned the evidence
   (§2), and require its DER SubjectPublicKeyInfo to equal the quote-bound key
   (`pkix` from step 5) and its SHA-256 to equal the keyset's
   `tls_public_keys[]` entry for the domain. With step 5's `key_possession`,
   this is the TLS-possession proof. Each replica has its own key: a leaf
   captured on another connection can belong to another replica and fails, and
   a valid WebPKI certificate whose key is not the quote-bound key fails. The
   independent verifier runs this check as `tls-key-custody` whenever
   `--tls-leaf` is given (from commit `77bb4b52`, PR #11; earlier builds need
   `--require-guest-tls-key`); `--allow-kbs-tls-key` only reports the key
   UNPROVEN and is meant for historical static-layout evidence. The verifier
   does not compare the nonce you sent (step 5 does). The report signature,
   `key_possession` and the registry signature remain separate trust
   operations. The separate serving-key nonce signature that this step
   required before 2026-12-07 is retired; do not require it.
7. **Registry.** Validate the schema, canonicalize the registry without its
   `signature` member, and verify its Ed25519 signature using the separately
   published public key. **Before trusting any record**, verify the registry's
   anti-rollback `chain` (`content_hash` / `transition_hash` — see
   [ATTESTATION-SPEC-v2.md §5](./ATTESTATION-SPEC-v2.md) "Registry
   anti-rollback") and reject any `version` below your previously accepted
   floor. A chain-less or rolled-back registry must not be used to approve
   measurements for a **returning** verifier (a stale pre-revocation registry
   has a valid signature — only the floor catches it). Keep that floor across
   restarts (e.g. persist the highest accepted `version`). On first contact, a
   chain and a freshly initialized local floor do not prove newest revocation
   state or complete history; that remains OPEN pending a separately reviewed
   witness. Do not invent epochs or witness formats. The verifier takes this
   floor as `--min-revision`. This chain belongs only to the backend registry,
   not the SNP `/2` document, which has no chain; its rollback floor is the
   reference version (`--min-reference-version`).
8. **Optional boot EAR.** For complete full-bundle EAR-inclusive acceptance,
   evaluate a present EAR's native Trustee evidence under pinned AS trust roots
   and the verifier's policy, failing if it cannot be appraised. Absence is
   compatible with independent hardware appraisal and proves neither producer
   EAR unavailability nor request freshness. Never substitute an optional boot
   EAR for the caller's nonce binding or the TLS-possession check.

Reject missing evidence, unknown types, certificate failures, report mismatches,
bad guest policy, unapproved measurements and TLS mismatches. Do not downgrade
failed native SNP verification to a transport or key-label check. AMD root
material, guest reference and processor expectations must be maintained
independently — KubeTEE's signed registry identifies the approved software/guest
reference; it cannot solely establish AMD's root of trust.

### What a verifier PASS consists of

This is the canonical list of what the
[independent verifier](https://github.com/KubeTEE-AI/kubetee-attestation-verifier)
checks on a gateway capture, at the commit the client skill pins (`9f286f1` at
the time of writing), run as in §2 with `--registry` and both floors. A passing
report has exactly these fifteen PASS lines:

| Check | What it compares | What a PASS shows |
|---|---|---|
| `protocol-label` | The v2 protocol labels of the envelope and statement | The evidence uses `kubetee.attestation.v2`, not a legacy or mixed form. |
| `amd-chain` | ARK → ASK → VCEK, then the report signature under the VCEK | The report was signed by a VCEK that chains to the AMD root (step 2). |
| `request-binding` | `report_data` against the v2 statement: key, nonce and the context `llm.kubetee.ai/tls-possession/<keyset_digest>` | The report commits the envelope's nonce, the per-boot key and the keyset (step 5). It does not know your nonce. |
| `deployment-config` | SHA-384 of the served `initdata_toml` against the report's `host_data` | The served InitData is the document the guest launched with. |
| `reference-signature` | Ed25519 signature over the SNP reference document | The reference was signed with the pinned KubeTEE key. |
| `reference-anti-rollback` | The reference's version, `status: active`, `not_before`, and your reference floor | The reference is active, already valid, and not older than one you accepted. |
| `reference-measurement` | Launch measurement, `host_data` and report version against one signed `release_measurements` entry | The guest launched a signed release; the line names that entry's `image_ref` (step 3). |
| `snp-machine-identity` | The report's `CHIP_ID` against the signed allowlist | The report came from an allowlisted AMD processor. |
| `snp-guest-policy` | The report's guest policy against the signed `guest_policy`, exact equality | Debugging and the migration agent are disabled. |
| `snp-vmpl` | The report's VMPL against the signed value (0) | The report comes from VMPL 0. |
| `snp-tcb-minimum` | The reported, committed, launch and current TCB (`bootloader`, `tee`, `snp`, `microcode`) against the signed minimum | Each component of all four TCB versions is at or above the signed minimum. |
| `registry-signature` | Ed25519 signature over the backend registry | The registry was signed with the pinned KubeTEE key. |
| `registry-anti-rollback` | The registry's chain links, revision and your registry floor | The registry is not older than one you accepted (step 7). |
| `key-possession` | The key's SPKI pin, then an ECDSA P-256 signature over the report data under the quote-bound key | The guest holds the private half of the quote-bound key (step 5). |
| `tls-key-custody` | The TLS leaf's key against the quote-bound per-boot key | The connection that carried the evidence terminated in the attested guest (step 6). |

The report also has two SKIP lines and the overall verdict:

- `SKIP trustee-ear optional appraisal absent`: the public gateway envelope
  carries no EAR. The EAR-present path has not been exercised on live
  evidence.
- `SKIP registry-match (no TDX backend relay in this SNP envelope)`: the
  registry is checked for signature and rollback, but no TDX registers are
  matched against it.
- `VERDICT PASS`.

**What is not checked.** The verifier takes no caller nonce: compare the
envelope's `nonce` with your own (§2). It does not check VCEK revocation (no CRL), does not support VLEK-signed reports,
and does not compare `family_id`, `image_id`, `guest_svn` or `platform_info`
(SMT, TSME and the other platform flags). It refuses a report with an FMC TCB
component, for which the reference has no minimum. It says
nothing about TDX, GPUs, model weights, a prompt or completion, backend
execution, other connections or future connections.

Later commits on the verifier's `main` (after `9f286f1`, not pinned by the
client skill as of 2026-12-19) add a check of AMD's product CRL (ARK and ASK
only; individual VCEK revocation is still not checked), opt-in acceptance of
VLEK-signed reports (tested against sample evidence only, not against live
KubeTEE hardware; the KubeTEE reference still states `vlek_supported: false`),
verification of a relayed TDX quote with event-log replay, and (since
2026-12-18) the `verify-backend` command for the `X-KubeTEE-Backend-Evidence`
header. None of these is part of the pinned verifier or the PASS lines above.

**Client skill workflow.** Skill version 0.4.0 was merged to `main` of
[KubeTEE-AI/kubetee-skills](https://github.com/KubeTEE-AI/kubetee-skills) on
2026-12-14 and still pins verifier commit `9f286f1` (read 2026-12-19;
version 0.3.0 was merged on 2026-12-08 and 0.3.1 on 2026-12-11).
Version 0.4.0 adds the `config` step below. Its `config` step does not accept
the current gateway release (below). An installed version 0.2.0 captures the
TLS leaf on a separate connection and performs fewer checks: update it. Hub
skills are scanned statically before release; a clean static scan is not a
proof of behaviour, and the gateway attestation does not cover the scanner. Its
helper `attestation_audit.py` needs no API key and makes no inference call; it
runs on POSIX only. In brief:

1. `collect`: three public GETs on one 20-second deadline. The evidence and the
   DER TLS leaf come from the same TLS 1.3 connection.
2. `init-state`, once: creates the audit state. Both floors start at 0; it
   reads no document.
3. `guard`: structural checks only, including that the envelope's nonce is
   yours.
4. `state --revision` and `state --reference-version`: read the two saved
   floors.
5. The verifier, with `--registry`, `--min-revision` and
   `--min-reference-version` set to those floors. Require exit code 0.
6. `verdict`: a report-only check that the report has the fifteen PASS lines
   above for the exact captured files.
7. `accept`: records the nonce, the floors and the file hashes. It
   refuses a reused nonce and keeps the newest 32 nonces.
8. `config` (optional, 0.4.0): checks the gateway's published configuration
   against the report you just verified
   ([below](#checking-the-attested-gateway-configuration)).

### Checking the attested gateway configuration

Since 2026-12-14 the gateway's deployment files are published per
`HOST_DATA` value:

```
https://kubetee.ai/.well-known/tee-gateway-configs/<host_data>/initdata.toml
https://kubetee.ai/.well-known/tee-gateway-configs/<host_data>/config.yaml
```

`<host_data>` is the lowercase hex `host_data` of the SNP report you verified
(§2). The chain is:

1. The first 32 bytes of SHA-384 of `initdata.toml` equal the report's
   `HOST_DATA`, so the file is the InitData this guest started with.
2. `initdata.toml` names the gateway image by digest and sets
   `KUBETEE_CONFIG_SHA256`, the SHA-256 of the configuration file.
3. SHA-256 of `config.yaml` equals that value.

On 2026-12-19 all three steps held for the production gateway: the published
`initdata.toml` for its `HOST_DATA` names `1.112.9-kubetee.1` by digest, and
the published `config.yaml` hashes to its `KUBETEE_CONFIG_SHA256`. That day
each of the six tuples in `release_measurements` had a published
configuration; a missing file is a failed check, not a pass.

The skill's `config` command does this after `verdict`: it takes `HOST_DATA`
from the verified report, fetches both files, checks the chain, and reads
ten privacy settings from the configuration. It ends with
`CONFIG VERIFIED; all 10 privacy settings as documented` (exit 0); exit 3 when
a setting differs; and `CONFIG NOT VERIFIED` (exit 2) when the chain fails or
the image's start-up arguments or policy rules differ from the values that
skill version has reviewed (after a gateway release that changes them, until
a new skill version ships). **That is the case on the current release:** on
2026-12-19, skill 0.4.0's chain check run on the published production
`initdata.toml` stops with "the pinned litellm startup argv is not one this
version reviewed", so 0.4.0 prints `CONFIG NOT VERIFIED` for it. The three
digest steps above still hold. The ten settings are:

| Setting | Expected |
|---|---|
| `store_prompts_in_spend_logs` | `false` |
| `turn_off_message_logging` | `true` |
| `disable_requester_ip_address_logging` | `true` |
| `cache` | `false` |
| `log_raw_request_response` | `false` |
| `json_logs_include_request` | `false` |
| `set_verbose` | `false` |
| `success_callback` | `[]` |
| `failure_callback` | `[]` |
| `model_list` | `[]` (model rows are not in the file) |

What this shows, and what it does not:

- The settings are in the measured configuration file of the guest that
  signed your report. The gateway's admin API refuses to change the pinned
  privacy settings.
- Usage rows keep no prompt, response, tool-call arguments, tool results,
  request metadata or client IP address. They do keep the User-Agent (cut to
  512 characters), the request's `user` field, a session id, and for MCP tool
  calls the tool name, server name, cost and session id.
- Settings stored in the gateway database (model rows, keys, teams) are not in
  the file and are not covered by this check.
- Pod logs can hold details of a failing request, such as an invalid role or
  schema type; this check does not show that logs hold nothing from a request.
- A request that an outside provider serves (§3, `X-KubeTEE-Provider`) is
  handled under that provider's terms, not by this configuration.

### Runnable backend-evidence checklist

For the **relayed backend envelope** (`X-KubeTEE-Backend-Evidence`):

```python
import base64, hashlib, json
from nacl.signing import VerifyKey  # Ed25519 for the tee-pubkey signature

def b64url_decode(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

def verify_backend_envelope(header_value: str, nonce_hex: str, *,
                            registry, as_jwks, amd_root, full_bundle: bool):
    env = json.loads(b64url_decode(header_value))

    # 1. Self-describing type + disjoint evidence. The schema is the TEE
    #    evidence schema (kubetee.tdx-evidence/1 or kubetee.snp-evidence/1).
    assert env["schema"] in ("kubetee.tdx-evidence/1", "kubetee.snp-evidence/1")
    tdx = "quote" in env and env.get("quote")
    snp = env.get("snp")
    assert (tdx != bool(snp)), "exactly one TEE half populated"
    assert (env["tee"] == "tdx") == bool(tdx), "tee disagrees with populated half"

    # 2. Freshness. Layer 1 (epoch) is always present and always enforced:
    epoch = env["epoch"]
    if epoch["valid_until"]:                                          # empty on a fresh nonce mint
        assert epoch["valid_until"] > now_utc(), "epoch expired"      # Layer 1 window
    else:
        assert nonce_hex, "no epoch window and no caller nonce"       # freshness = your nonce (step 3)

    # Layer 2 (per-request caller binding) is the STRONGEST form and is verified
    # whenever the backend mints it. It is a backend-side signature (LiteLLM
    # relays it and cannot re-sign — it does not hold the backend key), so it is
    # present only when the backend attaches one; today the epoch layer is the
    # freshness guarantee that is always in force. Verify it when present — do
    # NOT require it (an envelope without it is not invalid, just less bound):
    if env.get("signature"):
        # per-request signature over quote||nonce||epoch_id||counter
        msg = (hashlib.sha256(b64url_decode(env["quote"]) if tdx else canonical(env["snp"])).digest()
               + hashlib.sha256(bytes.fromhex(nonce_hex)).digest()
               + epoch["id"].encode()
               + int(env.get("counter", 0)).to_bytes(8, "big"))
        tee_pubkey = registry_key_for(epoch, env["role"])             # bound via keyset_digest
        VerifyKey(tee_pubkey).verify(msg, b64url_decode(env["signature"])) # Ed25519

    # 3. Report-data binding (64-byte convention). The TAIL is form-dependent:
    #    epoch form = 32 zero bytes; fresh CPU+GPU composite (X-KubeTEE-Nonce)
    #    = the caller's 32-byte nonce bytes. Both: head = SHA-256(statement).
    expected_head = hashlib.sha256(env["report_data_statement"].encode()).digest()
    actual = base64.b64decode(env["report_data"])                     # standard base64, 64 bytes
    assert actual[:32] == expected_head, "report_data does not bind statement"
    nonce_bytes = bytes.fromhex(nonce_hex) if nonce_hex else b""
    tail = actual[32:]
    assert tail == bytes(32) or tail == nonce_bytes, "unexpected report_data tail"
    if not epoch["valid_until"]:
        assert tail == nonce_bytes, "fresh mint not bound to your nonce"

    # 4. Hardware authenticity + composition against the SIGNED registry.
    if tdx:
        # VERIFY: Intel DCAP quote signature + chain, and read TDINFO registers.
        # cert_chain is null on TDX: the PCK chain is inside the quote.
        regs = verify_tdx_quote(env["quote"], env["cert_chain"])        # MRTD/RTMR0-3/MRCONFIGID
    else:
        # VERIFY: AMD ARK/ASK/VCEK chain + report signature (sev-snp), read
        # measurement/host_data/policy.
        regs = verify_snp_report(env["snp"], amd_root)
    # 4b. Deployment configuration (InitData) — on the FULL evidence bundle the
    #     exact document travels WITH the evidence (vm_config.initdata_toml).
    #     Hash the SERVED bytes (never trust the served digest alone) and check
    #     against the quote field. The compact inline envelope (this header) has
    #     no vm_config, so this runs only on the full bundle (the backend's own
    #     evidence service, east-west mTLS only). TDX binds mrconfigid (full 48);
    #     SNP binds host_data (sha384 truncated to 32).
    vm = env.get("evidence", {}).get("vm_config") or env.get("vm_config")
    if full_bundle:
        # A claimed full bundle may not silently SKIP a missing deployment
        # configuration. Also check the full convenience mirror before the
        # authenticated hardware comparison.
        assert vm and vm.get("initdata_toml"), "full bundle missing InitData"
        d = hashlib.sha384(vm["initdata_toml"].encode("utf-8")).digest()
        mirror = bytes.fromhex(vm["initdata_sha384"].removeprefix("hex:"))
        assert d == mirror, "InitData mirror is not SHA-384(TOML)"
        if tdx:
            assert d == regs.mrconfigid, "initdata_toml does not hash to MRCONFIGID"
        else:
            assert d[:32] == regs.host_data, "initdata_toml does not hash to host_data"
    else:
        assert vm is None, "compact envelope unexpectedly carries vm_config"

    # 4c. Registry anti-rollback (Phase 6 §3.2) — BEFORE trusting any record:
    #     verify the chain + reject any revision below your accepted floor.
    registry.verify_chain_and_floor(accepted_version)                   # fail-closed on chain-less / rollback

    ref = registry.match_any_active(regs, tee=env["tee"])               # VERIFY registry Ed25519 sig
    assert ref is not None, "registers match no active record"          # policy.match: any-active-record

    # 5. Boot EAR (bulk bundles only) — verify AS signature + Trustee policy,
    #    but NEVER use it to clear a breaker trip or replace Layer 2.
    if env.get("appraisal", {}).get("ear_token"):
        # Present but unappraised/unappraisable EAR fails complete full-bundle
        # EAR-inclusive acceptance; this call must not merely parse/display.
        appraise_ear_with_pinned_policy(env["appraisal"]["ear_token"], as_jwks)

    return True
```

This is deliberately a checklist, not a complete verifier: hardware-report
signature verification, chain validation and registry signature verification are
marked `# VERIFY` and must be filled from a native implementation before you
accept anything. A response that fails any assertion must be rejected outright —
do not downgrade to a transport or key-label check.

### Runnable proof-of-inference checklist (`X-KubeTEE-Proof-*` headers)

A **separate** trust operation from the hardware-report and registry signatures:
verify the gateway's per-response signature over the exact `…-Statement` bytes,
using the gateway key named in the keyset (matched to your own TLS session):

```python
import base64
from cryptography.hazmat.primitives.asymmetric import padding, utils, ec, ed25519
from cryptography.hazmat.primitives import hashes

def verify_proof(headers: dict, gateway_pubkey):
    # The statement is the exact text covered by the signature — hash it as
    # received, never re-serialize it.
    stmt = headers["X-KubeTEE-Proof-Statement"].encode("utf-8")
    alg = headers["X-KubeTEE-Proof-Signature-Alg"]
    sig = base64.b64decode(headers["X-KubeTEE-Proof-Signature"])

    # Verify the gateway's signature (the algorithm is reported in the header).
    # The key is the gateway's published key — the one that matches your TLS
    # session (§5 step 6).
    if alg == "EdDSA":
        ed25519.Ed25519PublicKey.from_public_bytes(gateway_pubkey).verify(sig, stmt)
    elif alg == "RS256":
        gateway_pubkey.verify(sig, stmt, padding.PKCS1v15(), hashes.SHA256())
    elif alg == "ES256":
        size = gateway_pubkey.curve.key_size // 8
        der = utils.encode_dss_signature(int.from_bytes(sig[:size], "big"),
                                         int.from_bytes(sig[size:], "big"))
        gateway_pubkey.verify(der, stmt, ec.ECDSA(hashes.SHA256()))

    # On non-streaming responses, re-check the response digest and confirm the
    # anchor (…-Anchor-Value) is the nonce or request digest you sent.
    return True
```

An unsigned proof (`X-KubeTEE-Proof-Error` present) proves nothing — reject it.

---

## 6. Reference values and keys

The exact measures and container provenance live as **records** in one signed
registry (Ed25519-signed; verification key via its `key_url`):

| Document | Records | Human doc | Status |
|---|---|---|---|
| [`tee-measurements-registry.json`](https://kubetee.ai/.well-known/tee-measurements-registry.json) | **all backend records** (schema `kubetee.tee-measurements-registry/1`) — `nim-terminator` TDX records, each with the six registers (`MRTD`/`MRCONFIGID`/`RTMR0-3`) captured from the booted guest's quote + CCEL replay. Revision 7 (issued 2026-12-16, chained to revision 6; read 2026-12-19): ten records, six **active**: Kimi K3.1 Pro and DeepSeek V4.1 Flash 1214 (SGLang), REAX-1.4 and REAX-1.5 (REAX engine), MiniMax H3-Image and MiniMax H3 (vLLM-Omni); **retired**: the three MiMo V2.6 Pro records and the earlier Kimi record. Record `model` names carry no `-tee` suffix | [ATTESTATION-REFERENCE-MEASURES-SGLANG.md](./ATTESTATION-REFERENCE-MEASURES-SGLANG.md) | **Active** (signed) |
| `litellm` (SNP gateway) | [`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json) | [ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) §2–5 | **`/2`, signed**; its version changes with every release. Carries `provenance` and the signed `release_measurements` allowlist; no chain or `not_after`. On 2026-12-03 it was v17 (primary `.22` plus three measured `.22`/`.24` tuples); on 2026-12-15 it was v144 (primary `1.112.2-kubetee.28`, five measured tuples); on 2026-12-19 v170 (primary `1.112.9-kubetee.1`, six measured tuples) |
| `nim-terminator` **CoRIM twin** | `tee-reference-values.cbor` (detached `.sig`, `.sha256`, human `.json`), withdrawn | [ATTESTATION-REFERENCE-MEASURES-SGLANG.md](./ATTESTATION-REFERENCE-MEASURES-SGLANG.md) §5 | **Withdrawn on 2026-12-15.** It was a detached-signed Kimi-only publication/projection — never live RVPS registration or stock-policy appraisal — of the six historical quote-minting registers as a CoRIM (CBOR tag 501/506, SHA-384). It carried the registers of the Kimi record retired on 2026-12-10 and had no consumer. No CoRIM is published; the signed registry above is the source of backend measurements |

**One registry, match-any-active-record (no per-model pin).** You do not pin one
reference per model or per image. Fetch the registry and verify its Ed25519
signature against the pinned public key before matching backend evidence to its
registers. The following is an **observation of the current public signed
JSON**, including its existing non-strict explanatory `match_note`:

```json
"policy": {
  "match": "any-active-record",
  "match_note": "Observed TEE evidence is legitimate iff its registers match ANY record with status=active and now < valid_until (when set), for the same `tee`. No per-model / per-image pin on the verifier.",
  "retention": {
    "generations_per_chain": 2,
    "chain": "model + role + tee (a chain rolls versions together)",
    "generation": "one immutable image_ref (content-addressed)",
    "note": "current + previous generation per chain stay ACTIVE so BOTH verify during AND after a rollout ... there is no time-based re-capture."
  },
  "hard_expiry": "valid_until is OPTIONAL and manual-only (e.g. throwaway canaries); absent = no expiry. A record past valid_until, or with status in {deprecated, revoked, retired}, never matches."
}
```

**Verifier behavior matches that text (revision 5 and later; earlier revisions said
`now <= valid_until`):** match
only a record whose `status` is `active` for the same `tee`, and when
`valid_until` is set compare parsed RFC3339 instants and require
`now < valid_until`; equality is expired. `active` means eligible under the
signed matching policy, not proof that the record's pod is currently online.
All **six** active backend records (revision 7) omit `valid_until`; optional hard expiry is
therefore **Absent** for each, with no fabricated expiry date. This preserves
the no-fixed-expiry policy and does not modify the backend publication in place.

**Record lifecycle (current + previous per chain).** A record's *generation* is
its immutable `image_ref`; its *chain* is (model, role, tee). The newest **two**
generations per chain — the current and the previous — stay active so **both**
verify during and after a rollout: when a new version is being rolled, the
outgoing version's measurements remain acceptable until the rollout completes,
and the pair doubles as the rollback window. A record leaves the allowlist only
when a third newer generation lands in its chain (housekeeping `--prune`), or it
is hard-expired / `status: "deprecated"` / `"revoked"` / `"retired"`. Measurements change only
at a rollout — there is no time-based re-capture and no fixed validity window.
`valid_until` is optional and reserved for manual hard-expiry (for example
throwaway canaries). Deploying a new measured model is simply one more active
record in this registry; the verifier needs no change.

- Compare the backend's live evidence registers against the registry's active
  records — never against a value supplied only by the serving guest. Each
  record names which fields are captured; a match against any active record is
  what keeps the circuit breaker from tripping, and a match against **none** is
  the drift that trips it. Note that `RTMR0` depends on the node and the guest's
  launch shape — a model on a new node or guest size may need a new record — so
  expect one record per measured launch configuration. Since revision 5 one Kimi
  record matches fresh evidence from both Kimi pods, and each Dallas backend has
  its own record with its own `MRCONFIGID`.
- Measurement signing key (public half). `signing_keys: []` in the keyset does
  not expose it. It is pinned in **two independent channels** — verify they
  agree before you trust a record's signature:

  | Channel | Value |
  |---|---|
  | 1 — machine record | [`tee-measurements-signing-key-2026.json`](https://kubetee.ai/.well-known/tee-measurements-signing-key-2026.json) |
  | 2 — this document | the literal values below |

  - `key_id`: `kubetee-measurements-2026-11-25`
  - algorithm: `Ed25519`, canonicalization: RFC 8785 JCS over the record without its
    `signature` member
  - public `x` (Ed25519): `FekS2fBdTq91Xe6IIUoGWot_ig7uybpX9vhO5WN_1Wc`
  - SPKI (DER, base64url): `MCowBQYDK2VwAyEAFekS2fBdTq91Xe6IIUoGWot_ig7uybpX9vhO5WN_1Wc`
  - SPKI SHA-256: `sha256:046b732aa6bb0695a15c00af9d58d64661e5e27ec3d169851ea77dc0bbf6f530`
- Serving TLS key custody and its limits are summarized in §1 ("What this does
  not prove") and §7A; the measured-container provenance behind these values is in
  [ATTESTATION-REFERENCE-MEASURES-SGLANG.md](./ATTESTATION-REFERENCE-MEASURES-SGLANG.md)
  §1.

**Schema and capture authority.** The public
[`tee-measurements.schema.json`](https://kubetee.ai/.well-known/tee-measurements.schema.json)
is SNP-only `/2`. The repository-local
[`tee-measurements-sglang.tdx.schema.json`](./tee-measurements-sglang.tdx.schema.json)
retains historical TDX `/1` validation under a URN, without claiming a new
public HTTP schema. The unsigned
[`tee-measurements-sglang.tdx.draft.json`](./tee-measurements-sglang.tdx.draft.json)
is historical capture/provenance under
[`tee-capture-provenance.schema.json`](./tee-capture-provenance.schema.json),
never production matching evidence. The multi-record backend registry is the
matching authority. Neither local schema upgrades the draft into current
deployment, application/model identity or independently verified raw GPU proof;
the placeholder signature is exactly an unsigned marker.

## 7. Current coverage and remaining gates (2026-12-03; gate 5 updated 2026-12-07)

Dated notes of 2026-12-15 are marked as such below; the rest is the
2026-12-03/07 record.

**Verified public reference-value read-back.** The backend v3 registry, SNP
measurement document, public key and Kimi CoRIM/detached signature were fetched
over TLS 1.3 with normal certificate/hostname validation and no redirects. The
registry signature and chain hashes, SNP signature, public-key pin/fingerprint
and CoRIM detached signature verified against the pinned key above; modified
registry and CoRIM inputs were rejected. Live v3 matched the protected registry
bytes. This is independent verification of those public artifacts, not a fresh
hardware-quote mint for every replica or a byte-identical third-party image
rebuild.

On 2026-12-15 the published registry was revision 5, signed and published on
2026-12-10 ([kubetee-website#54](https://github.com/KubeTEE-AI/kubetee-website/pull/54))
and chained to revision 4. Its Ed25519 signature and chain hashes, and the
signature of SNP document v144, verified again against the pinned key above.
The single-record CoRIM twin was withdrawn that day; no CoRIM is published.
On 2026-12-19 the published registry was revision 7 (issued 2026-12-16,
chained to revision 6) and the SNP document v170; their signatures were not
re-verified for this revision of the guide.

**Reviewed local work, not complete conformance.** The standalone Rust verifier
now authenticates Intel quote/PCK evidence itself, derives the six registry-
selection registers from authenticated quote claims, rejects ambiguous TDX
evidence and active-record selection, refuses collateral redirects and escapes
human-readable output. Its genuine Intel singleton control passed and its suite
passed **265 tests across 25 harnesses**. The standalone read-back requires
exactly one active measurement match, even for identical identity/custody
metadata, and passed **28 isolated tests**. Independent review accepted the
reviewed local fixes only, not publication, deployment or live identity capture.

The following required verification and delivery gates remain open:

1. **CC event-log replay:** the current standalone Rust verifier has no CC
   event-log/RTMR replay implementation. Existing producer/gm-side replay checks
   are separate and remain necessary; a valid Intel/PCK quote is not proof that
   the full event log was independently checked. (2026-12-15: the separate
   `kubetee-attestation-verifier` gained relayed-TDX-quote verification with
   event-log replay on its `main` after `9f286f1`, tested offline on captured
   evidence; the client skill does not pin it and it is not part of §5.)
2. **Canonical-list TDX configuration:** this verifier explicitly emits **SKIP**
   for the direct-backend InitData/MRCONFIGID check in that form. Full bundles
   still require recomputing SHA-384 of the presented uncompressed
   `evidence.vm_config.initdata_toml` and matching the authenticated quote field.
   Do not substitute a supplied digest or skip that check for a full-bundle
   assessment. The compact inline envelope omits `vm_config` entirely.
3. **Whole deployment vs InitData:** the supplied TOML is the exact TEE InitData
   document covered by `MRCONFIGID`/`host_data`, not a NEAR-style full compose,
   a serving-image or launch-argument pin, a weights digest, or a measured
   LiteLLM application/logging configuration. Shared launch measurements and
   the shared InitData role do not uniquely identify model weights.
4. **Raw GPU evidence:** the documented fresh mint echoes the caller nonce in
   the CPU quote and each GPU's SPDM `GET_MEASUREMENTS` frame (eight on a Kimi
   pod, four on DeepSeek V4.1 Flash 1214, one on each other Dallas backend).
   Public responses
   contain the compact summary and `evidence_digest`; full reports and
   certificate chains require the authorized backend east-west evidence path.
   Verifying that material independently remains an additional gate, not
   something the compact summary proves on its own.
5. **Identity, consumer, rollback-head and release gates:** the gateway
   TLS-possession gate closed on 2026-12-07; its remaining boundaries are in
   §7A.
   [PR #430](https://github.com/taostat/gm-miner/pull/430) remains open and is
   not a merged worker rollout, a TLS-possession consumer, EAR appraisal or
   backend/GPU verification. No live signed TDX PIID pin is claimed; the public
   backend registry (v3 then, revision 7 on 2026-12-19) lacks strict per-record `machine_identity`/`machine_custody`, so
   no strict live TDX identity read-back is claimed. Backend chain/floors help
   returning clients; first-contact newest-revocation/complete-history remains
   OPEN pending a reviewed witness. Website multi-record CoRIM/RVPS ingest is
   preparation, not live registration or stock-policy appraisal. Website
   exact-registry-byte/authenticated-floor preparations remain local; on
   2026-12-07 no v4 had been signed, published or deployed (revisions 4 and 5
   followed on 2026-12-10, see above). Separate legacy HTTP sidecars are
   not claimed to be one atomically visible generation. The gateway head/base
   OpenAPI comparison remains unfinished.

Full Phase 6 status and its work queue are in
[ATTESTATION-PHASE6-TRUST-BOOTSTRAP.md](./ATTESTATION-PHASE6-TRUST-BOOTSTRAP.md).

## 7A. Gateway TLS possession (status: delivered 2026-12-07)

**Status: delivered for the gateway on 2026-12-07.** Backend (SGLang) serving
keys are not covered; they remain KBS-released.

| Item | State on 2026-12-07 |
|---|---|
| Gateways | `llm.kubetee.ai` (production, cut over 2026-12-07) and `staging-llm.kubetee.ai` (staging, earlier the same day), three replicas each on the `kubetee` AMD SEV-SNP cluster, ACME mode since `1.112.2-kubetee.7`; image `ghcr.io/kubetee-ai/litellm-database:1.112.2-kubetee.8@sha256:ecc4e81af28bee50363e9b68753feac89e44504a4c69307545e5d553a48384ed` from 13:50Z that day. Later releases replaced it; the signed document names the current one. |
| TLS key | The per-boot P-256 key of the v2 binding: generated in guest memory at each container start, committed as `pkix_pubkey_b64url` and hashed into `report_data` with your nonce; `key_possession` signs `report_data` with it. The guest's CSR carries it, so it is the key your TLS connection uses. No new wire field. Each replica has its own key. |
| Your checks | Compare the envelope's `nonce` with the nonce you sent (§5 step 5), and require the leaf of the connection that returned the evidence to carry the quote-bound key (§5 step 6). §2 has a runnable single-connection capture. |
| What they prove | (1) *No replay:* your fresh 32-byte nonce, the per-boot key and the keyset digest are bound into `report_data`; your nonce comparison makes the evidence fresh for this request, and the same-connection custody check means the evidence cannot be presented on a connection that the attested guest does not terminate. (2) *The operator does not possess the TLS key of your session:* the key is generated inside the measured guest and never leaves it, no KBS release of a serving key remains, and you check that the connection key is the quote-bound key. |
| Certificate | Publicly trusted, from Google Trust Services (issuer `CN=WR1`, 90 days), ordered at each container start over ACME dns-persist-01. A static `_validation-persist.<name>` TXT record authorizes that environment's ACME account, so the guest holds no DNS credential. Each environment has its own account; its key is a KBS resource released only to that environment's measured gateway role inside its sealed bundle, and the startup deletes the key file after loading it. |
| Issuance controls | CAA on `llm.kubetee.ai`: `0 issue "pki.goog; accounturi=https://dv.acme-v02.api.pki.goog/account/k_VtFI40zE5MrYhg70xCLA"` and `0 issuewild ";"`. On `staging-llm.kubetee.ai` the same with `…/account/tcKpr4LmWXyBJ9detwlLAw`. On the apex `kubetee.ai` only `0 issuewild ";"` (other names keep renewing with Let's Encrypt). The zone is DNSSEC-signed, and Cloudflare Universal SSL is off (with it on, Cloudflare serves hidden partner-CA CAA records). Written and read back on 2026-12-07 from the Cloudflare API, both authoritative servers, 1.1.1.1 and 8.8.8.8, DNSSEC-validated. Tested: Google Trust Services still issues to the pinned accounts; Let's Encrypt (staging directory) refuses `llm.`, `staging-llm.` and `*.kubetee.ai` ("CAA record ... prevents issuance"). |
| Independent verifier | `kubetee-attestation-verifier` from commit `77bb4b52c4c2595ed9c2191e4e4d31c2a07184b2` (PR #11) requires `tls-key-custody` whenever `--tls-leaf` is given; `--allow-kbs-tls-key` reports the key UNPROVEN instead and only applies to historical static-layout evidence. Earlier builds needed `--require-guest-tls-key` (PR #10, `ca93ac1`, added the check). It has no caller-nonce input. The client skill merged on 2026-12-08 pins a later commit (`9f286f1`) that checks more ([What a verifier PASS consists of](#what-a-verifier-pass-consists-of)). |
| Live evidence | Per-replica attestation with the default verifier: production 3/3 `tls-key-custody` PASS and VERDICT PASS (runs in the 10:00Z hour and at 12:27Z); staging 3/3 (11:22Z, six attestations; 12:02Z after an in-place container restart; 12:27Z); again on `1.112.2-kubetee.8` at 13:58Z, 3/3 on each gateway. With the evidence fetched by `curl` and the leaf by a separate `openssl s_client` connection, 2 of 3 runs on `llm.kubetee.ai` failed `tls-key-custody`; a same-connection capture passed 6/6 on both gateways. These are dated observations, not continuous monitoring. |
| Renewal | By container restart. `GET /kubetee/tls-renewal` answers 503 once the certificate is due (between 2/3 and 7/9 of its lifetime, at a per-key offset), and the liveness probe asks it. Exercised twice on staging on 2026-12-07 by stopping one gateway container in place: the restarted container unsealed its KBS values, got a new key and GTS certificate, and passed `tls-key-custody`. The first production renewal is due about 2027-02-05 (every rollout restarts the replicas and moves it). |
| Retired on 2026-12-07 | The static (KBS-released) TLS layout. Its Let's Encrypt certificates were revoked: `staging-llm` `cbff5e11` (reason superseded, by the issuing account) and `llm` `e49027e3` (reason keyCompromise: revoked with its own key; Let's Encrypt records that reason for key-signed requests and blocklists the key). Two unused ones (`llm` `3f728244`, `staging-llm` `342fd4a3`) were revoked earlier the same day (cessationOfOperation). The KBS copies of the static pairs, the sealed bundles v1/v2 that carried them and a Kubernetes copy were deleted, so `--allow-kbs-tls-key` only applies to historical evidence. Also retired: the separate serving-key signature over `sha256(nonce)` (`tls_possession` block, `X-KubeTEE-TLS-*` headers; KubeTEE-AI/litellm PR #49 closed), because with the serving key bound into the quote it would prove nothing beyond your own handshake against the attested SPKI. |

**What this does not prove.**

- Non-possession holds per attesting session (the verifier compares the
  connection key with the quote-bound key), not name-wide. A client that
  checks only WebPKI also accepts other valid certificates for the name until
  they expire: Cloudflare's four `*.kubetee.ai` wildcards (issued by Google
  Trust Services under Cloudflare's own account, valid to 2027-01-31; no longer
  served and unable to renew since Universal SSL is off; only Cloudflare
  Support can revoke them), and revoked certificates if the client ignores
  revocation.
- The independent verifier does not prove freshness for you. It checks that
  the v2 statement's nonce equals the envelope's own `nonce` field and that
  `report_data` binds that statement, but it does not know the nonce you sent;
  compare it yourself (the `kubetee-skills` helper does this with
  `--expected-nonce`).
- Trustee (KBS, AS, RVPS) runs outside a TEE and is administered by the
  operator: the operator can read every KBS resource, including the gateways'
  ACME account keys, and can change the release policy. The CAA account pin
  therefore limits issuance to an account whose key the operator can read; it
  does not limit issuance to attested guests. Attesting clients reject any
  certificate whose key is not quote-bound.
- Whoever controls the DNS zone (the operator) can change CAA and obtain a
  certificate from another CA or account. This cannot be prevented, only
  detected through Certificate Transparency; attesting clients reject such a
  certificate. CT monitoring of the gateway names is not yet automated; it is
  planned together with running Trustee in a TEE.
- The KBS releases the gateway's secrets by InitData role with an affirming
  launch measurement; it does not pin each guest's exact InitData digest
  (`HOST_DATA`). That pin is planned once the KBS itself runs confidentially.
- Backend (SGLang) serving keys remain KBS-released; this delivery covers the
  gateway only.

**Availability.** Renewal is a container restart, so a few connections that
arrive while the old container stops can fail: 1–2 failed handshakes per
restart were observed on staging. A readiness change that drains the container
first is proposed, not deployed.
