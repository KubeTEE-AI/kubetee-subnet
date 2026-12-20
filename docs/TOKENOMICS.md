# Tokenomics — Utility Token & DePIN Model

This document is the full analysis behind the README [Tokenomics — Utility Token & DePIN Model](../README.md#tokenomics--utility-token--depin-model) section. It covers the economic design of SN90 (KubeTEE) Alpha: the current emission vector and gamma emission shares, recycle vs burn, securities posture, TAO on Base, the cross-subnet consumption loop, the vertically-split corporate structure, and the DePIN subsidy trajectory.

> **Not legal advice.** The securities analysis below is engineering design rationale, not legal advice.

---

## Overview

> **Phase 1 direction:** all customer/service revenue follows the Alpha burn path described below. The Gamma rail is live (a customer's Gamma mint for SN90 burns SN90 Alpha); the other rails are not implemented. Unused miner emission follows its own protocol path: since 2026-12-20 it is burned under SN90's `RecycleOrBurn` setting. Each other payment rail still requires reviewed, tested implementation and explicit financial-operation approval.

SN90 (KubeTEE) Alpha is a **utility token consumed to access confidential compute**, not a security. The design follows a DePIN subsidy model:

- External inference demand buys Alpha on the **open market** and spends it to consume compute. TAO — the asset swapped for Alpha — is now also **live on Base** as a Chainlink CCIP-bridged ERC-20 (2026-08-21; see [TAO on Base](#tao-on-base)).
- Spent Alpha is **burned** irreversibly, rather than recycled to replenish future issuance. This is the owner-selected Phase 1 direction for service revenues. It is live for Gamma only; no live Alpha/USDC payment/burn flow is implied. SN90's **configured** emission vector (since 2026-12-20) is 18% owner / 50% validators / 32% miners, with no gamma emission share; the vector set on 2026-12-14 was 18% / 41% / 40% / 1% gamma emission shares to other subnets, from 2026-12-08 to 2026-12-14 it was 18% / 41% / 33% / 8%, and the chain default it replaced on 2026-12-08 is 18% / 41% / 41%. The vector is owner-set and changeable, not an immutable protocol guarantee (see [Current emission vector](#current-emission-vector-and-gamma-emission-shares)).
- No entity sells tokens against promises, holds custody of a customer Gamma deposit or wallet, or accumulates an operational treasury from unused miner emissions. A V1.3 service-credit balance is an obligation to deliver service, not custody of the customer's chain deposit, and is covered explicitly below. All unused miner emission is burned; the owner-cut position remains owner-held under a non-decaying lock commitment. There is one disclosed owner-held accumulation: the [gamma service credit](#disclosure-gamma-service-credit) that SN90's gamma emission shares buy on other subnets. Owner and miner protocol income arrives through protocol emission; the owner's also includes that credit. If separately implemented and approved, direct customer receipts (for example x402 USDC) are a distinct receipt path requiring explicit payee custody, burn-route and accounting review—not proof of an operational treasury or of a currently enabled payment service.

The goal is a token whose value narrative is **compute access**, verifiable on-chain by anyone — the cleanest fact pattern for a utility-token / DePIN classification.

---

## Current emission vector and gamma emission shares

### The configured vector

On 2026-12-20 the SN90 owner set this emission vector. The earlier vectors are kept for reference:

| Slot | Share of new SN90 emission since 2026-12-20 (block 9,765,262) | Set 2026-12-14 (block 9,722,881) | 2026-12-08 to 2026-12-14 (block 9679905) |
|---|---|---|---|
| Burn | 0% | 0% | 0% |
| Recycle | 0% | 0% | 0% |
| Owner | 18% | 18.0% | 18.0% |
| Validator | 50% | 41.0% | 41.0% |
| Miner | 32% | 40.0% | 33.0% (then the chain minimum, `MIN_MINER_EMISSION`; runtime 505 no longer enforces it) |
| Gamma emission shares | none | 1.0% in total: SN28 (sayGM) 0.5%, SN64 (Chutes) 0.5% | 8.0% in total: SN28 (sayGM) 3.75%, SN64 (Chutes) 3.75%, SN22 (Desearch) 0.50% |

Between block 9,760,440 and block 9,765,262, both on 2026-12-20, the gamma shares of the 2026-12-14 vector were removed and the vector was 18 / 41 / 41.

Root stakers are paid out of the validator slot. Under the 2026-12-20 vector they receive about 17.7% of SN90's emission, which leaves about 32.3% for alpha validators and the stakers who delegate to them.

KubeTEE decided on 2026-12-20 to favor the stakers of the SN90 token, to improve the economics of the subnet. Three changes carry that decision: validators, and the stakers who delegate to them, receive 50% of emission instead of 41%; miners are paid the market average for their GPU class ([Competitive Pricing](./COMPETITIVE-PRICING.md#the-price-rule)); and what miners do not earn is burned ([below](#effect-on-miner-pay)).

The 2026-12-08 vector replaced the chain default `[0%, 0%, 18%, 41%, 41%]`. The 2026-12-14 shares are rounded: on chain they read owner 17.9995%, validator 41.0002%, miner 40.0002%. The chain stores each part as a u64; the parts sum to exactly 2^64 − 1. The vector is owner-configurable and rate-limited. It is the current configuration, not a protocol guarantee, and it can change again.

### What a gamma emission share does

Under subtensor runtime 499 (tag `v499`, live on Finney when this was checked on 2026-12-08; Finney ran runtime 502 on 2026-12-11, and these mechanics were not re-checked against it), each epoch, for each share:

1. The SN90 alpha for that share is sold into SN90's own pool, within a 2% price band.
2. The TAO buys the target subnet's alpha, and that alpha is burned.
3. Gamma credit is minted to the SN90 owner coldkey's deposit at the owner hotkey on the target subnet.

A target must be on root's gamma whitelist.

Current status:

- The deposits on the target subnets are paused (daily spend cap 0). No service has been paid from them yet.
- SN90 itself is on root's gamma whitelist (read 2026-12-20), so other subnets can route gamma emission shares to SN90.
- Separately, SN90's own Gamma service ([`llm.kubetee.ai/gamma/services.json`](https://llm.kubetee.ai/gamma/services.json)) is live. That is the inbound direction: a customer's Gamma mint for SN90 burns SN90 Alpha ([below](#what-all-service-revenue-is-burned-means)). The shares above are outbound: for SN90 they are an emission-funded sale of SN90 Alpha, not a burn of it.

### Disclosure: gamma service credit

The gamma emission shares create one owner-held accumulation, disclosed here. The no-treasury statements later in this document are narrowed to account for it.

- **Amount.** 1% of new SN90 emission under the vector set on 2026-12-14, as the configured gamma shares; 8% from 2026-12-08 to 2026-12-14. The vector set on 2026-12-20 has no gamma share, so no new credit is minted while it stands; credit minted earlier stays in the owner's deposits. No dollar value is promised or stated.
- **Targets.** SN28 (sayGM) and SN64 (Chutes). SN22 (Desearch) was a target from 2026-12-08 to 2026-12-14; credit minted there in that period stays in the owner's deposit on SN22.
- **Holder.** The SN90 owner coldkey's Gamma deposits on those subnets.
- **Funding.** Each epoch, emission-minted SN90 Alpha is sold into SN90's own pool, and the TAO buys and burns the target subnet's Alpha.
- **Use.** The credit pays only for those subnets' services that KubeTEE consumes (search, inference). It cannot be redeemed for TAO or Alpha. It can be transferred between coldkeys under runtime 499 (`do_transfer_gamma`). It does not expire; it is lost only if the target subnet is dissolved.
- **Ceiling.** There is no ceiling today. The owner sets the shares and can change them, and every change is visible on chain.

### Effect on miner pay

The validator sizes the miner pool from the live vector (v1.5.0): `Emission[] × miner / (validator + miner)`, where `Emission[]` is the alpha the metagraph records for the last epoch. Since 2026-12-20 that is 32 / 82 ≈ 0.3902; it was 40 / 81 ≈ 0.4938 under the vector of 2026-12-14, 33 / 74 ≈ 0.4459 from 2026-12-08, and 0.5 at 41/41. Because `Emission[]` describes an epoch already emitted, the pool lags a vector change: the first epochs after a change are still sized from emission under the old vector. The validator sets weights only after a fresh, valid read of the vector.

When miners' combined USD targets exceed the pool, each miner is paid pro rata under its target and nothing remains for the owner UID. Otherwise the remainder goes as weight to the owner UID, and the chain burns it: SN90's `RecycleOrBurn` setting is `Burn` since 2026-12-20 (read at block 9,765,271); it was `Recycle` before. Burned alpha is destroyed and still counts toward SN90's alpha issuance, so the alpha halving schedule is not delayed and that alpha is never minted again. Recycled alpha would have been subtracted from issuance and emitted again later. Neither setting changes SN90's share of TAO emission, and the chain applies no emission penalty for withheld miner emission ([Three distinct burn/recycle paths](#three-distinct-burnrecycle-paths)).

---

## Phase 1 revenue direction: all service revenue is burned

The selected **Gamma-aligned service-revenue burn direction** covers every customer/service payment rail. **The Gamma rail is live: a customer who mints Gamma for SN90 burns SN90 Alpha, and spends it on SN90's Gamma service. Every other rail (USDC-on-Base, TAO-on-Base, Finney TAO, direct Alpha) is work in progress and is not enabled.** The subnet, emissions-backed miner/validator cooperation and the separate path for unearned miner emission (burned under `RecycleOrBurn`) remain unchanged. The protocol's `RecycleOrBurn` setting for miner emission is independent of customer-service settlement.

### What "all service revenue is burned" means

- **Gamma (live).** Customer Gamma for SN90 burns SN90 Alpha at mint time, under runtime 499:
  - A TAO-funded mint (`do_mint_gamma`) swaps the customer's TAO into SN90's pool, records the TAO inflow, and burns the Alpha bought (`buy_and_burn_alpha` → `burn_subnet_alpha` → `AlphaAssets::burn_alpha`). This is a burn: the Alpha is not returned to unissued supply.
  - A stake-funded mint (`do_mint_gamma_with_stake`) burns the customer's staked SN90 Alpha directly.
  - The customer then spends the Gamma on SN90's service with `spend_gamma`. That destroys the credit, not another batch of Alpha.
  - SN90's Gamma service is published at [`llm.kubetee.ai/gamma/services.json`](https://llm.kubetee.ai/gamma/services.json). Snapshot of all-time totals on Taostats as of 2026-12-08: 18 mints (about 20.05 Gamma minted, about 10.02 SN90 Alpha burned, about 0.122 TAO used), 18 spends (about 9.52 Gamma) and 13 deposits.
- **Other rails (design target).** For paid compute, inference, tool, agent and other customer-service revenue on any other rail, the target is accounting in approved payment units, acquisition of SN90 Alpha as required by the rail, and permanent Alpha burn. These flows are not implemented or enabled yet; the exact split and route remain under active development. Direct Alpha receipts are intended to use `burn_alpha`-equivalent recognized operations once implemented.
- USDC-on-Base, TAO-on-Base, Finney TAO, or any future payment rail require a separately reviewed, atomic, receipt-bound and audited route to Alpha acquisition and permanent burning. Such automation is **not implemented**; the Gamma burn above does not cover these rails, and neither does the `recycle_or_burn` setting.
- "All revenue" means customer/service revenue in this milestone, not automatic destruction of owner 18% emissions, miner emissions, validator rewards, locked registration collateral, or unearned miner-weight remainder. Expanding that boundary would require a different owner policy and technical/financial design review.

### Gamma and operating-cost boundaries

The [Gamma Integration Standard V1.3](https://gist.github.com/mcjkula/a10336ddc42efad8e344175049b35074),
reviewed on 2026-11-28 at revision `c838cc8ccb665315b9c7038d696a38dc66fabb64`,
specifies the customer-signed spend, hotkey-only access, whole-product discovery,
total spendable balance, and five-step mainnet acceptance flow. SN90's Gamma
service follows it and is live; the standard itself is the specification, not
the evidence. Evidence is the published service manifest and the on-chain mint,
burn and spend records.

The [official Gamma guide](https://www.bittensor.com/docs/guides/gamma) states that a TAO-funded mint buys the subnet's Alpha and burns it; a stake-funded mint burns the existing Alpha position. One dollar-denominated credit is created at protocol valuation. Gamma is nonredeemable: there is no path back to TAO or Alpha. Under runtime 499 a Gamma balance or deposit can be transferred to another coldkey (`do_transfer_gamma`). Under the v493/V1.3 spend path, the customer's own hotkey signs fee-free `spend_gamma`, destroying Gamma and increasing `GammaSpent(netuid, service, hotkey)`; no Alpha or TAO is paid to the service. KubeTEE must therefore not advertise a customer spend as a second Alpha burn, direct miner payout, automatic burn of unrelated revenue, or automatic operator cash flow.

The service reconciles **finalized** total growth at each publisher hotkey, targeting visibility within about 10 finalized blocks. Its hotkey-keyed `credited_usd/used_usd/remaining_usd` decimal balance aggregates **all** funding sources; `remaining_usd` is total spendable USD, not only Gamma. `RegisteredSubnetCounter` moves the on-chain crediting baseline back to zero after subnet re-registration; it is not shorthand for arbitrarily mutating remaining customer service credit. A subnet-removal block requires the previous block's final totals plus that block's `GammaSpent` events, as specified in `subtensor/docs/guides/services.mdx`. Each request uses `btauth/1` with the service hotkey as receiver, trusted signer schemes, exact raw-body verification and shared replay storage. The customer's deposit/private key never enters KubeTEE, and KubeTEE submits no customer-spend transaction. Credit is checked before work.

Unused service credit is an obligation to deliver service, distinct from holding a customer's on-chain Gamma deposit or an operational treasury. Its financial/accounting characterization requires separate review rather than a blanket "no customer balance" claim.

**Inbound and outbound Gamma are different flows.** Inbound, a customer's Gamma mint for SN90 burns SN90 Alpha (above). Outbound, SN90's own gamma emission shares (none since 2026-12-20; 1% in the vector of 2026-12-14, 8% before) *sell* emission-funded SN90 Alpha into SN90's pool each epoch, and the TAO buys and burns the **target** subnet's Alpha (SN28 and SN64; SN22 until 2026-12-14) to credit the owner's deposit there ([Current emission vector](#current-emission-vector-and-gamma-emission-shares)). For SN90 the outbound flow is an emission-funded sale, not a burn of SN90 Alpha. If root whitelisted SN90 as a gamma target, other subnets' gamma emission shares would buy and burn SN90 Alpha the same way; SN90 is not whitelisted today.

### Consequence for the economics analysis

Permanent burning does not restore consumed Alpha to unissued issuance. Customer revenue cannot be described as refilling a miner-emission budget or achieving the consumption-recycle crossover modeled later in this document.

The network remains emission-funded under its configured miner/validator/root and owner split. Any operating-disbursement mechanism, reserve policy, litigation/accounting analysis or operating-cost claim requires a distinct design. Scarcity preference alone is not a sustainable operator-revenue model.

---

# Retained background: consumption-recycle design analysis

The remainder of this document analyzes a **consumption-recycle design and
its original economic projections**. It is retained to explain protocol
mechanics and the rationale behind the current choice; it is not the current
Phase 1 service-revenue policy. Sections such as "the spend leg", "The
flywheel", and "Net issuance and the crossover" describe the recycle model's
draft direction. Customer/service revenue follows the burn direction above.
Protocol mining operations and the burn of unused miner emission remain
separate flows.

## Recycle vs Burn

This is the reference comparison of burn and recycle protocol operations.
The selected customer-revenue path is burn; unused miner emission is a
separate flow, also burned since 2026-12-20.

### Mechanics

For a subnet's **Alpha**, burning removes tokens irreversibly but leaves both `SubnetAlphaOut` and `TotalAlphaIssuance` unchanged. Recycling also removes tokens from circulation, but it decreases `SubnetAlphaOut` and `TotalAlphaIssuance` by the recycled amount, restoring their capacity for future emission. This is the distinction between a token being gone and being returned to unissued supply.

The amount of Alpha a subnet emits per block is derived from its Alpha issuance through an issuance-driven halving curve. At each halving threshold the rate falls by half. Recycling Alpha therefore slows progress toward those thresholds and extends the emission runway; burning does not. This is an **Alpha** mechanism: burning or recycling a subnet's Alpha does not change the TAO issuance input used for the network-wide TAO emission curve.

### Three distinct burn/recycle paths

"Burn" and "recycle" are used for three different operations in this model. Combining their numbers would misstate the supply effects:

1. **Customer-service revenue.** The selected Phase 1 direction acquires Alpha for each settled payment and burns it irreversibly using the reviewed mechanism for that rail. **Gamma is the live mechanism**: a customer's Gamma mint for SN90 burns SN90 Alpha, and the later spend destroys only the credit. Direct Alpha receipts and USDC/TAO exchanges are not claimed live.
2. **Unused miner emission.** The validator's USD-denominated scoring assigns the unearned remainder as weight on the owner UID. The protocol does not pay that remainder to the owner: under SN90's `RecycleOrBurn` setting, `Burn` since 2026-12-20 (read at block 9,765,271; `Recycle` before), it is burned. Burned alpha is destroyed and still counts toward SN90's alpha issuance, so the issuance-driven halving is not delayed and that alpha is never minted again; recycled alpha would have been subtracted from issuance and emitted again later. The withheld proportion is recorded in `MinerBurned`, under either setting. Until runtime 505 the chain multiplied SN90's cross-subnet emission share by `1 − MinerBurned`, so withholding carried an emission penalty under either setting. Runtime 505 removed that scaling, and under runtime 600 (tag `v600`) withheld miner emission still enters no stage of the subnet's TAO share: `MinerBurned` is only recorded. `RecycleOrBurn` changes neither SN90's share of TAO emission, nor payouts, nor liquid supply, only `SubnetAlphaOut` / `TotalAlphaIssuance` and through them the halving timing. The setting is changed with `AdminUtils.sudo_set_recycle_or_burn` (owner coldkey or root, rate-limited); the emission vector's burn and recycle slots are a separate lever. Whenever miners' USD targets exceed the pool, there is no remainder ([Effect on miner pay](#effect-on-miner-pay)).
3. **Per-block emission-weight slots.** A subnet has a `[burn, recycle, owner, validator, miner]` vector, plus any gamma emission shares (runtime 499), controlling that block's new Alpha emission. The burn and recycle slots are configured shares of **new emission**, not a limit on recycled customer spend or registration fees. The chain default is `[0%, 0%, 18%, 41%, 41%]`; SN90's configured vector since 2026-12-20 is `[0%, 0%, 18%, 50%, 32%]` with no gamma emission share (earlier vectors [above](#current-emission-vector-and-gamma-emission-shares)). The owner can change it subject to protocol bounds and rate limits. Root holders are paid out of the validator slot, so the amount available to Alpha validators is about 32.3% of emission, not the nominal 50%.

**The emission slots are separate from customer-revenue settlement.** Until runtime 505 the per-block emission-weight vector capped the **combined burn and recycle shares at 33% of new emission**; runtime 505 no longer enforces that cap. Neither rule ever limited a direct receipt's `burn_alpha` operation. This distinction matters for the selected service-revenue burn path: it must not be confused with choosing an emission-slot percentage or with the `RecycleOrBurn` treatment of unused miner emission. Customer-service revenue is not redirected to replenish future miner issuance.

### Where "recycle instead of burn" does not buy anything

Choosing between recycle and burn of tokens is **not an emission-share optimization**: it changes supply, not the fact that the flow is recirculated. Emission weights and miner incentives determine where and how much emission goes; until runtime 505 a separate cross-subnet `MinerBurned` adjustment also applied. Neither operation should be described as increasing SN90's emission share. In particular, `RecycleOrBurn` does not change `MinerBurned`: the protocol counts a recycled owner-UID remainder toward the withheld proportion exactly as it counts a burned one.

### Where it does matter

- **Alpha emission runway.** Recycling reduces the Alpha issuance input to SN90's emission curve and delays its issuance-driven halvings, preserving the ability to fund future miner emissions. Burning does not rewind that input. The corresponding trade-off is that recycled Alpha can be emitted again. This says nothing about TAO's emission schedule.
- **Price support.** Burning and recycling remove the same Alpha from circulation now, so the immediate liquid-supply effect is identical. The difference is only whether issuance capacity is restored: recycling decrements `SubnetAlphaOut` and `TotalAlphaIssuance`, so the amount can be emitted again later; burning does not reduce `SubnetAlphaOut` and restores nothing. Burn is the stronger scarcity signal precisely because it is terminal.

The choice is a **sustainability versus terminal-scarcity trade**: recycle optimizes the network's long-run Alpha emission budget and future miner compensation; burn optimizes irrevocable holder scarcity.

SN90 burns unused miner emission since 2026-12-20: its halving stays on the issuance schedule, and the burned alpha is not available to be emitted again.

### Why the recycle comparison is retained

The comparison illustrates a sustainability versus terminal-scarcity trade: recycling consumption could fund future miner emissions, whereas burning cannot replenish that budget. SN90 has selected the burn direction for service revenue and, since 2026-12-20, for unused miner emission. This remains explanatory background, not an approval for automatic cross-rail buybacks, direct miner payments or miner-emission policy changes.

### Registration collateral can change where the registration fee goes (Phase 1)

Subtensor v437 adds a third possible destination for the registration price. With a nonzero `CollateralLockShare` (p), only the `(1 − p)` share is destroyed; the `p` share is **staked to the registering hotkey and locked**, then released back to withdrawable stake at `CollateralDrainRatio` (k) Alpha per Alpha of emission that hotkey earns.

**SN90's configured default is p = 0 in Phase 0** (verify the live registration parameters before describing deployed behavior). For the pinned Subtensor implementation, this is not an either-burn-**or**-recycle choice for the same Alpha: the TAO registration payment is swapped for Alpha, the burn-share Alpha is removed by directly decrementing `SubnetAlphaOut`, and the TAO registration charge is separately recorded through `RAORecycledForRegistration`. A nonzero `p` instead assigns the collateral share to the miner's registering hotkey. The **10 TAO per node deposit** miners will post directly onto their own hotkeys is **not collected in Early Access** — it is a validator-enforced requirement rather than a registration split, implemented in [Phase 1](../README.md#phase-1--expansion) (see [Miner deposit](../README.md#miner-deposit-registration-collateral)). Bonding a share of the registration price is also a [Phase 1](../README.md#phase-1--expansion) decision, because choosing `k` requires per-miner emission data the subnet does not have yet.

Three consequences worth stating plainly, because collateral is easy to mistake for a fee or a bond a platform holds:

- **It is not revenue and it is not a treasury.** The locked Alpha sits on the *miner's own* hotkey. KubeTEE never holds it, no KubeTEE key can move it, and it never appears on anyone's balance sheet. It does not touch the no-treasury posture above.
- **It is not slashable.** Bittensor has no confiscation extrinsic. A miner that breaches the SLA stops being scored, which stops its emission, which stops the lock draining — the deposit **freezes** on the miner's hotkey rather than transferring to anyone. Nobody is enriched by another miner's failure, so the mechanism creates no incentive to get rivals disqualified.
- **It would reduce the burned Alpha share of registration.** This is the one that matters for the model above, and the reason it is a deliberate Phase 1 decision rather than a default. With nonzero `p`, part of the purchased Alpha remains locked to the miner instead of being destroyed through the registration burn path; unburned Alpha from the swap remains outstanding and can be returned to the pool when unstaked. Set against that: a miner's route to recovering the collateral lock is constrained by the contract's drain rules as that hotkey earns emission, so collateral becomes a **claim contingent on doing the work** rather than an immediate disposable fee — closer to, not further from, the commodity framing above. The separate TAO burn/recycling record must not be relabeled as though the same Alpha were both burned and recycled.

---

## Securities Posture — No Treasury

SN90 has **no operational treasury funded by unused miner emissions**. Unearned miner emission is burned by protocol rules rather than diverted into an entity-controlled treasury. This does not imply zero service-credit liability: a V1.3 service may owe delivery against recorded unused customer credit after the customer's Gamma spend is finalized. That credit is distinct from customer-deposit or wallet custody and must be accounted for explicitly rather than denied. Two owner-held positions exist and are disclosed. The owner-cut Alpha accrues to the owner and is covered by the non-decaying lock policy below; it is not represented as burned or ownerless. From 2026-12-08 the [gamma service credit](#disclosure-gamma-service-credit) accumulated on SN28 and SN64 (and, from 2026-12-08 to 2026-12-14, on SN22), funded by selling emission-minted SN90 Alpha into SN90's pool, with no ceiling; the vector set on 2026-12-20 has no gamma share. The no-treasury claim is therefore narrow: no treasury funded by unused miner emission (that remainder is burned and never credited to the owner), no customer deposit or wallet custody, and no token sales against promises. It is not a claim that nothing accumulates, that the owner holds no asset, or that the system has zero discretion anywhere.

The SEC/CFTC interpretive release (Release No. 33-11412, March 17, 2026) applies the Howey test to **transactions** rather than assets themselves, and addresses how a non-security crypto asset may become subject to, and cease to be subject to, an investment contract. The question is not "is Alpha a security" but "do any of our practices create a scheme where purchasers reasonably expect profits from our managerial efforts." SN90 keeps unused miner emission out of any treasury and discloses the one owner-held accumulation that does exist (the gamma service credit).

### Fact patterns the no-treasury design avoids

1. **Receiving emissions (safe).** The release includes explicit safe harbors for protocol mining, staking, and airdrops — tokens received programmatically per protocol rules are not the problem. Under SN90's configured vector, the subnet owner's 18% and miners' 32% both arrive protocol-side, and the gamma shares of earlier vectors arrived as protocol-minted credit on the target subnets; validators determine individual miner allocations by published scoring rather than paying miners from a KubeTEE treasury. Passive accrual to a wallet is hard to attack.
2. **Accumulating and holding a discretionary position (avoided for unused miner emission).** A large discretionary insider position is a Howey factor (common enterprise, reliance on a promoter). A dormant treasury sits as ammunition for the argument that value depends on what you will do with it. Unused miner emission creates no such position. The [gamma service credit](#disclosure-gamma-service-credit) is an owner-held position: it is non-redeemable and usable only for the target subnets' services, and it is disclosed so it can be characterized on its facts.
3. **Selling treasury to fund operations (avoided for unused miner emission; the gamma conversion is disclosed).** Emissions → sell → servers and salaries is functionally a continuous primary distribution funding the enterprise; if buyers reasonably expect the funded development to drive token value, those sales transactions start to look like investment contracts — even while secondary trading of the same token stays commodity-like. The token can be a digital commodity and treasury sales can still be securities transactions. Unused miner emission is not sold this way. The gamma conversion is, however, a protocol-executed sale of newly emitted SN90 Alpha into SN90's pool, whose proceeds buy services KubeTEE consumes ([gamma service credit](#disclosure-gamma-service-credit)). It is disclosed here; its characterization is for counsel.
4. **Deploying treasury for holder benefit (avoided entirely).** Buybacks, price support, liquidity backstops, yield programs, "treasury works for the community" messaging — anything that positions discretionary decisions as the value driver walks directly into the "expectation of profits from the essential managerial efforts of others" prong. KubeTEE makes no such deployment. The [gamma service credit](#disclosure-gamma-service-credit) has no redemption path to TAO or Alpha under runtime 499 and is spendable only on the target subnets' services; KubeTEE does not use it for buybacks, price support or yields.

### Why burning unused miner emission keeps the no-treasury posture

Durbin's programmatic purchase-and-burn model is extreme precisely because it removes the entire category: no accumulation, no discretion, nothing to mischaracterize. Burn makes consumption **terminal**: no beneficiary, no residual claim anywhere.

Unused miner emission is burned the same way since 2026-12-20: no treasury is funded from it, no key receives it, and no residual claim on it remains. The burned alpha is destroyed and still counts toward SN90's alpha issuance, so it is never emitted again. The configured vector (18/50/32 since 2026-12-20; earlier vectors in [Current emission vector](#current-emission-vector-and-gamma-emission-shares)) is not immutable, and validators do exercise bounded scoring discretion. The load-bearing property is **no discretionary custody, resale, buyback, or deployment of accumulated tokens**, not the choice of burn over recycle and not a fiction of zero discretion anywhere in the system. Until 2026-12-20 the setting was recycle, which kept the same posture for that flow by returning the alpha to unissued supply for later emission under the chain's rules. The disclosed [gamma service credit](#disclosure-gamma-service-credit) is a separate, owner-held accumulation and is not covered by this argument.

### Mitigants

- Token is already functional (used per its programmatic utility on a functional system).
- No fundraising framing, no roadmap promises tied to sales.
- Arm's-length OTC disposal of any emission the owner entity does liquidate.
- Disclosure — especially important for a related-party structure.
- No staking of accumulated balances for yield (would add a passive-income feature on top).

### Owner position with non-decaying lock

The subnet owner — **KubeTEE AI LTD** (owns the mechanism, the $198k (≈1,003 TAO) subnet registration, and the configured 18% owner emission stream; no token sales against promises, no customer-deposit/wallet custody, no unused-emission treasury — all unused miner emission is burned; the [gamma service credit](#disclosure-gamma-service-credit) is disclosed separately; see [Corporate Structure](#corporate-structure-vertically-split)) — commits to enabling the chain's **perpetual lock** on its SN90 position and to auto-locking its owner-cut Alpha.

This is a real on-chain mechanism, not merely an off-chain re-locking script:

- The owner coldkey can enable `set_perpetual_lock(netuid, true)`. While enabled, its individual locked Alpha mass does not decay; ordinary locks decay by default.
- With `OwnerCutAutoLockEnabled` enabled, the coinbase owner-cut distribution automatically calls the lock operation for the retained owner-cut Alpha. This prevents that Alpha from arriving as an immediately withdrawable liquid payout.
- The lock is a **non-decaying commitment device, not a burn**. The same owner coldkey can call `set_perpetual_lock(netuid, false)` to restore decay, and the owner/root can change the auto-lock configuration subject to protocol controls. The commitment is that KubeTEE does not do so and does not otherwise withdraw the position. A liquid position under an unwithdrawable key would be different; this chain setting does not establish that.

It complements the no-treasury posture on the owner side but is not a substitute for it. Owner-cut Alpha still accrues to the owner coldkey before it is locked: the mechanism makes it non-decaying and illiquid rather than recycling it or placing it in a third-party trust. KubeTEE's commitment therefore limits owner exit and discretionary liquidation; it does not mean the owner has no position, no economic upside, or no ability to change configuration.

A perpetual Alpha lock also reduces circulating float and uses no burn or recycle emission-weight slot. Those are genuine advantages over allocating a large burn share. A locked balance nevertheless remains an owned asset and a treasury-like policy commitment; it cannot be presented as burn-equivalent, as an irreversible no-disposal guarantee, or as removing the concentration and incentives considered in this analysis.

---

## TAO on Base

**TAO is live on Base** as of 2026-08-21 — announced by [ForeverMoney (SN98)](https://x.com/forevermoney_ai/status/2090469070248235027). It is a Chainlink **CCIP-bridged ERC-20** of native Finney TAO, not a new token and not liquid-staked xTAO (Project Rubicon). Same asset, two rails.

| | Finney TAO | TAO-on-BASE |
|---|---|---|
| Chain | Bittensor (Subtensor) | Base (Coinbase L2) |
| Form | native `TAO` | ERC-20 `TAO` |
| Contract | — (native) | [`0xf3081494b87e8d5fb7960f066e931d1d0e6e3d67`](https://basescan.org/token/0xf3081494b87e8d5fb7960f066e931d1d0e6e3d67) |
| Bridge | — | Chainlink CCIP via [forevermoney.ai](https://forevermoney.ai/) |
| Spot market | SN dTAO pools (TAO ↔ Alpha) | Aerodrome TAO/USDC |

What this changes for SN90:

- **Acquisition is no longer Bittensor-wallet-only.** A consumer (or a consuming subnet's treasury) can buy TAO from USDC or ETH in any Base wallet, then CCIP-bridge to Finney and swap into SN90 Alpha on the open pool. The "must download a Bittensor wallet first" friction that kept EVM capital off-subnet is gone.
- **Phase 1 billing gets a native Base settlement asset.** The Early Access path is Alpha / Finney TAO; demand-side paid jobs at a resources price per hour are a [Phase 2 roadmap item](../README.md#phase-2--paid-jobsservicesinference). Phase 1 adds **USDC-on-BASE and TAO-on-BASE** customer-initiated payment/credit. The USDC→TAO hop is now a Base DEX swap (Aerodrome), not a custom KubeTEE bridge. The earlier retained model recycled on Finney: USDC-on-BASE (or TAO-on-BASE) → CCIP → Finney TAO → SN90 Alpha → spend → recycle. The selected Phase 1 customer-service direction is burn, and Gamma spends themselves burn Gamma rather than buying and recycling another batch of Alpha.
- **TAO-on-BASE does not change the no-treasury / no-discount posture.** TAO-on-BASE is another on-ramp onto the same open-pool acquisition leg. There is still no preferential Alpha placement, no volume discount, and no KubeTEE-held customer Gamma deposit. Any separately implemented service-credit obligation remains explicit, as described above. A Base wallet buying TAO on Aerodrome and a Finney wallet swapping TAO for Alpha are the same economic act.

What this does **not** change: SN90 Alpha is still the access ticket; the retained background model recycled spent Alpha on Finney, while the current Phase 1 service-revenue direction is burn; SN90's emission split is the configured vector (18% owner / 50% validators / 32% miners since 2026-12-20; 18 / 41 / 40 / 1% gamma emission shares in the vector of 2026-12-14; 18 / 41 / 33 / 8 from 2026-12-08; chain default 18 / 41 / 41), with root holders paid out of the validator slot. Bridged TAO is a representation of Finney TAO, so circulating supply on Base is locked on Finney — it does not mint extra TAO. The retained background references to recycling spent Alpha below describe the earlier model; the reviewed Phase 1 service-revenue direction above selects burn.

---

## Cross-Subnet Consumption Loop

### The protocol-native (no-invoice) model

The cleanest structure is the **protocol-native model**: SN90's Alpha is the access ticket to the compute; any other subnet or AI service (e.g. an inference subnet like SN64 / Chutes) acquires it on the open market and spends it to consume. No bilateral paper anywhere.

**Securities-wise this is the strongest possible fact pattern for SN90.** The absence of a contract is not a gap — it is the feature. There is no bilateral scheme to characterize as an investment contract, just spot acquisition of a token followed by its consumptive use, which lands squarely in the release's carve-out that securities laws generally do not apply to items purchased for use or consumption.

Better still, it upgrades SN90's own token classification: an Alpha that **must be spent to obtain compute** is a token with genuine programmatic utility on a functional system — precisely the digital-commodity definition — rather than a token whose only story is speculation. Demand from subnets and AI services gives organic, verifiable consumption.

### The flywheel

```mermaid
flowchart LR
    Cust["External customers<br/>pay fiat for AI services"] --> Cons["Subnets & AI services<br/>(e.g. SN64 / Chutes inference)"]
    Base["BASE L2<br/>USDC / ETH"] -->|"Aerodrome swap"| BaseTAO["TAO-on-BASE<br/>CCIP ERC-20"]
    BaseTAO -->|CCIP bridge| Cons
    Cons -->|swap TAO for Alpha<br/>on open pool| Pool["SN90 Alpha pool<br/>(open market, no discounts)"]
    Pool -->|Alpha| Cons
    Cons -->|spend Alpha<br/>for compute| SN90["SN90 (KubeTEE)<br/>confidential compute"] <!-- historical recycle model -->
    SN90 -->|historical model: spent Alpha recycled| Unissued["Unissued supply<br/>(zero discretion)"]
    Unissued -->|re-emit via the configured split<br/>(owner-set emission vector)| Proto["Bittensor protocol"]
    Proto -->|miners / validators / owner| SN90
    Cons -.->|run validator on SN90| Val["Consumer-aligned validator<br/>scores miner output = SLA"]
    Val -.->|Yuma Consensus| Proto
```

The acquisition leg is where the value transfer happens: a consuming subnet or AI service swaps TAO into SN90's pool to get Alpha — that swap is the real payment. Every purchase is TAO inflow into SN90's reserve and upward pressure on the Alpha price. TAO itself can now be bought on **Base** (USDC/ETH → Aerodrome → TAO-on-BASE → CCIP → Finney) as well as on Finney, so the buyer set is any EVM wallet, not only a Bittensor-native one. Under the current emission model, each subnet's base emission share follows its EMA token price normalized across all subnets; that share is then processed by the emission gate (until runtime 505 it was first scaled by `1 − MinerBurned`). Sustained consumer buying can therefore raise SN90's base emission share, other things equal, but does not guarantee a one-for-one increase in realized emission. The flywheel: external enterprise AI-service revenue → consumers buy SN90 Alpha → price and emissions rise → miner incentive grows → more compute capacity → more services served. Because consumer demand is funded by outside customers, this is genuinely **external demand one hop removed** — not the circular emissions-recycling pattern that gets subnets dismissed as hot-potato economics.

### The spend leg (design decision)

When a consumer spends Alpha for compute, SN90's mechanism decides what happens to it:

- **Burn** — permanent supply reduction, does not touch `SubnetAlphaOut`, maximum scarcity signal.
- **Recycle** (historical option, not the current Phase 1 service-revenue direction) — returns Alpha to unissued supply, reduces `SubnetAlphaOut` and Alpha issuance, slows SN90's issuance-driven emission decay, and restores capacity for future Alpha miner emissions. It does not pay the consumed token directly to miners.
- **Route to miners** as supplemental incentive on top of emissions — directly couples miner pay to real usage (tightest incentive alignment) but reintroduces sell pressure since miners liquidate.

Recycle is the mechanically interesting choice for a compute subnet: recycling consumption back into future miner emissions is a self-sustaining security budget, the Bitcoin-fee model applied to Alpha.

### Reflexivity risks (the flywheel spins both ways)

- **Concentration**: if any single subnet or AI service becomes the dominant source of TAO inflow, SN90's emission share is a derivative of one customer's purchasing schedule. The day they pause, your price EMA decays, emission share follows, miner revenue drops, and capacity exits. Single-customer alpha demand is how a subnet deregisters fast — diversify the consumer base across multiple subnets and services.
- **Predictability**: if a consumer buys on a fixed cadence sized to revenue, that flow is visible on-chain and will be front-run. Use continuous small swaps (TWAP-style) rather than monthly lumps — this also smooths the EMA rather than spiking it.
- **Inventory exposure**: a consumer holds SN90 Alpha between purchase and spend, carrying the token's volatility as working-capital risk. The deeper the pool, the smaller that risk; pool depth is partly the subnet owner's problem to solve.

### Quality enforcement without contracts

No SLA means SN90's validators **are** the SLA: scoring must measure exactly what consumers experience — latency, throughput, uptime, correctness of the compute delivered — or miners will optimize for the metric while consumers experience something worse. An elegant protocol-native option: a consuming subnet or AI service (or an entity aligned with them) runs a validator on SN90, so the customer's own quality observations feed Yuma Consensus directly. The customer scores the vendor's workers, and the chain settles it.

### Keep the loop at the market layer

The clean version is entirely arm's-length at the market layer: every consumer swaps on the open pool like anyone else, spends like anyone else, and SN90's edge is just being the subnet whose token has real consumers (subnets and AI services, not just one named partner). That is also the version where the flywheel narrative — usage-backed Alpha demand — is verifiable by anyone reading the chain.

---

## Corporate Structure (vertically split)

```mermaid
flowchart LR
    Proto["Bittensor protocol<br/>configured emission vector<br/>owner 18 / validator 50 / miner 32"]
    Proto -->|"18% owner stream"| Kube["KubeTEE AI LTD<br/>subnet owner<br/>mechanism + IP"]
    Proto -->|"32% miner stream<br/>(one pool)"| Pool["Miner emission pool<br/>(scored, competed for)"]
    Pool -->|"scored share<br/>shrinks as network grows"| Hori["1-HORIZON LTD<br/>miner operator<br/>GPU/TEE capex"]
    Pool -->|"scored share<br/>grows as network grows"| Ext["External miners<br/>(permissionless, competitive)"]
```

- **KubeTEE AI LTD — subnet owner**: owns the subnet layer (mechanism, the $198k (≈1,003 TAO) registration, the configured 18% owner stream — owner position covered by the auto-lock and perpetual-lock commitment). Receives protocol value through the owner-emission path, and, under earlier vectors, through the gamma emission shares as the disclosed [gamma service credit](#disclosure-gamma-service-credit) on the target subnets. Any separately implemented customer payment is a distinct reviewed receipt path, not proof of an enabled treasury or settlement flow.
- **1-HORIZON LTD — miner operator**: a miner competing inside SN90 for a slice of the miner pool (32% of SN90 emission in the configured vector since 2026-12-20). Funds GPU, TEE hardware, and rack commitments. Registers, competes, and is deregistered under identical rules as every other miner — same registration cost, same immunity period, no reserved UIDs.

### What the subnet owner pays for

KubeTEE AI LTD pays for two pieces of infrastructure:

1. **The KubeTEE CPU confidential cluster**, which runs on AMD SEV-SNP, in production and in staging. Today it runs the gateway (`llm.kubetee.ai`), the MCP servers, the Skills Hub and CoCo Trustee / KBS, the attestation service and key broker (`kbs.kubetee.ai`). A2A (agent-to-agent) is planned on it.
2. **A separate multi-cluster management cluster** that runs Rancher / Fleet for the miner GPU clusters. Today it is **not** a TEE; moving it into a confidential cluster is planned.

This is the owner's operating cost, and it is part of what the owner cut and the disclosed [gamma service credit](#disclosure-gamma-service-credit) support. The gamma credit pays for the third-party services (search, inference) that the gateway consumes. None of this runs on miner clusters, and the owner runs no miner.

### What the split gets right

Separating the subnet-owner entity from the miner entity means each receives value **through protocol emission channels**: KubeTEE's 18% arrives as owner emissions and the gamma emission shares of earlier vectors as the disclosed [gamma service credit](#disclosure-gamma-service-credit) on other subnets; 1-HORIZON's share arrives as scored miner emissions. Neither entity needs to sell tokens against promises, hold custody of a customer Gamma deposit or wallet, or accumulate a treasury from unused miner emissions — all unused miner emission is burned. A paid service may still have the explicit service-credit delivery obligation described above. Capex lands in the right place — GPUs, TEE hardware, rack commitments sit in 1-HORIZON, insulated from the subnet-layer entity, which owns the mechanism and IP and pays for the control-plane infrastructure [above](#what-the-subnet-owner-pays-for).

### Concentration risk (classification risk is concentration, not existence)

A related-party miner on the subnet is unremarkable — most owner teams bootstrap capacity this way. What degrades both the DePIN story and the digital-commodity posture is **1-HORIZON becoming the dominant miner**: at that point the network is not meaningfully permissionless, the compute consumers pay for is mostly produced by the owner's sister company, and token value starts depending on one director's operational decisions across both entities — the managerial-efforts prong creeping back in. This is the "own a DC, fully self-mine, limit access" anti-pattern.

### Phase 1: external miners only

**Only external miners are onboarded and scored**, including related-party miners such as 1-HORIZON under identical rules. The subnet owner operates the control plane and runs no miner. The owner UID, where unearned miner emission is set as weight and burned, remains separate from miner participation.

### Load-bearing mitigations (in order)

1. The incentive mechanism must be **objective and published**, scoring measurable compute properties so no validator judgment call can favor 1-HORIZON.
2. The validator set should include parties KubeTEE does not control (a consumer-aligned validator from a consuming subnet or AI service doubles as both quality signal and independence proof).
3. 1-HORIZON registers, competes, and is deregistered under identical rules as every other miner — same registration cost, same immunity period, no reserved UIDs.
4. **Want external miners to out-compete 1-HORIZON over time** — a declining related-party share is the on-chain evidence the network is real. Target state: a taostats chart where the related-party (purple) share shrinks as external (gray) miners grow.

---

## DePIN Subsidy Trajectory

```mermaid
---
config:
  themeVariables:
    xyChart:
      plotColorPalette: '#D97706, #16A34A'
---
xychart-beta
    title "DePIN Subsidy Trajectory"
    x-axis "Time (horizon unknown)" 0 --> 100
    y-axis "Value" 0 --> 100
    line "Emission subsidy" [88, 83, 77, 70, 62, 53, 43, 32, 22, 12, 5]
    line "Consumption revenue" [10, 11, 13, 17, 22, 29, 37, 46, 57, 70, 84]
```

The amber **emission subsidy** line decays as emissions taper over an unknown horizon; the green **consumption revenue** line rises as consumer spend (from subnets and AI services) grows. They cross at the **crossover** — the point where consumption recycling offsets miner emission at the current rate, rather than depending on continually rising net Alpha issuance. The exact date is unknown because recycling changes SN90's issuance balance and therefore the timing of its issuance-driven halvings; the x-axis is an undated horizon, not a halving schedule.

### The DePIN subsidy thesis

Consumers (subnets and AI services) get compute at below-market price because SN90 emissions subsidize the cost of compute. This is the goal of SN90: help subsidize the cost of compute, with a more efficient tech stack that monetizes compute better than a VM.

### Mechanics of who is paying

A miner's all-in compensation is **emissions plus consumption spend**. When emissions cover most of the cost base, miners can price delivered compute below their cash cost, and the consumer pockets the gap. That gap is not free — it is paid by **Alpha dilution**, i.e., by stakers and holders absorbing issuance. The honest description: token holders are collectively funding customer acquisition for the compute network. That is legitimate DePIN bootstrapping (the Helium/Filecoin/io.net playbook), and stated that way it is also classification-safe — the discount is protocol-programmatic, available to anyone who buys Alpha on the open pool, not a managerial pricing decision.

### Net issuance and the crossover

The decomposition below concerns only the SN90 miner-incentive flow that the consumption/refill model is intended to offset:

`net miner Alpha issuance = fresh miner Alpha paid out − Alpha recycled from consumption`.

It must **not** be equated with Total Alpha Supply on an explorer. A full-subnet `get_alpha_issuance(netuid)` read is `SubnetAlphaIn + SubnetAlphaOut + protocol Alpha reservoir`; the pool-side Alpha can change independently of miner compensation, and separate owner/validator/root and any configured burn/recycle-slot flows also exist. Protocol source commentaries sometimes use `subnet issuance` and `TotalAlphaIssuance` for narrower accounting counters; the metric and denominator must be named explicitly when publishing a number.

- **Pre-crossover (amber)**: low utilization; inflation-funding the subsidy.
- **Crossover**: as consumer spend grows, recycling offsets more fresh miner payout; when consumption recycling equals that payout, net **miner-flow** issuance is roughly zero, and the "subsidy" has become a closed loop in which consumption replenishes future miner emissions.
- **Past crossover**: the refill ratio is above one at the then-current emission schedule, but it cannot rise without a corresponding net-supply correction — as recycling lowers issuance, the halving curve decays, eventually falling below recurring spend and restoring balance. Emission-rate decay after the crossover is natural; indefinite negative issuance is not a coherent endpoint.

A miner-flow issuance measure near zero also does not mean that emission has stopped: recycled Alpha can be re-emitted at the current block rate. The crossover is therefore about offsetting new issuance with consumption, not about conservation of tokens through a literal same-token miner-payment pipeline.

This gives a single on-chain KPI worth publishing from day one — the **subsidy ratio** (fresh miner-emission value ÷ total miner compensation) — and its required trajectory is **monotonically down**. The numerator must exclude any recycled-consumption component to avoid double counting; total Alpha changes are not a substitute for this ratio. That number declining is simultaneously the economic health metric, the DePIN credibility proof, and the answer to anyone claiming the token only exists to farm emissions.

### Defenses against the reflexive spiral

Failure mode: Alpha price falls → subsidy value shrinks → below-market pricing evaporates → consumers route compute elsewhere → consumption falls → price falls further.

1. **Subsidy tapers by policy expectation, not by surprise.** If a consumer builds unit economics assuming permanent 40%-below-market compute, the first halving breaks their margin model and the demand simultaneously. Consumers should price in a published glide path.
2. **Stack efficiency is the moat.** If the KubeTEE stack genuinely extracts more revenue per GPU-hour than VM rental — Kubernetes bin-packing multiple workloads per card instead of dedicated-VM idle time, TEE attestation commanding a confidential-compute premium, higher effective utilization — then part of the discount is structural and survives emission decay. Emissions buy time; stack efficiency is the moat. A subnet whose price advantage is 70% subsidy / 30% efficiency at launch needs to be 30/70 by crossover.

### Wash consumption (attack surface specific to subsidized-compute subnets)

If the incentive mechanism scores miners on utilization, a miner can spend Alpha consuming its own compute — the spend recycles, but the score farms emissions worth more than the spend. Defenses:

- Score **verifiable properties** instead: delivered capacity, attested TEE execution, latency/correctness on validator-issued challenges.
- Treat real consumption as a demand signal rather than the direct emission driver, **or** make self-consumption economically neutral (spend ≥ emission value gained).

Given 1-HORIZON mines on the subnet its sister company owns, this must be closed before anyone asks — a related-party miner on a utilization-scored subnet is exactly where an observer would go looking first.

SN90 takes the first defense: miners are scored on provable available capacity, so self-consumption buys a related-party miner no score and the spend is pure loss. The residual is on the demand side — the planned competitive-pricing formula derives `demand_pressure` from Armada queue depth, and a deeper queue lifts the target price every miner is scored against. That must be closed before the term bears weight: see [Wash consumption (open question)](./COMPETITIVE-PRICING.md#wash-consumption-open-question).

---

## Boundary Conditions (what breaks the model)

1. **Unbounded owner-hotkey withholding** of miner emission — the documented automatic burn of the unearned remainder is supported by the chain, but any withdrawal, diversion, or undisclosed deviation is disqualifying. Until runtime 505, heavy owner-associated miner emissions also cost realized emission through `MinerBurned`. Runtime 505 removes that penalty; a published burn policy does not remove the concentration concern.
2. **Discretionary accumulation outside the disclosed [gamma service credit](#disclosure-gamma-service-credit)**, for example inserted between spend and burn (no treasury funded by unused miner emission; all unused miner emission must be burned).
3. **Public messaging** that frames Alpha appreciation — rather than compute access — as the reason to hold.
4. **Preferential Alpha placement**, side-letters, or volume discounts to large consumers — contaminates the loop into a primary distribution with investment characteristics.
5. **Owner disabling perpetual lock or unlocking its position** — non-decay and auto-lock are the commitments; disabling the lock would gradually restore withdrawability rather than instantly convert the entire position into liquidity. Liquidation would re-introduce the discretionary liquid insider position and the incentives this design seeks to constrain.

The mechanism is defensible only as long as the story told about it matches the arrows.

---

## Source verification note

The mechanics in this document were checked against the `subtensor/` source snapshot pinned by this repository on 2026-11-05; the emission-vector floor and gamma mechanics against runtime 499 on 2026-12-08; the emission-vector limits and the `MinerBurned` scaling against tag `v505` on 2026-12-15, before that runtime was live. On 2026-12-19 Finney runs runtime 600 (spec version read at block 9,756,457). On 2026-12-20 the treatment of withheld miner emission was re-read against tag `v600`: it enters no stage of the subnet's TAO share and `MinerBurned` is only recorded; burn only raises `AlphaBurned`, while recycle lowers `SubnetAlphaOut` and issuance. The other mechanics were not re-checked against runtime 600. In particular:

- `pallets/alpha-assets/src/lib.rs`: `mint_alpha` increases `TotalAlphaIssuance`; `burn_alpha` records `AlphaBurned` without decreasing issuance; `recycle_alpha` decreases `TotalAlphaIssuance`.
- `pallets/subtensor/src/coinbase/alpha.rs`: recycling decrements `SubnetAlphaOut`; burning does not.
- `pallets/subtensor/src/staking/stake_utils.rs`: current full-subnet Alpha issuance is `SubnetAlphaIn + SubnetAlphaOut + protocol Alpha reservoir`.
- `pallets/subtensor/src/coinbase/block_emission.rs` and `coinbase/run_coinbase.rs`: both TAO and per-subnet Alpha emission are issuance-driven; Alpha emission follows its subnet issuance.
- `pallets/subtensor/src/subnets/emission_weights.rs`: the `[burn, recycle, owner, validator, miner]` emission-weight vector (plus gamma emission shares in runtime 499), its default 0/0/18/41/41 allocation, and validation limits. In `v505` these are owner ≤33% and validator ≤50%; the combined burn+recycle ceiling (33%) and the miner floor `MIN_MINER_EMISSION` (33%), enforced up to runtime 501, are marked deprecated there and are not enforced. The default is not a permanently fixed split; SN90's configured vector is in [Current emission vector](#current-emission-vector-and-gamma-emission-shares).
- `pallets/subtensor/src/subnets/gamma.rs` (runtime 499, tag `v499`): `do_mint_gamma` → `buy_and_burn_alpha` burns the Alpha a TAO-funded mint buys; `do_mint_gamma_with_stake` burns staked Alpha; `mint_gamma_emission_share` sells a subnet's gamma-share Alpha into its own pool and buys and burns the target subnet's Alpha; `do_transfer_gamma` moves a Gamma balance or deposit to another coldkey.
- `pallets/subtensor/src/coinbase/run_coinbase.rs`: configured-slot processing; owner-associated miner incentives are recycled/burned under `RecycleOrBurn`, not credited to owner keys, and counted toward `MinerBurned` under either setting (runtime 499; unchanged in `v505` and `v600`).
- `pallets/subtensor/src/coinbase/subnet_emissions.rs`: up to runtime 501, EMA-price shares were scaled by `1 − MinerBurned` and then processed by the emission gate; `v505` removes that scaling, and `v600` does not apply it either.
- `pallets/subtensor/src/staking/lock.rs` and `macros/dispatches.rs`: `set_perpetual_lock(true)` suppresses locked-mass decay, can be disabled by the coldkey, and owner-cut auto-lock depends on `OwnerCutAutoLockEnabled`.

These are code-level facts about the pinned source, not a claim that every SN90 configuration flag has been individually verified on live Finney in this document-review pass. Check live chain configuration before treating a default or intended setting as deployed state.

## References

- [Bittensor dTAO Whitepaper](https://bittensor.com/dtao-whitepaper)
- [Emission in Dynamic TAO](https://docs.bittensor.com/dynamic-tao/emission)
- [Recycling — Learn Bittensor](https://learnbittensor.org/concepts/tokenomics/recycling)
- [Recycling — TaoStats](https://docs.taostats.io/docs/recycling)
- [Tao Emission — TaoStats](https://docs.taostats.io/docs/tao-emission)
- [TAO live on Base](https://x.com/forevermoney_ai/status/2090469070248235027) — ForeverMoney (SN98), 2026-08-21
- [ForeverMoney bridge](https://forevermoney.ai/) — Finney TAO ↔ TAO-on-BASE via Chainlink CCIP
- [TAO-on-BASE (Basescan)](https://basescan.org/token/0xf3081494b87e8d5fb7960f066e931d1d0e6e3d67) — ERC-20 `0xf3081494b87e8d5fb7960f066e931d1d0e6e3d67`
- [Bittensor (CCIP-Bridged) — CoinGecko](https://www.coingecko.com/en/coins/bittensor-ccip-bridged)

