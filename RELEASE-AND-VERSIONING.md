# Release & Versioning

The KubeTEE subnet validator follows **Semantic Versioning 2.0.0** (`MAJOR.MINOR.PATCH`), with image tags published to `ghcr.io/kubetee-ai/kubetee-validator` by the [`release-image.yml`](.github/workflows/release-image.yml) GitHub Actions workflow.

## Version scheme

| Bump | When | Example |
|------|------|---------|
| **MAJOR** (`v2.0.0`) | Breaking change to the on-chain weight protocol, the price-card schema (`version` field), the payout.json schema or the proxy auth protocol: an old validator cannot follow it. Also: a subnet migration (netuid change, chain fork). | Adding a new required field to `payout.json` that old readers don't understand → bump `version` in the JSON AND major. |
| **MINOR** (`v1.1.0`) | New feature that is backward-compatible — old readers keep working unchanged, but new readers gain capability. New GPU class added to the card, new fallback tier, new env var with a safe default. Also a change of the price rule or of the weights. | Adding `RTX6000` to `DEFAULT_USD_CARD`; adding the S3 price fallback. |
| **PATCH** (`v1.0.1`) | Bug fix, doc change, log wording, test addition, image rebuild with no behavior change. Old readers and new readers produce identical weights. | Fixing a log message; updating doc examples. |

**The test for "is this a major bump?": can an old validator still read the chain, the published files and the proxy, and set valid weights?** If no → major. If yes but behavior changed → minor. If only logs/docs → patch.

A minor version can change the weights: an old and a new validator can then set different weights from the same data. The [changelog](./CHANGELOG.md) says so when it happens. Validators that follow the tag `v1` get such a change by themselves.

## Image tags

The [`release-image.yml`](.github/workflows/release-image.yml) workflow builds `linux/amd64` + `linux/arm64` via `docker buildx` and pushes to `ghcr.io/kubetee-ai/kubetee-validator`. The tag is resolved as:

| Trigger | Image tag |
|---------|-----------|
| `git push tag v1.0.0` | `v1.0.0` + `v1.0` + `v1` + `latest` |
| `workflow_dispatch` with `tag=v1.0.0` | `v1.0.0` + `v1.0` + `v1` + `latest` |
| Push to `main` (validator/subtensor changes) | `sha-<short-sha>` + `latest` |

Validators that follow the tag `v1` get a new release by themselves.

The `latest` tag always points to the most recent build. The Fleet deployment pins a specific version tag (e.g. `v1.0.0`) — **never** `latest` — so a pod restart always pulls the intended version, not whatever was last pushed.

## Release procedure

1. **Verify tests pass** on `main`:
   ```bash
   pytest validator/tests -q
   ```

2. **Tag the release** on the `kubetee-subnet` repo:
   ```bash
   git tag -a v1.0.0 -m "v1.0.0 — first public release"
   git push origin v1.0.0
   ```
   The tag push triggers `release-image.yml` automatically.

3. **Wait for the image build** to complete:
   ```bash
   gh run watch -R KubeTEE-AI/kubetee-subnet \
     "$(gh run list -R KubeTEE-AI/kubetee-subnet --workflow release-image.yml \
        -L 1 --json databaseId -q '.[0].databaseId')"
   ```

4. **Read the digest and check the provenance** of the tag build, never of
   `latest`:
   ```bash
   docker buildx imagetools inspect ghcr.io/kubetee-ai/kubetee-validator:v1.0.0 \
     --format '{{json .Manifest.Digest}}'
   gh attestation verify oci://ghcr.io/kubetee-ai/kubetee-validator:v1.0.0 -R KubeTEE-AI/kubetee-subnet
   ```

5. **Update KubeTEE's own validator.** It runs in a TEE and pins the image by
   digest. The steps are in the private deployment repository.

6. **Delete old image tags** from ghcr (optional cleanup):
   ```bash
   # List all tagged versions
   gh api /orgs/kubetee-ai/packages/container/kubetee-validator/versions \
     --paginate | jq '.[] | select(.metadata.container.tags | length > 0) | {id, tags: .metadata.container.tags}'

   # Delete a specific version by ID
   gh api --method DELETE /orgs/kubetee-ai/packages/container/kubetee-validator/versions/<ID>
   ```

7. **Smoke-test the proxy** from a reader perspective:
   ```bash
   VALIDATOR_HOTKEY_SEED=<mnemonic> python scripts/smoke_proxy.py
   ```

## Changelog

Add the changes that a user can see to [CHANGELOG.md](./CHANGELOG.md), in the pull request of the release. The message of the tag can be short.

## Pre-release / development tags

During active development before a release, the workflow tags images as `sha-<short-sha>` on every `main` push. These are for testing only — never pin a Fleet deployment to a `sha-*` tag. Once the version is stable, tag it `vX.Y.Z` and update the Fleet deployment.
