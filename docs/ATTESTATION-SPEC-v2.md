# KubeTEE attestation specification: `kubetee.attestation.v2`

This is the protocol of the evidence that `https://llm.kubetee.ai` gives about
itself. It is for people who write or review a verifier. The other pages:

- [Check KubeTEE yourself](https://kubetee.ai/docs/evidence/): run the check.
- [Evidence reference](https://kubetee.ai/docs/evidence-reference/): the
  endpoint, headers, limits and errors, with a complete program.
- [Checking the gateway](./CLIENT-FACING-ATTESTATION.md): what the evidence
  does not prove, and the checks behind a PASS.

The gateway runs in AMD SEV-SNP guests. KubeTEE runs no model servers of its
own today, so this document does not describe evidence from model servers.

`JCS` means JSON in the fixed form of
[RFC 8785](https://www.rfc-editor.org/rfc/rfc8785). `‖` joins bytes. Hex is
lowercase.

## 1. The evidence

`GET https://llm.kubetee.ai/v1/attestation?nonce=<64 hex>` returns JSON. The
nonce is 32 random bytes of the caller. It goes in the query: a header alone
gives a 422.

| Member | What it holds |
|---|---|
| `spec_version`, `report_data_input` | `kubetee.attestation.v2` |
| `tee`, `tee_type` | `snp` |
| `runtime_class` | `kata-qemu-snp-runtime-rs` |
| `nonce` | The nonce of the caller |
| `keyset` | The public keys of the copy of the gateway that answered (§3) |
| `bindings` | `version`, `report_data_statement` and `keyset_digest` (§3) |
| `key_possession` | A signature with the key in the report (§3) |
| `evidence.snp` | `attestation_report` and `cert_chain`, schema `kubetee.snp-evidence/1` |
| `evidence.vm_config` | The start-up file of the guest (§2) |
| `pod` | The name of the copy that answered. It is not proof of anything |

`quote` and `cc_eventlog` belong to another kind of processor and are null.
Reject evidence whose `tee`, `tee_type`, `runtime_class` and schema do not
agree.

## 2. What the report covers

| Field of the report | Rule |
|---|---|
| `version` | 3, 4 or 5, and equal to the version in the signed list (§5) |
| `measurement` | 48 bytes. The firmware, kernel and start options of the guest. Compare with the signed list |
| `host_data` | 32 bytes: the first 32 bytes of the SHA-384 of the start-up file. Compare with the signed list |
| `report_data` | 64 bytes: the binding (§3) |
| `policy` | Equal to `snp.policy.guest_policy` in the signed list: debugging and the migration agent are off |
| `vmpl` | 0 |
| `chip_id` | In `attestation.machine_identity.active` of the signed list, and not in `revoked` |
| TCB versions | `reported`, `committed`, `launch` and `current`: each part is at least the minimum in `snp.tcb`. A higher value is fine |
| `signature` | Valid under the VCEK of the processor, whose certificates lead to the AMD root. VLEK, SEV and SEV-ES are refused |

`cert_type` in `cert_chain` is only a label. Decide by the certificates
themselves, and take the AMD root from AMD, not from us.

**The start-up file.** `evidence.vm_config.initdata_toml` is the exact text
(InitData) with which the guest started:

```text
host_data = first 32 bytes of SHA-384(initdata_toml)
```

Compute it over the served text, and compare it with `host_data` in the signed
report. `initdata_sha384`, `host_data`, `files` and `agent_policy_claims` next to
the text are only there to read. Evidence from this endpoint without
`initdata_toml` is not complete: reject it.

The rules in that file name the image, the start command and the SHA-256 of the
configuration, `KUBETEE_CONFIG_SHA256`. Both files are published for each
release (§5). Settings that KubeTEE stores in the database of the gateway are in
neither file.

## 3. The binding

Each copy of the gateway makes an ECDSA P-256 key inside the guest when it
starts. The same key is its TLS key. The report ties that key to the nonce of
the caller:

```text
report_data = SHA-384( tag ‖ frame(pkix) ‖ frame(nonce) ‖ frame(context) ) ‖ 16 zero bytes

frame(x) = length of x as 8 bytes, big-endian ‖ x
tag      = kubetee.attestation.v2/ReportDataForKeyWithContext   (ASCII, no frame)
pkix     = the public key, DER SubjectPublicKeyInfo
nonce    = the 32 raw bytes
context  = llm.kubetee.ai/tls-possession/ + keyset_digest       (ASCII)
```

`keyset_digest` is `sha256:` and the hex SHA-256 of `JCS(keyset)`. The keyset:

```json
{
  "subject": "kubetee.attestation.v2/llm.kubetee.ai",
  "not_after": "<RFC 3339>",
  "tls_public_keys": [{"domain": "llm.kubetee.ai", "spki_sha256": "<64 hex>"}],
  "signing_keys": [],
  "e2ee_keys": [],
  "phase6_key_attestation": [{
    "domain": "llm.kubetee.ai",
    "key_type": "tls-ephemeral",
    "pkix_pubkey_b64url": "<DER, base64url>",
    "purpose": "kubetee.attestation.v2"
  }]
}
```

`e2ee_keys` is empty unless you add `&e2ee=1` to the address. It then holds the
key for client encryption, `kubetee-e2ee/1`, and `keyset_digest` covers it. The
[browser client](https://github.com/KubeTEE-AI/kubetee-attestation-verifier/tree/main/js)
uses it.

`bindings.report_data_statement` holds the same inputs as one JCS string, with
exactly these members:

```json
{"context":"llm.kubetee.ai/tls-possession/sha256:<64 hex>","keyset_digest":"sha256:<64 hex>","nonce":"<64 hex>","pkix_pubkey_b64url":"<base64url>","purpose":"kubetee.attestation.v2"}
```

`key_possession.signature_b64` is an ECDSA P-256 signature with SHA-256, in DER,
over the 64 bytes of `report_data`. Its `input` is `quote_report_data` and its
`alg` is `ecdsa-secp256r1-sha256`.

Compute every value yourself, from the keyset and from the nonce you sent. In
Python, for evidence whose AMD signature you have already checked:

```python
import base64, hashlib, json
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

V2 = "kubetee.attestation.v2"
HOST = "llm.kubetee.ai"


def must(true, otherwise):
    if not true:
        raise ValueError(otherwise)


def check_binding(evidence, nonce, certificate):
    """nonce: the hex you sent. certificate: DER, from the same connection."""
    def jcs(value):  # enough for these values: text and lists, no numbers
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False).encode()

    def frame(data):
        return len(data).to_bytes(8, "big") + data

    must(evidence["spec_version"] == V2, "another protocol")
    must(evidence["bindings"]["version"] == V2, "another binding")
    must(evidence["nonce"] == nonce, "not for our nonce")
    keyset = evidence["keyset"]
    digest = "sha256:" + hashlib.sha256(jcs(keyset)).hexdigest()
    keys = [k["pkix_pubkey_b64url"] for k in keyset["phase6_key_attestation"]
            if k["domain"] == HOST and k["purpose"] == V2]
    must(len(keys) == 1, "not exactly one key")
    context = f"{HOST}/tls-possession/{digest}"
    statement = jcs({"context": context, "keyset_digest": digest,
                     "nonce": nonce, "pkix_pubkey_b64url": keys[0],
                     "purpose": V2})
    must(evidence["bindings"]["report_data_statement"].encode() == statement,
         "another statement")
    must(evidence["bindings"]["keyset_digest"] == digest, "another keyset")

    pkix = base64.urlsafe_b64decode(keys[0] + "=" * (-len(keys[0]) % 4))
    expected = hashlib.sha384(
        b"kubetee.attestation.v2/ReportDataForKeyWithContext"
        + frame(pkix) + frame(bytes.fromhex(nonce)) + frame(context.encode())
    ).digest() + bytes(16)
    report = evidence["evidence"]["snp"]["attestation_report"]
    must(bytes(report["report_data"]) == expected, "the report says otherwise")

    proof = evidence["key_possession"]
    must(proof["input"] == "quote_report_data", "another input")
    must(proof["alg"] == "ecdsa-secp256r1-sha256", "another algorithm")
    serialization.load_der_public_key(pkix).verify(
        base64.b64decode(proof["signature_b64"]), expected,
        ec.ECDSA(hashes.SHA256()))  # or an error
    leaf = x509.load_der_x509_certificate(certificate).public_key()
    must(leaf.public_bytes(serialization.Encoding.DER,
                           serialization.PublicFormat.SubjectPublicKeyInfo)
         == pkix, "the connection has another key")
```

The certificate must come from the connection that brought the evidence. Each
copy of the gateway has its own key, so a certificate from another connection
can belong to another copy.

`kubetee.attestation.v1` is an older binding. Do not accept it.

## 4. Signed answers: `kubetee.proof.v1`

A request with `X-KubeTEE-Proof` gets a statement in
`X-KubeTEE-Proof-Statement`, signed with the TLS key of the gateway. Check the
signature over the bytes of that header as they came. It is `ES256`: 64 bytes,
`r ‖ s`, in base64.

| Member | What it holds |
|---|---|
| `purpose`, `version` | `kubetee.proof.v1` |
| `request_anchor` | `{"kind":"nonce","value":"<64 hex>"}`, or `{"kind":"request-digest","value":"sha256:<hex>"}` when the header was `1`. For chat completions and `/v1/messages`, the digest is `sha256(utf8(jcs({messages,model})))` of the request. Decisions add `input`, the way that digest is made |
| `response_mode` | `response-bound` or `request-bound` |
| `response_input` | How `response_digest` is made |
| `response_digest` | `sha256:` and hex |
| `backend_endpoint` | The address of the service that ran the model |
| `backend_evidence_digest` | Empty for an outside provider |
| `keyset_digest` | The digest of the keyset without `phase6_key_attestation`. It is not the digest of §3 |
| `issued_at` | The time of the signature |

| Route | Mode | `response_input` |
|---|---|---|
| Chat completions, not streamed | `response-bound` | `sha256(utf8(jcs({content,model})))` |
| Chat completions, streamed or without text, and `/v1/messages` | `request-bound` | `sha256(utf8(jcs({messages,model})))` |
| `/v1/systemone`, `/v1/decisions` | `response-bound` | `sha256(utf8(jcs({answers,model})))` |

A decision without an answer is `request-bound`, and `response_input` says how.
In these recipes, `pick(request,[…])` means the named members of the request,
as far as they are there. Other routes give `X-KubeTEE-Proof-Error` and no
statement.

A `request-bound` statement does not cover the answer.

A stream that asked for a proof or sent a nonce is not continued by another
provider. If the first one fails after the stream has started, the stream ends
with the error code `kubetee_verified_stream_not_continued`.

The gateway signs, not the processor. The statement shows that this gateway sent
this answer. It does not show which model wrote it.

## 5. The signed lists

These documents are at `https://kubetee.ai/.well-known/`:

| Document | Schema | What it holds |
|---|---|---|
| [`tee-measurements.json`](https://kubetee.ai/.well-known/tee-measurements.json) | [`kubetee.tee-measurements/2`](https://kubetee.ai/.well-known/tee-measurements.schema.json) | The releases of the gateway, the settings of the guest and the processors |
| [`tee-gateway-configs.json`](https://kubetee.ai/.well-known/tee-gateway-configs.json) | [`kubetee.tee-gateway-configs/1`](https://kubetee.ai/.well-known/tee-gateway-configs.schema.json) | For each release, the address and digest of its start-up file and its configuration |
| [`tee-measurements-registry.json`](https://kubetee.ai/.well-known/tee-measurements-registry.json) | `kubetee.tee-measurements-registry/1` | The list for model servers that KubeTEE runs itself |
| [`tee-measurements-signing-key-2026.json`](https://kubetee.ai/.well-known/tee-measurements-signing-key-2026.json) | | The public key. It is also in [Checking the gateway](./CLIENT-FACING-ATTESTATION.md#reference-values-and-signing-key) |

### Provenance and signature

`signature.sig` is Ed25519 over the JCS form of the document without its
`signature` member. `provenance` in `tee-measurements.json` names the source
commit, the build and the image of the current release.

Parse the documents strictly. Reject an object with the same name twice. An
integer is written as `0`, or as digits that do not start with `0`, and is at
most `9007199254740991`. Reject any other form, such as `1.0`, `1e3`, `-0` or a
number in quotes.

### Release admission (`release_measurements`)

`release_measurements` lists the releases that may run. Each entry has an
`image_ref`, a `measurement` and a `host_data`.

1. Check the signature. Require `status` `active` and a `not_before` in the past.
2. Refuse a `version` lower than the highest one you have accepted. Without that
   rule, an old list with a good signature passes.
3. Accept a report only if its `measurement` and its `host_data` are equal to
   those of one entry.

Several entries are valid at the same time, because an old and a new release run
next to each other during an update. A change of the configuration alone also
makes a new entry. A release is in the list before it reaches production.

### The chain of the registry

`tee-measurements-registry.json` has a `chain` member that ties each version to
the one before it:

```text
content_hash    = hex SHA-256 of JCS(document without signature and chain)
transition_hash = hex SHA-256 of
                  tag ‖ frame(content_hash) ‖ frame(previous_transition_hash)

tag = kubetee.registry.transition/1   (ASCII, no frame)
```

Both hashes go in as their 64 ASCII characters, not as 32 bytes. The first
version uses 64 zeros for `previous_transition_hash`. `frame` is the one of §3.
The signature covers the chain.

Refuse a registry without a correct chain, or with a `version` lower than the
highest one you have accepted. On the first contact, nothing shows that you got
the newest version.

A record counts only if its `status` is `active` and, when it has `valid_until`,
that time has not come yet.

## 6. Checklist

Accept a connection to the gateway only if all of this holds:

1. The evidence has the form of §1.
2. The report has a valid AMD signature, and the certificates lead to the AMD
   root.
3. `tee-measurements.json` has our signature and is not older than the one you
   accepted.
4. The report matches one entry of the list, and the other rules of §2.
5. The start-up file gives the `host_data` of the report.
6. The nonce is yours, and the binding and the signature with the key are
   correct (§3).
7. The certificate of this same connection has the key of the report.

If one point fails, do not send private content, and do not fall back to a
weaker check. The
[verifier](https://github.com/KubeTEE-AI/kubetee-attestation-verifier) makes
these checks, except for your nonce in point 6 and, at the commit that the
website names, the comparison with the report in point 5.
