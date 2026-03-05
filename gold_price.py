import json
import urllib.request

GOLD_GRAMS = 300
GRAMS_PER_TROY_OUNCE = 31.1035

def get_gold_valuation() -> str:
    """Fetches the current gold spot price and returns the value of 300g of gold in GBP."""
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }

        # Fetch Gold Price in USD (GC=F)
        url_gold = "https://query1.finance.yahoo.com/v8/finance/chart/GC=F"
        req_gold = urllib.request.Request(url_gold, headers=headers)
        with urllib.request.urlopen(req_gold, timeout=10) as response:
            data_gold = json.loads(response.read().decode())
        price_per_oz_usd = data_gold["chart"]["result"][0]["meta"]["regularMarketPrice"]

        # Fetch USD to GBP exchange rate (GBP=X)
        url_gbp = "https://query1.finance.yahoo.com/v8/finance/chart/GBP=X"
        req_gbp = urllib.request.Request(url_gbp, headers=headers)
        with urllib.request.urlopen(req_gbp, timeout=10) as response:
            data_gbp = json.loads(response.read().decode())
        usd_to_gbp_rate = data_gbp["chart"]["result"][0]["meta"]["regularMarketPrice"]

        # Calculate gold price per troy ounce in GBP
        price_per_oz = price_per_oz_usd * usd_to_gbp_rate

        # Convert to price per gram and calculate total value
        price_per_gram = price_per_oz / GRAMS_PER_TROY_OUNCE
        total_value = price_per_gram * GOLD_GRAMS

        return json.dumps({
            "gold_grams": GOLD_GRAMS,
            "price_per_troy_oz_gbp": round(price_per_oz, 2),
            "price_per_gram_gbp": round(price_per_gram, 2),
            "total_value_gbp": round(total_value, 2),
            "currency": "GBP",
        })

    except Exception as e:
        return json.dumps({"error": f"Failed to fetch gold price: {str(e)}"})
