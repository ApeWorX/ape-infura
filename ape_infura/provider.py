import os
import random
from functools import cached_property
from typing import TYPE_CHECKING

from ape.api import UpstreamProvider
from ape.exceptions import ContractLogicError, ProviderError, VirtualMachineError
from ape.utils.rpc import request_with_retry
from ape_ethereum.provider import Web3Provider
from requests import Session
from web3 import Web3
from web3.exceptions import (
    ContractLogicError as Web3ContractLogicError,
    ExtraDataLengthError,
)
from web3.gas_strategies.rpc import rpc_gas_price_strategy

from ape_infura.config import InfuraConfig
from ape_infura.retry import RetryingHTTPProvider, connect_websocket
from ape_infura.utils import INFURA_ECOSYSTEM_NAMES

if TYPE_CHECKING:
    from web3.middleware import ExtraDataToPOAMiddleware
else:
    try:
        from web3.middleware import ExtraDataToPOAMiddleware
    except ImportError:  # pragma: no cover
        from web3.middleware import geth_poa_middleware as ExtraDataToPOAMiddleware  # noqa: N812

from web3.middleware.validation import MAX_EXTRADATA_LENGTH

_API_KEY_ENVIRONMENT_VARIABLE_NAMES = ("WEB3_INFURA_PROJECT_ID", "WEB3_INFURA_API_KEY")
_API_SECRET_ENVIRONMENT_VARIABLE_NAMES = ("WEB3_INFURA_PROJECT_SECRET", "WEB3_INFURA_API_SECRET")

# NOTE: Networks with a "JSON-RPC over WebSocket" endpoint on
#   https://docs.metamask.io/services/get-started/endpoints
_WEBSOCKET_CAPABLE_NETWORKS = {
    "arbitrum": ("mainnet", "sepolia"),
    "arc": ("mainnet",),
    "avalanche": ("fuji", "mainnet"),
    "base": ("mainnet", "sepolia"),
    "bsc": ("mainnet", "opbnb"),
    "ethereum": ("hoodi", "mainnet", "sepolia"),
    "hyperliquid": ("mainnet",),
    "linea": ("mainnet", "sepolia"),
    "mantle": ("mainnet",),
    "megaeth": ("mainnet",),
    "optimism": ("mainnet", "sepolia"),
    "polygon": ("amoy", "mainnet"),
    "robinhood": ("mainnet",),
    "scroll": ("mainnet",),
    "zksync": ("mainnet",),
}

_MAX_REQUEST_RETRIES = 15  # Number of retries before giving up
_REQUEST_RETRY_DELAY = 5  # Delay in seconds between retries


class InfuraProviderError(ProviderError):
    """
    An error raised by the Infura provider plugin.
    """


class MissingProjectKeyError(InfuraProviderError):
    def __init__(self):
        env_var_str = ", ".join([f"${n}" for n in _API_KEY_ENVIRONMENT_VARIABLE_NAMES])
        super().__init__(f"Must set one of {env_var_str}")


def _get_api_key_secret() -> str | None:
    for name in _API_SECRET_ENVIRONMENT_VARIABLE_NAMES:
        if secret := os.environ.get(name):
            return secret

    return None


def _get_session() -> Session:
    session = Session()
    if api_secret := _get_api_key_secret():
        session.auth = ("", api_secret)

    return session


