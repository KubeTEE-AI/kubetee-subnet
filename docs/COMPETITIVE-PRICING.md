# Competitive Pricing & Miner Scoring

This document is the full design behind the README [Validator Scoring & Attestation](../README.md#validator-scoring--attestation) → [Competitive Pricing](../README.md#competitive-pricing) subsection. It explains how the SN90 (KubeTEE) validator prices a GPU-hour against the other Bittensor compute subnets, **Targon (SN4)**, **Lium (SN51)** and **Chutes (SN64)**, and how that price becomes miner weights.

> **Status: live since validator v1.5.0; this document describes v1.6.2 (2026-12-13) with the average rule of 2026-12-20, which is not yet released: until the next release, v1.6.2 applies `max(floor, 1.05 × highest)`.** Every epoch the subnet-owner
> validator reads all three providers and publishes one shared market
> snapshot (`market.json`). Every validator prices each GPU class at
>
> ```
> price[c] = max( floor[c], average( targon[c], lium[c], chutes[c] ) )
> ```
>
> No premium is added, and there is no card ceiling. The code is in `validator/market_snapshot.py`
> (snapshot and rule), `validator/targon_payout_feed.py`,
> `validator/market_pricing.py` (Lium) and
> `validator/chutes_earnings_feed.py`.
>
> **Not implemented:** a per-job-class target price driven by SN90 demand
> (Armada queue depth and wait time), and scoring miners on price
> competitiveness. Those sections are marked **design**.
>
> **Two different price feeds.** The *compensation* feed reads TAO/USD
> from the chain's accepted TAO/USD oracle (Taostats, then CoinGecko, then
> the last good value when the oracle is unavailable or stale) and
> alpha→TAO from the on-chain metagraph (`mg.price`), so the validator can
> size the miner pool in USD. The *competitive* feed above decides what a
> GPU-hour is worth. Both fail **closed**: without a usable value the cycle
> is skipped and the previous on-chain weights stay in place.

---

## Supported GPU classes

SN90 is **Blackwell-only**. The classes priced for miners are:

| Class | GPUs |
|-------|------|
| `B300` | NVIDIA B300 |
| `B200` | NVIDIA B200 |
| `RTX6000` | NVIDIA RTX PRO 6000 Blackwell |

Hopper GPUs (H100, H200) are not rewarded since validator v1.6.0: they are not counted, have no price and earn no weight.

Every price, floor and example in this document is per GPU-hour, in USD.

## Why competitive pricing matters

SN90 sells confidential compute, and miners choose where to put their GPUs. If SN90 pays a B200 node far below the market, the miner moves its capacity to Targon, Lium or Chutes. If it pays far above the market, emission is spent buying capacity the market prices lower, and the [DePIN subsidy ratio](./TOKENOMICS.md) never crosses over.

So SN90 does not fix pay by decree. Each epoch it reads what the three competitors pay for the same GPU class, pays their average, and holds a manual floor under it.

SN90 pays the market average for a GPU class, rather than a premium over its best-paying provider. KubeTEE decided this on 2026-12-20, together with a larger validator share of emission and the burn of what miners do not earn, to favor the stakers of the SN90 token and improve the economics of the subnet.

## The three providers

All three signals are **what a miner of that GPU class earns** on the competing subnet, normalized to USD per GPU-hour. They are public, read-only and need no customer account.

| Provider | Source | Field the validator uses | Per-class rule |
|----------|--------|--------------------------|----------------|
| **Targon (SN4)** | `https://stats.targon.com/api/trpc/statistics.getSnapshot`, the endpoint behind Targon's `/targets` page | `PAYOUT/h` (`unitRate`) per SKU | Highest positive `PAYOUT/h` across the class's SKUs. With none, the Target price (`targetPrice`) of the class's TDX VM row. With no Target price either, Targon gives no price for the class. Maximum (`maxPrice`) is not used (since v1.6.0) |
| **Lium (SN51)** | Lium's public Grafana (`grafana.lium.io`), the "Utilisation and earnings by GPU type, last 7 days" panel of the "Price your GPUs" dashboard, anonymous read. Since v1.6.2 the validator sends that panel's own saved query, unchanged; Lium runs no other query without signing in | **Earned p75**: 95% of the asking price while rented, idle time excluded, 75th percentile over nodes with at least 96 samples in 7 days, at least 3 nodes per type | Highest GPU type in the class. For B300 only `NVIDIA B300 SXM6 AC` counts; B300 PC rows are ignored |
| **Chutes (SN64)** | `api.chutes.ai` (nodes, per-chute miner stats, chute catalog) and the SN64 metagraph from Taostats | 24-hour miner payout per earning GPU-hour, for miners serving TEE chutes | Median over miners of that class |

