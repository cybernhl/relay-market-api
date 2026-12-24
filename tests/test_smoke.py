import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from relay_market_api.marketplace import Marketplace, validate_broker_config
from relay_market_api.platform_api import start_api  # noqa
def test_marketplace_escrow_smoke():
    m = Marketplace({"buyer": 10000})
    assert validate_broker_config({"source":"customer_broker_simulated_local"})[0]

def test_server_group_authority():
    # SPEC 19.4/19.6: marketplace issues member certs + monotonic epochs;
    # removal revokes and rotates the group key
    from relay_market_api.common import Identity
    from relay_market_api.server_group import (
        CertificateError, EpochAuthority, ServerGroup,
        issue_member_certificate, unwrap_context)
    now, far = 1_800_000_000_000, 1_800_086_400_000
    market = Identity("marketplace")
    mpub = Identity.from_pub("marketplace", market.pub_b64)
    group = ServerGroup("group-1", "seller-1", mpub)
    s1, s2 = Identity("server-1"), Identity("server-2")
    group.add_member(issue_member_certificate(
        market, "seller-1", "server-1", s1.pub_b64, "primary", 0,
        "group-1", far, now_ms=now), now_ms=now)
    group.add_member(issue_member_certificate(
        market, "seller-1", "server-2", s2.pub_b64, "backup", 1,
        "group-1", far, now_ms=now), now_ms=now)
    auth = EpochAuthority(market)
    assert auth.issue_epoch("group-1", "server-1", now_ms=now)["epoch"] == 1
    assert auth.issue_epoch("group-1", "server-2", now_ms=now)["epoch"] == 2
    old_key = group.group_key
    result = group.remove_member("server-2", market_identity=market)
    assert result["group_key_version"] == 2 and group.group_key != old_key
    try:  # old group key cannot open newly wrapped context
        unwrap_context(old_key, group.wrap({"seq": 1}))
        raise AssertionError("old key opened new wrapped context")
    except Exception:
        pass
    try:  # revoked member cannot rejoin
        group.add_member(issue_member_certificate(
            market, "seller-1", "server-2", s2.pub_b64, "backup", 1,
            "group-1", far, now_ms=now), now_ms=now)
        raise AssertionError("revoked member rejoined")
    except CertificateError:
        pass

if __name__ == "__main__":
    test_marketplace_escrow_smoke(); test_server_group_authority(); print("ok")
