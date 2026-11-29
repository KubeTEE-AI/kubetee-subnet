#!/usr/bin/env python3
"""Build the CoRIM (Concise Reference Integrity Manifest) twin of the signed
TDX measurement record, for Trustee RVPS ingestion.

Produces the standard `kubetee.tee-reference-values/1` CoRIM that a Verifier's
RVPS ingests so a custom appraisal policy can compare a TDX quote's launch
registers (MRTD / MRCONFIGID / RTMR0-3) against KubeTEE's approved reference
state. This is the CoRIM twin of the human/JSON record published at
`/.well-known/tee-measurements-sglang.tdx.json`.

Design constraints (all verified against the DEPLOYED Trustee v0.23.0 source,
`confidential-containers/trustee@564a3ba51eaedd4734e88e1883a905dd780ee45b`,
specifically `rvps/src/extractors/corim/` + `rvps/Cargo.toml`'s pinned
`veraison/corim-rs@8d297d0`):

* The RVPS CoRIM extractor maps EACH reference value to a URI built from
  `class.vendor` / `class.model` / `mkey` / `mval.name` / `mval.serial_number`
  joined by `/`, with `/digests` appended when `mval.digests` is used (and the
  value stored as a JSON list of hex digests). So this manifest sets
  vendor=`kubetee`, model=<role-model>, mkey=<register> to yield URIs of the
  form `kubetee/<role-model>/<register>/digests`.
* Those URIs are DELIBERATELY namespaced. The stock `default_cpu` attestation
  policy queries BARE ids (`mr_td`, `rtmr_1`, `rtmr_2`, `xfam`, ...), so this
  CoRIM is inert to live appraisal (it cannot accidentally affirm an arbitrary
  guest). A KubeTEE appraisal policy opts in explicitly by querying these
  namespaced URIs -- see `ATTESTATION-REFERENCE-MEASURES-SGLANG.md` for the
  Rego snippet.
* The extractor does NOT verify CoRIM signatures (Trustee v0.23.0 note), so the
  detached Ed25519 signature here is a PUBLICATION integrity artifact (same key
  + key_id as the JSON record), not a Trustee-enforced input. It is emitted as
  a sidecar for offline verification and supply-chain provenance.
* Encoding is canonical CBOR (RFC 8949 4.2.1 key sorting) with the integer-key
  maps corim-rs expects for CBOR (`is_human_readable == false`):
    - CoRIM            = CBOR tag 501 -> {0: id(tstr), 1: [CoMID]}
    - CoMID            = CBOR tag 506 -> <CBOR-in-BYTES of the CoMID map below>
    - CoMID map        = {1: tag-identity, 4: triples}
    - tag-identity     = {0: tag-id(tstr), 1: tag-version(uint)}
    - triples          = {0: [reference-triple]}
    - reference-triple = [environment-map, [measurement-map, ...]]
    - environment-map  = {0: class-map}
    - class-map        = {1: vendor(tstr), 2: model(tstr)}
    - measurement-map  = {0: mkey(tstr), 1: {2: [digest]}}
    - digest           = [alg(int), val(bytes)]   SHA-384 alg = 7
  The tag-506 CoMID MUST be a CBOR **byte string** (CBOR-in-bytes) because
  corim-rs's `ConciseMidTag` deserializes it that way; an inline-map CoMID is
  rejected `Semantic(None, "CoRIM tag must be a byte string")` (verified against
  the live v0.23.0 RVPS, 2026-11-25). This matches upstream
  `rvps/src/extractors/corim/unsigned-example-corim.cbor`.

Usage (the private key never enters argv or Git):
    python3 scripts/build-tee-reference-values-corim.py \
        --key /path/to/signing-key.pem --out-dir kubetee-website/public/.well-known

Outputs (byte-reproducible -- canonical CBOR + fixed inputs):
    tee-reference-values.cbor          the unsigned CoRIM (tag 501)
    tee-reference-values.cbor.sig      detached Ed25519 over the CBOR bytes
    tee-reference-values.cbor.sha256   hex digest of the CBOR bytes
    tee-reference-values.json          human-readable twin + derived RV URIs
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path

try:
    import cbor2
    from cbor2 import CBORTag
except ImportError:  # pragma: no cover
    sys.exit("needs cbor2:  python3 -m pip install --user cbor2")

# --- the approved reference state (byte-exact from the signed JSON record) ---
# Captured 2026-11-25T01:26:30Z from the booted TDX guest (the Kimi-K3.1-Pro
# `nim-terminator` backend on the lu-luxembourg-133 node-pinned manifest) via
# the in-guest evidence route
# GET .../kubetee/evidence over strict mTLS. Cross-validated: (1) the quote's
# report_data == sha256(epoch statement)||0^32 MATCH; (2) the CCEL event log
# (22 records) replayed reproduces all four RTMRs EXACTLY. See the JSON record's
# `measurements._capture` for the full provenance.
REFERENCE_VALUES = {
    "mr_td": "382d7bb61e152a5cc6eb22922a4dc9d33025211e24ec199fe38d6233c39cd86bf633e3c4f6e62393cf7ce6da91069ca0",
    "rtmr_0": "14f01287aefb3ac196451163aa8cf68cc1635083b24eb317256288815a5b48bbe7cdf2e2395ebf0474b3e528d2004014",
    "rtmr_1": "97fa8ac275f656b876de7c68709608bfe6ace60b58a3b8fb6e990c15bd8711ce8807ed86956f39b62afb9a9daee80227",
    "rtmr_2": "77903a48ffcc66809d3f01a9853186ac08bc0081d06e4d05a0e0307450188e08d9f21b9c77e6747df0a90e65d7e3bff9",
    "rtmr_3": "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "mr_config_id": "0484a58e5927efd31bf871c74bcc9f1768f4335bb92340176989b3c5b320f9341d772b9e3e9c4fe4d824613cc19e6e0b",
}

SHA384_ALG = 7  # corim-rs `HashAlgorithm::Sha384` -> to_u8() == 7
KEY_ID = "kubetee-measurements-2026-11-25"

# --- ingestion-preparation trust boundary ------------------------------------
# `prepare_rvps_ingest` turns a published multi-record CoRIM SET into RVPS
# RegisterReferenceValue messages ONLY after: the detached Ed25519 signature
# over the exact CBOR bytes verifies with the pinned publication key, every
# sidecar digest matches, the set is bound to one registry revision (version +
# transition hash + exact registry bytes), and coverage of the active registry
# records is complete. NOTHING here contacts a live RVPS -- messages are
# prepared output only; live RVPS registration is NOT implemented or claimed.
SET_MANIFEST_NAME = "tee-reference-values-set.json"
SET_SCHEMA = "kubetee.tee-reference-values-set/1"
SET_GENERATION_TAG = b"kubetee.tee-reference-values-set/1"
SET_RECORD_PREFIX = "tee-reference-values-"
# The combined publisher out-dir also carries the SINGLE-record publication
# manifest. It shares the set's file-name prefix but is a legitimate sibling,
# never a set artifact/orphan (mirrors the publisher's classifier exactly).
CORIM_MANIFEST_NAME = "tee-reference-values-publication.json"
REGISTRY_ARTIFACT_NAME = "tee-measurements-registry.json"
REGISTRY_TRANSITION_TAG = b"kubetee.registry.transition/1"
# Public raw Ed25519 x of the measurements signing key
# `kubetee-measurements-2026-11-25` (public trust anchor, not a credential).
REGISTRY_SIGNING_KEY_B64URL = "FekS2fBdTq91Xe6IIUoGWot_ig7uybpX9vhO5WN_1Wc"
INGEST_REGISTER_ORDER = (
    ("mr_td", "mrtd"),
    ("rtmr_0", "rtmr0"),
    ("rtmr_1", "rtmr1"),
    ("rtmr_2", "rtmr2"),
    ("rtmr_3", "rtmr3"),
    ("mr_config_id", "mrconfigid"),
)
INGEST_NOT_REGISTERED_NOTE = (
    "PREPARED ONLY: these messages are the RVPS RegisterReferenceValue input "
    "shape ({'version':'0.1.0','type':'corim','payload':'<base64-STANDARD CBOR>'}); "
    "they are NOT registered with any live RVPS -- no live RVPS registration "
    "has been performed or is claimed."
)

# Environment class naming: yields RV URIs `kubetee/<MODEL>/<register>/digests`.
# The class identifies the MODEL (Kimi-K3.1-Pro), never a deployment/node suffix.
VENDOR = "kubetee"
MODEL = "sglang-kimi-k3-1-pro"
COMID_TAG_ID = "kubetee-sglang-kimi-k3-1-pro-tdx-reference-values"
COMID_TAG_VERSION = 1
CORIM_ID = "kubetee-tee-reference-values-sglang-tdx-20261125"

OPENSSL = "/opt/homebrew/bin/openssl"


def derived_uri(register: str) -> str:
    """Re-implements the Trustee v0.23.0 CoRIM extractor's URI derivation."""
    return f"{VENDOR}/{MODEL}/{register}/digests"


