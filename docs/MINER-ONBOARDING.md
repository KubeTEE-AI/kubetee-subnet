# Miner onboarding

You prepare the servers, and KubeTEE does the rest: it configures the system and
the GPUs, builds the cluster and registers it. Until miners can do this alone,
every cluster goes through these steps with us.

| You | KubeTEE |
|---|---|
| Hardware and firmware | Updates, security settings and the kernel |
| BIOS settings | TDX, SGX and the confidential mode of the GPUs |
| A plain Ubuntu 26.04 LTS | GPU drivers |
| Empty data disks | The layout of the data disks |
| Access by SSH and remote power | The cluster, its registration and its labels |

Do not install NVIDIA software, change the kernel or its options, format the
data disks, change the confidential mode of the GPUs, or set labels yourself.

## 1. Hardware

Check that every server meets the
[GPU node requirements](./GPU-NODE-REQUIREMENTS.md). Update the firmware of the
server and the GPUs with the procedure of its maker.

## 2. BIOS

TDX and SGX must be on. These are the names on Dell servers; other makers use
similar ones. Some settings can only be changed after others are active, so
**restart the server after each part**, and read the settings again.

**Part 1**

| Setting | Value |
|---|---|
| `SysProfile` | `PerfOptimized` |
| `NodeInterleave` | `Disabled` |
| `ProcX2Apic` | `Enabled` |
| `CpuPaLimit` | `Disabled` |
| `IntelTxt` | `Off` |
| `TpmSecurity` | `On` |
| `EnergyPerformanceBias` | `MaxPower` |

**Part 2**

| Setting | Value |
|---|---|
| `MemoryEncryption` | `MultipleKeys` |
| `EnableTdx` | `Enabled` |
| `KeySplit` | `1` |
| `EnableTdxSeamldr` | `Enabled` |
| `IntelSgx` | `On` |

**Part 3**

| Setting | Value |
|---|---|
| `GlbMemIntegrity` | `Disabled` |
| `PrmrrSize` | `2G` |
| `SgxAutoRegistrationAgent` | **`Disabled`** |
| `SgxPackageInfoInBandAccess` | `On` |

> **Never switch on the automatic registration of SGX**
> (`SgxAutoRegistrationAgent`, or its equivalent). It uses up data that the
> server gives only once, and our own registration then fails. If it was on, tell
> us. Do not reset SGX yourself.

If the SGX settings disappear from a Dell iDRAC after a restart, restart only
the iDRAC, not the server, and read the settings again.

## 3. Operating system

Install a plain **Ubuntu 26.04 LTS** on the system disk, with its own kernel and
the user `ubuntu`. Do not put the data disks into the system volume.

## 4. Data disks

Leave the data disks without partitions, file systems, RAID or LVM data and
mount points. If you use several, use identical ones.

```bash
lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS,MODEL
```

## 5. Remote power

We need a way to turn a server off and on when it no longer answers. Redfish is
best. IPMI or the API of the data center also works. Send us the address and the
login through a secure channel, never through Git. Without remote power, a server
that hangs earns nothing until you restart it.

## 6. SSH access

We connect as `ubuntu`, not as `root`. You get our public key through a secure
channel. As the user `ubuntu`:

```bash
export KUBETEE_SSH_PUBLIC_KEY='<SSH-PUBLIC-KEY-PROVIDED-BY-KUBETEE>'
printf '%s\n' "$KUBETEE_SSH_PUBLIC_KEY" | ssh-keygen -l -f -
install -d -m 700 -o ubuntu -g ubuntu /home/ubuntu/.ssh
touch /home/ubuntu/.ssh/authorized_keys
chmod 600 /home/ubuntu/.ssh/authorized_keys
printf '%s\n' "$KUBETEE_SSH_PUBLIC_KEY" >> /home/ubuntu/.ssh/authorized_keys

printf 'ubuntu ALL=(ALL) NOPASSWD:ALL\n' | sudo visudo -cf /dev/stdin
printf 'ubuntu ALL=(ALL) NOPASSWD:ALL\n' | sudo tee /etc/sudoers.d/90-kubetee-ubuntu >/dev/null
sudo chmod 0440 /etc/sudoers.d/90-kubetee-ubuntu
sudo -n true && echo "ready"
```

The second line must print the fingerprint of the key, and the last line
`ready`.

## 7. Before you hand over

- [ ] 8 GPUs of the same supported model in each server
- [ ] At least 128 CPU cores and 2 TB of memory in each server
- [ ] 3 servers of the same GPU type, in one data center
- [ ] TDX and SGX on, and the automatic registration of SGX **off**
- [ ] The newest firmware on the server and the GPUs
- [ ] Plain Ubuntu 26.04 LTS, with no NVIDIA software and no changes to the kernel
- [ ] A system disk with more than 784 GB usable
- [ ] Empty data disks, each larger than 3.84 TB, more than 7 TB together
- [ ] Our key works for `ubuntu`, and `sudo` asks for no password
- [ ] Remote power is arranged

## 8. After you hand over

Do not change the servers while we prepare them. We tell you when the cluster is
ready. After that, keep the SSH access and the remote power, and agree every
restart, update or repair with us first.

For help, send us the name of the server and of the cluster, the output of
`lsblk`, and the exact error text. Never send a password or a private key.
