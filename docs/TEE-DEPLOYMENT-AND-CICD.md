# Deploying in a TEE — Challenge and debugging

A confidential pod is a virtual machine with an encrypted, attested memory boundary, not a namespaced process on the host. From Phase 1, workloads run on **external miner clusters** with CC on and guest debug off. **Only external miners are onboarded and scored.** The subnet owner runs the control plane and no miner. There is no staging promotion workflow.

## Runtime classes (Kata 4.4.0)

Kata is **4.4.0** (upstream `f9cbda4d235b345340bf461e4aaba8c89e841d8d`; `kata-deploy` Fleet bundle, vendored chart `4.4.0+kubetee.1`, `updateStrategy: RollingUpdate`, `maxUnavailable: 1`; deployed on external-miner clusters). KubeTEE uses **only** the runtime-rs classes — the Go shims (`kata-qemu-nvidia-gpu-tdx`, `kata-qemu-tdx`) are retired.

The following TDX classes are scoped to **external-miner** workloads:

| `runtimeClassName` | External-miner workload |
|--------------------|-------------------------|
| `kata-qemu-nvidia-gpu-tdx-runtime-rs` | GPU TEE (NIM / SGLang / Armada GPU jobs) |
| `kata-qemu-tdx-runtime-rs` | CPU-only TDX jobs (for example, a data-preparation worker) |

The separate Subnet-Owner public gateway runs the CPU-only AMD SNP class
`kata-qemu-snp-runtime-rs` in the owner `kubetee` cluster. It is **not** part of
external-miner Fleet, does not establish SNP GPU-miner delivery, and has its own
owner staging path. That staging path is distinct from the external-miner
no-promotion boundary: neither path promotes workloads into the other.

Keep CoCo `kata-as-coco-runtime` **disabled** — it duplicates these RuntimeClasses.

**Attestation stack.** Guests attest to [CoCo Trustee](https://github.com/confidential-containers/trustee)
v0.23.0 (KBS, AS, RVPS) through guest-components v0.23.1. AMD is SEV-SNP only:
legacy SEV and SEV-ES are rejected, reports are verified on the VCEK path, and
VLEK is not supported. The public gateway attestation covers the gateway guest
only. It does not cover backend GPU guests, model weights, a given prompt or
completion, the Skills Hub scanner guest (a separate SEV-SNP guest with its own
InitData and KBS grants), or Trustee. See
[Client-facing attestation](./CLIENT-FACING-ATTESTATION.md#what-this-does-not-prove).

TDX guests use **erofs + host-pull** (`IfNotPresent`). Nydus is installed only; do not select it for TDX shims. `#13482` (`WantedBy=rke2-server.service`) is in 4.1.0+ — do **not** restore `WantedBy=multi-user.target` or the retired `nydus-systemd-fix` drop-in.

**Still overlayed on 4.4.0:** shim `v4.4.0-fix11649-t15t16-vsocktimeout` (branch `kubetee-fix11649-t15t16-440`, [`KubeTEE-AI/kata-containers`](https://github.com/KubeTEE-AI/kata-containers) — fix15 for [#11649](https://github.com/kata-containers/kata-containers/issues/11649) plus T15/T16 missing-task `stop_vm` for [#13665](https://github.com/kata-containers/kata-containers/issues/13665)/[#13746](https://github.com/kata-containers/kata-containers/issues/13746); host shim sha256 `82cd97b52ac8…`, overlay image `ghcr.io/kubetee-ai/kata-deploy-shim-overlay:v4.4.0-fix11649-t15t16-vsocktimeout@sha256:a8699a87…`). **OVMF overlay retired:** stock Kata supplies lazy-accept `edk2-stable202608` through [#13717](https://github.com/kata-containers/kata-containers/pull/13717); [#13535](https://github.com/kata-containers/kata-containers/issues/13535) closed completed 2026-10-27. Other retired overlays: `kata-deploy-gpu-extension-overlay` (2026-08-24, `#13471` stock), `nydus-systemd-fix` (2026-08-24, `#13482` stock), `kata-deploy-base-overlay` (2026-09-15, NVRC v0.1.7 stock).

Never `kubectl delete --force --grace-period=0` a Kata/CC pod. After a CC GPU node reboot, **cordon** until `kata-deploy` has finished extracting and the shim overlay hash is applied — a pod that starts on the stock shim can leave a leftover VM holding all GPUs.

## The external-miner boundary

External miner clusters keep CC on and guest debug off; [CoCo Trustee](https://github.com/confidential-containers/trustee) (KBS) appraises those guests. For TDX guests the appraisal compares no measurement: a genuine quote, TCB `UpToDate` and debug off are enough. A CC-off node or a debug-enabled guest is not production capacity and is not scored.

## Supply-chain CI

The public gateway image is built in GitHub Actions from the `kubetee-prod` branch of KubeTEE's LiteLLM fork and deployed by immutable `tag@sha256` digest. Its build signs the image digest with cosign (Sigstore), attaches an SLSA provenance attestation, and scans the image with Trivy for fixable high and critical CVEs. A gateway release goes to staging first and is measured there; before a production release is published in the signed record, the release chain verifies that signature and provenance against the `kubetee-prod` build identity.

For the other components, ordinary supply-chain CI (SAST, image CVE, IaC, provenance) is a **design reference** (manual/advisory practice).

### Secrets and images

Workload secrets live in CoCo Trustee / KBS and are released only to an appraised guest (guest debug off). They must not appear in Git, Helm, or image layers. KBS compares SNP guests to RVPS launch-measurement and TCB references and TDX guests to no measurement. On neither TEE does KBS compare InitData or a machine identity: the role that selects secrets is declared by the launcher in InitData. Trustee itself runs outside a TEE and its EAR signing key is a Kubernetes Secret. The RVPS `snp_*` references lapse 2027-11-19/20 unless re-registered.

See the [README Phase 1 miner model](../README.md#phase-1-miner-model) and [Miner Onboarding](./MINER-ONBOARDING.md).
