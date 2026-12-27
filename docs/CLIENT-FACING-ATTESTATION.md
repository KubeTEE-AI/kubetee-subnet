# Checking the `llm.kubetee.ai` gateway

The guides are on the website:

- [Check KubeTEE yourself](https://kubetee.ai/docs/evidence/): what a check
  proves and how to run it.
- [Evidence reference](https://kubetee.ai/docs/evidence-reference/): the
  endpoint, signed answers, headers, limits and errors, with a complete program.

The exact protocol is in [ATTESTATION-SPEC-v2.md](./ATTESTATION-SPEC-v2.md).
This page is for people who write or review a verifier. It holds the limits of
the evidence, the checks behind a PASS, the names of the headers, and our
signing key.

## What this does not prove

- **Only the gateway is covered.** The evidence says nothing about the service
  that runs the model, its GPUs, the model weights, a given prompt or answer,
  or other KubeTEE services. `X-KubeTEE-Provider` names the service that ran the
  model.
- **An answer is not a check.** An HTTP 200, or a summary without a signature,
  proves nothing. Run the verifier on evidence that you fetched yourself.
- **Your random number.** The verifier does not know the nonce you sent.
  Compare it with `nonce` in the evidence, or an old answer can pass.
- **One connection.** The gateway runs in several copies, each with its own
  key. A check covers the connection that brought the evidence, not a later one.
- **The connection, not the name.** Other valid certificates for the name can
  exist, because KubeTEE controls its DNS. A client that checks the evidence
  refuses them. A client that checks only the certificate does not.
- **The service that hands out secrets.** The gateway gets its other secrets
  from Trustee. KubeTEE runs Trustee outside a TEE and can read those secrets.
  The TLS key is not one of them ([below](#the-tls-key)).
- **Signed answers.** The gateway makes the signature of `X-KubeTEE-Proof`, not
  the processor. It shows that this gateway sent the answer, not which model
  wrote it.
- **The processor.** Only AMD SEV-SNP reports signed with a VCEK are accepted.
  The verifier does not check whether AMD has withdrawn the certificate of one
  processor. The list of processors names those we use; it does not prove who
  can reach the machines.
- **The release.** A PASS shows that the gateway started as a release we
  published. It does not show that the release has no faults, or that nothing
  changed inside the TEE after the start.

## What a verifier PASS consists of

This is the full list of what the
[verifier](https://github.com/KubeTEE-AI/kubetee-attestation-verifier) checks,
at the commit that the website guide names. This is the command with all its
options; `evidence.json` and `certificate.der` come from the same connection:

```bash
curl --fail -sS -O https://kubetee.ai/.well-known/tee-measurements.json
curl --fail -sS -O https://kubetee.ai/.well-known/tee-measurements-registry.json
kubetee-attestation-verifier verify --evidence evidence.json --kds=false \
  --reference tee-measurements.json \
  --registry tee-measurements-registry.json \
  --tls-leaf certificate.der --tls-domain llm.kubetee.ai \
  --min-reference-version <the highest version you accepted> \
  --min-revision <the highest registry revision you accepted>
```

Without the last two options, an older list with a good signature also passes.
Use 0 the first time. Never pass `--no-reference-signature` or
`--allow-kbs-tls-key`.

A passing report has these fifteen PASS lines, then `VERDICT PASS`:

| Line | What a PASS shows |
|---|---|
| `protocol-label` | The evidence uses `kubetee.attestation.v2`, not an older or mixed form. |
| `amd-chain` | The report is signed with a key that leads to the AMD root. |
| `request-binding` | The report holds the nonce of the evidence, the key of the gateway and the digest of the key set. |
| `deployment-config` | The start-up file in the evidence agrees with the digest served next to it. At this commit the digest is not compared with the signed report: do that yourself, as the [website program](https://kubetee.ai/docs/evidence-reference/#published) does. |
| `reference-signature` | Our signing key signed the list of releases. |
| `reference-anti-rollback` | The list is active, already valid, and not older than the version you gave. |
| `reference-measurement` | The program and its start-up file match one release in the list. The line names it. |
| `snp-machine-identity` | The processor is in the signed list. |
| `snp-guest-policy` | Debugging and the migration agent are off. |
| `snp-vmpl` | The report comes from the most privileged level of the TEE (VMPL 0). |
| `snp-tcb-minimum` | No part of the processor firmware is older than the minimum in the list. |
| `registry-signature` | Our signing key signed the list for model servers. |
| `registry-anti-rollback` | That list is complete and not older than the revision you gave. |
| `key-possession` | The gateway holds the secret half of the key in the report. |
| `tls-key-custody` | The connection that brought the evidence ended inside the TEE. |

Two lines say SKIP. `trustee-ear` is about an optional part that our evidence
does not have. `registry-match` is about model servers, which this evidence
does not cover.

Reject missing evidence, unknown types and every line that fails. Do not fall
back to a weaker check.

## Headers

Names are not case-sensitive. The
[evidence reference](https://kubetee.ai/docs/evidence-reference/#headers) says
how to ask for them and what the main ones hold.

| When | Headers, each after `X-KubeTEE-` |
|---|---|
| Every model answer | `Provider` |
| You send a nonce or ask for a proof | `Backend`, `Backend-Endpoint`, `Backend-Attested`: the model that answered, where it ran, and whether evidence for it exists |
| You send `X-KubeTEE-Nonce` | `Nonce`, `Attestation-Tee`, `Runtime-Class`, `Attestation-SNP`, `Attestation-SNP-Encoding`, `Attestation-Report-Data`, `Report-Data-Input`, `Binding-Version`, `Binding-Statement`, `Binding-Keyset-Digest`, `Key-Possession-Input`, `Key-Possession-Alg`, `Key-Possession-Signature` |
| You send `X-KubeTEE-Proof` | `Proof-Spec`, `Proof-Mode`, `Proof-Response-Input`, `Proof-Response-Digest`, `Proof-Anchor-Kind`, `Proof-Anchor-Value`, `Proof-Backend-Evidence-Digest`, `Proof-Keyset-Digest`, `Proof-Issued-At`, `Proof-Statement`, `Proof-Signature`, `Proof-Signature-Alg` |
| Something is missing | `Attestation-Error` or `Proof-Error`, instead of the evidence or the signature |

On a stream, the headers come before the first part of the answer.

## Reference values and signing key

| Document | What it holds |
|---|---|
| [`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json) | The releases of the gateway that may run, and the settings of the TEE |
| [`tee-gateway-configs.json`](https://kubetee.ai/.well-known/tee-gateway-configs.json) | Where to find the start-up file and the configuration of each release |
| [`tee-measurements-registry.json`](https://kubetee.ai/.well-known/tee-measurements-registry.json) | The same for model servers that KubeTEE runs itself. Outside providers run the models today, so no answer refers to it |

All three are signed with one key. It is published in two places, so that you
can compare them:
[`tee-measurements-signing-key-2026.json`](https://kubetee.ai/.well-known/tee-measurements-signing-key-2026.json)
and here.

- Key id: `kubetee-measurements-2026-11-25`
- Algorithm: Ed25519, over the document without its `signature` member, in the
  form of RFC 8785 (JCS)
- Public key `x`: `FekS2fBdTq91Xe6IIUoGWot_ig7uybpX9vhO5WN_1Wc`
- SPKI (DER, base64url): `MCowBQYDK2VwAyEAFekS2fBdTq91Xe6IIUoGWot_ig7uybpX9vhO5WN_1Wc`
- SHA-256 of the SPKI: `046b732aa6bb0695a15c00af9d58d64661e5e27ec3d169851ea77dc0bbf6f530`

The signature shows which releases we approve. That the processor is genuine
follows from the AMD root, not from us.

## The TLS key

Each copy of the gateway makes its TLS key inside the TEE when it starts. The
key does not leave the TEE, KubeTEE has no copy of it, and its public half is
part of the signed report. When the certificate of your connection has the key
from the report, your connection ends inside the TEE. A copy that restarts has
a new key.
