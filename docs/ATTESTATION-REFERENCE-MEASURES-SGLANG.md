# Attestation reference measures — SGLang serving backend (`nim-terminator`)

This document is the **values record** for the TDX launch measures and
container provenance of KubeTEE's east-west model backends — the guests
that the measured AMD SEV-SNP LiteLLM gateway calls over strict mTLS (the
"backend hop" of [EAST-WEST-ATTESTED-MTLS.md](./EAST-WEST-ATTESTED-MTLS.md)).
Protocol, framing and binding are specified in
[ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md); the client procedure is
[CLIENT-FACING-ATTESTATION.md](./CLIENT-FACING-ATTESTATION.md). Status:
aligned with backend registry revision 5 on 2026-12-15; inventory, images and
InitData digests updated to revision 7 on 2026-12-19.

**Not every backend is SGLang.** The file name and title say SGLang because
the first measured backends were SGLang guests. Of the six active records of
revision 7, Kimi K3.1 Pro (`subject: "sglang-strict-mtls-backend"`) and
DeepSeek V4.1 Flash 1214 (`subject: "sglang-backend"`) run SGLang. REAX-1.4 and
REAX-1.5 run the REAX engine image (`subject: "reax-engine-backend"`), and
MiniMax H3-Image and H3 video run one vLLM-Omni image (`subject:
"vllm-omni-backend"`). All six share the role
`nim-terminator`, the runtime class, the `/kubetee/evidence` route and the
register scheme below, so this record covers them. Statements about the
SGLang process itself (Granian, the SGLang fork, the keyed watermark) apply to
the Kimi backend only.

