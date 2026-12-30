import pytest
from starlette.requests import Request

from evalforge_api.configuration import trusted_proxy_config, validate_environment
from evalforge_api.main import client_address, rate_limit_key

PEER = "10.1.2.3"


def req(xff=None, peer=PEER):
    headers = [(b"x-forwarded-for", v.encode()) for v in ([xff] if isinstance(xff, str) else xff or [])]
    return Request({"type": "http", "headers": headers, "client": (peer, 5000) if peer else None})


@pytest.fixture
def trust(monkeypatch):
    def set_(hops, cidrs="10.0.0.0/8"):
        monkeypatch.setenv("EVALFORGE_TRUSTED_PROXY_HOPS", str(hops))
        monkeypatch.setenv("EVALFORGE_TRUSTED_PROXY_CIDRS", cidrs)

    monkeypatch.delenv("EVALFORGE_TRUSTED_PROXY_HOPS", raising=False)
    monkeypatch.delenv("EVALFORGE_TRUSTED_PROXY_CIDRS", raising=False)
    return set_


def test_default_trusts_nothing(trust):
    assert client_address(req("203.0.113.9")) == PEER
    # control: the same request is trusted once both settings are present, so this test fails if trust is hard-wired off
    trust(1)
    assert client_address(req("203.0.113.9")) == "203.0.113.9"


def test_hops_without_cidrs_or_cidrs_without_hops_trust_nothing(trust, monkeypatch):
    trust(1, "")
    assert client_address(req("203.0.113.9")) == PEER
    trust(0, "10.0.0.0/8")
    assert client_address(req("203.0.113.9")) == PEER
    trust(1, "10.0.0.0/8")
    assert client_address(req("203.0.113.9")) == "203.0.113.9"


def test_header_from_untrusted_peer_is_ignored(trust):
    trust(1)
    assert client_address(req("203.0.113.9", peer="198.51.100.7")) == "198.51.100.7"
    assert client_address(req("203.0.113.9", peer="10.200.0.1")) == "203.0.113.9"


def test_one_hop_uses_last_entry(trust):
    trust(1)
    assert client_address(req("203.0.113.9")) == "203.0.113.9"
    assert client_address(req("6.6.6.6, 203.0.113.9")) == "203.0.113.9"


def test_two_hops_cdn_and_reverse_proxy(trust):
    trust(2)
    # client, then the CDN address appended by the reverse proxy
    assert client_address(req("203.0.113.9, 172.70.0.1")) == "203.0.113.9"


def test_three_hops(trust):
    trust(3)
    assert client_address(req("203.0.113.9, 172.70.0.1, 10.9.9.9")) == "203.0.113.9"


def test_spoofed_leading_entries_are_ignored(trust):
    trust(2)
    assert client_address(req("1.1.1.1, 2.2.2.2, 203.0.113.9, 172.70.0.1")) == "203.0.113.9"
    trust(1)
    assert client_address(req("1.1.1.1, 203.0.113.9")) == "203.0.113.9"


def test_fewer_entries_than_hops_falls_back_to_peer(trust):
    trust(3)
    assert client_address(req("203.0.113.9, 172.70.0.1")) == PEER
    assert client_address(req(None)) == PEER


def test_multiple_header_lines_are_joined_in_order(trust):
    trust(2)
    assert client_address(req(["1.1.1.1, 203.0.113.9", "172.70.0.1"])) == "203.0.113.9"


def test_invalid_selected_entry_falls_back_to_peer(trust):
    trust(1)
    assert client_address(req("203.0.113.9, garbage")) == PEER
    assert client_address(req("")) == PEER
    assert client_address(req("203.0.113.9:80")) == PEER


def test_invalid_leading_entry_is_not_read(trust):
    trust(1)
    assert client_address(req("garbage, 203.0.113.9")) == "203.0.113.9"


def test_ipv6_client_and_ipv6_proxy_cidr(trust):
    trust(1, "fd00::/8, 10.0.0.0/8")
    assert client_address(req("2001:db8::1", peer="fd00::5")) == "2001:db8::1"
    assert client_address(req("2001:DB8:0:0::1", peer="fd00::5")) == "2001:db8::1"
    assert client_address(req("2001:db8::1", peer="2001:db8::99")) == "2001:db8::99"


def test_ipv4_peer_is_not_matched_by_ipv6_cidr(trust):
    trust(1, "fd00::/8")
    assert client_address(req("203.0.113.9")) == PEER


def test_missing_or_non_ip_peer_never_trusts_header(trust):
    trust(1)
    assert client_address(req("203.0.113.9", peer=None)) == "unknown"
    assert client_address(req("203.0.113.9", peer="testclient")) == "testclient"


@pytest.mark.parametrize("hops", ["-1", "abc", "1.5", "²"])
def test_bad_hops_rejected(monkeypatch, hops):
    monkeypatch.setenv("EVALFORGE_TRUSTED_PROXY_HOPS", hops)
    with pytest.raises(RuntimeError, match="EVALFORGE_TRUSTED_PROXY_HOPS"):
        trusted_proxy_config()
    with pytest.raises(RuntimeError, match="EVALFORGE_TRUSTED_PROXY_HOPS"):
        validate_environment()


@pytest.mark.parametrize("cidrs", ["10.0.0.0/33", "not-a-cidr", "10.0.0.0/8, nope"])
def test_bad_cidrs_rejected(monkeypatch, cidrs):
    monkeypatch.delenv("EVALFORGE_TRUSTED_PROXY_HOPS", raising=False)
    monkeypatch.setenv("EVALFORGE_TRUSTED_PROXY_CIDRS", cidrs)
    with pytest.raises(RuntimeError, match="EVALFORGE_TRUSTED_PROXY_CIDRS"):
        validate_environment()


def test_old_boolean_setting_no_longer_trusts_anything(trust, monkeypatch):
    monkeypatch.setenv("EVALFORGE_TRUST_PROXY", "true")
    assert client_address(req("203.0.113.9")) == PEER
    assert client_address(req("203.0.113.9", peer="10.200.0.1")) == "10.200.0.1"
    trust(1)
    assert client_address(req("203.0.113.9")) == "203.0.113.9"


def test_rate_limit_key_groups_ipv6_by_64():
    assert rate_limit_key("2001:db8:1:2:aaaa:bbbb:cccc:dddd") == "2001:db8:1:2::/64"
    assert rate_limit_key("2001:db8:1:2::1") == rate_limit_key("2001:db8:1:2:ffff::9")
    assert rate_limit_key("2001:db8:1:3::1") != rate_limit_key("2001:db8:1:2::1")


def test_rate_limit_key_normalizes_ipv4_mapped_and_keeps_ipv4():
    assert rate_limit_key("::ffff:203.0.113.9") == "203.0.113.9"
    assert rate_limit_key("::ffff:cb00:7109") == "203.0.113.9"
    assert rate_limit_key("203.0.113.9") == "203.0.113.9"
    assert rate_limit_key("unknown") == "unknown"
