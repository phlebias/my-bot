"""
Fixed Investments Module
========================
Reads fixed investment values from fixed_investments.json.
These are investments that are updated manually, roughly once a year.
"""

import json
import os


def get_fixed_investments() -> str:
    """Loads and returns the fixed investment data from the JSON file."""
    json_path = os.path.join(os.path.dirname(__file__), "fixed_investments.json")
    try:
        with open(json_path, "r") as f:
            data = json.load(f)

        investments = data.get("investments", [])
        last_updated = data.get("last_updated", "unknown")
        total = sum(inv["value_gbp"] for inv in investments)

        return json.dumps({
            "last_updated": last_updated,
            "investments": investments,
            "total_gbp": total,
        })
    except Exception as e:
        return json.dumps({"error": str(e)})


def update_fixed_investment(name: str, value_gbp: float) -> str:
    """Updates the value of a named fixed investment in the JSON file."""
    json_path = os.path.join(os.path.dirname(__file__), "fixed_investments.json")
    try:
        with open(json_path, "r") as f:
            data = json.load(f)

        # Find the investment by name (case-insensitive)
        found = False
        for inv in data.get("investments", []):
            if inv["name"].lower() == name.lower():
                old_value = inv["value_gbp"]
                inv["value_gbp"] = value_gbp
                found = True
                break

        if not found:
            return json.dumps({
                "error": f"Investment '{name}' not found.",
                "available": [inv["name"] for inv in data.get("investments", [])],
            })

        # Update the last_updated date
        from datetime import date
        data["last_updated"] = date.today().isoformat()

        with open(json_path, "w") as f:
            json.dump(data, f, indent=4)
            f.write("\n")

        return json.dumps({
            "success": True,
            "name": name,
            "old_value_gbp": old_value,
            "new_value_gbp": value_gbp,
        })
    except Exception as e:
        return json.dumps({"error": str(e)})
