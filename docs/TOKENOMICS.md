# Tokenomics — Utility Token & DePIN Model

How SN90 (KubeTEE) tokenomics works: where emission goes, how miners are paid, how consumers pay, and why nothing accumulates in a treasury. The README's [Tokenomics](../README.md#tokenomics--utility-token--depin-model) section is the short version. The settings below are the owner's current configuration and can change; the chain is the source for live values.

> **Not legal advice.** The posture described here is design rationale, not legal advice.

---

## In short

- **SN90 Alpha is a utility token** used to pay for confidential compute in a TEE.
- **Consumers pay with Gamma.** Minting Gamma for SN90 buys SN90 Alpha on the open pool and burns it.
- **Miners are paid from emission** at the market price of their GPU class. What they do not earn is burned.
- **Nothing accumulates.** No treasury, no token sales, no discounts, and the owner's position is locked.

---

## Emission split

Each block, the protocol emits SN90 Alpha and splits it by the owner-set emission vector:

```mermaid
flowchart TB
    E["SN90 Alpha emission"]
    E --> O["Owner: 18%<br/>KubeTEE AI LTD"]
    E --> V["Validators and their stakers: 50%"]
    E --> M["Miners: 32%<br/>external operators"]
```

There is no burn, recycle or gamma emission share. Root stakers are paid out of the validator share, so alpha validators and their stakers receive less than the nominal 50%.