def build_corim() -> CBORTag:
    claims = []
    for register, hexval in REFERENCE_VALUES.items():
        digest_bytes = bytes.fromhex(hexval)
        if len(digest_bytes) != 48:
            raise SystemExit(
                f"{register}: expected 48-byte SHA-384, got {len(digest_bytes)}"
            )
        claims.append({0: register, 1: {2: [[SHA384_ALG, digest_bytes]]}})

    # ONE reference-triple = one compound reference state for one target
    # environment (all six registers must match together -- RATS "compound
    # reference value", confidential-containers/trustee#350).
    environment = {0: {1: VENDOR, 2: MODEL}}  # class-map: vendor + model
    reference_triple = [environment, claims]
    triples = {0: [reference_triple]}  # reference-triples
    comid_map = {
        1: {0: COMID_TAG_ID, 1: COMID_TAG_VERSION},  # tag-identity
        4: triples,  # triples
    }
    # Trustee's corim-rs `ConciseMidTag` deserializes the payload of CBOR tag 506
    # as a CBOR **byte string** (CBOR-in-bytes), NOT an inline map. Verified
    # against the live Trustee v0.23.0 RVPS (2026-11-25): an inline-map CoMID is
    # rejected `Semantic(None, "CoRIM tag must be a byte string")`; a byte-string
    # CoMID is accepted. Matches upstream
    # `rvps/src/extractors/corim/unsigned-example-corim.cbor` (`<tag 506> -> bstr`).
    comid = CBORTag(506, cbor2.dumps(comid_map, canonical=True))
    corim = CBORTag(501, {0: CORIM_ID, 1: [comid]})  # id + tags
    return corim