The previous `stats.targon.com/api/miners` endpoint is retired: it listed only classes with supplied capacity, so B200 and RTX6000 had no live price.

## The price rule

For each class `c`:

```
market[c] = average( targon[c], lium[c], chutes[c] )   # providers without a value, or with zero, are left out
price[c]  = max( floor[c], market[c] )
```

- **Average, not highest.** The class takes the mean of the providers that report it. A provider with no value for the class, or a value of zero, is left out of the average, so one or two providers still give a price.
- **No premium.** The price is the average itself.
- **Manual floor.** The subnet owner sets a USD floor per class, so one thin provider (a class can be a single node on a competitor) cannot drag pay down. A published floor is accepted only inside `[0.5×, 1.25×]` of the compiled-in default for that class.
- **No card ceiling.** If the market average rises above the published card, SN90 pays the market average.
- A class that no provider prices pays its floor. A class with neither a provider value nor a floor is not priced that epoch, and a snapshot with no usable class at all skips the cycle.

### Example: epoch 27125 (2026-12-20)

From the live snapshot of that epoch, priced with the average rule and, for comparison, with the earlier rule `max(floor, 1.05 × highest)`:

| Class | Targon | Lium | Chutes | Floor | Earlier rule | Average rule |
|-------|--------|------|--------|-------|--------------|--------------|
| B200 | 5.192 | 6.080 | 8.301 | 5.00 | 8.716 | 6.524 |
| B300 | 7.788 | 7.125 | 6.616 | 6.00 | 8.177 | 7.176 |
| RTX6000 | 1.200 | 1.567 | 1.425 | 1.20 | 1.646 | 1.398 |

The average is above the floor in each class, so the market sets the price.

### Example: epoch 26889 (2026-12-08)

From the live validator log for that epoch, under the rule then in force (`max(floor, 1.05 × highest)`):

| Class | Floor | Price paid |
|-------|-------|------------|
| B300 | 7.500 | 8.042 |
| B200 | 6.000 | 6.061 |
| RTX6000 | 1.875 | 2.100 |

All three classes priced above their floors, so the market set the price in each.

## One publisher, many readers

If every validator polled the providers itself, they would sample at different moments, compute different prices and set different weights for the same fleet. Instead:

