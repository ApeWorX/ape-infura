import os
from typing import TYPE_CHECKING

import pytest
from ape import networks
from requests import HTTPError
from web3.exceptions import ExtraDataLengthError

if TYPE_CHECKING:
    from web3.middleware import ExtraDataToPOAMiddleware
else:
    try:
        from web3.middleware import ExtraDataToPOAMiddleware
    except ImportError:  # pragma: no cover
        from web3.middleware import geth_poa_middleware as ExtraDataToPOAMiddleware  # noqa: N812

from ape_ethereum.retry import RetryingHTTPProvider

from ape_infura.provider import _WEBSOCKET_CAPABLE_NETWORKS, Infura, _get_session
from ape_infura.utils import INFURA_ECOSYSTEM_NAMES


def test_infura_http(provider):
    ecosystem = provider.network.ecosystem.name
    network = provider.network.name

    if network in ("opbnb-testnet",):
        pytest.skip("This network is weird and has missing trie node errors")

    assert isinstance(provider, Infura)
    assert provider.http_uri.startswith("https")
    infura_name = INFURA_ECOSYSTEM_NAMES.get(ecosystem, ecosystem)
    ecosystem_uri = "" if ecosystem == "ethereum" else f"{infura_name}-"
    if "opbnb" in network:
        expected = (
            "https://opbnb-mainnet.infura.io/v3/"
            if network == "opbnb"
            else f"https://{network}.infura.io/v3/"
        )
    else:
        expected = f"https://{ecosystem_uri}{network}.infura.io/v3/"

    assert expected in provider.uri


def test_infura_ws(provider, requires_infura_key):
    ecosystem = provider.network.ecosystem.name
    if provider.network.name not in _WEBSOCKET_CAPABLE_NETWORKS.get(ecosystem, []):
        assert provider.ws_uri is None
        return

    assert provider.ws_uri.startswith("wss")

    try:
        ws = provider.connect_websocket()
        ws.close()

    except Exception as err:
        pytest.fail(f"Websocket URI not accessible. Reason: {err}")


def test_load_multiple_api_keys(provider, mocker):
    original_env = os.environ.copy()
    mocker.patch.dict(
        os.environ,
        {"WEB3_INFURA_PROJECT_ID": "key1,key2,key3", "WEB3_INFURA_API_KEY": "key4,key5,key6"},
    )
    # As there will be API keys in the ENV as well
    provider.disconnect()
    assert len(provider._api_keys) == 6
    assert "key1" in provider._api_keys
    assert "key6" in provider._api_keys

    os.environ.clear()
    os.environ.update(original_env)

    # Disconnect so key isn't cached.
    provider.disconnect()


def test_load_single_and_multiple_api_keys(provider, mocker):
    original_env = os.environ.copy()
    mocker.patch.dict(
        os.environ,
        {
            "WEB3_INFURA_PROJECT_ID": "single_key1",
            "WEB3_INFURA_API_KEY": "single_key2",
        },
    )
    provider.disconnect()
    assert len(provider._api_keys) == 2
    assert "single_key1" in provider._api_keys
    assert "single_key2" in provider._api_keys

    os.environ.clear()
    os.environ.update(original_env)

    # Disconnect so key isn't cached.
    provider.disconnect()


def test_uri_with_random_api_key(provider, mocker):
    original_env = os.environ.copy()
    mocker.patch.dict(os.environ, {"WEB3_INFURA_PROJECT_ID": "key1, key2, key3, key4, key5, key6"})

    uris = set()
    for _ in range(100):  # Generate multiple URIs
        provider.disconnect()  # connect to a new URI
        uri = provider.uri
        uris.add(uri)
        assert uri.startswith("https")
        assert "/v3" in uri
    assert len(uris) > 1  # Ensure we're getting different URIs with different

    os.environ.clear()
    os.environ.update(original_env)

    # Disconnect so key isn't cached.
    provider.disconnect()


def test_dynamic_poa_check(mocker, offline_infura_key):
    real = networks.ethereum.sepolia.get_provider("infura")
    mock_web3 = mocker.MagicMock()
    mock_web3.eth.get_block.side_effect = ExtraDataLengthError
    infura = Infura(name=real.name, network=real.network)
    patch = mocker.patch("ape_infura.provider._create_web3")
    patch.return_value = mock_web3

    def make_request(rpc, arguments):
        if rpc == "eth_chainId":
            return {"result": "0x4268"}
        return None

    mock_web3.provider.make_request.side_effect = make_request

    infura.connect()
    mock_web3.middleware_onion.inject.assert_called_once_with(ExtraDataToPOAMiddleware, layer=0)


def test_api_secret():
    os.environ["WEB3_INFURA_PROJECT_SECRET"] = "123"
    session = _get_session()
    assert session.auth == ("", "123")
    del os.environ["WEB3_INFURA_PROJECT_SECRET"]


def test_chain_id(networks, requires_infura_key):
    with networks.ethereum.sepolia.use_provider("infura") as infura:
        assert infura.chain_id == 11155111

    with networks.ethereum.mainnet.use_provider("infura") as infura:
        assert infura.chain_id == 1


def test_chain_id_matches_ape(provider, requires_infura_key):
    """
    Every network we map must be the chain ape thinks it is.
    """
    http_provider = RetryingHTTPProvider(
        provider.uri, session=_get_session(), retry_settings=provider.retry_settings
    )
    try:
        result = http_provider.make_request("eth_chainId", [])
    except HTTPError as err:
        body = err.response.text if err.response is not None else ""
        pytest.fail(f"Infura rejected eth_chainId for {provider.network.choice}: {err} {body}")

    assert int(result["result"], 16) == provider.network.chain_id


def test_chain_id_cached(mocker, networks, offline_infura_key):
    """
    A test just showing we utilize a cached chain ID
    to limit unnecessary requests.
    """

    infura = networks.ethereum.sepolia.get_provider("infura")
    # Do not connect: the web3 client is replaced with a mock below.

    class ChainIdTracker:
        call_count = 0

        def make_request(self, rpc, arguments):
            if rpc == "eth_chainId":
                self.call_count += 1
                return {"result": "0x4268"}
            return None

    tracker = ChainIdTracker()
    mock_web3 = mocker.MagicMock()
    mock_web3.provider.make_request.side_effect = tracker.make_request
    infura._web3 = mock_web3

    # Start off fresh for the sake of the test.
    infura.__dict__.pop("chain_id", None)

    _ = infura.chain_id
    _ = infura.chain_id  # Call again!
    _ = infura.chain_id  # Once more!

    assert tracker.call_count == 1