def verify_extraction(raw: bytes) -> list[dict]:
    """Round-trip the CBOR and re-derive the RV URIs + hex values exactly as the
    Trustee extractor would, so a layout mistake cannot ship silently."""
    dec = cbor2.loads(raw)
    assert dec.tag == 501, f"outer tag {dec.tag} != 501"
    out = []
    for tag in dec.value[1]:
        assert tag.tag == 506, f"CoMID tag {tag.tag} != 506"
        # The CoMID is a CBOR byte string (corim-rs ConciseMidTag); decode it.
        comid = cbor2.loads(tag.value)
        assert set(comid.keys()) == {
            1,
            4,
        }, f"unexpected CoMID keys {comid.keys()}"
        assert comid[1][0] == COMID_TAG_ID and comid[1][1] == COMID_TAG_VERSION
        for env, ref_claims in comid[4][0]:
            base = []
            cls = env.get(0)
            if cls is not None:
                if 1 in cls:
                    base.append(cls[1])
                if 2 in cls:
                    base.append(cls[2])
            for claim in ref_claims:
                comps = list(base)
                mkey = claim.get(0)
                if isinstance(mkey, str):
                    comps.append(mkey)
                elif isinstance(mkey, int):
                    comps.append(f"claim{mkey}")
                mval = claim[1]
                if 11 in mval:
                    comps.append(mval[11])
                if 8 in mval:
                    comps.append(mval[8])
                if 2 in mval:
                    uri = "/".join(comps + ["digests"])
                    hexes = [d[1].hex() for d in mval[2]]
                    out.append({"uri": uri, "value": hexes})
    return out


def sign_detached(cbor_bytes: bytes, key: Path) -> bytes:
    """Ed25519 detached signature over the CBOR bytes. The private key is passed
    only via `-inkey <file>`; it is never placed in argv or output."""
    derived = subprocess.check_output(
        [OPENSSL, "pkey", "-in", str(key), "-pubout", "-outform", "DER"]
    )
    expected_pub = (key.parent / "signing-public.der").read_bytes()
    if derived != expected_pub:
        raise SystemExit(
            "offline key does not match its intended public identity"
        )
    in_path = key.parent / ".tee-ref-values.cbor.tmp"
    sig_path = key.parent / ".tee-ref-values.sig.tmp"
    try:
        # `pkeyutl -rawin` needs a seekable input file (not a pipe/stdin).
        in_path.write_bytes(cbor_bytes)
        subprocess.run(
            [
                OPENSSL,
                "pkeyutl",
                "-sign",
                "-rawin",
                "-inkey",
                str(key),
                "-in",
                str(in_path),
                "-out",
                str(sig_path),
            ],
            check=True,
        )
        return sig_path.read_bytes()
    finally:
        in_path.unlink(missing_ok=True)
        sig_path.unlink(missing_ok=True)


