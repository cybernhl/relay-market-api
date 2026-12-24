import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from relay_market_api.marketplace import Marketplace, validate_broker_config
from relay_market_api.platform_api import start_api  # noqa
def test_marketplace_escrow_smoke():
    m = Marketplace({"buyer": 10000})
    assert validate_broker_config({"source":"customer_broker_simulated_local"})[0]
if __name__ == "__main__":
    test_marketplace_escrow_smoke(); print("ok")