1. The **subnet-owner validator** reads Targon, Lium and Chutes at most once per chain epoch and writes `market.json` (version 3) to a public bucket on [Hippius (SN75)](https://docs.hippius.com/storage/s3/integration) S3. A validator holding the Hippius write key publishes; every other validator reads.
2. **Readers never call a provider.** Each one fetches the snapshot for the **current** chain epoch and prices from it, so every honest validator computes the same prices.
3. The snapshot carries the floors, each provider's per-class values, and a `source_epochs` map. If a provider was unreachable, the publisher may carry its last good observation forward, but it records the older epoch it came from. A carried-forward Chutes sample is explicitly marked `stale`. An old value is never relabelled as new. Lium rates are carried for at most 140 epochs (7 days, the window of the figure itself); after that the snapshot has no Lium value until a read works again.

A reader rejects the whole snapshot if the version is not 3, the epoch is not the current chain epoch, a class is unknown, a value is negative or not a number, a source epoch is later than the pricing epoch, or the Chutes sample does not match its own epoch bucket.

The snapshot is unsigned. It is public aggregate data from public APIs. Its integrity rests on the Hippius write credential (the bucket must grant public **read** only) and on TLS. Prices cannot mint emission: the miner pool is fixed by the chain each epoch, and prices only decide how that pool is split.

### Failure behaviour

| Situation | Behaviour |
|-----------|-----------|
| A provider is unreachable (publisher) | Its last good observation is carried forward, with its older `source_epoch` recorded. Lium: for at most 140 epochs, then it is left out |
| Lium changes its dashboard query or answer (publisher) | Treated as unreachable: the validator does not send a query it has not checked |
| A provider's observation is older than 3 epochs, or the provider is absent | Every validator logs a WARNING and sets `kubetee_market_source_stale{provider}` to 1 |
| No provider usable for a class | The class pays its floor |
| No `market.json` for the current epoch, or it fails validation | Cycle skipped (`skip_total{reason="market"}`); previous on-chain weights persist |
| No TAO/USD from the chain oracle, Taostats, CoinGecko or the last good value, and no published `payout.json` fallback | Cycle skipped; previous on-chain weights persist |

The owner also still publishes `price-card.json` (card, floors and the `targon_pricing` / `lium_pricing` switches) and `payout.json`, the objects that validators older than v1.4.0 read. A v1.4.0+ validator prices only from `market.json`.

## How the price becomes weights

The price is a **scoring input**, not a bill. Each epoch:

1. **Readiness.** Each miner's cluster must pass the infrastructure-readiness gate (a `PROBATION` → `EARNING` reliability state machine).
2. **USD target.** For each ready miner, `target = Σ price[c] × qualifying GPUs of class c × hours per epoch`.
3. **Weight.** `weight = target / miner pool in USD`, where the pool is the miner slot's part of the alpha the metagraph records for the last epoch (`miner / (validator + miner)` from the live emission vector; 32 / 82 since 2026-12-20), priced with the compensation feed. If the targets add up to more than the pool, every miner is paid pro rata (`kubetee_validator_miner_underpayment_ratio` above 1). Otherwise the part of the pool that miners do not earn is set as weight on the owner UID, and the chain burns it (see [Tokenomics](./TOKENOMICS.md)).

Miners are not scored on their own price today: every ready GPU of a class earns the same `price[c]`.

## Design: demand-driven target price (not implemented)

The next step is a target price per SN90 **job class** that also reflects SN90's own demand, so it can become the published resources price per hour for paid jobs:

```
target_price[c] = price[c] × ( 1 + alpha × demand_pressure[c] )
demand_pressure[c] = f( armada_queue_depth[c], wait_time[c] )   # 0..1
```

- `alpha` would be a published, bounded coefficient, the same "programmatic commitment, not discretion" posture as the [no-treasury](./TOKENOMICS.md#securities-posture--no-treasury) policy.
- The formula would be monotonic and published, so anyone can recompute it from the same public inputs.

**Price-competitiveness scoring (design).** Once miners serve jobs, a miner's effective price (emission earned ÷ compute delivered) would be compared to `target_price[c]`: at or below target earns full credit, modestly above earns reduced credit, far above earns none for that class. Undercutting below target would not earn extra, which would restart the below-cash-cost race the subsidy ratio is meant to avoid.

**Wash consumption (open question).** `demand_pressure[c]` is the one term a miner could inflate by submitting its own jobs. The [tokenomics boundary conditions](./TOKENOMICS.md) require self-consumption to be economically neutral, so this term needs a defense before it bears weight: charge the submitter the target price, exclude a miner's own jobs from the signal it benefits from, or cap `alpha` low enough that the gain never exceeds the spend. **Unresolved.**

## Data sources & verifiability

| Signal | Source | How anyone verifies it |
|--------|--------|------------------------|
| Targon payout | `stats.targon.com` snapshot API | Same public endpoint, or `market.json` |
| Lium Earned p75 | `grafana.lium.io` public dashboard | Same public dashboard query, or `market.json` |
| Chutes payout median | `api.chutes.ai` + SN64 metagraph | Same public endpoints, or `market.json` |
| Floors, per-class prices | `market.json` on Hippius S3 | Recompute `max(floor, average of the providers)` from the snapshot |
| Miner pool | Live emission vector + metagraph | Any Bittensor node or indexer |
| SN90 demand (design) | Armada queues | Armada metrics |

The validator exports the inputs and results as Prometheus metrics, including `kubetee_pricing_source`, the emission-vector and miner-pool metrics, and `kubetee_validator_miner_underpayment_ratio`, so the weight vector can be audited end to end.

## Roadmap alignment

- **Phase 0 (shipped):** the USD compensation feed (TAO/USD, on-chain alpha→TAO) and the live Targon supply-side read. Since v1.4.5 TAO/USD comes from the chain's oracle first, with Taostats as a fallback.
- **Shipped since (v1.4.0+):** Lium and Chutes added as providers, the shared three-provider `market.json` with manual floors, and the `max(floor, 1.05 × highest)` rule, replaced on 2026-12-20 by `max(floor, average of the providers)`.
- **Phase 1 (Expansion):** TEE-attestation, Armada job metrics and health added to scoring.
- **Phase 2 (Paid Jobs/Services/Inference):** the demand-driven target price published as the resources price per hour for Alpha / TAO paid jobs, with USDC-on-BASE and TAO-on-BASE billing on top. TAO is live on Base as a Chainlink CCIP-bridged ERC-20 (2026-08-21; [ForeverMoney SN98](https://x.com/forevermoney_ai/status/2090469070248235027)).
- **Phase 3 (Job-Type/Services Growth):** extend the price rule to new job classes as new workload types come online.

## References

- [Targon (SN4)](https://targon.com) and its [stats site](https://stats.targon.com): per-SKU payout
- [Lium (SN51) docs](https://docs.lium.io/intro) and its public Grafana (`grafana.lium.io`): GPU rental earnings
- [Chutes (SN64)](https://chutes.ai): public node, miner and chute APIs
- [Hippius (SN75) S3](https://docs.hippius.com/storage/s3/integration): object store for the published snapshot
- [Bittensor docs](https://docs.bittensor.com/): metagraph and emission data
- [Tokenomics: Utility Token & DePIN Model](./TOKENOMICS.md): subsidy ratio, miner pool, wash-consumption defenses
