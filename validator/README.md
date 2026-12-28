# Run an SN90 validator

The validator scores the miners of SN90 and sets one set of weights per epoch. It is one Python program in a container. It only reads: it never changes a miner cluster.

## What you need

- a hotkey registered on SN90 with a validator permit
- a [Taostats](https://taostats.io) API key
- a server with Docker Compose

Only the hotkey is used. Never put a coldkey on this server.

## Start

```bash
git clone https://github.com/KubeTEE-AI/kubetee-subnet.git
cd kubetee-subnet/validator
cp .env.example .env
```

Set these values in `.env` and leave `RANCHER_BEARER_TOKEN` empty:

| Variable | Value |
|---|---|
| `SUBNET_NETUID` | `90` |
| `VALIDATOR_HOTKEY_SEED` | the mnemonic of your hotkey |
| `RANCHER_URL` | `https://validator.kubetee.ai` |
| `TAOSTATS_API_KEY` | your Taostats key |

Protect the file with `chmod 600 .env`. Then run one cycle that sets no weights:

```bash
docker compose run --rm -e DRY_RUN=1 -e ONCE=1 validator
```

If the log says `dry-run: would set_weights on … uids`, start it:

```bash
docker compose up -d
docker compose logs -f
```

Optional settings:

| Variable | Default | Use |
|---|---|---|
| `SUBTENSOR_ENDPOINT` | public nodes | your own Bittensor node, as a websocket address |
| `KUBETEE_OWNER_UID` | `0` | the slot that gets the weight that miners do not earn; keep it |

`docker-compose.yaml` opens ports 9100 and 9101 on the server. Keep 9100 closed to the internet. You do not need 9101: remove that line.

## Updates

The image follows the tag `v1`: every new version 1, never a version 2. The compose file also starts Watchtower, which looks for a new image every hour and restarts the validator with it. Watchtower needs Docker 25.0 or later here; for an older Docker, set `WATCHTOWER_DOCKER_API_VERSION=1.40` in `.env`.

Watchtower is no longer maintained, so check from time to time that it runs:

```bash
docker compose logs --tail 20 watchtower
```

Watchtower has access to the Docker socket, which gives it full control of the server. If you do not want that, stop it and update by hand:

```bash
docker compose stop watchtower
docker compose pull validator && docker compose up -d validator
```

To go back to an older version, stop Watchtower, put that version in `docker-compose.yaml` instead of `v1`, and run the second command.

## What it does

It runs a cycle every 6 minutes and sets weights once per epoch (72 minutes):

1. It reads the miners and the settings of SN90 from the chain.
2. It reads the state of the miner clusters.
3. It reads the market data that KubeTEE publishes for this epoch.
4. It reads the rates between TAO, US dollars and Alpha.
5. It decides which miners are ready and what each one is owed.
6. It sets the weights. What miners do not earn goes to the owner's slot, and the chain burns it.

If it cannot read something that it needs, it skips the cycle and the previous weights stay. If a cycle hangs for 15 minutes, the program stops and Docker starts it again.

How miners are paid: [Tokenomics](../docs/TOKENOMICS.md#how-miners-are-paid).

## What you trust

Your validator does the scoring itself, but two of its inputs come from KubeTEE:

- **The state of the miner clusters.** `validator.kubetee.ai` answers two read-only calls, the list of clusters and the servers of a cluster. Your validator signs each call with its hotkey.
- **The market data of the epoch**, one public file.

It does not check hardware evidence of the miners' servers yet.

`validator.kubetee.ai` answers `403` when the signature is missing or wrong, when the hotkey has no validator permit, and for any other call.

## Metrics

Prometheus metrics are on port 9100. The most useful ones:

| Metric | Meaning |
|---|---|
| `kubetee_validator_cycles_total{outcome}` | cycles, `ok` or `skip` |
| `kubetee_validator_skip_total{reason}` | skipped cycles, by reason |
| `kubetee_validator_last_completed_cycle_timestamp_seconds` | time of the last full cycle |
| `kubetee_validator_miners_earning` | miners that earned weight |
| `kubetee_validator_uid_weight{uid}` | the weights |

`validator_metrics.py` has the full list.

## Owner mode

KubeTEE runs one validator in owner mode. It also serves `validator.kubetee.ai`, and it publishes the market data and the [dashboard](https://s3.hippius.com/kubetee-validator/index.html). It needs credentials that are not public.

## Work on the code

From the root of the repository:

```bash
pip install -e ".[dev]"
pytest validator/tests -q
VALIDATOR_HOTKEY_SEED=<mnemonic> python scripts/smoke_proxy.py
```

The last command tests the connection to `validator.kubetee.ai`. The main loop is in `validator.py`, and the scores are in `miner_scoring.py`. Releases: [RELEASE-AND-VERSIONING.md](../RELEASE-AND-VERSIONING.md).
