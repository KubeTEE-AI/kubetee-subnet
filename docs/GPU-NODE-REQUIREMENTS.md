# GPU node requirements

What a server and a cluster need for SN90. The same rules hold for every miner.
How to prepare a server is in [Miner onboarding](./MINER-ONBOARDING.md).

New capacity is added to match demand. Ask us before you order hardware.

## Each server

| Part | Requirement |
|---|---|
| CPU | Intel 6th Gen Xeon (Granite Rapids) with TDX and SGX |
| CPU cores and memory | At least 128 cores and 2 TB |
| GPUs | Exactly 8, all of the same model |
| Firmware | The newest BIOS, BMC, GPU firmware and VBIOS from the maker of the server |
| Operating system | Plain Ubuntu 26.04 LTS with its own kernel, and no NVIDIA software |
| System disk | More than 784 GB usable |
| Data disks | Each larger than 3.84 TB, more than 7 TB together, completely empty |
| Remote power | A way for KubeTEE to turn the server off and on: Redfish, IPMI or the API of the data center |

### GPUs

| Model | State |
|---|---|
| NVIDIA B200 | Accepted and rewarded |
| NVIDIA B300 | Accepted and rewarded |
| NVIDIA RTX PRO 6000 Blackwell **Server Edition** | Accepted and rewarded |
| NVIDIA Vera Rubin | Accepted, but it earns nothing yet |
| NVIDIA H100 and H200 | Not accepted, and they earn nothing |
| All others, and the RTX PRO 6000 Workstation Edition | Not supported |

The versions of the GPU firmware and VBIOS must be in NVIDIA's
[list for confidential computing](https://docs.nvidia.com/confidential-computing/).
You update the firmware. Leave the confidential computing mode and the drivers
to us.

### Processors

Older Intel generations are not accepted for new servers. GPU servers with AMD
processors are planned, for the 6th Gen EPYC (9006 series) with SEV-SNP. The
older SEV and SEV-ES are not supported.

## The cluster

- **3 servers of the same GPU type.** Each one runs the control plane and
  workloads. With three, the cluster keeps working when one fails. The validator
  does not require three.
- **3 servers for each GPU type**, if you bring more than one type. For example,
  3 with B200 and 3 with B300.
- **One data center** and one fast local network. Ethernet is enough, and
  100 Gbit/s or more is recommended. An RDMA network is not needed: confidential
  virtual machines cannot use it today.
- **One hotkey for each cluster.** With two clusters you need two hotkeys.

## Check a server

Run this before you hand the server over:

```bash
lscpu | grep "Model name"
# an Intel Xeon 6 of the Granite Rapids generation

lspci -nn | grep -i nvidia | grep -ciE "3D controller|VGA"
# 8

lspci -nn | grep -i nvidia | grep -iE "3D controller|VGA" | grep -oE "\[10de:[0-9a-f]{4}\]" | sort | uniq -c
# one line: all GPUs have the same number

ls /sys/kernel/iommu_groups | wc -l
# more than 0

lsb_release -ds
# Ubuntu 26.04 LTS, or a later 26.04 update

command -v nvidia-smi || echo "no NVIDIA software: good"

lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS,MODEL
# the data disks have no file system, no mount point and no partitions
```

TDX and SGX are switched on in the BIOS:
[Miner onboarding](./MINER-ONBOARDING.md#2-bios).
