#!/usr/bin/env python3
"""RVPS ingestion-preparation tests for scripts/build-tee-reference-values-corim.py.

The ingestion preparation path is a TRUST BOUNDARY: nothing may be turned into
an RVPS `RegisterReferenceValue` message before the detached Ed25519 signature
over the exact CoRIM CBOR bytes has been verified with the pinned publication
key, the sidecar digests match, and the artifact set is bound to one registry
revision with full active-record coverage.

These tests cover: detached signature verification before ingestion (missing /
tampered signatures never produce a message), stale-sidecar detection,
registry revision / transition-hash mismatch, duplicate target environments,
and removed-record coverage reconciliation. All keys and identities are
synthetic test fixtures.

NOTE: nothing here contacts a live RVPS. Prepared messages are output only;
live RVPS registration is NOT implemented or claimed.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

SUBNET_SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "scripts"
    / "build-tee-reference-values-corim.py"
)
WEBSITE_ROOT = (
    Path(__file__).resolve().parent.parent.parent / "kubetee-website"
)
PUBLISHER_PATH = WEBSITE_ROOT / "scripts" / "publish-tee-measurements.py"
REGISTRY_BUILDER_PATH = (
    WEBSITE_ROOT / "scripts" / "build-tee-measurements-registry.py"
)


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ingest = load_module("reference_values_ingest", SUBNET_SCRIPT)
publisher = load_module("ingest_set_publisher", PUBLISHER_PATH)
registry_builder = load_module(
    "ingest_registry_builder", REGISTRY_BUILDER_PATH
)

# Synthetic test-only keys (never production identities or signing keys).
PRIVATE_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(9, 41)))
PUBLIC_KEY = PRIVATE_KEY.public_key().public_bytes(
    serialization.Encoding.Raw,
    serialization.PublicFormat.Raw,
)
PRIVATE_PEM = PRIVATE_KEY.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
)

REGISTER_KEYS = ("mrtd", "rtmr0", "rtmr1", "rtmr2", "rtmr3", "mrconfigid")


def make_record(
    record_id: str,
    *,
    model: str = "xiaomi/mimo-v2.6-pro",
    status: str = "active",
) -> dict:
    return {
        "id": record_id,
        "model": model,
        "tee": "tdx",
        "role": "image-gen",
        "runtime_class": "kata-qemu-nvidia-gpu-tdx",
        "image_ref": f"ghcr.io/kubetee-ai/sglang:test@sha256:{hashlib.sha256(record_id.encode()).hexdigest()}",
        "measurements": {
            key: "hex:"
            + hashlib.sha384(f"{record_id}:{key}".encode()).hexdigest()
            for key in REGISTER_KEYS
        },
        "initdata": {"sha384": "00" * 48},
        "captured_at": "2026-11-29T00:00:00Z",
        "status": status,
    }


def make_registry(records: list[dict]) -> tuple[dict, bytes]:
    document = {
        "schema": registry_builder.SCHEMA,
        "version": 1,
        "key_id": registry_builder.KEY_ID,
        "key_url": "https://example.invalid/test-only-registry-key",
        "issued_at": "2026-11-29T00:00:00Z",
        "policy": {"match": "any-active-record"},
        "records": records,
    }
    registry = registry_builder.attach_chain(document, None)
    registry = registry_builder.sign_registry(registry, PRIVATE_PEM)
    registry_bytes = (json.dumps(registry, indent=2) + "\n").encode()
    return registry, registry_bytes


def write_set(
    out_dir: Path, records: list[dict] | None = None
) -> tuple[dict, dict, bytes]:
    if records is None:
        records = [make_record("rec-a"), make_record("rec-b")]
    registry, registry_bytes = make_registry(records)
    manifest = publisher.write_reference_values_set(
        out_dir,
        registry,
        registry_bytes,
        key_pem=PRIVATE_PEM,
        verification_key=PUBLIC_KEY,
        registry_verification_key=PUBLIC_KEY,
    )
    return manifest, registry, registry_bytes


def prepare(out_dir: Path):
    return ingest.prepare_rvps_ingest(
        out_dir,
        verification_key=PUBLIC_KEY,
        registry_verification_key=PUBLIC_KEY,
    )


def test_messages_are_prepared_only_after_detached_signature_verification(
    tmp_path,
):
    manifest, registry, registry_bytes = write_set(tmp_path)
    prepared = prepare(tmp_path)
    messages = prepared["messages"]
    assert sorted(prepared["record_ids"]) == ["rec-a", "rec-b"]
    assert len(messages) == 2
    for message in messages:
        assert message["version"] == "0.1.0"
        assert message["type"] == "corim"
        payload = base64.b64decode(message["payload"])
        record_id = message["record_id"]
        assert (
            payload
            == (
                tmp_path / f"tee-reference-values-{record_id}.cbor"
            ).read_bytes()
        )
    assert (
        "NOT registered" in prepared["note"]
        or "not registered" in prepared["note"].lower()
    )


def test_missing_detached_signature_never_yields_a_message(tmp_path):
    write_set(tmp_path)
    (tmp_path / "tee-reference-values-rec-a.cbor.sig").unlink()
    with pytest.raises(SystemExit, match="signature|sidecar|missing"):
        prepare(tmp_path)


def test_tampered_detached_signature_never_yields_a_message(tmp_path):
    write_set(tmp_path)
    sig_path = tmp_path / "tee-reference-values-rec-a.cbor.sig"
    bad = bytearray(sig_path.read_bytes())
    bad[0] ^= 1
    sig_path.write_bytes(bytes(bad))
    # Keep non-cryptographic pointers consistent so ONLY the detached
    # signature check can reject.
    manifest_path = tmp_path / publisher.SET_MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text())
    manifest["records"]["rec-a"]["artifacts"]["signature"].update(
        {
            "sha256": hashlib.sha256(bytes(bad)).hexdigest(),
            "bytes": len(bad),
        }
    )
    registry_bytes = (tmp_path / "tee-measurements-registry.json").read_bytes()
    manifest["records"]["rec-a"]["generation"] = (
        publisher._set_record_generation(
            manifest["publication"],
            registry_bytes,
            "rec-a",
            (tmp_path / "tee-reference-values-rec-a.cbor").read_bytes(),
            bytes(bad),
        )
    )
    manifest["generation"] = publisher._set_generation(
        manifest["publication"],
        registry_bytes,
        [
            (
                rid,
                (tmp_path / f"tee-reference-values-{rid}.cbor").read_bytes(),
                (
                    tmp_path / f"tee-reference-values-{rid}.cbor.sig"
                ).read_bytes(),
            )
            for rid in manifest["record_ids"]
        ],
    )
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    with pytest.raises(SystemExit, match="signature"):
        prepare(tmp_path)


def test_stale_sidecars_are_rejected_before_ingestion(tmp_path):
    write_set(tmp_path)
    (tmp_path / "tee-reference-values-rec-a.cbor.sha256").write_text("stale\n")
    with pytest.raises(SystemExit, match="stale sidecar|digest"):
        prepare(tmp_path)


def test_registry_revision_or_transition_mismatch_is_rejected(tmp_path):
    write_set(tmp_path)
    manifest_path = tmp_path / publisher.SET_MANIFEST_NAME
    registry_bytes = (tmp_path / "tee-measurements-registry.json").read_bytes()
    manifest = json.loads(manifest_path.read_text())
    manifest["publication"]["registry_transition_hash"] = "ee" * 32
    manifest["generation"] = publisher._set_generation(
        manifest["publication"],
        registry_bytes,
        [
            (
                rid,
                (tmp_path / f"tee-reference-values-{rid}.cbor").read_bytes(),
                (
                    tmp_path / f"tee-reference-values-{rid}.cbor.sig"
                ).read_bytes(),
            )
            for rid in manifest["record_ids"]
        ],
    )
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    with pytest.raises(SystemExit, match="revision|transition"):
        prepare(tmp_path)


def test_incomplete_coverage_is_rejected_before_ingestion(tmp_path):
    write_set(tmp_path)
    manifest_path = tmp_path / publisher.SET_MANIFEST_NAME
    registry_bytes = (tmp_path / "tee-measurements-registry.json").read_bytes()
    manifest = json.loads(manifest_path.read_text())
    manifest["record_ids"].remove("rec-b")
    manifest["records"].pop("rec-b")
    manifest["generation"] = publisher._set_generation(
        manifest["publication"],
        registry_bytes,
        [
            (
                rid,
                (tmp_path / f"tee-reference-values-{rid}.cbor").read_bytes(),
                (
                    tmp_path / f"tee-reference-values-{rid}.cbor.sig"
                ).read_bytes(),
            )
            for rid in manifest["record_ids"]
        ],
    )
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    with pytest.raises(SystemExit, match="coverage|active"):
        prepare(tmp_path)


def test_duplicate_target_environments_are_rejected_before_ingestion(tmp_path):
    write_set(tmp_path)
    manifest_path = tmp_path / publisher.SET_MANIFEST_NAME
    registry_bytes = (tmp_path / "tee-measurements-registry.json").read_bytes()
    manifest = json.loads(manifest_path.read_text())
    # Forge rec-b's target environment onto rec-a's -- RVPS would overwrite by
    # name; ingestion must refuse the clobber rather than register it.
    manifest["records"]["rec-b"]["target_environment"] = manifest["records"][
        "rec-a"
    ]["target_environment"]
    manifest["records"]["rec-b"]["uris"] = manifest["records"]["rec-a"]["uris"]
    for rid in manifest["record_ids"]:
        corim = (tmp_path / f"tee-reference-values-{rid}.cbor").read_bytes()
        signature = (
            tmp_path / f"tee-reference-values-{rid}.cbor.sig"
        ).read_bytes()
        manifest["records"][rid]["generation"] = (
            publisher._set_record_generation(
                manifest["publication"],
                registry_bytes,
                rid,
                corim,
                signature,
            )
        )
    manifest["generation"] = publisher._set_generation(
        manifest["publication"],
        registry_bytes,
        [
            (
                rid,
                (tmp_path / f"tee-reference-values-{rid}.cbor").read_bytes(),
                (
                    tmp_path / f"tee-reference-values-{rid}.cbor.sig"
                ).read_bytes(),
            )
            for rid in manifest["record_ids"]
        ],
    )
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    with pytest.raises(SystemExit, match="duplicate target environment"):
        prepare(tmp_path)


def test_removed_record_artifacts_reconcile_and_ingest_only_active_records(
    tmp_path,
):
    write_set(tmp_path, [make_record("rec-a"), make_record("rec-b")])
    write_set(tmp_path, [make_record("rec-a")])
    assert not (tmp_path / "tee-reference-values-rec-b.cbor").exists()
    prepared = prepare(tmp_path)
    assert prepared["record_ids"] == ["rec-a"]
    assert len(prepared["messages"]) == 1


# ---------------------------------------------------------------------------
# ingest-directory hygiene (fail closed BEFORE any message is constructed)
#
# `prepare_rvps_ingest` must detect stray/unreconciled artifacts in its ingest
# directory the same way the publisher does: a missing artifact, a tampered
# artifact, a stale sidecar digest, or an orphan/unreconciled set-shaped
# artifact (e.g. a removed record's leftovers) all refuse to produce messages.
# ---------------------------------------------------------------------------


def test_ingest_missing_artifact_fails_closed(tmp_path):
    write_set(tmp_path)
    (tmp_path / "tee-reference-values-rec-a.cbor").unlink()
    with pytest.raises(SystemExit, match="missing"):
        prepare(tmp_path)


def test_ingest_tampered_artifact_fails_closed(tmp_path):
    write_set(tmp_path)
    cbor_path = tmp_path / "tee-reference-values-rec-a.cbor"
    tampered = bytearray(cbor_path.read_bytes())
    tampered[0] ^= 1
    cbor_path.write_bytes(bytes(tampered))
    with pytest.raises(SystemExit, match="digest|mismatch"):
        prepare(tmp_path)


def test_ingest_stale_sidecar_digest_fails_closed(tmp_path):
    write_set(tmp_path)
    (tmp_path / "tee-reference-values-rec-a.cbor.sha256").write_text("stale\n")
    with pytest.raises(SystemExit, match="stale sidecar|digest"):
        prepare(tmp_path)


def test_ingest_stale_removed_record_artifacts_fail_closed(tmp_path):
    write_set(tmp_path, [make_record("rec-a"), make_record("rec-b")])
    write_set(tmp_path, [make_record("rec-a")])
    # An unreconciled artifact left behind by a removed record (e.g. a foreign
    # or interrupted writer) must be detected before ANY message is prepared.
    (tmp_path / "tee-reference-values-rec-b.cbor").write_bytes(
        b"stale-leftover"
    )
    with pytest.raises(SystemExit, match="stale sidecar"):
        prepare(tmp_path)


def test_ingest_orphan_artifacts_fail_closed(tmp_path):
    write_set(tmp_path)
    (tmp_path / "tee-reference-values-ghost.cbor").write_bytes(b"orphan")
    with pytest.raises(SystemExit, match="stale sidecar"):
        prepare(tmp_path)
    (tmp_path / "tee-reference-values-ghost.cbor").unlink()
    (tmp_path / "tee-reference-values-ghost-record.json").write_text("{}\n")
    with pytest.raises(SystemExit, match="stale sidecar"):
        prepare(tmp_path)


def test_ingest_accepts_the_combined_out_dir_sibling_manifests(tmp_path):
    """The combined publisher out-dir carries the single-record publication
    manifest (`tee-reference-values-publication.json`) next to the set. It is
    a legitimate sibling -- the orphan scan must not flag it."""
    registry, registry_bytes = make_registry(
        [make_record("rec-a"), make_record("rec-b")]
    )
    write_set(tmp_path, [make_record("rec-a"), make_record("rec-b")])
    corim = b"single-record-corim-twin"
    publisher.write_corim_publication(
        tmp_path,
        corim,
        PRIVATE_KEY.sign(corim),
        registry=registry,
        registry_bytes=registry_bytes,
        verification_key=PUBLIC_KEY,
        registry_verification_key=PUBLIC_KEY,
    )
    prepared = prepare(tmp_path)
    assert sorted(prepared["record_ids"]) == ["rec-a", "rec-b"]
    assert len(prepared["messages"]) == 2
