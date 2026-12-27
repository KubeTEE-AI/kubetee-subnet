# Running workloads in a TEE

This page is for miners and for people who build workloads. The hardware is in
[GPU node requirements](./GPU-NODE-REQUIREMENTS.md), and the steps are in
[Miner onboarding](./MINER-ONBOARDING.md).

A confidential workload runs in a virtual machine of its own. The processor
encrypts the memory of that machine, and signs a statement about what was
started in it.

## Rules for miner clusters

- Only external miners are onboarded and scored. The subnet owner runs the
  control plane and no miner.
- Confidential computing stays on, and debugging of the guest stays off. A node
  without them is not production capacity and is not scored.
- Never delete a confidential pod with `--force --grace-period=0`. Its virtual
  machine can stay behind and keep all GPUs of the server.
- After a restart of a GPU server, keep the node cordoned until the confidential
  runtime is ready.

## Runtime classes

KubeTEE installs the runtime, [Kata Containers](https://katacontainers.io), on
the clusters.

| `runtimeClassName` | TEE | Used for |
|---|---|---|
| `kata-qemu-nvidia-gpu-tdx-runtime-rs` | Intel TDX and NVIDIA Confidential Computing | GPU workloads on miner clusters |
| `kata-qemu-tdx-runtime-rs` | Intel TDX | Workloads without a GPU on miner clusters |
| `kata-qemu-snp-runtime-rs` | AMD SEV-SNP | The public gateway, on the cluster of the subnet owner |

## Secrets and images

A workload gets its secrets from
[Trustee](https://github.com/confidential-containers/trustee), after the
processor has signed evidence for its virtual machine. Secrets are never in Git,
in Helm values or in an image.

That a workload received its secrets does not prove which software it runs. Only
its evidence does, compared with the signed list. For the gateway, read
[Check KubeTEE yourself](https://kubetee.ai/docs/evidence/).

## Supply-chain CI

The image of the public gateway is built in GitHub Actions from the branch
`kubetee-prod` of [`KubeTEE-AI/litellm`](https://github.com/KubeTEE-AI/litellm)
and runs by its digest. The build signs the image with cosign, attaches SLSA
provenance, and scans it for known high and critical vulnerabilities that have a
fix. A release runs on staging first. Before it is published in the signed list,
its signature and provenance are checked.

For the other components, these checks are a
[design reference](./NEMO-AND-SUBNETS-INTEGRATIONS.md#6-stage-0--supply-chain-security-gate),
not an automatic step.