def _jcs(obj) -> bytes:
    """RFC 8785 (JCS) bytes -- the serialization registry signatures cover."""
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def _framed(part: bytes) -> bytes:
    return len(part).to_bytes(8, "big") + part


def _b64d(value: str) -> bytes:
    normalized = value.replace("-", "+").replace("_", "/")
    return base64.b64decode(
        normalized + "=" * (-len(normalized) % 4), validate=True
    )


def _hex32(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def verify_detached_signature(
    corim: bytes, signature: bytes, public_key: bytes
) -> None:
    """Verify the detached Ed25519 signature over the EXACT CoRIM bytes.

    This is a hard gate before ingestion: Trustee v0.23.0's RVPS CoRIM
    extractor does NOT verify CoRIM signatures, so anything that turns CBOR
    into a RegisterReferenceValue message must verify the detached signature
    itself or an unsigned/tampered manifest could be registered.
    """
    if not isinstance(signature, bytes) or len(signature) != 64:
        raise SystemExit(
            "CoRIM detached Ed25519 signature must be exactly 64 bytes"
        )
    if not isinstance(public_key, bytes) or len(public_key) != 32:
        raise SystemExit(
            "CoRIM verification key must be a raw 32-byte Ed25519 public key"
        )
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey,
        )

        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, corim)
    except SystemExit:
        raise
    except Exception as exc:
        raise SystemExit(
            f"CoRIM detached Ed25519 signature verification failed: {exc}"
        ) from exc


def build_rvps_ingest_message(
    corim: bytes, record_id: str | None = None
) -> dict:
    """One RVPS `RegisterReferenceValue` message (Trustee v0.23.0 rvps Message).

    Callers MUST have run `verify_detached_signature` on these exact bytes
    first -- this function never verifies for you.
    """
    message = {
        "version": "0.1.0",
        "type": "corim",
        "payload": base64.b64encode(corim).decode(),
    }
    if record_id is not None:
        message["record_id"] = record_id
    return message


def _set_record_names(record_id: str) -> dict:
    base = f"{SET_RECORD_PREFIX}{record_id}"
    return {
        "cbor": base + ".cbor",
        "signature": base + ".cbor.sig",
        "sha256": base + ".cbor.sha256",
        "human": base + ".json",
    }


def _set_record_generation(
    publication: dict,
    registry_bytes: bytes,
    record_id: str,
    corim: bytes,
    signature: bytes,
) -> str:
    digest = hashlib.sha256()
    digest.update(SET_GENERATION_TAG)
    digest.update(_framed(b"registry"))
    digest.update(_framed(registry_bytes))
    digest.update(publication["registry_version"].to_bytes(8, "big"))
    digest.update(bytes.fromhex(publication["registry_transition_hash"]))
    digest.update(_framed(record_id.encode()))
    digest.update(_framed(corim))
    digest.update(_framed(signature))
    return "sha256:" + digest.hexdigest()


def _set_generation(publication: dict, registry_bytes: bytes, items) -> str:
    digest = hashlib.sha256()
    digest.update(SET_GENERATION_TAG)
    digest.update(_framed(b"registry"))
    digest.update(_framed(registry_bytes))
    digest.update(publication["registry_version"].to_bytes(8, "big"))
    digest.update(bytes.fromhex(publication["registry_transition_hash"]))
    for record_id, corim, signature in sorted(items):
        digest.update(_framed(record_id.encode()))
        digest.update(_framed(corim))
        digest.update(_framed(signature))
    return "sha256:" + digest.hexdigest()


def _publication_fields(publication: object) -> dict:
    if not isinstance(publication, dict) or set(publication) != {
        "registry_version",
        "registry_transition_hash",
    }:
        raise SystemExit(
            "registry publication binding requires both version and transition_hash"
        )
    version = publication["registry_version"]
    transition = publication["registry_transition_hash"]
    if (
        isinstance(version, bool)
        or not isinstance(version, int)
        or version < 1
    ):
        raise SystemExit(
            "registry publication version must be a positive integer"
        )
    if not _hex32(transition):
        raise SystemExit(
            "registry transition_hash must be 64 lowercase hex characters"
        )
    return {
        "registry_version": version,
        "registry_transition_hash": transition,
    }


