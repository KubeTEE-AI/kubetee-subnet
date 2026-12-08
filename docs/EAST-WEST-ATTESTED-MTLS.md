# Attested mTLS between the KubeTEE gateway and model backends

**Current deployment (2026-12-08):** an **AMD SEV-SNP** LiteLLM gateway on the
Subnet-Owner-controlled `kubetee` cluster, calling **Intel TDX + NVIDIA-CC**
model guests on external-miner clusters and the Skills Hub scanner, a
separate SNP guest (§2A; staging and production since 2026-12-08). The gateway uses
`kata-qemu-snp-runtime-rs`; the GPU backends use
`kata-qemu-nvidia-gpu-tdx-runtime-rs`. Both gateways (`llm.kubetee.ai`,
`staging-llm.kubetee.ai`) have run in ACME mode since 2026-12-07
(`1.112.2-kubetee.7`, then `1.112.2-kubetee.8` that day): the v2
per-boot key is also the TLS serving key, and a client checks that the leaf of
the connection that returned the evidence carries the quote-bound key
([CLIENT-FACING-ATTESTATION.md §7A](./CLIENT-FACING-ATTESTATION.md)).
The current release is whatever the signed
[`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json)
names (`provenance`, `release_measurements`); a verifier's PASS line names the
matched `image_ref`. Statements below about SNP v17 (primary
`1.110.2-kubetee.22` provenance, three measured `.22`/`.24` release tuples) are
the 2026-12-03 read-back. PR #430 consumer work is incomplete.

This document describes the serving topology and its evidence boundaries.
The public request contract is
[ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md); its endpoint guide is
[CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md).

---

## 1. Serving topology

```text
Caller
  │ HTTPS, llm.kubetee.ai
  │ Cloudflare DNS-only; Gateway API TLS passthrough
  ▼
Traefik listener :8443
  │ no payload decryption
  ▼
LiteLLM :4000 inside SNP Kata guest
  │ fresh v2 binding; TLS key = quote-bound per-boot key (since 2026-12-07)
  │ (client checks the leaf of the connection that returned the evidence)
  │ mTLS using gateway leaf + east-west CA
  ▼
Remote public mTLS endpoint inside backend Kata CVM
  │ verified gateway client identity
  │
  ├─► Granian frontend (new standard): strict mTLS + HTTP/2
  │   terminated by the measured SGLang process on :8443;
  │   separate loopback health listener on :8000
  │
  └─► HAProxy :8443 (legacy frontend, migrating): mTLS terminated
      by in-CVM HAProxy → SGLang on 127.0.0.1:8000
```

The application payloads are decrypted by LiteLLM inside its measured
guest, not by Cloudflare or the Traefik listener. They are encrypted again
on the backend mTLS hop and terminate in the same confidential VM as the
inference engine.

| Hop | Current implementation | Evidence contract |
|---|---|---|
| Client → gateway | SNP gateway replicas (three on image `1.112.2-kubetee.8` on 2026-12-07; the current release is named in the signed `tee-measurements.json`; SNP v17's `.22`/`.24` release tuples describe the 2026-12-03 generation); Traefik passes TLS to LiteLLM. | Fresh AMD SNP report with v2 keyset-bound context/required quote-bound `key_possession`. Since 2026-12-07 the quote-bound key is the TLS serving key, so `key_possession`, the client's nonce comparison and its check of the leaf on the evidence connection close the session leg; an ordinary handshake alone does not. |
| Gateway → backend | Trustee-gated mTLS to the backend's public DNS hostname. The measured inference process (Granian frontend) or an in-CVM HAProxy (legacy frontend) presents the server identity and checks the gateway client certificate. | Backend platform appraisal occurs at boot before its identity is released. For these TDX guests Trustee compares no measurement (a genuine quote, TCB `UpToDate` and debug off suffice) and no InitData. The historical 2026-11-27 `.8` behavior supplied cached-epoch evidence ordinarily and a fresh CPU+8-GPU composite only on explicit caller-nonce request (§6); independent raw GPU verification remains separate. |
| Gateway → Skills Hub scanner | East-west TLS 1.3 from the gateway, with its client certificate, to a separate AMD SEV-SNP Kata guest (§2A). | The scanner guest has its own measured InitData and KBS grants. The gateway attestation does not cover it. |

The SNP gateway and TDX backend measurements are independent. Neither type
of report proves the other hop; an independent verifier must use the right
native evidence for each platform.

## 2. Current backend routes

| Public model family | Backend placement | Gateway URL |
|---|---|---|
| `moonshotai/kimi-k3.1-pro` | External-miner TDX B300-CC guest (Granian frontend) | `https://kimi-k3-1-pro39.eu-lu-luxembourg-133.inference.kubetee.ai:443/v1` |
| `xiaomi/mimo-v2.6-pro` | External-miner TDX B300-CC guest (Granian frontend) | `https://mimo-v2-6-pro.eu-lu-luxembourg-133.inference.kubetee.ai/v1` |
| `xiaomi/mimo-v2.6-pro` (second row) | External-miner TDX B200-CC guest (Granian frontend) | `https://mimo-v2-6-pro.na-us-dallas-132.inference.kubetee.ai/v1` |

The backend hostname, certificate SAN, serving certificate and appraised
workload identity must agree. A public hostname resolving successfully or
returning HTTP 200 does not itself prove confidential-compute custody.

Each backend uses its measured CDH fetch configuration and a role-specific
server leaf. The gateway uses its approved outbound identity; it does not
ask an operator or a miner-local certificate authority to accept arbitrary
non-confidential workloads.

## 2A. Skills Hub scanner (east-west peer)

The gateway calls the Skills Hub scanner (`skill-scanner`, NVIDIA
SkillSpector 2.13.9 on 2026-12-08). It performs a static scan only.
It runs in its own AMD SEV-SNP Kata guest with its own measured InitData and
KBS grants, and the gateway reaches it over east-west TLS 1.3 with the
gateway's client certificate. It has run in staging and production since
2026-12-08.

The gateway attestation does not cover the scanner guest. A gateway PASS says
nothing about the scanner's measurement or keys; the scanner guest is a
separate boundary.

## 3. Trustee and key release

CoCo Trustee v0.23.0 appraises platform evidence and releases resources via
CDH only after its configured policy and role/path checks allow them.
KBS exposes the HTTPS endpoint `https://kbs.kubetee.ai`. Its public surface
does not expose the administrative API; protected administration and
Trustee storage are explicitly trusted. Trustee itself runs outside a TEE,
and its EAR signing key is a Kubernetes Secret.

What the KBS compares differs by TEE. For SNP guests it compares the launch
measurement and TCB to RVPS references (the `snp_*` references lapse
2027-11-19/20 unless re-registered); for TDX guests it compares no
measurement (a genuine quote, TCB `UpToDate` and debug off suffice). On
neither TEE does it compare InitData or a machine identity.

The gateway, each backend and the scanner identify themselves through native
guest attestation and measured InitData. The role that selects their
resources is declared by the launcher in InitData; the KBS does not check it
against a reference. Each side obtains only the resources required for its
role, such as:

```text
Gateway:   default/eastwest-ca/ca.pem
           default/eastwest-litellm/{tls.crt,tls.key}
           its environment's ACME account key (inside its sealed bundle)
Backends:  default/eastwest-ca/ca.pem
           default/eastwest-nim-<approved-backend>/{tls.crt,tls.key}
           default/hf-token/token
Scanner:   its own scoped grants (§2A)
```

Until 2026-12-07 the gateway also received a static public TLS pair,
`default/litellm-confidential/{tls.crt,tls.key}`. Since then it generates its
public TLS key in the guest (§4); the KBS copies of the static pairs, the
sealed bundles v1/v2 that carried them and a Kubernetes copy were deleted.

The public CA certificate can be verified independently. Private-key and
protected-resource content must never be printed, logged or committed.

Trustee and KBS follow standard upstream confidential-containers behavior.
The workload validates its own measured InitData and scoped resource paths
rather than relying on default-allow key delivery or legacy SEV
compatibility. AMD gateway guests use SEV-SNP; legacy SEV/SEV-ES is not an
acceptable substitute. SNP reports are verified on the VCEK path; VLEK is not
supported.

## 4. Key custody in the deployed pods

| Identity | Delivery and storage | Scope of the boundary |
|---|---|---|
| `llm.kubetee.ai` TLS certificate/key | **Generated in guest memory at each container start** (ACME mode since 2026-12-07; `staging-llm.kubetee.ai` likewise). The guest's CSR carries the key; Google Trust Services certifies it over ACME dns-persist-01, so the guest holds no DNS credential; for issuance it uses its environment's ACME account key from its sealed KBS bundle, which the startup deletes after loading it. | The key is the quote-bound per-boot key, so a client checks its custody per connection, and it is never KBS-released. Until 2026-12-07 the measured bootstrap instead read a static pair, `default/litellm-confidential/{tls.crt,tls.key}`, over CDH loopback into Memory `emptyDir` `/etc/tls`; that pair could be reused across starts. Non-possession holds per attesting session, not name-wide ([CLIENT-FACING-ATTESTATION.md §7A](./CLIENT-FACING-ATTESTATION.md)). |
| Gateway mTLS client identity | The image-local `kubetee_bootstrap` retrieves the CA and client certificate before normal LiteLLM startup into container-local `/run/kubetee-eastwest`, failing closed if unavailable. Production does not declare a shared host-visible volume for this directory. | The key is confined to container guest storage after attested release. There is no claim that it must have been generated inside this particular VM. |
| Backend mTLS server identity | A measured init container fetches its resources through in-guest CDH into `/certs` on `emptyDir: {}`. On the Granian frontend the measured SGLang process reads that material and terminates mTLS directly; on the legacy frontend an in-CVM HAProxy container reads the same `/certs` and fronts loopback SGLang. | This is disk-backed storage **inside the CVM**, not Memory tmpfs and not a direct mount of an ordinary K8s TLS Secret. |
| Offline measurement-signing key | Kept outside the gateway; its Ed25519 public key is separately published at [`kubetee.ai/.well-known/tee-measurements-signing-key-2026.json`](https://kubetee.ai/.well-known/tee-measurements-signing-key-2026.json). | Its private counterpart is not delivered to a serving pod. This is independent of the registry-signature, SNP-report-signature and TLS-possession operations. |

On 2026-12-03 SNP v17 signed primary `.22` provenance and three measured `.22`/`.24` release tuples. Verification selects the exact matching entry of the signed `release_measurements` allowlist for each report rather than assuming one image for every replica ([ATTESTATION-SPEC-v2.md, release admission](./ATTESTATION-SPEC-v2.md#release-admission-release_measurements)). The earlier three-replica captures were independently verified at their recorded times; they are historical evidence, not a current all-replica or full-contract acceptance/read-back PASS. What a current client PASS consists of is in [CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md#what-a-verifier-pass-consists-of); its custody result covers only the connection checked.
The measured agent policy denies `ExecProcessRequest`. This strengthens
custody by rejecting ordinary `kubectl exec` access; it does not prove every
possible kernel or privileged management read path is absent. Trustee's
key-release escrow and privileged administration also remain explicit trust
boundaries rather than a zero-operator-trust mechanism.

## 5. How the two workloads consume their keys

### Public gateway

The current release's callback and bootstrap code is baked into the measured
image, not injected from an unmeasured ConfigMap. It obtains the gateway's
client identity before handing execution to normal LiteLLM startup.

```text
LiteLLM configured east-west ssl_verify CA
  → scoped measured sitecustomize.py SSLContext hook
  → /run/kubetee-eastwest/ca.pem matches exactly
  → load /run/kubetee-eastwest/{tls.crt,tls.key}
  → LiteLLM backend HTTPS request carries the client certificate
```

The context hook is explicitly keyed to the east-west CA so the gateway
client identity is not attached to public HTTPS upstreams. Failure to load
an approved east-west identity fails startup rather than reverting to an
unauthenticated backend path.

### Model backend

On the Granian frontend (the 2026-11-23 standard, now the **only** frontend in
deployed backends — MiMo on Dallas and Luxembourg and the K3.1-Pro B300 cells),
the measured SGLang process itself binds `:8443` and enforces strict
client-certificate mTLS with HTTP/2 — no transport proxy sits in the trust path,
and the mTLS TLS state and serving key live in the same measured process as the
inference engine. Kubelet probes use a separate loopback-only HTTP listener
(`/health`, `/health_generate` only; all other routes return 404) so probe
traffic never traverses the mTLS surface.

On the legacy HAProxy frontend (one HAProxy container + SGLang in one CVM — now
retained only in the not-yet-migrated K3.1 cell, `0/0` today), HAProxy binds
`:8443` and performs certificate verification before allowing inference
requests, fronting loopback SGLang on `127.0.0.1:8000`. Its health-check
exception is limited to probe paths; other API traffic requires a verified
client identity.

Both frontends keep the serving image's native protocol behind the same
measured mTLS boundary. The server certificate is built inside the guest from
CDH-delivered material and is not read from a host filesystem mount.

## 6. Client-visible evidence

A `GET /v1/attestation?nonce=<64hex>` request returns a complete gateway
bundle; `X-KubeTEE-Nonce` adds inline evidence to a chat response.

Gateway evidence includes:

- native CoCo SNP report and certificate chain;
- exact current `kubetee.attestation.v2` statement and keyset, including
  `phase6_key_attestation`, context
  `llm.kubetee.ai/tls-possession/` + the independently recomputed
  `sha256:<64 lowercase hex>` JCS keyset digest, and quote-bound
  `key_possession` over `report_data`;
- launch and InitData reference values in the `release_measurements` entries
  of the independently signed SNP `/2` publication (not the backend registry);
- since 2026-12-07, no separate TLS nonce signature: the quote-bound key is the
  TLS serving key, so the client compares the envelope's `nonce` with its own
  and checks that the leaf of the connection that returned the evidence
  carries the quote-bound key (the earlier serving-key nonce signature is
  retired);
- optional boot Trustee appraisal. Absence does not imply producer EAR
  unavailability; a present EAR in a claimed complete full bundle requires
  pinned-policy appraisal or rejection. PR #430 does not claim EAR appraisal.
  On 2026-12-08 the public gateway envelope carried no EAR token.

On 2026-12-08 the public gateway envelope also carried no TDX backend relay:
its top-level `quote` and `cc_eventlog` were null. A gateway PASS does not
cover backend GPU guests, model weights, a given prompt or completion, the
scanner guest or Trustee.

Backend headers report `X-KubeTEE-Backend-Attested` as one of three **evidence
boundary** labels: `boot-time (Trustee EAR; east-west mTLS)` (freshness gap /
degraded), `hardware-evidence (shared epoch cache)` (the default cached epoch
path), or `hardware-evidence (fresh cpu+gpu, nonce-bound)` (a fresh mint on
`X-KubeTEE-Nonce`). The label is the **evidence boundary**, not an assertion
that model-output bytes are signed. Fresh SNP evidence proves the live
client-to-gateway hop; backend evidence establishes a separate, different
evidence chain.

The historically observed per-backend fresh-evidence result (Phase 4b + release
`.8`, captured 2026-11-27, not a current release assertion) was: on
`X-KubeTEE-Nonce: <64-hex>`, the routed backend minted a **fresh composite** —
one CPU TDX quote (caller nonce bound in `report_data`) plus 8× GPU SPDM
`GET_MEASUREMENTS` NVAT frames (each echoing the nonce) — surfacing a compact
`gpu` summary + `evidence_digest` in the relayed envelope and the full 8-GPU
set on the backend's own east-west-mTLS evidence service. The mint is
rate-limited to 1 per minute per API key with a self-documenting `429` beyond.
`X-KubeTEE-Proof` (unlimited) attaches the routed pod's cached evidence plus a
gateway signature binding it to the response. Its backend linkage explicitly
trusts this gateway and the east-west mTLS hop; the hardware does **not** sign
model-output bytes and the signature does not independently prove the backend
generated them. Ordinary completions ride the shared cached epoch (one hardware
quote per ≤5 min per replica). A measurement mismatch trips the circuit breaker
(fail-closed, sticky: new verified routing is blocked client-side while KubeTEE
alerts operators and never auto-kills a serving pod).

`signing_keys: []` is intentional in this deployment. The public
measurement-signing key is obtained independently from the registry's
`key_url`.

## 7. Current verification and remaining gaps

At the 2026-12-03 read-back the SNP v17 primary `.22` source was
`KubeTEE-AI/litellm@ab5e9056b76471d9ad9839879f28112389495951`,
produced by GitHub Actions [run `46728933559`](https://github.com/KubeTEE-AI/litellm/actions/runs/46728933559),
with image
`ghcr.io/kubetee-ai/litellm-database:1.110.2-kubetee.22@sha256:2229f0f967c3a09789bc3e31dfa04b36285f3390e79d5629d6c36bb598b224e4`.
The current source commit, build run and image are named in the signed
document's `provenance`.

The signed v17 publication identified the unchanged launch measurement,
then-current primary InitData `HOST_DATA` derivation, measured `.22`/`.24`
release tuples, images, firmware and kernel. Earlier three-replica native AMD capture
results remain historical, not a current TLS-proof or appraisal completion
claim.
Independent SNP consumer work (AMD SEV-SNP appraisal of the current
`kubetee.attestation.v2` binding) is under review in
[SayGM/gm-miner PR #430](https://github.com/taostat/gm-miner/pull/430) (its
predecessor #419 was closed unmerged and superseded); that pull request is not
a claim of an already-merged worker migration, a TLS-possession consumer, EAR
appraisal, or a backend/GPU verifier.

Acceptance still requires native client verification rather than only a
chat 200; there is no per-request hardware verification. The verifier does
not check VCEK revocation or
`family_id`/`image_id`/`guest_svn`/`platform_info`; it compares the reported,
committed, launch and current TCB with the signed minimum. The
live gateway v2 key closes its dedicated gateway slices: the
evidence key and, since 2026-12-07, the TLS serving key (every production and
staging replica, 3/3 each, passed the independent verifier's `tls-key-custody`
check that day). Per-boot generation of the backend **TLS serving
identities** and evidence keys, and byte-reproducible builds, remain open;
none of these is complete zero-operator trust, and the gateway's TLS
non-possession holds per attesting session, not name-wide
([CLIENT-FACING-ATTESTATION.md §7A](./CLIENT-FACING-ATTESTATION.md)). The
Phase 4b + release `.8`
GPU result is retained as a dated 2026-11-27 observation, with independent raw
SPDM/NVAT verification a separate gate. There is no exclusive physical-instance
guarantee and no deployed TDX PIID publication/pin. Signed SNP metadata (v17
on 2026-12-03) **contained three active AMD `CHIP_ID`s with `revoked: []`** for
the gateway. The client verifier checks that allowlist as
`snp-machine-identity`; that is distinct from PR #430 consumer enforcement. The standalone matcher's revocation-first/active-second path is
`registry.rs:722-744`. Co-located relay and vendor custody remain boundaries;
public backend v3 lacks strict per-record TDX `machine_identity` and
`machine_custody`, so no successful strict live TDX identity read-back is
claimed.

**Backend registry anti-rollback (Phase 6 §3.2) remains at chained v3.** This
is not the SNP `/2` document (v17 at the 2026-12-03 read-back), which has no
chain. The backend registry is
version 3 (transition hash `d1af6b46…`) chained from v2 (`095e5996…`), and the
gateway matcher and reference verifier have transition-chain plus monotonic
floor enforcement for returning clients (see
[ATTESTATION-SPEC-v2.md §5](./ATTESTATION-SPEC-v2.md) "Registry anti-rollback");
there is no pending first-chained-v1 publish. The narrow general rule — *a
returning verifier never accepts material older than the newest it has already
trusted* — is the same one this doc recommends for the east-west mesh-CA
rotation in §3. On first contact, a supplied chain and a new local floor do not
prove globally newest revocation state or complete history; that remains OPEN
pending a separately reviewed witness, with no epoch or witness format invented.
A separate chained mesh-CA history for per-boot identities remains future work;
the backend registry floor does not deliver it.
Reproducible-build equivalence is published source-commit → CI-run →
image-digest provenance today; bit-for-bit reproducibility is not claimed.