class Infura(Web3Provider, UpstreamProvider):
    network_uris: dict[tuple[str, str], str] = {}

    @property
    def infura_config(self) -> InfuraConfig:
        return self.config_manager.get_config("infura")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def __get_random_api_key(self) -> str:
        """
        Get a random api key a private method.
        """
        if keys := self._api_keys:
            return random.choice(list(keys))

        raise MissingProjectKeyError()

    @cached_property
    def _api_keys(self) -> set[str]:
        api_keys = set()
        for env_var_name in _API_KEY_ENVIRONMENT_VARIABLE_NAMES:
            if env_var := os.environ.get(env_var_name):
                api_keys.update({key.strip() for key in env_var.split(",")})

        if not api_keys:
            raise MissingProjectKeyError()

        return api_keys

    @property
    def uri(self) -> str:
        ecosystem_name = self.network.ecosystem.name
        network_name = self.network.name
        if (ecosystem_name, network_name) in self.network_uris:
            return self.network_uris[(ecosystem_name, network_name)]

        key = self.__get_random_api_key()

        if ecosystem_name == "bsc" and "opbnb" in network_name:
            sub_network = network_name.split("-")[-1] if "-" in network_name else "mainnet"
            prefix = f"opbnb-{sub_network}"
        else:
            infura_name = INFURA_ECOSYSTEM_NAMES.get(ecosystem_name, ecosystem_name)
            prefix = f"{infura_name}-" if ecosystem_name != "ethereum" else ""
            prefix = f"{prefix}{network_name}"

        network_uri = f"https://{prefix}.infura.io/v3/{key}"

        self.network_uris[(ecosystem_name, network_name)] = network_uri
        return network_uri

    @property
    def http_uri(self) -> str:
        # NOTE: Overriding `Web3Provider.http_uri` implementation
        return self.uri

    @property
    def ws_uri(self) -> str | None:
        # NOTE: Overriding `Web3Provider.ws_uri` implementation
        ecosystem_name = self.network.ecosystem.name
        network_name = self.network.name
        if network_name not in _WEBSOCKET_CAPABLE_NETWORKS.get(ecosystem_name, []):
            return None

        # Remove `http` in default URI w/ `ws`, also infura adds `/ws` to URI
        return "ws" + self.uri[4:].replace("v3", "ws/v3")

    @property
    def connection_str(self) -> str:
        return self.uri

    @cached_property
    def chain_id(self):
        return request_with_retry(
            lambda: self._get_chain_id(),
            max_retries=_MAX_REQUEST_RETRIES,
            min_retry_delay=_REQUEST_RETRY_DELAY * 1_000,
        )

    def _get_chain_id(self):
        result = self.make_request("eth_chainId", [])
        if isinstance(result, int):
            return result

        # Is a hex.
        return int(result, 16)

    def connect(self):
        session = _get_session()
        http_provider = RetryingHTTPProvider(
            self.uri, session=session, retry_config=self.infura_config
        )
        self._web3 = _create_web3(http_provider)

        if self._needs_poa_middleware:
            self._web3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)

        self._web3.eth.set_gas_price_strategy(rpc_gas_price_strategy)

    @property
    def _needs_poa_middleware(self) -> bool:
        if self._web3 is None:
            return False

        # Any chain that *began* as PoA needs the middleware for pre-merge blocks
        optimism = (10, 420)
        polygon = (137, 80001, 80002)
        linea = (59144, 59140)
        blast = (11155111, 168587773)

        chain_id = self.chain_id  # NOTE: Includes retry mechanism
        if chain_id in (*optimism, *polygon, *linea, *blast):
            return True

        for block_id in ("earliest", "latest"):
            try:
                block = self.web3.eth.get_block(block_id)  # type: ignore
            except ExtraDataLengthError:
                return True
            except Exception:
                # Some nodes are "light" and may not find earliest blocks.
                continue
            else:
                if (
                    "proofOfAuthorityData" in block
                    or len(block.get("extraData", "")) > MAX_EXTRADATA_LENGTH
                ):
                    return True

        return False

    def connect_websocket(self, **kwargs):
        """
        Open a websocket connection to this provider's websocket URI,
        retrying if Infura rate-limits the handshake.

        Returns None if this network does not support websockets.
        """
        if (uri := self.ws_uri) is None:
            return None

        return connect_websocket(uri, config=self.infura_config, **kwargs)

    def disconnect(self):
        """
        Disconnect the connected API.
        Refresh the API keys from environment variable.
        Make the self.network_uris empty otherwise the old network_uri will be returned.
        """
        self._web3 = None
        (self.__dict__ or {}).pop("_api_keys", None)
        self.network_uris = {}

    def get_virtual_machine_error(self, exception: Exception, **kwargs) -> VirtualMachineError:
        txn = kwargs.get("txn")
        if not hasattr(exception, "args") or not len(exception.args):
            return VirtualMachineError(base_err=exception, txn=txn)

        args = exception.args
        message = args[0]
        if (
            not isinstance(exception, Web3ContractLogicError)
            and isinstance(message, dict)
            and "message" in message
        ):
            # Is some other VM error, like gas related
            return VirtualMachineError(message["message"], txn=txn)

        if not isinstance(message, str):
            return VirtualMachineError(base_err=exception, txn=txn)

        # If get here, we have detected a contract logic related revert.
        message_prefix = "execution reverted"
        if message.startswith(message_prefix):
            message = message.replace(message_prefix, "")

            if ":" in message:
                # Was given a revert message
                message = message.split(":")[-1].strip()
                return ContractLogicError(revert_message=message, txn=txn)
            # No revert message
            return ContractLogicError(txn=txn)

        return VirtualMachineError(message, txn=txn)


def _create_web3(http_provider: RetryingHTTPProvider) -> Web3:
    return Web3(http_provider)
