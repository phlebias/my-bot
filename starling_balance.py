import os
import json
import urllib.request

STARLING_API_BASE = "https://api.starlingbank.com/api/v2"

def get_starling_balance() -> str:
    """Fetches the balance of the user's Starling Bank account(s) using the API.
    Supports multiple accounts by checking comma-separated tokens in STARLING_ACCESS_TOKEN.
    """
    token_str = os.environ.get("STARLING_ACCESS_TOKEN", "")
    tokens = [t.strip() for t in token_str.split(",") if t.strip()]
    
    if not tokens:
        return json.dumps({"error": "STARLING_ACCESS_TOKEN is not set in the .env file."})

    all_results = []
    errors = []

    for token in tokens:
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "BillBot/1.0",
        }

        try:
            # Step 1: Get the account UID
            accounts_req = urllib.request.Request(
                f"{STARLING_API_BASE}/accounts", headers=headers
            )
            with urllib.request.urlopen(accounts_req, timeout=10) as resp:
                accounts_data = json.loads(resp.read().decode())

            accounts = accounts_data.get("accounts", [])
            if not accounts:
                continue

            # Collect balances for all accounts linked to this token
            for account in accounts:
                account_uid = account["accountUid"]
                account_name = account.get("name", "Starling Account")
                currency = account.get("currency", "GBP")

                # Step 2: Get the balance for this account
                balance_req = urllib.request.Request(
                    f"{STARLING_API_BASE}/accounts/{account_uid}/balance",
                    headers=headers,
                )
                with urllib.request.urlopen(balance_req, timeout=10) as resp:
                    balance_data = json.loads(resp.read().decode())

                # Extract the key balance figures
                cleared = balance_data.get("clearedBalance", {})
                effective = balance_data.get("effectiveBalance", {})

                all_results.append({
                    "account_name": account_name,
                    "currency": currency,
                    "cleared_balance": cleared.get("minorUnits", 0) / 100,
                    "effective_balance": effective.get("minorUnits", 0) / 100,
                })

                # Step 3: Get Spaces (savings pots) for this account
                try:
                    spaces_req = urllib.request.Request(
                        f"{STARLING_API_BASE}/account/{account_uid}/spaces",
                        headers=headers,
                    )
                    with urllib.request.urlopen(spaces_req, timeout=10) as resp:
                        spaces_data = json.loads(resp.read().decode())

                    for space in spaces_data.get("savingsGoals", []):
                        space_name = space.get("name", "Unnamed Space")
                        space_balance = space.get("totalSaved", {})
                        
                        # Use a more descriptive name if it's a joint account space
                        prefix = account_name if "Joint" in account_name else "Starling"
                        
                        all_results.append({
                            "account_name": f"{prefix} - Space: {space_name}",
                            "currency": currency,
                            "balance": space_balance.get("minorUnits", 0) / 100,
                        })
                except Exception:
                    pass  # Spaces permission may not be granted, skip silently

        except urllib.error.HTTPError as e:
            error_body = e.read().decode() if e.readable() else ""
            errors.append(f"Starling API error {e.code}: {error_body[:200]}")
        except Exception as e:
            errors.append(f"Failed to fetch Starling balance: {str(e)}")

    if not all_results and errors:
        return json.dumps({"error": " | ".join(errors)})
    
    return json.dumps({"accounts": all_results})
