# Quick Start

Use the [Metamask Developer](https://developer.metamask.io/) (F.K.A. Infura) provider plugin to interact with blockchains via APIs.
This plugin supports the following ecosystems:

- Arbitrum
- Avalanche
- Base
- BSC
- Celo
- Ethereum
- Linea
- Mantle
- Optimism
- Polygon
- Scroll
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
ape-infura retries it with exponential backoff and jitter, and waits for the
`Retry-After` header when Infura sends one.
This applies to HTTP JSON-RPC requests and to websocket handshakes opened with
`provider.connect_websocket()`.
If the request is still rate-limited after all retries, ape-infura raises a
`RateLimitRetryError`.

You can change the retry behavior in your `ape-config.yaml`:

```yaml
infura:
  max_retries: 5  # retries after the first attempt; 0 disables retries
  backoff_base: 0.5  # seconds before the first retry, doubled each retry
  backoff_max: 8.0  # maximum seconds to wait before any single retry
  backoff_jitter: 0.25  # up to this many random seconds added to each wait
```

## Networks

Supported networks include `ethereum:hoodi`, `ethereum:sepolia`, `ethereum:mainnet`
and `celo:sepolia`, among others.
