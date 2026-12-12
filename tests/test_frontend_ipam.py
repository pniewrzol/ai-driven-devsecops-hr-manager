import pytest

from scripts.validate_frontend_ipam import validate


def configuration(n=0):
    return {
        "networks": {"frontend": {"ipam": {"config": [
            {"subnet": f"172.30.{n}.0/24", "ip_range": f"172.30.{n}.128/25"}
        ]}}},
        "services": {
            "caddy": {"networks": {"frontend": {"ipv4_address": f"172.30.{n}.2"}}},
            "keycloak": {"networks": {"frontend": {}},
                         "environment": {"KC_PROXY_TRUSTED_ADDRESSES": f"172.30.{n}.2"}},
            "app": {"networks": {"frontend": {}}},
        },
    }


@pytest.mark.parametrize("n", [0, 1])
def test_valid_ipam(n):
    validate(configuration(n))


@pytest.mark.parametrize("subnet, pool, proxy, trusted", [
    ("172.30.1.0/24", "172.30.0.128/25", "172.30.1.2", "172.30.1.2"),
    ("172.30.0.0/24", "172.30.0.0/24", "172.30.0.2", "172.30.0.2"),
    ("172.30.0.0/24", "172.30.0.128/25", "172.30.0.130", "172.30.0.130"),
    ("172.30.0.0/24", "172.30.0.128/25", "172.30.1.2", "172.30.1.2"),
    ("172.30.0.0/24", "172.30.0.128/25", "172.30.0.1", "172.30.0.1"),
    ("172.30.0.0/24", "172.30.0.128/25", "172.30.0.0", "172.30.0.0"),
    ("172.30.0.0/24", "172.30.0.128/25", "172.30.0.255", "172.30.0.255"),
    ("172.30.0.0/24", "172.30.0.128/25", "172.30.0.2", "172.30.0.0/24"),
    ("172.30.0.0/24", "172.30.0.0/25", "172.30.0.130", "172.30.0.130"),
    ("172.30.0.0/24", "172.30.0.129/25", "172.30.0.2", "172.30.0.2"),
])
def test_reject_invalid_ipam(subnet, pool, proxy, trusted):
    cfg = configuration()
    cfg["networks"]["frontend"]["ipam"]["config"][0] = {"subnet": subnet, "ip_range": pool}
    cfg["services"]["caddy"]["networks"]["frontend"]["ipv4_address"] = proxy
    cfg["services"]["keycloak"]["environment"]["KC_PROXY_TRUSTED_ADDRESSES"] = trusted
    with pytest.raises(ValueError):
        validate(cfg)


def test_missing_pool_rejected():
    cfg = configuration()
    del cfg["networks"]["frontend"]["ipam"]["config"][0]["ip_range"]
    with pytest.raises(KeyError):
        validate(cfg)


def test_dynamic_service_cannot_claim_static_address():
    cfg = configuration()
    cfg["services"]["app"]["networks"]["frontend"]["ipv4_address"] = "172.30.0.2"
    with pytest.raises(ValueError):
        validate(cfg)
