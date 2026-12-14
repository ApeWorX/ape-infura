import os

import pytest

from ape_infura import NETWORKS

# Recorded at import time, before any fixture substitutes a placeholder key.
_HAS_API_KEY = bool(
    os.environ.get("WEB3_INFURA_PROJECT_ID") or os.environ.get("WEB3_INFURA_API_KEY")
)


def _has_api_key() -> bool:
    return bool(os.environ.get("WEB3_INFURA_PROJECT_ID") or os.environ.get("WEB3_INFURA_API_KEY"))


# NOTE: Using a str as param for better pytest test-case name generation.
@pytest.fixture(params=[f"{e}:{n}" for e, values in NETWORKS.items() for n in values])
def provider(networks, request, monkeypatch):
    if not _has_api_key():
        # Allow tests that only inspect URIs or keys to run without a real Infura key.
        monkeypatch.setenv("WEB3_INFURA_PROJECT_ID", "ape-infura-offline-test-key")

    ecosystem, network = request.param.split(":")
    ecosystem_cls = networks.get_ecosystem(ecosystem)
    network_cls = ecosystem_cls.get_network(network)
    # Do not connect here: these tests do not need a live connection.
    return network_cls.get_provider("infura")


@pytest.fixture
def requires_infura_key():
    if not _HAS_API_KEY:
        pytest.skip("Requires $WEB3_INFURA_PROJECT_ID or $WEB3_INFURA_API_KEY")


@pytest.fixture
def offline_infura_key(monkeypatch):
    """Supply a placeholder key when none is configured, for tests that never call Infura."""
    if not _has_api_key():
        monkeypatch.setenv("WEB3_INFURA_PROJECT_ID", "ape-infura-offline-test-key")