KubeTEE decided on 2026-12-20 to favor the stakers of the SN90 token, to improve the economics of the subnet. Three changes carry that decision: validators, and the stakers who delegate to them, receive 50% of emission instead of 41%; miners are paid the market average for their GPU class ([Competitive Pricing](./COMPETITIVE-PRICING.md#the-price-rule)); and what miners do not earn is burned ([below](#how-miners-are-paid)).

The vector is owner-configurable and rate-limited, and every change is visible on chain.

---

## How miners are paid

```mermaid
flowchart TB
    P["Miner share of emission"]
    P --> T["Each miner's USD target:<br/>the market average for its GPU class"]
    T --> Pay["Paid to the miner in Alpha"]
    T --> R["Remainder, set on the owner UID"]
    R --> B["Burned by the chain"]
```

The validator gives each miner a USD target: the market average price of its GPU class, read from Targon, Lium and Chutes ([Competitive Pricing](./COMPETITIVE-PRICING.md#the-price-rule)). It converts that target into Alpha at the live price and pays it from the miner share.

- If the miners' targets add up to more than the miner share, each miner is paid pro rata and nothing is left over.
- Otherwise the remainder is set as weight on the owner UID, and the chain burns it: SN90's `RecycleOrBurn` setting is `Burn`. The owner never receives it.

Miners are scored on provable available capacity, not on utilization, so a miner gains nothing by paying for its own compute.

---

## How consumers pay: Gamma

```mermaid
flowchart TB
    C["Consumer: a subnet, an AI service or an agent"]
    C --> Mint["Mints Gamma for SN90 with TAO"]
    Mint --> Burn["The TAO buys SN90 Alpha on the open pool,<br/>and the Alpha is burned"]
    Burn --> Credit["Gamma credit, valued in US dollars,<br/>in the consumer's deposit"]
    Credit --> Spend["Spends the Gamma at SN90's service"]
    Spend --> Use["Uses confidential compute in a TEE<br/>through the gateway"]
```

Gamma is the chain's service credit, and it is how consumers pay for SN90 today:

1. **Mint.** The consumer mints Gamma for SN90. With TAO, the mint buys SN90 Alpha on the open pool and burns it in the same call; with staked SN90 Alpha, the stake is burned. The credit is valued in US dollars and sits in a deposit at the consumer's hotkey. It cannot be redeemed for TAO or Alpha.
2. **Spend.** The consumer's hotkey spends the Gamma at SN90's service ([`services.json`](https://llm.kubetee.ai/gamma/services.json)), which destroys the credit, then calls the gateway with hotkey-signed requests. The gateway serves that hotkey up to what it has spent.

The chain counts a TAO-funded mint as TAO inflow to SN90. There is no contract or invoice: the service listing, the mint and the spend are on chain, and the price is the published one. Every consumer uses the same call on the same open pool, with no preferential placement and no volume discount.

### All service revenue is burned

Every customer payment rail ends in a permanent burn of SN90 Alpha. Gamma is the only live rail. Payments from Base wait for the bridge between Base and Bittensor proposed in Subtensor ([RaoFoundation/subtensor#3373](https://github.com/RaoFoundation/subtensor/pull/3373), open). Any other rail (Base, Finney TAO, direct Alpha) needs a reviewed, receipt-bound route that acquires SN90 Alpha and burns it before it is enabled.

Spending Gamma destroys only the credit: it is not a second burn of Alpha, and it pays no Alpha or TAO to miners or to KubeTEE. "All service revenue" means customer payments, not the owner share, miner emission or validator rewards.

---

## Burn, not recycle

The chain offers two ways to take Alpha out of circulation:

- **Recycle** returns the Alpha to unissued supply. It delays SN90's emission halvings, and the Alpha can be emitted again later.
- **Burn** destroys the Alpha. The halving schedule is not delayed, and the Alpha is never emitted again.

SN90 burns in both flows it controls: consumer payments and the miner remainder. Neither choice changes SN90's share of TAO emission.

---

## Disclosure: gamma service credit

Earlier emission vectors, from 2026-12-08 to 2026-12-20, included gamma emission shares to sayGM (SN28), Chutes (SN64) and, at first, Desearch (SN22). Each epoch, those shares sold SN90 Alpha into SN90's pool and used the TAO to buy and burn the target subnet's Alpha, crediting Gamma to the owner's deposit on that subnet. The credit pays for the inference and search the gateway uses. It cannot be redeemed for TAO or Alpha, and it is the one owner-held accumulation. The current vector has no gamma share, so no new credit is minted.

SN90 is on root's gamma whitelist, so other subnets' gamma emission shares can buy and burn SN90 Alpha the same way.

---

## Securities Posture — No Treasury

SN90 has no treasury:

- Unused miner emission is burned, never credited to the owner.
- KubeTEE holds no customer deposit or wallet. Unused service credit on the gateway is an obligation to deliver service, and it is accounted for as one.
- No tokens are sold against promises. There are no buybacks, price support or yield programs.
- The owner share is auto-locked on chain, and the owner commits to the chain's perpetual lock, so the position does not decay and is not withdrawn. The lock is a commitment, not a burn: the owner could change it, and the commitment is that it does not.

The disclosed [gamma service credit](#disclosure-gamma-service-credit) is the only accumulation. The design keeps to tokens received under protocol rules and avoids a discretionary treasury that is sold, or deployed for holder benefit.

---

## Corporate Structure

- **KubeTEE AI LTD** owns the subnet: the mechanism, the registration and the owner share.
- **Miners** are external operators. They fund GPU and TEE hardware and compete for the miner share under identical rules. The owner runs no miner.

### What the subnet owner pays for

1. **The KubeTEE CPU confidential cluster** on AMD SEV-SNP, in production and in staging. It runs the gateway (`llm.kubetee.ai`), the MCP servers, the Skills Hub and CoCo Trustee / KBS, the attestation service and key broker (`kbs.kubetee.ai`). A2A (agent-to-agent) is planned on it.
2. **A separate management cluster** that runs Rancher / Fleet for the miner GPU clusters. It is not a TEE today; moving it into a confidential cluster is planned.

The owner share and the gamma service credit support these costs. None of this runs on miner clusters.

### Miners and concentration

Only external miners are onboarded and scored, all under identical rules: same registration cost, same immunity period, no reserved UIDs. Scoring is objective and published, so no validator judgment can favor a miner. The validator set should include parties KubeTEE does not control; a consumer that runs a validator on SN90 scores the compute it buys and shows independence at the same time. A broad set of independent miners, none of them dominant, is the evidence that the network is real.

### Registration fee and collateral

The protocol takes the registration price out of circulation. Bonding part of it as collateral on the miner's own hotkey, and the per-node miner deposit, are Phase 1 decisions ([Miner Deposit](./MINER-DEPOSIT.md)). Collateral would stay on the miner's hotkey: KubeTEE never holds it, and it cannot be confiscated. A miner that stops working stops being scored, and its collateral stays frozen.

---

## The DePIN model

SN90 emission subsidizes the cost of compute, so consumers get confidential compute below market price. Issuance pays for that subsidy, and stakers and holders absorb it. This is DePIN bootstrapping, open to anyone who mints Gamma on the open pool, not a managerial pricing decision.

Over time, consumption burns offset new miner Alpha in circulation. The **crossover** is the point where consumers burn as much SN90 Alpha as miners are paid over the same period. Emission keeps its schedule either way, because burning does not delay the halvings. The metric to watch is the **burn coverage ratio**: SN90 Alpha burned by Gamma mints divided by miner Alpha paid out. It should rise.

Emission subsidies decline over time, so the lasting advantage has to be stack efficiency: more revenue per GPU-hour than VM rental, through Kubernetes bin-packing, TEE attestation and higher utilization.

Risks:

- **Concentration.** If one consumer dominates the Gamma mints for SN90, SN90's inflow depends on its schedule. The consumer base has to be diverse.
- **Subsidy taper.** Consumers should plan for a declining subsidy, not a permanent discount.
- **Wash consumption.** Scoring capacity rather than utilization removes the incentive. The planned demand term in the price rule must be closed before it bears weight ([Competitive Pricing](./COMPETITIVE-PRICING.md#design-demand-driven-target-price-not-implemented)).

---

## What would break the model

1. Withdrawal, diversion or undisclosed handling of the miner remainder instead of the burn.
2. Any accumulation beyond the disclosed gamma service credit.
3. Public messaging that frames Alpha appreciation, rather than compute access, as the reason to hold.
4. Preferential Alpha placement, side letters or volume discounts.
5. The owner disabling the lock or selling its position.

The mechanism holds only as long as what we say about it matches what the chain shows.

---

## Sources

The mechanics were read against Subtensor tag `v600` on 2026-12-20: the Gamma mint and spend, burn and recycle, and credited flow. Live settings, such as the emission vector and `RecycleOrBurn`, are read on chain.

- [Bittensor dTAO Whitepaper](https://bittensor.com/dtao-whitepaper)
- [Emission in Dynamic TAO](https://docs.bittensor.com/dynamic-tao/emission)
- [Gamma guide](https://www.bittensor.com/docs/guides/gamma)
- [Recycling — Learn Bittensor](https://learnbittensor.org/concepts/tokenomics/recycling)
- [Recycling — TaoStats](https://docs.taostats.io/docs/recycling)
- [Canonical rails and the bridge between Base and Bittensor](https://github.com/RaoFoundation/subtensor/pull/3373) — RaoFoundation/subtensor#3373, open