def verify_registry_document(
    registry: dict, *, verification_key: bytes | None = None
) -> dict:
    """Verify the registry signature + transition chain; return its publication.

    Independently re-derived here (not imported from the website tooling): the
    ingestion side is a trust boundary and must not inherit a bug from the
    publishing side.
    """
    if not isinstance(registry, dict):
        raise SystemExit("signed registry is required for CoRIM ingestion")
    version = registry.get("version")
    if (
        isinstance(version, bool)
        or not isinstance(version, int)
        or version < 1
    ):
        raise SystemExit("registry version is required")
    chain = registry.get("chain")
    if not isinstance(chain, dict):
        raise SystemExit("registry chain is required")
    publication = _publication_fields(
        {
            "registry_version": version,
            "registry_transition_hash": chain.get("transition_hash"),
        }
    )
    signature = registry.get("signature")
    if (
        not isinstance(signature, dict)
        or signature.get("alg", "").lower() != "ed25519"
    ):
        raise SystemExit("registry Ed25519 signature is required")
    if verification_key is None:
        verification_key = _b64d(REGISTRY_SIGNING_KEY_B64URL)
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey,
        )

        Ed25519PublicKey.from_public_bytes(verification_key).verify(
            _b64d(signature.get("sig") or ""),
            _jcs(
                {
                    key: value
                    for key, value in registry.items()
                    if key != "signature"
                }
            ),
        )
    except SystemExit:
        raise
    except Exception as exc:
        raise SystemExit(f"registry signature does not verify: {exc}") from exc
    if chain.get("algorithm") != "sha256":
        raise SystemExit("registry chain algorithm must be sha256")
    content_hash = chain.get("content_hash")
    previous_transition = chain.get("previous_transition_hash")
    if not _hex32(content_hash) or not _hex32(previous_transition):
        raise SystemExit(
            "registry chain content/previous hashes are malformed"
        )
    computed_content = hashlib.sha256(
        _jcs(
            {
                key: value
                for key, value in registry.items()
                if key not in {"signature", "chain"}
            }
        )
    ).hexdigest()
    if content_hash != computed_content:
        raise SystemExit("registry chain content_hash mismatch")
    preimage = (
        REGISTRY_TRANSITION_TAG
        + _framed(str(content_hash).encode())
        + _framed(str(previous_transition).encode())
    )
    if (
        publication["registry_transition_hash"]
        != hashlib.sha256(preimage).hexdigest()
    ):
        raise SystemExit("registry chain transition_hash mismatch")
    previous_version = chain.get("previous_version")
    if previous_version is not None and previous_version != version - 1:
        raise SystemExit("registry chain previous_version mismatch")
    if version == 1 and previous_transition != "00" * 32:
        raise SystemExit("registry genesis chain must start at zero")
    return publication


def _is_set_artifact_name(name: str) -> bool:
    """True only for artifacts OWNED by the multi-record set.

    Mirrors the publisher's classifier: the single-record publication manifest
    `tee-reference-values-publication.json` shares the `tee-reference-values-`
    prefix but is a legitimate SIBLING in a combined out-dir, never a set
    artifact/orphan.
    """
    if name == CORIM_MANIFEST_NAME:
        return False
    if not name.startswith(SET_RECORD_PREFIX):
        return False
    return name.endswith((".cbor", ".cbor.sig", ".cbor.sha256", ".json"))


