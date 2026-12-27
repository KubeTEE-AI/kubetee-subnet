# Tokenomics

How SN90 (KubeTEE) pays its miners, how users pay, and what happens to the token.

SN90 Alpha is a utility token: it pays for confidential compute. The settings below are today's and the owner can change them. The chain shows the live values. This page is not legal or investment advice.

---

## Emission

The chain creates SN90 Alpha in each block and splits it:

| Part | Share |
|---|---|
| Validators and the stakers behind them | 50% |
| Miners | 32% |
| Owner (KubeTEE AI LTD) | 18% |

Root stakers are paid out of the validator part, so validators and stakers in Alpha receive less than 50%. The split has no part for burn, recycle or gamma. Every change of the split is visible on chain.

---

## How miners are paid

The validator sets a target in US dollars for the ready GPUs of each miner and pays it in Alpha from the miner part.

- If the targets add up to more than the miner part, each miner gets the same fraction of its target.
- What miners do not earn is burned. The validator gives that weight to the owner's slot, and the chain burns it (the setting `RecycleOrBurn` is `Burn`). The owner does not receive it.

Miners are paid for capacity that is ready, not for its use. A miner gains nothing by buying its own compute.

---

## How users pay: gamma

Gamma is the chain's service credit, valued in US dollars.

1. **Mint.** The user mints gamma for SN90. Paid with TAO, the mint buys SN90 Alpha in the open pool and burns it in the same call. Paid with staked SN90 Alpha, it burns that stake. The gamma cannot be changed back into TAO or Alpha.
2. **Spend.** The user spends the gamma at SN90's service, which destroys it. Our gateway then serves the user up to that amount.

Gamma is the only way to pay today, and everyone uses the same call and the same pool. The spend burns no more Alpha, and it pays nothing to miners or to KubeTEE.

KubeTEE can add bonus or test credit on its gateway. That credit is service only: it creates no gamma and no Alpha, and it burns none.

---

## Burn

Burned Alpha is destroyed and never created again. SN90 burns in both places that it controls: the payments of users, and what miners do not earn. With today's settings of the chain, burning does not change the share of TAO emission that SN90 gets.

---

## What KubeTEE holds

There is no treasury, no token sale, no buyback and no yield program.

- **The owner's Alpha is locked on chain.** The lock is a commitment and not a burn: the owner could change it.
- **Service credit on other subnets.** Between 2026-12-08 and 2026-12-20, a part of the emission bought and burned the Alpha of SN28, SN64 and SN22, and gave the owner gamma there. It pays for models and search behind our gateway and cannot be changed back into TAO or Alpha. The split has no such part today.
- **Unused credit of users** on our gateway is service that we owe.

---

## What the subnet owner pays for

- The confidential cluster that runs the gateway, the tools, the Skills Hub and the key service.
- A separate cluster that manages the miner clusters. It does not run in a TEE today.

None of this runs on miner clusters. The owner runs no miner, and the same rules apply to every miner.

---

## Limits

- **Few users.** If one user pays for most of the gamma, SN90 depends on that user.
- **Emission falls over time.** It pays the miners today; later, payments of users have to carry the subnet. The number to watch is the Alpha burned by users compared with the Alpha paid to miners.
- **The owner controls the settings** on this page: the split, burn or recycle, and the lock.

---

## Sources

The rules were read in the code of [Subtensor](https://github.com/RaoFoundation/subtensor), and the live settings on chain, on 2026-12-27.

- [Emission in Dynamic TAO](https://docs.bittensor.com/dynamic-tao/emission)
- [Gamma guide](https://www.bittensor.com/docs/guides/gamma)
- [Subnet guide](https://www.bittensor.com/docs/guides/subnets)
