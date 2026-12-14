# NOTE: Every EVM network on Infura's endpoints page that has an ecosystem in ape.
#   https://docs.metamask.io/services/get-started/endpoints
#   Chains Infura offers without an ape ecosystem are not listed.
NETWORKS = {
    "arbitrum": ["mainnet", "sepolia"],
    "arc": ["mainnet", "testnet"],
    "avalanche": ["fuji", "mainnet"],
    "base": ["mainnet", "sepolia"],
    "bsc": ["mainnet", "opbnb", "opbnb-testnet", "testnet"],
    "celo": ["mainnet", "sepolia"],
    "ethereum": ["hoodi", "mainnet", "sepolia"],
    "hemi": ["mainnet", "testnet"],
    "hyperliquid": ["mainnet", "testnet"],
    "linea": ["mainnet", "sepolia"],
    "mantle": ["mainnet", "sepolia"],
    "megaeth": ["mainnet", "testnet"],
    "monad": ["mainnet", "testnet"],
    "optimism": ["mainnet", "sepolia"],
    "polygon": ["amoy", "mainnet"],
    "robinhood": ["mainnet", "testnet"],
    "scroll": ["mainnet"],  # NOTE: scroll-sepolia.infura.io no longer resolves.
    "sei": ["mainnet", "testnet"],
    "unichain": ["mainnet", "sepolia"],
    "zksync": ["mainnet", "sepolia"],
}

# Ecosystems whose name in ape differs from the name Infura uses in its URLs.
INFURA_ECOSYSTEM_NAMES = {
    "hyperliquid": "hyperevm",  # HyperEVM
}
