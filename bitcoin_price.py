"""
Bitcoin Valuation Module
========================
Fetches the live BTC/GBP price and calculates the value of the user's
Bitcoin holding. Uses the CoinGecko public API (no key required).
"""

import json
import urllib.request

BTC_HOLDING = 0.06660418


def get_bitcoin_valuation() -> str:
    """Fetches the current Bitcoin price in GBP and returns the value of the user's holding."""
    try:
        url = "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=gbp"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "application/json",
        })

        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode())

        price_per_btc = data["bitcoin"]["gbp"]
        total_value = price_per_btc * BTC_HOLDING

        return json.dumps({
            "btc_holding": BTC_HOLDING,
            "price_per_btc_gbp": round(price_per_btc, 2),
            "total_value_gbp": round(total_value, 2),
            "currency": "GBP",
        })

    except Exception as e:
        return json.dumps({"error": f"Failed to fetch Bitcoin price: {str(e)}"})
