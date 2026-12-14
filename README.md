# Quick Start

Use the [Metamask Developer](https://developer.metamask.io/) (F.K.A. Infura) provider plugin to interact with blockchains via APIs.
This plugin supports the following ecosystems:

- Arbitrum
- Arc
- Avalanche
- Base
- BSC (including opBNB)
- Celo
- Ethereum
- Hemi
- Hyperliquid (HyperEVM)
- Linea
- Mantle
- MegaETH
- Monad
- Optimism
- Polygon
- Robinhood Chain
- Scroll
- Sei
- Unichain
- zkSync

## Dependencies

- [Python 3](https://www.python.org/downloads) version 3.10 or greater.

## Installation

### via `pip`

You can install the latest release via [`pip`](https://pypi.org/project/pip/):

```bash
pip install ape-infura
```

### via source

You can clone the repository and install for development:

```bash
git clone https://github.com/ApeWorX/ape-infura.git
cd ape-infura
uv sync --group dev
uv run prek install
```

## Quick Usage

First, make sure you have one of the following environment variables set (it doesn't matter which one):

- WEB3_INFURA_PROJECT_ID
- WEB3_INFURA_API_KEY

Either in your current terminal session or in your root RC file (e.g. `.bashrc`), add the following:

```bash
export WEB3_INFURA_PROJECT_ID=MY_API_TOKEN

# Multple tokens
export WEB3_INFURA_PROJECT_ID=MY_API_TOKEN1, MY_API_TOKEN2
```

Additionally, if your app requires an API secret as well, use either of the following environment variables:

- WEB3_INFURA_PROJECT_ID
- WEB3_INFURA_API_KEY

And each request will use the secret as a form of authentication.

To use the Infura provider plugin in most commands, set it via the `--network` option:

```bash
ape console --network ethereum:sepolia:infura
```

To connect to Infura from a Python script, use the `networks` top-level manager:

```python
from ape import networks

with networks.parse_network_choice("ethereum:mainnet:infura") as provider:
    # Also, access the websocket URI:
    print(provider.ws_uri)
```

## Rate-limit retries

When Infura rate-limits a request (HTTP 429) or is temporarily unavailable (HTTP 503),
Ape retries it with exponential backoff and jitter, and waits for the
`Retry-After` header when one is sent.
This applies to HTTP JSON-RPC requests (including direct `provider.web3.eth.*` calls
and batches) and to websocket handshakes opened with `provider.connect_websocket()`.
If the request is still rate-limited after all retries, Ape raises a
`RateLimitRetryError`.

### Infura plans

ape-infura picks retry settings from your Infura plan. Set it in your
`ape-config.yaml` (or with `APE_INFURA_PLAN=developer`) as a shortcut:

```yaml
infura:
  plan: developer  # free, developer, or team
```

If `plan` is not set, the `free` preset is used. Delays are in milliseconds:

| Plan        | Credits per second | Daily credits | `min_retry_delay` | `max_retry_delay` | `retry_jitter` | `max_retries` |
| ----------- | ------------------ | ------------- | ----------------- | ----------------- | -------------- | ------------- |
| Free (Core) | 500                | 3,000,000     | 500               | 8,000             | 250            | 5             |
| Developer   | 4,000              | 15,000,000    | 250               | 4,000             | 125            | 5             |
| Team        | 40,000             | 75,000,000    | 100               | 2,000             | 50             | 5             |

The credits columns are Infura's published limits (see
[Infura pricing](https://docs.infura.io/get-started/pricing); each method costs a
different number of credits, for example `eth_call` costs 80, see
[credit costs](https://docs.infura.io/get-started/pricing/credit-cost)).
A throughput limit (HTTP 429) clears when the per-second window resets, so about a
second is enough on any plan. The free plan has the smallest budget, so its requests
are the most likely to be limited and to stay limited while other requests share the
key; it waits longer between retries. Higher plans have more headroom (8x and 80x the
free throughput), so they retry sooner. Every preset retries up to 5 times, so a
request that keeps failing still gives up in bounded time.

You can override individual settings; anything you set wins over the plan's preset,
field by field:

```yaml
infura:
  plan: developer
  retry:
    max_retries: 8  # retries after the first attempt; 0 disables retries
    min_retry_delay: 500  # milliseconds before the first retry, doubled each retry
    max_retry_delay: 8000  # maximum milliseconds to wait before any single retry
    retry_jitter: 250  # up to this many random milliseconds added to each wait
```

### Infura plan limits

Infura limits throughput in credits per second, and each method costs a different
number of credits (for example, `eth_call` costs 80 credits). See
[Infura pricing](https://docs.infura.io/get-started/pricing) and
[credit costs](https://docs.infura.io/get-started/pricing/credit-cost):

| Plan        | Credits per second | Daily credits |
| ----------- | ------------------ | ------------- |
| Free (Core) | 500                | 3,000,000     |
| Developer   | 4,000              | 15,000,000    |
| Team        | 40,000             | 75,000,000    |

If you keep hitting the throughput limit, raise `max_retries` or `max_retry_delay`,
or slow down your requests. Exceeding the daily credit limit returns HTTP 402, which is
not retried because access stays blocked until the daily reset at 00:00 UTC. See
[Avoid rate limiting](https://docs.infura.io/how-to/avoid-rate-limiting/).

## Networks

ape-infura supports every EVM network on [Infura's endpoints page](https://docs.metamask.io/services/get-started/endpoints) that has an ecosystem in Ape.
Pass them as `--network <ecosystem>:<network>:infura`.

| Ecosystem     | Networks                                       | Websocket          |
| ------------- | ---------------------------------------------- | ------------------ |
| `arbitrum`    | `mainnet`, `sepolia`                           | both               |
| `arc`         | `mainnet`, `testnet`                           | `mainnet`          |
| `avalanche`   | `mainnet`, `fuji`                              | both               |
| `base`        | `mainnet`, `sepolia`                           | both               |
| `bsc`         | `mainnet`, `testnet`, `opbnb`, `opbnb-testnet` | `mainnet`, `opbnb` |
| `celo`        | `mainnet`, `sepolia`                           | none               |
| `ethereum`    | `mainnet`, `sepolia`, `hoodi`                  | all                |
| `hemi`        | `mainnet`, `testnet`                           | none               |
| `hyperliquid` | `mainnet`, `testnet`                           | `mainnet`          |
| `linea`       | `mainnet`, `sepolia`                           | both               |
| `mantle`      | `mainnet`, `sepolia`                           | `mainnet`          |
| `megaeth`     | `mainnet`, `testnet`                           | `mainnet`          |
| `monad`       | `mainnet`, `testnet`                           | none               |
| `optimism`    | `mainnet`, `sepolia`                           | both               |
| `polygon`     | `mainnet`, `amoy`                              | both               |
| `robinhood`   | `mainnet`, `testnet`                           | `mainnet`          |
| `scroll`      | `mainnet`                                      | `mainnet`          |
| `sei`         | `mainnet`, `testnet`                           | none               |
| `unichain`    | `mainnet`, `sepolia`                           | none               |
| `zksync`      | `mainnet`, `sepolia`                           | `mainnet`          |

Most of these ecosystems are defined by Ape itself.
Installing an ecosystem plugin such as `ape-arbitrum`, `ape-base` or `ape-optimism` is optional,
but adds that chain's chain-specific features.