def prepare_rvps_ingest(
    out_dir: Path,
    *,
    verification_key: bytes,
    registry_verification_key: bytes | None = None,
    registry: dict | None = None,
) -> dict:
    """Resolve one published CoRIM set into RVPS messages -- fail closed.

    Nothing is emitted before EVERY detached signature has verified against
    `verification_key` and the set is bound to one verified registry revision
    covering exactly the active records. This prepares messages only; it never
    contacts an RVPS (live registration is not implemented or claimed).
    """
    out_dir = Path(out_dir)
    try:
        manifest = json.loads((out_dir / SET_MANIFEST_NAME).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"CoRIM set manifest is unusable: {exc}") from exc
    if manifest.get("schema") != SET_SCHEMA:
        raise SystemExit("CoRIM set manifest schema mismatch")
    publication = _publication_fields(manifest.get("publication"))
    records = manifest.get("records")
    record_ids = manifest.get("record_ids")
    if (
        not isinstance(records, dict)
        or not isinstance(record_ids, list)
        or sorted(records) != record_ids
    ):
        raise SystemExit(
            "CoRIM set record_ids do not match the record entries"
        )

    resolved = {}
    for rid, entry in records.items():
        if not isinstance(entry, dict):
            raise SystemExit(f"CoRIM set entry {rid} is malformed")
        names = _set_record_names(rid)
        pointers = entry.get("artifacts")
        if not isinstance(pointers, dict) or set(pointers) != {
            "cbor",
            "signature",
            "sha256",
            "human",
        }:
            raise SystemExit(
                f"CoRIM set entry {rid} artifact set is incomplete"
            )
        data = {}
        for logical, pointer in pointers.items():
            if (
                not isinstance(pointer, dict)
                or set(pointer) != {"name", "sha256", "bytes"}
                or pointer.get("name") != names[logical]
                or not _hex32(pointer.get("sha256"))
                or isinstance(pointer.get("bytes"), bool)
                or not isinstance(pointer.get("bytes"), int)
            ):
                raise SystemExit(
                    f"CoRIM set entry {rid} {logical} pointer is malformed"
                )
            try:
                payload = (out_dir / names[logical]).read_bytes()
            except OSError as exc:
                raise SystemExit(
                    f"CoRIM set artifact {names[logical]} is missing"
                ) from exc
            if (
                len(payload) != pointer["bytes"]
                or hashlib.sha256(payload).hexdigest() != pointer["sha256"]
            ):
                raise SystemExit(
                    f"CoRIM set entry {rid} {logical} digest/length mismatch"
                )
            data[logical] = payload
        # THE ingestion gate: the detached signature must verify before any of
        # these bytes may become an RVPS message.
        verify_detached_signature(
            data["cbor"], data["signature"], verification_key
        )
        expected_sha = (
            hashlib.sha256(data["cbor"]).hexdigest() + f"  {names['cbor']}\n"
        ).encode()
        if data["sha256"] != expected_sha:
            raise SystemExit(
                f"CoRIM set entry {rid} stale sidecar digest mismatch"
            )
        human = json.loads(data["human"])
        resolved[rid] = {
            "corim": data["cbor"],
            "signature": data["signature"],
            "human": human,
            "uris": entry.get("uris"),
            "target_environment": entry.get("target_environment"),
            "generation": entry.get("generation"),
        }

    registry_pointer = manifest.get("registry")
    if (
        not isinstance(registry_pointer, dict)
        or set(registry_pointer) != {"name", "sha256", "bytes"}
        or registry_pointer.get("name") != REGISTRY_ARTIFACT_NAME
        or not _hex32(registry_pointer.get("sha256"))
        or isinstance(registry_pointer.get("bytes"), bool)
        or not isinstance(registry_pointer.get("bytes"), int)
    ):
        raise SystemExit("CoRIM set registry pointer is malformed")
    registry_bytes = (out_dir / REGISTRY_ARTIFACT_NAME).read_bytes()
    if (
        len(registry_bytes) != registry_pointer["bytes"]
        or hashlib.sha256(registry_bytes).hexdigest()
        != registry_pointer["sha256"]
    ):
        raise SystemExit("CoRIM set registry artifact digest/length mismatch")
    if registry is None:
        try:
            registry = json.loads(registry_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SystemExit(
                "CoRIM set registry artifact is not valid JSON"
            ) from exc
    if not isinstance(registry, dict):
        raise SystemExit("CoRIM set registry artifact is not valid JSON")
    registry_publication = verify_registry_document(
        registry, verification_key=registry_verification_key
    )
    if registry_publication != publication:
        raise SystemExit(
            "CoRIM set registry revision/transition_hash mismatch between the "
            "manifest binding and the served registry"
        )

    for rid in record_ids:
        human = resolved[rid]["human"]
        corim_meta = human.get("corim") or {}
        signature_meta = corim_meta.get("signature") or {}
        if (
            human.get("publication") != publication
            or corim_meta.get("sha256")
            != hashlib.sha256(resolved[rid]["corim"]).hexdigest()
            or corim_meta.get("bytes") != len(resolved[rid]["corim"])
            or signature_meta.get("alg") != "ed25519"
            or signature_meta.get("sig")
            != base64.b64encode(resolved[rid]["signature"]).decode()
        ):
            raise SystemExit(
                f"CoRIM set entry {rid} human twin describes a different generation"
            )

    environment_seen = {}
    for rid in record_ids:
        target = resolved[rid]["target_environment"]
        if not isinstance(target, dict) or set(target) != {"class"}:
            raise SystemExit(
                f"CoRIM set entry {rid} target environment is malformed"
            )
        scoped = (target.get("class") or {}).get("model")
        if not isinstance(scoped, str) or not scoped:
            raise SystemExit(
                f"CoRIM set entry {rid} target environment is malformed"
            )
        if scoped in environment_seen:
            raise SystemExit(
                f"duplicate target environment {scoped!r} for records "
                f"{environment_seen[scoped]!r} and {rid!r} -- RVPS would "
                "overwrite reference values by name"
            )
        environment_seen[scoped] = rid

    active_ids = sorted(
        record["id"]
        for record in registry.get("records", [])
        if isinstance(record, dict) and record.get("status") == "active"
    )
    if sorted(records) != active_ids:
        raise SystemExit(
            f"coverage: CoRIM set covers {sorted(records)} but the active "
            f"registry records are {active_ids}"
        )

    for rid in record_ids:
        record = next(
            (
                item
                for item in registry["records"]
                if isinstance(item, dict) and item.get("id") == rid
            ),
            None,
        )
        if record is None:
            raise SystemExit(
                f"coverage: no registry record for CoRIM set entry {rid}"
            )
        target = resolved[rid]["target_environment"]["class"]
        expected_scoped = f"{record.get('model')}#{rid}"
        expected_uris = [
            f"{target.get('vendor')}/{expected_scoped}/{mkey}/digests"
            for mkey, _ in INGEST_REGISTER_ORDER
        ]
        if (
            target.get("model") != expected_scoped
            or resolved[rid]["uris"] != expected_uris
        ):
            raise SystemExit(
                f"CoRIM set entry {rid} target environment mismatch"
            )
        expected_generation = _set_record_generation(
            publication,
            registry_bytes,
            rid,
            resolved[rid]["corim"],
            resolved[rid]["signature"],
        )
        if resolved[rid]["generation"] != expected_generation:
            raise SystemExit(f"CoRIM set entry {rid} generation mismatch")
    expected_set_generation = _set_generation(
        publication,
        registry_bytes,
        [
            (rid, resolved[rid]["corim"], resolved[rid]["signature"])
            for rid in record_ids
        ],
    )
    if manifest.get("generation") != expected_set_generation:
        raise SystemExit("CoRIM set generation mismatch")

    # Fail closed on stray/unreconciled artifacts -- the same scan the publisher
    # runs: any set-owned artifact not referenced by this manifest (e.g. a
    # removed record's leftovers or a foreign orphan) must block ingestion
    # BEFORE any message is constructed. Legitimate non-set siblings (the
    # single-record publication manifest, legacy projections, the registry)
    # are not set artifacts and are never flagged.
    expected_names = {
        SET_MANIFEST_NAME,
        REGISTRY_ARTIFACT_NAME,
        *(
            pointer["name"]
            for entry in records.values()
            for pointer in entry["artifacts"].values()
        ),
    }
    strays = sorted(
        path.name
        for path in out_dir.iterdir()
        if _is_set_artifact_name(path.name) and path.name not in expected_names
    )
    if strays:
        raise SystemExit(
            f"stale sidecar artifact(s) not in the set manifest: {strays}"
        )

    messages = [
        dict(
            build_rvps_ingest_message(resolved[rid]["corim"], rid),
            uris=resolved[rid]["uris"],
        )
        for rid in record_ids
    ]
    return {
        "messages": messages,
        "record_ids": list(record_ids),
        "publication": publication,
        "registry": registry_bytes,
        "note": INGEST_NOT_REGISTERED_NOTE,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--key",
        type=Path,
        help="offline Ed25519 private key (PEM) -- required unless --prepare-ingest",
    )
    ap.add_argument("--out-dir", type=Path)
    ap.add_argument(
        "--prepare-ingest",
        type=Path,
        help="verify a published CoRIM set and EMIT RVPS ingest messages "
        "(fail closed; never contacts a live RVPS)",
    )
    ap.add_argument(
        "--verification-key",
        help="raw Ed25519 publication key (base64) for --prepare-ingest",
    )
    ap.add_argument(
        "--ingest-out",
        type=Path,
        help="write the prepared ingest messages JSON here (default: stdout)",
    )
    a = ap.parse_args()

    if a.prepare_ingest:
        if not a.verification_key:
            raise SystemExit("--prepare-ingest requires --verification-key")
        verification_key = _b64d(a.verification_key)
        prepared = prepare_rvps_ingest(
            a.prepare_ingest, verification_key=verification_key
        )
        payload = (
            json.dumps(
                {"messages": prepared["messages"], "note": prepared["note"]},
                indent=2,
            )
            + "\n"
        )
        if a.ingest_out:
            a.ingest_out.write_text(payload)
            print(
                f"wrote {a.ingest_out} with {len(prepared['messages'])} prepared message(s)"
            )
        else:
            print(payload, end="")
        print(prepared["note"], file=sys.stderr)
        return

    if a.key is None or a.out_dir is None:
        raise SystemExit(
            "--key and --out-dir are required (or use --prepare-ingest)"
        )
    key = a.key.expanduser().resolve(strict=True)
    a.out_dir.mkdir(parents=True, exist_ok=True)

    corim = build_corim()
    raw = cbor2.dumps(corim, canonical=True)

    derived = verify_extraction(raw)
    expected = {derived_uri(r): [v] for r, v in REFERENCE_VALUES.items()}
    got = {d["uri"]: d["value"] for d in derived}
    if got != expected:
        raise SystemExit(
            f"extractor round-trip mismatch:\n got={got}\n want={expected}"
        )

    cbor_path = a.out_dir / "tee-reference-values.cbor"
    cbor_path.write_bytes(raw)
    (a.out_dir / "tee-reference-values.cbor.sha256").write_text(
        hashlib.sha256(raw).hexdigest() + "  tee-reference-values.cbor\n"
    )

    sig = sign_detached(raw, key)
    # Detached-signature verification gate: nothing may be ingested from this
    # generator before its own detached signature has been verified against
    # the offline public identity (Trustee's RVPS extractor never checks).
    from cryptography.hazmat.primitives import serialization as _serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PublicKey as _Pub,
    )

    _pub = _serialization.load_der_public_key(
        (key.parent / "signing-public.der").read_bytes()
    )
    if not isinstance(_pub, _Pub):
        raise SystemExit("signing-public.der is not an Ed25519 public key")
    verify_detached_signature(
        raw,
        sig,
        _pub.public_bytes(
            _serialization.Encoding.Raw, _serialization.PublicFormat.Raw
        ),
    )
    (a.out_dir / "tee-reference-values.cbor.sig").write_bytes(sig)

    twin = {
        "schema": "kubetee.tee-reference-values/1",
        "version": 1,
        "status": "active",
        "key_id": KEY_ID,
        "corim": {
            "encoding": "application/corim-cbor+diagnostic; canonical CBOR (RFC 8949)",
            "outer_tag": 501,
            "comid_tag": 506,
            "digest_alg": "sha384",
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "signature": {
                "alg": "ed25519",
                "key_id": KEY_ID,
                "sig": base64.b64encode(sig).decode(),
            },
            "signature_note": (
                "Detached Ed25519 over the raw CBOR bytes (sign offline with key_id "
                + KEY_ID
                + " via scripts/build-tee-reference-values-corim.py --key <offline-key.pem>; "
                "the private half never enters the cluster or Git). Trustee v0.23.0's RVPS "
                "CoRIM extractor does not verify CoRIM signatures, so this is a "
                "publication integrity artifact (same key/key_id as "
                "tee-measurements-sglang.tdx.json), not a Trustee-enforced input."
            ),
        },
        "target_environment": {"class": {"vendor": VENDOR, "model": MODEL}},
        "reference_values": [
            {"uri": derived_uri(r), "register": r, "value": v}
            for r, v in REFERENCE_VALUES.items()
        ],
        "rvps": {
            "ingest": (
                "RVPS RegisterReferenceValue with a JSON Message "
                '{"version":"0.1.0","type":"corim","payload":"<base64-STANDARD CBOR>"} '
                "(Trustee v0.23.0 rvps/src/lib.rs Message + extractors/corim)."
            ),
            "note": (
                "Namespaced URIs are inert to the stock default_cpu attestation "
                "policy (which queries bare mr_td/rtmr_1/rtmr_2/xfam). Only a "
                "policy that explicitly queries these kubetee/<model>/<register>/"
                "digests URIs appraises against them."
            ),
        },
    }
    (a.out_dir / "tee-reference-values.json").write_text(
        json.dumps(twin, indent=2) + "\n"
    )

    print(
        "cbor        =",
        cbor_path,
        "sha256=",
        twin["corim"]["sha256"],
        "bytes=",
        len(raw),
    )
    print(
        "signature   =",
        a.out_dir / "tee-reference-values.cbor.sig",
        "len=",
        len(sig),
    )
    for d in derived:
        print("rv          =", d["uri"], "->", d["value"])


if __name__ == "__main__":
    main()