**Where these values are consumed: the signed registry (live allowlist).** The
registers below are published as **records** in the single signed
[`tee-measurements-registry.json`](https://kubetee.ai/.well-known/tee-measurements-registry.json)
(schema `kubetee.tee-measurements-registry/1`). A verifier — and the gateway's
circuit breaker — accepts live evidence iff its registers match **any active
record** for the same `tee` (`policy.match: "any-active-record"`); there is no
per-model / per-image pin. Records are retained **current + previous generation
per chain** (a chain = model + role + tee; a generation = one immutable
`image_ref`): both stay active so **both** verify during and after a rollout,
and a record leaves the allowlist only when a third newer generation lands in
its chain (or it is hard-expired / `status: "deprecated"` / `"revoked"` /
`"retired"`). Since revision 5 a retired record stays in the document with
`status: "retired"` and a `retired: {on, reason}` note; it never matches.
Measurements change only at a rollout — there is no time-based re-capture and no
fixed validity window. `valid_until` is optional, reserved for manual
hard-expiry (for example throwaway canaries). Rotation is a re-capture + re-add
(or `--prune` to drop the old one).

**Per-backend MRCONFIGID sets in the gateway (since 2026-12-10).** The
gateway's measured configuration also maps each backend host to the
MRCONFIGIDs that backend may report (`KUBETEE_BACKEND_ACCEPTED_MRCONFIGIDS`,
visible in the gateway InitData published under
[`tee-gateway-configs`](https://kubetee.ai/.well-known/tee-gateway-configs.json)).
The gateway compares a backend's MRCONFIGID with that backend's own set,
separately from the registry match: a value listed for another backend does
not count. When the value is accepted, the response names it in
`X-KubeTEE-Backend-Mrconfigid` and `X-KubeTEE-Backend-Mrconfigid-Accepted`.

**Client checks of this registry (2026-12-15).** The public gateway envelope
(`GET /v1/attestation`) carries no TDX backend relay, so on it the client
verifier reports `SKIP registry-match`
([what a verifier PASS consists of](./CLIENT-FACING-ATTESTATION.md#what-a-verifier-pass-consists-of)).
Backend evidence reaches a client inline, on a request that carries
`X-KubeTEE-Nonce` or `X-KubeTEE-Proof` (§3.1). The standalone
[verifier](https://github.com/KubeTEE-AI/kubetee-attestation-verifier) (`main`
at `ae5fdbc`, 2026-12-18) has a `verify-backend` command for the evidence a
request with `X-KubeTEE-Nonce` returns in `X-KubeTEE-Backend-Evidence`: it
checks the TDX quote against Intel collateral, the evidence binding to the
caller's nonce and this registry. It reports the GPU block as present and does
not verify it; a run that leaves a property unproven exits with code 3. The client skill `kubetee-attestation-verification`
0.4.0 checks the SNP gateway only. The gateway attestation does not cover
these backend GPU guests or their model weights.

**The `nim-terminator` role is TEE-generic.** The role names the SGLang/NIM
backend regardless of hardware. The deployed NIM backends run on Intel TDX
nodes, so the records below are the `tee: "tdx"` family and their filenames
carry `.tdx.`. An AMD SEV-SNP NIM deployment publishes a separate `tee: "snp"`
sibling record with `evidence.snp` populated and `quote`/`event_log`/`tdx` null —
the same `role`, a different TEE. Do not treat the TDX registers below as
intrinsic to the role.

---

## 1. Record inventory and provenance

As of 2026-12-19 the published backend registry is **revision 7** (issued
2026-12-16T11:24:44Z, chained to revision 6). It holds ten signed records,
each one a measured launch: six `active`, four `retired`. Read the live
registry for its current revision. None has a `valid_until` member: no
record-level expiry is set. The registry's `model` field is the model's own
name; the gateway serves it with the suffix `-tee`.

| Record id | Model | Status | Captured | MRCONFIGID | Observed on |
|---|---|---|---|---|---|
| `kimi-k3.1-pro-mtls-evidence-freshgpu-3117f580-20261127-initdata-ed5d68f2` | `moonshotai/kimi-k3.1-pro` | active | 2026-12-08T17:00:16Z; both pods again 2026-12-10 | `ed5d68f2…5399` | lu-b300-39 and lu-b300-40 |
| `deepseek-v4.1-flash-1214-mtls-evidence-freshgpu-3117f580-20261127-initdata-27ce8887` | `deepseek/deepseek-v4.1-flash-1214` | active | 2026-12-15T06:38:45Z | `27ce8887…44ad` | tx-b200-16 |
| `reax-1.5-reax15-1d32244f3d7e-r49347764497-1-initdata-89e45709` | `decisionmodels/reax-1.5` | active | 2026-12-16T11:14:10Z | `89e45709…fa0d` | tx-b200-16 |
| `reax-1.4-reax14-e032d409053a-r48508093542-1-initdata-9d3de4f4` | `decisionmodels/reax-1.4` (no longer served on the gateway) | active | 2026-12-10T17:57:24Z | `9d3de4f4…965b` | tx-b200-16 |
| `minimax-h3-image-vllm-omni-v0.34.0-kubetee-14d4fb9b76a5-202612100740-initdata-0ea758e8` | `minimaxai/minimax-h3-image` | active | 2026-12-10T17:57:47Z | `0ea758e8…f972` | tx-b200-16 |
| `minimax-h3-vllm-omni-v0.34.0-kubetee-14d4fb9b76a5-202612100740-initdata-46cd3059` | `minimaxai/minimax-h3` (video) | active | 2026-12-10T18:01:12Z | `46cd3059…816a` | tx-b200-16 |
| `kimi-k3.1-pro-kimi-k31-granian-mtls-45497390909-b8f8015d` | `moonshotai/kimi-k3.1-pro` | retired 2026-12-10 | 2026-11-25T01:28:17Z | `0484a58e…6e0b` | lu-b300-39 |
| `mimo-v2.6-pro-mtls-evidence-3117f580-20261125-d12bfac` | `xiaomi/mimo-v2.6-pro` | retired 2026-12-10 | 2026-11-25T17:41:08Z | `0484a58e…6e0b` | tx-b200-16 |
| `mimo-v2.6-pro-mtls-evidence-3117f580-20261125-lub30040` | `xiaomi/mimo-v2.6-pro` | retired 2026-12-10 | 2026-11-26T10:28:53Z | `0484a58e…6e0b` | lu-b300-40 |
| `mimo-v2.6-pro-mtls-evidence-freshgpu-3117f580-20261127-initdata-e76d27ac` | `xiaomi/mimo-v2.6-pro` | retired 2026-12-10 | 2026-12-08T17:08:55Z | `e76d27ac…e63e` (derived, never observed) | tx-b200-16 |

A new measured launch configuration is one more record; a pod whose six
registers equal an active record's needs none (the two Kimi pods match one
record). The verifier needs no change.

An `active` row means **eligible under the signed matching policy**, not that
its pod is currently online. History of the backend set: revision 3 (issued
2026-11-28) held the three records captured 2026-11-25/26; revision 4 (issued
2026-12-10T00:09:45Z) added the Kimi `ed5d68f2` and MiMo `e76d27ac` records;
revision 5 added REAX-1.4, H3-Image and H3 video and retired the old Kimi
record and all MiMo records (MiMo V2.6 Pro was retired on 2026-12-10);
revisions 6 and 7 added the DeepSeek V4.1 Flash 1214 and REAX-1.5 records.
REAX-1.5 replaced REAX-1.4 on the gateway; REAX models answer decision
requests on `/v1/systemone` and `/v1/decisions`, not chat.

**Observed later rollout; not a new measurement publication (2026-11-27,
history).** The
MiMo pods on tx-b200-16 and lu-b300-40 and the Kimi-K3.1-Pro pod named
`kimi-k3-1-pro39-sglang-b300-cc-0` on lu-b300-39 were observed with the later
**freshgpu** image (`mtls-evidence-freshgpu-3117f580-20261126`, provenance
below) and the fresh CPU+8-GPU collector path configured/enabled. That later
configured image and observed deployment are distinct from the original
quote-minting captures. Launch-register equality across an application-only
image roll does not verify that later image, its model/application identity,
or a new deployment generation. No 20261126 records were appended to public v3;
do not infer otherwise from unchanged launch registers.

The SGLang serving engine is built from **KubeTEE's SGLang fork
[`KubeTEE-AI/sglang`](https://github.com/KubeTEE-AI/sglang)** (public fork of
[`sgl-project/sglang`](https://github.com/sgl-project/sglang)), in GitHub
Actions on GitHub-hosted runners only, and consumed `@sha256:` digest-pinned.
The strict-mTLS transport and evidence route are fork source code inside the
OCI image. Their exact commit, CI run and image digest provide **source/build
provenance**, not hardware measurement by MRTD, MRCONFIGID or RTMR0–3. Image
provenance/admission is therefore a separate requirement.

| Capture/build observation | Image | Fork source | CI run |
|---|---|---|---|
| Kimi original quote-minting capture (lu-b300-39) | `ghcr.io/kubetee-ai/sglang:kimi-k31-granian-mtls-45497390909-b8f8015d@sha256:68cb8790dd1a959831f9bb10403c6f68142ddf9b5963722d3aa2b5b3f1cf59cb` | `kubetee/kimi-k31-granian-mtls-day0` @ [`b8f8015d3291`](https://github.com/KubeTEE-AI/sglang/commit/b8f8015d329182a8d973aacc71e3d7ca371a5e22) | [`45497390909`](https://github.com/KubeTEE-AI/sglang/actions/runs/45497390909) |
| MiMo original quote-minting captures (tx-b200-16, lu-b300-40) | `ghcr.io/kubetee-ai/sglang:mtls-evidence-3117f580-20261125@sha256:982c8c10f59c5e8fb724a9cc5d67e8f777c5fde36704d79a5e0dba5f727a9590` | `kubetee-overlay` @ [`d12bfac85c87`](https://github.com/KubeTEE-AI/sglang/commit/d12bfac85c87076fd80983751d4f10f5dcb5c377) | [`45639037187`](https://github.com/KubeTEE-AI/sglang/actions/runs/45639037187) |
| Later **freshgpu** observed deployment (2026-11-27 on the three pods above) | `ghcr.io/kubetee-ai/sglang:mtls-evidence-freshgpu-3117f580-20261126@sha256:b1b9b705cc7db51e20c9405b3c3c5e6a8e97f6d48dbf4596ff5541777c44148e` | `kubetee-overlay` @ [`b25fafc964cd`](https://github.com/KubeTEE-AI/sglang/commit/b25fafc964cda56ff7d8cf32f59a38f003a95abc) | [`45882334220`](https://github.com/KubeTEE-AI/sglang/actions/runs/45882334220) |

The rows above are history: their records are retired. The images of the
active records, as the signed records name them:

| Active record | Image |
|---|---|
| Kimi K3.1 Pro (`…initdata-ed5d68f2`) | `ghcr.io/kubetee-ai/sglang:mtls-evidence-freshgpu-initdata-3117f580-20261127@sha256:d0fe5c4296261a9293cdb3c66bf3845087dd7d8eb9f02927d0f77629925edd0f` |
| DeepSeek V4.1 Flash 1214 (same image as Kimi) | `ghcr.io/kubetee-ai/sglang:mtls-evidence-freshgpu-initdata-3117f580-20261127@sha256:d0fe5c4296261a9293cdb3c66bf3845087dd7d8eb9f02927d0f77629925edd0f` |
| REAX-1.5 | `ghcr.io/kubetee-ai/reax-engine:reax15-1d32244f3d7e-r49347764497-1@sha256:c01576438fa25e237aa6e51440477d7bf4214a5be0b90a375c4947010a2a1a7c` |
| REAX-1.4 | `ghcr.io/kubetee-ai/reax-engine:reax14-e032d409053a-r48508093542-1@sha256:1d53073ab2c8d4954da25bc321bcd335da8e7061030088b8aee44c1881c6a7b6` |
| MiniMax H3-Image and H3 video (one image) | `ghcr.io/kubetee-ai/vllm-omni:v0.34.0-kubetee-14d4fb9b76a5-202612100740@sha256:36de68e4fcb28e40d4ba3cbd995f81c4144381e587070b5322460910998b0184` |

These records carry no source-commit or CI-run field, so this document gives
none for them.

RuntimeClass is `kata-qemu-nvidia-gpu-tdx-runtime-rs` for every record. Launch registers measure
firmware + kernel + initrd + cmdline and **not** application code. Per-record or
later-build provenance is carried by exact source commit, immutable image digest
and CI links above. Those inputs support inspection of the release, not an
independently reproduced byte-identical image digest.

Keep four evidence layers separate: (1) collector code being enabled/configured;
(2) GPU SPDM frame capture and CPU nonce binding being observed on a particular
mint; (3) raw reports and certificate chains being retained on the authorized
backend evidence service; and (4) independent SPDM/NVAT signature, certificate,
nonce and measurement appraisal of those retained bytes. Enabling the collector
does not prove that every backend has fully verified CPU+GPU evidence.

---

## 2. Measured launch inputs (TDX / NVIDIA-CC)

These are the inputs a verifier pins. Trustee's KBS does not pin them: for TDX
guests it compares no measurement and no InitData (see
[§4](#4-what-is-proven-and-what-is-not)).

### 2.1 InitData → MRCONFIGID / `host_data`

The guest's InitData is the gzip+base64 blob in the Kata annotation
`io.katacontainers.config.hypervisor.cc_init_data`. Per
[ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) §2, Kata 4.x computes
**SHA-384(uncompressed InitData TOML)**; the first 32 bytes are the SNP
`host_data`, and the full 48-byte digest is the TDX **MRCONFIGID**.

Since 2026-12-10 each backend has its own InitData (role `image-gen`, KBS
endpoint `https://kbs.kubetee.ai`, algorithm `sha384`). Each active record
carries the InitData SHA-384, and that value is the MRCONFIGID observed in the
backend's quote (`mrconfigid_observed: true`). The InitData text of these
records is not published (`initdata.text`), so a client compares MRCONFIGID
with the signed record; it cannot recompute it:

| Active record | InitData SHA-384 (= MRCONFIGID) |
|---|---|
| Kimi K3.1 Pro (both pods) | `ed5d68f2999a99e0df9a1537c756feab06bd6ba613e771668d6bc6f88f5c963354979cee3acd0616c8d7540a58cc5399` |
| DeepSeek V4.1 Flash 1214 | `27ce8887fb45efd799550d46c0b4aa52df859b00f90db7786fd3c3feced1baf7308ddc11e5a84825e6341f22941444ad` |
| REAX-1.5 | `89e4570912b769dfdb9a8e11109cdf5412bf31dd6ad57199097800965bd15883e1b5ef27f7c18bd59bfdbe102e54fa0d` |
| REAX-1.4 | `9d3de4f4db7b0da53e15959f850712582f284504dcb5c3f6be81b1505a36ab5aa84d98614d4ae475892238478799965b` |
| MiniMax H3-Image | `0ea758e8a14e4be5b192fea02f1d29629863e58e92dffee22566a3994a8821cb78bface1dda3e07ebc097024b105f972` |
| MiniMax H3 video | `46cd305957baf63e8718ff9041701add46cc96054278137b3a262a805761fb7daa37b4fc53a983ba74f9b8ba0135816a` |

History: until 2026-12-10 the backend records shared one InitData (role
`image-gen`, committing `policy.rego`, `aa.toml`, `cdh.toml` at algorithm
`sha384`, KBS endpoint `https://kbs.kubetee.ai`). Its records are retired in
revision 5:

- **InitData SHA-384 (= MRCONFIGID):**
  `0484a58e5927efd31bf871c74bcc9f1768f4335bb92340176989b3c5b320f9341d772b9e3e9c4fe4d824613cc19e6e0b`
- **`host_data` prefix-32 (SNP sibling field):**
  `0484a58e5927efd31bf871c74bcc9f1768f4335bb92340176989b3c5b320f934`

Recomputed from the annotation and confirmed byte-for-byte equal to the booted
guests' quotes.

**Delivery with full evidence bundles (2026-11-29):** the exact uncompressed
TOML is also sent as `evidence.vm_config.initdata_toml` in the gateway SNP and
backend TDX bundles. An independent verifier must recompute its SHA-384 and
require equality with TDX `MRCONFIGID` (48 bytes) or SNP `host_data` (the 32-byte
prefix). Thus the former "hash present, document absent" gap is addressed for
these **full-bundle** forms. Compact inline envelopes omit `vm_config` and do
not establish this configuration check; fetch a full bundle instead. The
backend envelope that the gateway relays to a client is a compact inline form
without `vm_config`. The standalone verifier's `deployment-config` check
(`main` at `ae5fdbc`) recomputes SHA-384(`initdata_toml`) and requires it to
bind SNP `host_data` and any TDX MRCONFIGID present; it needs the full bundle.
This exact
InitData document is not a NEAR-style full compose, per-image/launch-argument
pin, weights commitment, or attestation of the gateway's application logging
configuration; those remain separate claims, as §4 makes explicit.

**Gateway request binding is separate from launch `host_data`.** A local
recheck of the gateway SNP capture dated 2026-11-29 reproduced the exact
[v2 `REPORT_DATA` derivation](./ATTESTATION-SPEC-v2.md#34-current-binding--kubeteeattestationv2-quote-bound-per-boot-key):
`SHA-384(tag ‖ framed(pkix) ‖ framed(nonce) ‖ framed(context)) ‖ 16 zero bytes`
matched the hardware report's full 64-byte `REPORT_DATA`. The 64-lowercase-hex
caller nonce is **hex-decoded to 32 bytes before framing**; it is not a
64-byte ASCII nonce or a bare `SHA-384(nonce)` construction. The request nonce,
envelope nonce and canonical statement nonce agreed, and the JCS keyset digest
agreed with `bindings.keyset_digest`. This construction check does not replace
AMD certificate/report authentication, key-possession verification, the TLS
session check, or backend GPU evidence checks; complete the full procedure in
[§3.4 of the normative spec](./ATTESTATION-SPEC-v2.md#34-current-binding--kubeteeattestationv2-quote-bound-per-boot-key).
This dated derivation capture is not current full-contract acceptance: the
current context must be `llm.kubetee.ai/tls-possession/` plus the independently
recomputed `sha256:<64 lowercase hex>` JCS keyset digest, and TLS possession
additionally needs the client's own nonce comparison and its check that the
leaf of the evidence connection carries the quote-bound key (delivered for the
gateway 2026-12-07; the separate serving-key nonce proof was retired that
day). An arbitrary or prefix-only context, or quote-bound `key_possession`
without those checks, does not close it.

### 2.2 Measured agent policy

The `policy.rego` inside InitData is **measured** — changing it changes
MRCONFIGID, so enabling a denied capability is a measurement change a
registry-matching verifier would reject (KBS would not; see §4). On the
retired records (MRCONFIGID `0484a58e…`) the posture denied `ExecProcessRequest`
and `WriteStreamRequest` (the host could not exec into the guest or write to a
process's stdin) while allowing the standard container-lifecycle and read
surface. Since 2026-12-10 every active backend runs its own default-deny
policy: it names every request type of the Kata 4.4.0 agent, denies among
others `ExecProcessRequest`, `WriteStreamRequest`, `SetPolicyRequest` and
`UpdateContainerRequest`, and admits only the pause container and the
containers listed in its policy data, each matched on, among other fields,
its image reference (`tag@sha256`, the same digest as the signed record),
its full argument list and its full environment. The policy names the image
reference; this record does not claim that the guest verifies the image layers
against it. The pod's secrets arrive as one sealed
bundle that the Kata agent unseals at container creation (§4). Inspect the
actual `policy.rego` in the measured InitData carried by a full evidence bundle
and verify its digest, rather than relying on a prose restatement or a
log-suppression label; for the active records the InitData text is not
published (§2.1).

### 2.3 Guest composition

| Input | Value |
|---|---|
| RuntimeClass | `kata-qemu-nvidia-gpu-tdx-runtime-rs` |
| Kata | **`4.4.0`** (upstream `f9cbda4d235b345340bf461e4aaba8c89e841d8d`, kata-deploy chart `4.4.0+kubetee.1`) |
| Shim | `/opt/kata/runtime-rs/bin/containerd-shim-kata-v2`, sha256 `82cd97b52ac89b6a73871d5ca68b61f840c5d84e030f28b72dc03f9baab9a73a` (overlay `v4.4.0-fix11649-t15t16-vsocktimeout`) |
| Firmware (OVMF) | `/opt/kata/share/ovmf/OVMF.inteltdx.fd`, **`edk2-stable202608`** (in-tree lazy-accept) — fd sha256 **`2a2dc2710b0cfafc813310c7e98c67b72b919b8e1572d52a4c79466a2e499226`** |
| NVIDIA guest driver | `615.71.09` (`kata-containers/versions.yaml` `nvidia.driver`) |

---

## 3. TDX launch registers (captured from booted quotes)

Active records of revision 5, each register read from a verified, nonce-bound
quote of 2026-12-10 (§3.1):

| Register | Kimi K3.1 Pro (lu-b300-39 and lu-b300-40) | REAX-1.4 (tx-b200-16) | H3-Image and H3 video (tx-b200-16) | Extended by |
|---|---|---|---|---|
| **MRTD** | `382d7bb61e152a5cc6eb22922a4dc9d33025211e24ec199fe38d6233c39cd86bf633e3c4f6e62393cf7ce6da91069ca0` | *(identical)* | *(identical)* | TDX module (initial TD: OVMF + kernel + initrd + cmdline) |
| **MRCONFIGID** | `ed5d68f2…5399` | `9d3de4f4…965b` | `0ea758e8…f972` (H3-Image), `46cd3059…816a` (H3 video) | from `cc_init_data` (= §2.1 InitData SHA-384, full values there) |
| **RTMR0** | `14f01287aefb3ac196451163aa8cf68cc1635083b24eb317256288815a5b48bbe7cdf2e2395ebf0474b3e528d2004014` | `d1954605ebe87863936274dd101dce1c8fa33a24b7cc55c4fc81e1ed79315be1b14d7df8dbe9ca165b98bd176e8644bb` | `2cb333583c7c29557099bea11d59ff23bc74c67b7d96c25980469c78f89bffd4adeea510ee4851771128f39c8efe240b` | firmware / CCEL — **not a constant of the role** (below) |
| **RTMR1** | `97fa8ac275f656b876de7c68709608bfe6ace60b58a3b8fb6e990c15bd8711ce8807ed86956f39b62afb9a9daee80227` | *(identical)* | *(identical)* | kernel cmdline (incl. `agent.guest_components_rest_api=all`) |
| **RTMR2** | `77903a48ffcc66809d3f01a9853186ac08bc0081d06e4d05a0e0307450188e08d9f21b9c77e6747df0a90e65d7e3bff9` | *(identical)* | *(identical)* | initrd / OS |
| **RTMR3** | `0000…0000` (zero) | *(identical)* | *(identical)* | unused (zero) |
| **MROWNER / MROWNERCONFIG** | `0000…0000` (both zero) | *(identical)* | *(identical)* | unset (as expected) |

Retired records (history): MRTD and RTMR1-3 as above; MRCONFIGID
`0484a58e…6e0b` (old Kimi record, both 2026-11-25/26 MiMo records) or
`e76d27ac…e63e` (MiMo `freshgpu` record); RTMR0 `14f01287…2004014` (Kimi,
lu-b300-39), `e5f1d7d291f34258fec25a5ba409a9b3a7a17d7057756fa556b22fad5e8d76d47f50be3d294d210e85039bacc57b1e19`
(MiMo, tx-b200-16) and
`f448be9c9b0a239e72852dc0711f87593a961823318ece53123693e555c08ee4fdd5908d9f12dafbc251f0b4ef19ef0b`
(MiMo, lu-b300-40).

**Register behavior across records:**

- `MRTD`, `RTMR1`, `RTMR2`, `RTMR3` are a function of the guest's
  **launch config** (OVMF `edk2-stable202608` + kernel `6.18.62-211-nvidia-gpu`
  + initrd + cmdline), **not** the in-guest container image. They are
  byte-identical across every record above, active and retired, across the
  SGLang, REAX and vLLM-Omni images — and stay identical across canary image
  rolls that change only application code. `MRCONFIGID` is the SHA-384 of the
  backend's InitData (§2.1): one value per backend since 2026-12-10.
- `RTMR0` (firmware / CCEL) is **not a constant of the role**. In revision 5 it
  is equal for the two Kimi pods on two nodes, and it differs between REAX-1.4
  and the H3 pods on the same node; H3-Image and H3 video, which run the same
  image, have equal values. This is why the registry
  matches **any active record** rather than one pinned register set — and why
  a new launch configuration needs one new record.

Capture procedure (per release): (a) MRCONFIGID from the InitData digest as in
§2.1; (b) `MRTD` + `RTMR0-3` from a booted guest's hardware quote via the
`/kubetee/evidence` route (or the gateway relay), cross-checked by CCEL replay;
(c) OVMF/shim sha256 per node from the host. Each measure-changing release goes
through the publication lifecycle in
[ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md) §5.

### 3.1 Capture method and cross-checks

The registers are captured **from the live guest, with no pod disruption and no
`ExecProcess`**, via the in-guest evidence surface (CoCo's
`GET 127.0.0.1:8006/aa/evidence`, relayed by our `/kubetee/evidence` route,
enabled by the guest kernel parameter `agent.guest_components_rest_api=all`).
`GET https://<backend-host>:8443/kubetee/evidence?role=nim-terminator&nonce=<64-hex>`
over strict mTLS with the gateway east-west identity returns the
`kubetee.attestation.v1` envelope (epoch statement, Ed25519 `tee-pubkey`,
monotonic counter, `quote`, `cc_eventlog`); `MRTD`, `MRCONFIGID` and `RTMR0-3`
are read from the quote's TDINFO. When the direct listener is unavailable, the
same envelope is obtained through the gateway relay
(`X-KubeTEE-Backend-Evidence`).

**Cross-checks (passed on the Kimi and tx-b200-16 MiMo captures):**

- **Report-data binding** — the quote's 64-byte `report_data` equals
  `SHA-256(epoch statement) ‖ 32 zero bytes` on the cached epoch form,
  recomputed independently: **match**. On the **fresh composite** form
  (`?nonce=`), it is `SHA-256(nonce statement) ‖ <nonce bytes>` instead
  (verified live 2026-11-27, MiMo lu-b300-40).
- **CCEL replay** — the CC event log replayed with the TDX rule
  `RTMR[i] = SHA-384(RTMR[i] ‖ digest)` (records 1–4 → RTMR0–3) reproduces
  **all four** quote RTMRs exactly. MRTD is TDX-module-measured and is not in
  the event log.
- **MRCONFIGID live-confirm** — equals the recomputed InitData SHA-384 (§2.1).

The lu-b300-40 MiMo capture was cross-checked by register identity against its
tx-b200-16 twin (MRTD/MRCONFIGID/RTMR1-3 byte-exact) plus the MRCONFIGID
binding.

**Revision 5 captures (2026-12-10).** Every register of the active records
was read from a live quote taken through a public gateway (H3 video through
the staging gateway), with a normal client request carrying a fresh
`X-KubeTEE-Nonce`; no backend pod was
contacted. Each quote was a fresh-nonce mint (`kubetee.tdx-evidence/1`), with
the nonce in `report_data` and a GPU summary echoing it (8 Blackwell GPUs on
each Kimi pod, 1 on each Dallas backend). Each capture verified against
Intel's collateral with **34 PASS, 3 INFO, 0 FAIL**: PCK chain to the Intel SGX
Root CA, CRLs, QE identity, TCB info, quote signature, `report_data` binding
to the nonce, keyset digest, CCEL replay of RTMR0-3, and MRCONFIGID equal to
the SHA-384 of the backend's InitData; TDX TCB, QE and TDX module status
`UpToDate`. The two Kimi pods were told apart by the platform instance ID in
each quote's PCK certificate. Captures, collateral and results are published in
[`kubetee-website/captures/registry-v5/`](https://github.com/KubeTEE-AI/kubetee-website/tree/main/captures/registry-v5).
The GPU reports themselves were not verified there.

**Archived compact v1 envelope scope (retired record).** The retained raw file
`captures/kimi-k3-1-pro-tdx-20261125T012817Z.evidence.json` carries
`pod: "kimi-k3-1-pro39-sglang-b300-cc-0"`, `issued_at:
2026-11-25T01:26:30Z` and `valid_until: 2026-11-25T01:31:30Z`, with no
`vm_config`, GPU block or EAR. Its intentionally expired five-minute epoch is
not a defect; it is also not a full-bundle configuration/EAR or raw-GPU
verification artifact. Some surrounding working-capture prose uses
`kimi-k3-1-pro-sglang-b300-cc-0` (without `pro39`) as a host/capture label.
These values are reconciled as historical labels, **not** silently rewritten:
the raw envelope's `pro39` `pod` bytes remain authoritative for that archived
envelope, and no later identity is inferred by renaming either one.

---

## 4. What is proven, and what is not

Proven / in the measured surface:

- The TLS key is built **in-guest** from attested CDH delivery — no Kubernetes
  Secret, no host mount, no unmeasured proxy in the trust path. Since
  2026-12-10 it arrives in the pod's sealed bundle, which the Kata agent
  unseals through the in-guest CDH, and is written to guest memory. TLS
  terminates inside the measured serving process on `:8443` (Granian strict
  mTLS in SGLang for Kimi; the engine's own TLS listener, client certificate
  required, for REAX-1.4 and the vLLM-Omni H3 backends). KBS
  releases that key without comparing the registers in §3 or the InitData, so
  the delivery is not bound to these values (see "KBS appraisal" below).
- Key possession is provable: the backend signs the caller's nonce with the TLS
  key.
- Exec into the guest is **measured-denied** (`ExecProcessRequest := false`),
  and stopping the pod destroys the VM and its decrypted memory.
- Transport source/provenance of the SGLang backend is separately
  identifiable: the code was built from our public fork at an exact commit by
  a public, SHA-pinned workflow.
  This does not place application transport bytes in the TDX launch registers.

**Historical bounded result (release `.8`, Phase 4b, 2026-11-27; not a current
release label):** an explicit `X-KubeTEE-Nonce` mint produced a CPU quote and
8× GPU SPDM frames bound to that caller nonce, rate-limited to 1/min/key;
ordinary completions used the cached epoch. The relayed public envelope carried
the compact `gpu` summary + `evidence_digest`, while the complete raw GPU set
was retained on the backend's east-west-mTLS evidence service. Capture of those
frames and retention of their bytes do not establish independent SPDM/NVAT
verification on every backend, an every-request mint, or summary-only proof.

**Dated result of 2026-12-10 (revision 5 captures).** For each active backend
an explicit `X-KubeTEE-Nonce` request through a public gateway returned a
fresh CPU quote bound to that nonce and a GPU summary echoing it (8 GPUs on
each Kimi pod, 1 on each Dallas backend) with the `evidence_digest` of the full
GPU set. The CPU quotes were verified independently (§3.1); the GPU reports
were not. The same limits apply: no independent SPDM/NVAT verification, no
every-request mint.

Not claimed:

- **KBS appraisal against these values.** Trustee v0.23.0 compares TDX guests
  to no measurement (a genuine quote, TCB UpToDate and debug off suffice), and
  on neither TEE compares InitData or a machine identity; the role that selects
  secrets is declared by the launcher in InitData. Trustee itself runs outside
  a TEE, and its EAR signing key is a Kubernetes Secret.
- **Complete coverage by the standalone verifier.** At `main` `ae5fdbc` it
  verifies a relayed TDX backend quote against Intel collateral (PCK chain,
  CRLs, QE identity, TCB info, quote signature, TCB status `UpToDate` by
  default, DEBUG refused), the evidence binding (statement hash and nonce in
  `report_data`, keyset digest, replay of the event-log digests to RTMR0-3,
  relayed registers equal to the quote's) and the registry match, and it
  matches a PIID when a record carries `machine_identity` (no record of
  revision 7 does, so every TDX match is `UNPINNED`). It does not verify the
  GPU block or event-log payloads (only their digests are replayed), and it is
  tested on captured backend envelopes, not end to end against a live gateway
  relay. Producer/gm-side event-log replay described above is a separate
  required gate from standalone Intel/PCK verification.
- **Public delivery of the complete raw GPU reports.** The compact summary and
  `evidence_digest` are public; the full GPU reports and certificate chains are
  on the authorized east-west evidence service. Independent partner extraction
  and verification of the full raw set remains a separate acceptance gate.
- **Byte-identical reproducible digest** from a third party's own build.
  Transitive dependency resolution at build time (only one requirements file is
  fully hash-locked) and build-timestamp normalization (`SOURCE_DATE_EPOCH` /
  layer-tar normalization) block bit-reproducibility. Independent **rebuild +
  verify** is available (public source, digest-pinned bases, SHA-pinned
  workflow). We state bit-reproducibility only once a third-party rebuild
  actually matches.
- Freshness is **the cached epoch on an `X-KubeTEE-Proof` request versus an
  explicitly requested fresh nonce mint (`X-KubeTEE-Nonce`)**; a request with
  neither header gets no backend evidence, and no stronger every-request
  freshness is asserted.
- A bit-for-bit independent recomputation of `MRTD` from firmware inputs — it is
  captured from the hardware quote and cross-checked via the CCEL replay + the
  report-data binding, but no Intel TDX `tdx-measure`-equivalent recompute has
  run (that tool has no TDX MRTD mode).
- **Model identity.** MRTD and RTMR1-3 are shared across models, and no
  weights digest is a measured launch input. Since 2026-12-10 each backend has
  its own InitData, so MRCONFIGID tells the backends' launch configurations
  apart, and its measured policy names the image by `tag@sha256` and the
  argument list (§2.2); it does not commit the weights, and the image pin is
  what the policy names, not an in-guest verification of the image layers.
  On the retired records the InitData
  was shared across models and the measured agent policy set
  `default CreateContainerRequest := true` (no image or argument pin).
  A record's `Model` column is a signed registry statement, not a measurement.
- **Output marking.** The SGLang keyed text watermark is present in the fork
  source at `b25fafc964cd` but is not enabled on any backend. Design,
  prerequisites and limits:
  [ATTESTATION-PHASE6-TRUST-BOOTSTRAP.md §3.6](./ATTESTATION-PHASE6-TRUST-BOOTSTRAP.md).

---

## 5. The CoRIM twin and RVPS ingestion preparation

Alongside the signed JSON records, KubeTEE published a detached-signed **CoRIM**
(Concise Reference Integrity Manifest, IETF RATS) until 2026-12-15, and prepares
material suitable
for a Verifier's **RVPS** (Trustee Reference Value Provider Service). Prepared
ingestion material or a detached signature is **not live RVPS registration** and
is not stock-policy appraisal. The multi-record signed JSON registry remains
the matching authority.

- **CoRIM (CBOR):** `/.well-known/tee-reference-values.cbor` (withdrawn)
- **Detached signature:** `/.well-known/tee-reference-values.cbor.sig` (Ed25519,
  same `key_id` as the JSON records; withdrawn)
- **Digest:** `/.well-known/tee-reference-values.cbor.sha256` (withdrawn)
- **Human twin + derived URIs:** `/.well-known/tee-reference-values.json`
  (schema `kubetee.tee-reference-values/1`; withdrawn)

These four artifacts were withdrawn from the website on 2026-12-15: they
carried the registers of a record that registry revision 5 marks `retired`, and
nothing consumed them (not the gateway, the verifier or the client skill). No
CoRIM is published today; the signed multi-record registry
`tee-measurements-registry.json` is the source of backend measurements. The
publisher script can still produce a CoRIM on a manual TDX canary run. The SNP
gateway document, schema `kubetee.tee-measurements/2`, changes version with
every release; at v17 (when this section was written) it published three
active gateway `CHIP_ID`s, `revoked: []` and separate vendor-custody metadata,
with no chain and no `not_after`; this signed publication is separate from
exclusive custody and consumer enforcement. Gateway releases are admitted by
its signed `release_measurements` allowlist, not by this TDX registry
([release admission](./ATTESTATION-SPEC-v2.md#release-admission-release_measurements)).
On 2026-12-19 the SNP gateway document is at version 170 and lists three
active gateway `CHIP_ID`s and `revoked: []`. The backend registry (revision 7
on 2026-12-19) is its own `/1` multi-record artifact with a valid chain. The manifest/generation-pointer reader and staged replacement
behavior in `scripts/publish-tee-measurements.py` remain implementation + tests
for the CoRIM publication path. Safe **multi-record CoRIM set** publication
(`kubetee-subnet/scripts/build-tee-reference-values-corim.py`,
schema `kubetee.tee-reference-values-set/1`) and its RVPS ingest **preparation**
(`kubetee-subnet/tests/test_reference_values_ingest.py` — detached-signature
verification before any message exists, sidecar digests, registry-revision
binding, active-record coverage) are likewise implementation + tests: prepared
`RegisterReferenceValue` messages only — **no live RVPS registration has been
performed or is claimed**. Consumers must not infer live registration,
stock-policy appraisal, or one atomically visible generation from detached
signatures or independent HTTP object reads.

**Scope: one retired Kimi-K3.1-Pro record only.** The withdrawn detached CoRIM
carried the
historical `kimi-k3.1-pro` register set (its signed model class is `kubetee` /
`sglang-kimi-k3-1-pro`): MRCONFIGID `0484a58e…`, the register set of the Kimi
record that registry revision 5 retired on 2026-12-10. It was never reissued
and was withdrawn on 2026-12-15; the active
records exist only in the JSON matching registry. No resulting live RVPS
reference state or appraisal is claimed for any backend. A future custom-policy ingestion would need its own authorization,
registration and exact-state read-back.

The CoRIM is canonical CBOR (RFC 8949), CoRIM tag **501** wrapping one CoMID tag
**506** with a single compound reference-triple (all six registers must match
together — the RATS "compound reference value" model,
[trustee#350](https://github.com/confidential-containers/trustee/issues/350)).
Digests are SHA-384 (`alg = 7`). The build is byte-reproducible:
`kubetee-subnet/scripts/build-tee-reference-values-corim.py`.

### Reference-value URIs (RVPS)

Trustee's CoRIM extractor (`rvps/src/extractors/corim/`, v0.23.0) maps each
reference value to a URI `class.vendor / class.model / mkey / digests`. The model
class identifies the signed model label (`vendor = kubetee`,
`model = sglang-kimi-k3-1-pro`), not a hardware-measured model/image identity;
it carries no deployment or node suffix. Prepared extraction yields:

| URI | Register | Value (SHA-384) |
|---|---|---|
| `kubetee/sglang-kimi-k3-1-pro/mr_td/digests` | `MRTD` | `382d7bb6…1069ca0` |
| `kubetee/sglang-kimi-k3-1-pro/rtmr_0/digests` | `RTMR0` | `14f01287…2004014` |
| `kubetee/sglang-kimi-k3-1-pro/rtmr_1/digests` | `RTMR1` | `97fa8ac2…e80227` |
| `kubetee/sglang-kimi-k3-1-pro/rtmr_2/digests` | `RTMR2` | `77903a48…e3bff9` |
| `kubetee/sglang-kimi-k3-1-pro/rtmr_3/digests` | `RTMR3` | `00000000…00000000` |
| `kubetee/sglang-kimi-k3-1-pro/mr_config_id/digests` | `MRCONFIGID` | `0484a58e…19e6e0b` |

(Full values are in the retired JSON record; truncated here for width.)

**These prepared URIs are namespaced on purpose.** No live registration is
claimed. In addition, the stock `default_cpu` attestation policy queries **bare**
ids (`mr_td`, `rtmr_1`, `rtmr_2`, `xfam`, …), so even a future ingestion of only
these namespaced URIs would not produce stock-policy appraisal. Only a reviewed
policy that explicitly queries the namespaced URIs could appraise against them.
An illustrative KubeTEE policy would opt in like this:

```rego
package policy

import rego.v1

# Appraise the TDX launch registers against the KubeTEE reference state
# registered in RVPS (kubetee/sglang-kimi-k3-1-pro/.../digests). Each
# query_reference_value("<uri>") returns the list of approved hex digests, so a
# quote register is affirmed when it is a member of that list.
executables := 3 if {
	input.tdx
	input.tdx.quote.body.mr_td in query_reference_value("kubetee/sglang-kimi-k3-1-pro/mr_td/digests")
	input.tdx.quote.body.rtmr_1 in query_reference_value("kubetee/sglang-kimi-k3-1-pro/rtmr_1/digests")
	input.tdx.quote.body.rtmr_2 in query_reference_value("kubetee/sglang-kimi-k3-1-pro/rtmr_2/digests")
}

hardware := 2 if {
	input.tdx
	input.tdx.quote.body.mr_config_id in query_reference_value("kubetee/sglang-kimi-k3-1-pro/mr_config_id/digests")
}
```

Compare the quote's `report_data` / `mr_config_id` against the record's
`initdata.sha384` for the InitData binding, exactly as in the JSON twin.

The CoRIM's detached signature is a **publication integrity artifact** (same
offline key as the JSON records); verify it offline before ingesting if you want
supply-chain assurance. Trustee v0.23.0's RVPS CoRIM extractor does not verify
CoRIM signatures itself.

The byte-reproducible generator is
[`scripts/build-tee-reference-values-corim.py`](../scripts/build-tee-reference-values-corim.py).
Its prepared-message conformance is covered by
[`tests/test_reference_values_ingest.py`](../tests/test_reference_values_ingest.py),
including detached-signature verification, canonical records, registry-revision
binding and RVPS message preparation. Those APIs and tests alone do **not**
establish a live registration. A consumer performing a live
`RegisterReferenceValue` operation still needs explicit authorization, the
registry signature/floor checks, and read-back of the exact registered values.

---

## 6. Publication gate and signing key

A generated-but-unsigned record is a **draft**, not evidence — a successful
hardware appraisal does not establish the claim you are publishing. The
multi-record backend registry is the **matching authority**; publication into
it requires capture/cross-checks (§3.1) and an independently verified offline
Ed25519 signature (RFC 8785 JCS over the document with `signature` removed)
against the published verification key
([`tee-measurements-signing-key-2026.json`](https://kubetee.ai/.well-known/tee-measurements-signing-key-2026.json)).
Detached CoRIM publication and prepared RVPS ingestion do not replace that
matching authority or imply live registration.

The public [`tee-measurements.schema.json`](https://kubetee.ai/.well-known/tee-measurements.schema.json)
is the authoritative **SNP-only `/2`** schema. The local
[`tee-measurements-sglang.tdx.schema.json`](./tee-measurements-sglang.tdx.schema.json)
is the legacy, single-record **TDX `/1` projection** schema under a URN, with
its validation constraints preserved, not a successor or claimed new public URL. The working
[`tee-measurements-sglang.tdx.draft.json`](./tee-measurements-sglang.tdx.draft.json)
uses separate
[`tee-capture-provenance.schema.json`](./tee-capture-provenance.schema.json):
it is explicitly unsigned historical capture/provenance, not production
matching evidence. Its `UNSIGNED-BY-DESIGN (see _note)` marker and signed
publication metadata are preserved verbatim. The scoped schema does not assert
current deployment, application/model identity or raw GPU verification.

The verification key (public half) — mirrored here independently of the machine
record so a website-repo change cannot silently swap it. Verify the two agree
before trusting a record signature:

| Field | Value |
|---|---|
| `key_id` | `kubetee-measurements-2026-11-25` |
| algorithm | `Ed25519` (RFC 8785 JCS, without the `signature` member) |
| public `x` | `FekS2fBdTq91Xe6IIUoGWot_ig7uybpX9vhO5WN_1Wc` |
| SPKI (DER, base64url) | `MCowBQYDK2VwAyEAFekS2fBdTq91Xe6IIUoGWot_ig7uybpX9vhO5WN_1Wc` |
| SPKI SHA-256 | `sha256:046b732aa6bb0695a15c00af9d58d64661e5e27ec3d169851ea77dc0bbf6f530` |


**Public signature/read-back evidence (2026-12-15).** The backend registry was
fetched from its live HTTPS URL over TLS 1.3 with no redirects as **revision 5**,
with SHA-256 `6a72dfca94bee22c8965c8e62fccedcdc8f27e6042bebd80e4eea37ecff915b0`,
equal to the file on `kubetee-website` `main`. Its Ed25519 signature verified
against the pinned key above; its content hash and its transition hash
(`5cebce18…`, chained to revision 4's `45aec84e…`) recomputed equal; a copy with
one changed field was rejected. This is proof of the served publication, not a
fresh capture of any backend.

**Public signature/read-back evidence (2026-11-29, history).** The backend registry was
fetched from its live HTTPS URL over TLS 1.3 with no redirects as **v3**, with
SHA-256 `74cc3066ebfe0dab31368dcc69b825e81994fbee42355c5ad3585d8244b19055`.
The bytes match the protected artifact. Its Ed25519 signature and content /
transition hashes verified against the pinned key above. The separately served
SNP measurements and Kimi CoRIM/detached signature (withdrawn on 2026-12-15)
also verified against that
same key and published key fingerprint; modified registry and CoRIM inputs were
rejected. This is proof of the then-served reference publications, not a
fresh capture of the present GPU/CPU reports, a signed TDX PIID record, a general
CoRIM match, a new signed v4 or a third-party byte-identical rebuild. Website
publication-floor and multi-record-generation hardening remains local and must
complete its own final review before any authorized replacement.
