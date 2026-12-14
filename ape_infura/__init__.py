from ape import plugins


@plugins.register(plugins.Config)
def config_class():
    from ape_infura.config import InfuraConfig

    return InfuraConfig


@plugins.register(plugins.ProviderPlugin)
def providers():
    from ape_infura.provider import Infura
    from ape_infura.utils import NETWORKS

    for ecosystem_name in NETWORKS:
        for network_name in NETWORKS[ecosystem_name]:
            yield ecosystem_name, network_name, Infura


def __getattr__(name: str):
    if name == "Infura":
        from ape_infura.provider import Infura

        return Infura

    if name == "InfuraConfig":
        from ape_infura.config import InfuraConfig

        return InfuraConfig

    if name == "NETWORKS":
        from ape_infura.utils import NETWORKS

        return NETWORKS

    raise AttributeError(name)


__all__ = [
    "Infura",
    "InfuraConfig",
    "NETWORKS",
]
