# KubeTEE AI Factory — Decentralized Clusters (Kube) for SOTA AI Services in Trusted Execution Environment (TEE)

> Enterprise-grade confidential computing for **SOTA AI services** and **enhanced services for enterprises** on decentralized Kubernetes across Bittensor miner clusters

[![FIPS-140-3 Target](https://img.shields.io/badge/FIPS--140--3-Target-blue)](https://docs.rke2.io/security/fips_support)
[![FIPS-140-2](https://img.shields.io/badge/FIPS--140--2-Validated-green)](https://docs.rke2.io/security/fips_support)
[![Kata Containers](https://img.shields.io/badge/Kata%20Containers-TEE%20Runtime-blue)](https://katacontainers.io/)
[![Confidential Containers](https://img.shields.io/badge/Confidential%20Containers-CoCo-9b59b6)](https://github.com/confidential-containers/confidential-containers)
[![RKE2](https://img.shields.io/badge/RKE2-Kubernetes-3FDD43)](https://docs.rke2.io/)
[![Rancher](https://img.shields.io/badge/Rancher-Multi--Cluster-0075A8)](https://www.rancher.io/)
[![Armada](https://img.shields.io/badge/Armada-Multi--Cluster%20Scheduler-blue)](https://armadaproject.io/)
[![Confidential Computing](https://img.shields.io/badge/Confidential%20Computing-Enabled-brightgreen)](https://confidentialcomputing.io/)
[![Intel TDX](https://img.shields.io/badge/Intel%20TDX-Supported-lightgrey)](https://www.intel.com/content/www/us/en/developer/tools/tdx/overview.html)
[![Intel SGX](https://img.shields.io/badge/Intel%20SGX-Supported-blueviolet)](https://www.intel.com/content/www/us/en/architecture-and-technology/software-guard-extensions.html)
[![Trusted Execution Environment](https://img.shields.io/badge/Trusted%20Execution%20Environment-TEE-green)](https://en.wikipedia.org/wiki/Trusted_execution_environment)
[![NVIDIA](https://img.shields.io/badge/NVIDIA-GPU%20Optimized-green)](https://developer.nvidia.com/)
[![NVIDIA Inception](https://img.shields.io/badge/NVIDIA-Inception-76B900)](https://www.nvidia.com/startups/)
[![CCC Member](https://img.shields.io/badge/Confidential%20Computing%20Consortium-Member-blue)](https://confidentialcomputing.io/)
[![OpenInfra](https://img.shields.io/badge/OpenInfra%20Foundation-Kata%20Containers-DA1A32)](https://openinfra.org/)
[![X](https://img.shields.io/badge/X-@KubeTEEAI-black)](https://x.com/KubeTEEAI)

---

## About

**KubeTEE AI** is the **AI Factory** of the Bittensor network, on subnet 90 (SN90). It offers AI services through one gateway, `llm.kubetee.ai`, which runs in a Trusted Execution Environment (TEE): a protected part of a computer that the owner of the machine cannot read into. External miners bring GPU clusters on which confidential workloads run in TEEs, with [Kata Containers](https://katacontainers.io/) and [Confidential Containers (CoCo)](https://github.com/confidential-containers/confidential-containers).

This repository holds the validator of the subnet and the documents for miners, validators and people who check our evidence. The guides for users are at [kubetee.ai/docs](https://kubetee.ai/docs/).

KubeTEE AI is registered with the [**NVIDIA Inception Program**](https://www.nvidia.com/startups/) and is an active contributor to both the [**Kata Containers**](https://katacontainers.io/) and [**Confidential Containers (CoCo)**](https://github.com/confidential-containers/confidential-containers) ecosystems. It also leverages [**CNCF**](https://www.cncf.io/) projects for cloud-native infrastructure.

### About the Owner

Known as Pierre in the Bittensor community, I have mined since February 2024. I was the first to bring Confidential Computing nodes to Targon (Subnet 4), later helped Chutes (Subnet 64) onboard B200/B300 nodes, and most recently worked with the Lium (Subnet 51) team to deploy Confidential Computing on their stack. Beyond Bittensor, I was also the first to provide Confidential Computing to Telegram Cocoon and Phala Network.

Forty years in infrastructure architecture and deployment at scale. I started in 1986 installing Linux and Novell servers, and in 1992 built one of the first internet providers in Canada. I deployed internet distribution infrastructure in Morocco and have managed tech stacks at scale for cloud providers. One of my specialty is security, and I have done multiple security audits for Fortune 500 companies.

### Motivation

My expertise in Confidential Computing, Kubernetes, networking, and security at the kernel and hardware level can benefit the Bittensor ecosystem. Having run infrastructure for the compute subnets for more than two years — monitoring, upgrades, and improvements to each subnet tech stack including recently onboarding B200/B300 on Chutes and H200 on Lium — I want to offer a different tech stack that I believe the ecosystem can benefit from and build on: the most secure and efficient decentralized AI Factory stack available.

**Direct Engineering Collaboration**: I work directly with **Intel** and **NVIDIA** engineers throughout the development and testing of NVIDIA technology, especially Kata and CoCo Containers. This close collaboration ensures optimal integration of confidential computing features, early access to emerging technologies, and validation of the KubeTEE implementation against the most stringent security and performance standards.

I actively contribute to OpenInfra and CNCF projects — [Kata Containers](https://katacontainers.io/) and [Confidential Containers (CoCo)](https://github.com/confidential-containers/confidential-containers) provide the TEE foundation for Kubernetes orchestration.

### Confidential Computing Consortium Resources

As a member of the [Confidential Computing Consortium (CCC)](https://confidentialcomputing.io/), I recommend two references:

- **[Protecting Agentic AI Workloads with Confidential Computing](https://confidentialcomputing.io/2026/01/20/protecting-agentic-ai-workloads-with-confidential-computing/)** (January 2026) — Mike Bursell, CCC Executive Director, on why an agent running in infrastructure its owner does not control needs hardware-rooted isolation and remote attestation to get identity integrity and capability confidentiality. That is precisely the threat model KubeTEE's Intel TDX/SGX + NVIDIA CC architecture addresses.
- **[Gartner Top 10 Strategic Technology Trends for 2026](https://www.gartner.com/en/articles/top-technology-trends-2026)** — Gartner ranks **Confidential Computing #3**, alongside AI Supercomputing Platforms (#2), Multiagent Systems (#4), Preemptive Cybersecurity (#7), Digital Provenance (#8), and AI Security Platforms (#9). KubeTEE spans all three of Gartner's themes: The Architect (AI infrastructure), The Synthesist (orchestration), and The Vanguard (security and trust).

### Mission & Vision

**Mission**: To turn decentralized multi-cluster GPU nodes into a worldwide (and in-space) confidential AI factory — hosting **SOTA AI services** and **enhanced services for enterprises** in Trusted Execution Environments across Bittensor miner clusters, with the highest standards of security, compliance, and performance.

**What makes it different**:
- **You can check it**: the gateway proves with hardware evidence which release it runs, and the validator code is public
- **Security first**: confidential workloads run in virtual machines of their own, on [RKE2](https://docs.rke2.io/security/fips_support), which is built with FIPS-validated cryptographic libraries
- **Decentralized**: one hotkey per cluster, each cluster in one data center, run by external miners
- **Built on open source**: OpenInfra Foundation and CNCF projects. KubeTEE's own code is source-available

---

## Table of Contents

- [What runs today](#what-runs-today)
- [Use KubeTEE](#use-kubetee)
- [How it works](#how-it-works)
- [Tokenomics](#tokenomics--utility-token--depin-model)
- [Validator Scoring & Attestation](#validator-scoring--attestation)
- [For Miners (Infrastructure)](#for-miners-infrastructure)
- [Roadmap](#roadmap)
- [Documentation](#documentation)
- [License](#license)
- [Community & Support](#community--support)

---

## What runs today

| Area | Today | Planned |
|---|---|---|
| **Gateway** | `llm.kubetee.ai` runs in AMD SEV-SNP guests with debugging off. [Anyone can check it](https://kubetee.ai/docs/evidence/) | |
| **Models** | Chat, embeddings, decisions, images and video. Outside providers run them all, and each answer names its provider | Models on miner clusters |
| **Tools and skills** | [Web search, social media and chain data](https://kubetee.ai/docs/tools/) through one MCP address, and a [Skills Hub](https://kubetee.ai/docs/skills/) | More tools |
| **Payment** | Gamma, the prepaid service credit of Bittensor | Payments from Base |
| **Validator** | Live on Finney, sets weights once per epoch. The validator of the subnet owner runs in an AMD SEV-SNP guest; its evidence is not public yet | Public evidence of the validator |
| **Miner clusters** | Only external miners are onboarded and scored. The [dashboard](https://s3.hippius.com/kubetee-validator/index.html) shows who earns in the current epoch. At the moment no cluster is in service | Onboarding without our help |
| **Miner deposit** | Not collected | 10 TAO per node |
| **Batch jobs** | Not available | Fine-tuning, evaluation and pipelines on miner clusters, with [Armada](https://armadaproject.io/) |

A model name that ends in `-tee` means that the provider states that it runs the model in a TEE. KubeTEE does not describe those answers as verified.

---

## Use KubeTEE

| You want to | Read |
|---|---|
| Send a first request | [Quickstart](https://kubetee.ai/docs/quickstart/) |
| Get credit and keys | [Keys and credit](https://kubetee.ai/docs/keys/) |
| See the models and prices | [Models](https://kubetee.ai/docs/models/) |
| Connect your agent | [Onboarding skill](https://kubetee.ai/SKILL.md) and [Tools](https://kubetee.ai/docs/tools/) |
| Check that the gateway runs in a TEE | [Check KubeTEE yourself](https://kubetee.ai/docs/evidence/) |
| Write your own check | [Evidence reference](https://kubetee.ai/docs/evidence-reference/) and [Checking the gateway](./docs/CLIENT-FACING-ATTESTATION.md) |

The gateway speaks the OpenAI and the Anthropic formats, so most programs only need another base URL and key.

---

## How it works

```mermaid
flowchart TB
    You["Your program or agent"] -->|"encrypted connection"| Gateway["Gateway in a TEE<br/>llm.kubetee.ai"]
    Gateway --> Providers["Outside providers<br/>run the models today"]
    Gateway -.->|"planned"| Miners["Miner clusters<br/>workloads in TEEs"]
    Validator["Validator"] -->|"checks and prices the capacity"| Miners
    Validator -->|"weights, once per epoch"| Chain["Bittensor, SN90"]
```

**The gateway.** Your encrypted connection ends inside the gateway's protected virtual machine. It makes its own TLS key at each start, and the evidence of the processor covers that key. A [signed list](https://kubetee.ai/.well-known/tee-measurements.json) names the releases that may run ([release admission](./docs/ATTESTATION-SPEC-v2.md#release-admission-release_measurements)). The evidence covers the gateway only, not the provider that runs the model.

**Miner clusters.** Each external miner brings one or more RKE2 clusters, each with its own hotkey and in one data center. KubeTEE prepares and manages them with Rancher Fleet. Confidential workloads run there in virtual machines with encrypted memory ([Running workloads in a TEE](./docs/TEE-DEPLOYMENT-AND-CICD.md)).

**The subnet owner** runs the gateway, the control plane and a validator, and no miner ([what the owner pays for](./docs/TOKENOMICS.md#what-the-subnet-owner-pays-for)). The control plane is not in a TEE today.

**Upstream work.** We report the problems that we find to the projects that we build on, for example [kata-containers#13535](https://github.com/kata-containers/kata-containers/issues/13535), about the slow start of large TDX guests. Our changes to upstream code are in public forks under [KubeTEE-AI](https://github.com/KubeTEE-AI).

---

## Tokenomics — Utility Token & DePIN Model

SN90 Alpha is a **utility token** to pay for confidential compute.

- **Users pay with gamma.** 1 gamma pays for 1 USD of KubeTEE service. Minting gamma for SN90 buys SN90 Alpha in the open pool and burns it.
- **Emission** goes 18% to the owner, 50% to validators and their stakers, and 32% to miners. The owner can change this split, and every change is visible on chain.
- **Miners are paid from emission**, at the market price of their GPU class. What they do not earn is burned.
- **There is no treasury**, and the owner share is locked on chain.

The full text, with the limits of this model: [Tokenomics](./docs/TOKENOMICS.md).

---

## Validator Scoring & Attestation

The validator is the referee of the subnet. In each epoch it reads the chain and the state of each miner cluster, decides which miners are ready, and sets one set of weights. It only reads: it never changes a cluster.

A miner is ready when its cluster has:

- the label `kubetee.ai/hotkey` with its registered hotkey, and no other cluster with the same hotkey
- a working control plane and etcd
- at least one server with 8 NVIDIA B200, B300 or RTX PRO 6000 Blackwell GPUs that confidential virtual machines can use
- at least 72 CPU cores and 1,024 GiB of memory on each worker

If one of these is missing, or if KubeTEE has blocked the cluster with the label `kubetee.ai/ban`, the miner earns nothing in that cycle. If the validator cannot read the chain, the prices or the clusters, it skips the cycle and the previous weights stay.

**What the score does not prove today:** the validator reads what the management system reports about a cluster. It does not check hardware evidence from each server yet, nor the quality of the work. Both are on the [roadmap](#phase-1--expansion).

### Competitive Pricing

The price of a GPU-hour is the average of what three other Bittensor compute subnets pay for the same class: **Targon (SN4)**, **Lium (SN51)** and **Chutes (SN64)**. It is never below a floor that KubeTEE sets. One published snapshot per epoch gives every validator the same numbers. The rule and the sources: [Competitive Pricing & Miner Scoring](./docs/COMPETITIVE-PRICING.md).

### Run a validator

The code and the instructions are in [`validator/`](./validator/README.md). The [dashboard](https://s3.hippius.com/kubetee-validator/index.html) shows the prices, the miners and the burn of the current epoch.

---

## For Miners (Infrastructure)

**KubeTEE onboards external miners.** You bring the servers, and KubeTEE installs the software and registers the cluster. New capacity is added to match demand, so ask us before you order hardware for SN90.

What you provide:

- **3 servers of the same GPU type**, in one data center. The validator does not require three, but a cluster with fewer cannot lose a server
- **8 GPUs in each server**: NVIDIA B200, B300 or RTX PRO 6000 Blackwell Server Edition. Vera Rubin servers are accepted, but the validator has no price for them yet. H100 and H200 earn nothing
- **Intel 6th Gen Xeon (Granite Rapids)** with TDX and SGX. AMD SEV-SNP for GPU servers is planned
- **Confidential computing on**, and debugging of the guests off
- **One hotkey for each cluster**

KubeTEE sets the `kubetee.ai/*` labels of a cluster. Do not set them yourself.

Read next: [GPU node requirements](./docs/GPU-NODE-REQUIREMENTS.md), [Miner onboarding](./docs/MINER-ONBOARDING.md), [Running workloads in a TEE](./docs/TEE-DEPLOYMENT-AND-CICD.md), [Cluster naming](./docs/CLUSTER_NAMING_CONVENTION.md).

### Miner deposit (registration collateral)

A deposit of **10 TAO for each node** is planned, as collateral on your own hotkey. It is not a fee, KubeTEE never holds it, and it cannot be taken away. If you stop meeting the requirements, it stays frozen until you meet them again. It is not collected today. Details: [Miner Deposit](./docs/MINER-DEPOSIT.md).

---

## Roadmap

The subnet is in **Phase 1**. A plan here is not a promise of a date.

### Phase 0 — Early Access (Completed)

- [x] Confidential workloads with Kata Containers and Confidential Containers on miner clusters
- [x] Registration, scoring and emissions for external miners, from end to end
- [x] The first models in TEEs, on miner clusters
- [x] Prices from Targon, Lium and Chutes

### Phase 1 — Expansion

- [x] **Gamma**: pay with SN90 from a Bittensor wallet
- [x] **Evidence for the gateway**: a TLS key that is made inside the TEE, a signed list of releases, and their published configuration
- [x] **Several providers for one model**, so that a failure of one does not stop the service
- [x] **Automatic choice of the model**: `kubetee/auto-tee`
- [x] **Tools**: web search, social media and chain data through one MCP address
- [x] **Skills Hub**
- [x] **Documentation website**
- [x] **The validator of the subnet owner runs in a TEE**
- [ ] **Payments from Base**, after the bridge between Base and Bittensor ([RaoFoundation/subtensor#3373](https://github.com/RaoFoundation/subtensor/pull/3373)), with the same burn of SN90 Alpha
- [ ] **Onboarding of miners without our help**: a miner proves control of its cluster and registers it
- [ ] **Miner deposit**: measure it, then require it. A part of the registration price becomes collateral
- [ ] **Scoring with hardware evidence** from each miner cluster, job results and uptime
- [ ] **Prices that follow demand** on SN90
- [ ] More services on the gateway: deep research, search in your own documents, agent memory, guardrails
- [ ] Agents that run in a TEE

### Phase 2 — Paid Jobs/Services/Inference

- [ ] **Batch jobs** on miner clusters, scheduled by Armada in a TEE
- [ ] Job templates for fine-tuning, evaluation and NVIDIA software
- [ ] Public evidence of the validator
- [ ] The control plane in a TEE

### Phase 3 — Job-Type/Services Growth

- [ ] Jobs from Apache Airflow and Metaflow, and from agents through MCP
- [ ] More kinds of confidential hardware
- [ ] FIPS 140-3
- [ ] NVIDIA NIM Operator in confidential virtual machines, when NVIDIA supports it in production

---

## Documentation

**For users**, on the website: [all guides](https://kubetee.ai/docs/).

**For miners**
- [GPU node requirements](./docs/GPU-NODE-REQUIREMENTS.md)
- [Miner onboarding](./docs/MINER-ONBOARDING.md)
- [Running workloads in a TEE](./docs/TEE-DEPLOYMENT-AND-CICD.md)
- [Miner deposit](./docs/MINER-DEPOSIT.md)
- [Cluster naming](./docs/CLUSTER_NAMING_CONVENTION.md)

**For validators and holders**
- [Running the validator](./validator/README.md)
- [Competitive Pricing & Miner Scoring](./docs/COMPETITIVE-PRICING.md)
- [Tokenomics](./docs/TOKENOMICS.md)
- [Releases and versions](./RELEASE-AND-VERSIONING.md) and the [changelog](./CHANGELOG.md)

**For people who check our evidence**
- [Checking the gateway](./docs/CLIENT-FACING-ATTESTATION.md): the limits of the evidence and the checks behind a PASS
- [Attestation specification](./docs/ATTESTATION-SPEC-v2.md): the protocol

**Background**
- [FIPS 140-3](./docs/FIPS-140-3.md)
- [Confidential computing standards](./docs/certification-confidential-containers.md)
- [Nemotron-3-Nano-Omni API](./docs/NEMOTRON-OMNI-MULTIMODAL-API.md)

---

## License

KubeTEE's own code is source-available under the [PolyForm Shield License 1.0.0](LICENSE). It is not open source. The projects that it builds on keep their own licenses.

## Community & Support

- **GitHub**: [KubeTEE-AI/kubetee-subnet](https://github.com/KubeTEE-AI/kubetee-subnet)
- **Discord**: [our server](https://discord.gg/KUeXm9XQG4). Ask in the public channel, not in DMs. **We never DM first.** Anyone in DMs claiming to be KubeTEE support, or pointing at a ticket server, is a scammer. Team members are listed in the pinned post.
- **X (Twitter)**: [@KubeTEEAI](https://x.com/KubeTEEAI)
- **Security problems**: report them privately, as [SECURITY.md](./SECURITY.md) says

---

**Built by the KubeTEE Community**

*Confidential compute for SOTA AI services and enhanced services for enterprises — secured by TEE, incentivized by Bittensor.*
