import asyncio
import os
import argparse
import requests
import locale
import json
import hashlib
from datetime import datetime
from monarchmoney import MonarchMoney
from dotenv import load_dotenv

# Initialize
load_dotenv()
locale.setlocale(locale.LC_ALL, 'en_US.UTF-8')

# Constants
SYNC_LOG_FILE = "sync_log.json"
AW_API_BASE = "https://business.awardwallet.com/api/export/v1"
LOYALTY_API_BASE = "https://loyalty.awardwallet.com/v1"

def get_transaction_hash(txn):
    """Generates a unique hash for a transaction based on date, merchant, and amount."""
    txn_str = "|".join([str(txn.get("date", "")), str(txn.get("merchant", "")), str(txn.get("amount", ""))])
    return hashlib.sha256(txn_str.encode()).hexdigest()

def load_json_file(filename):
    """Generic loader for JSON files."""
    if os.path.exists(filename):
        with open(filename, "r") as f:
            return json.load(f)
    return {}

def save_json_file(filename, data):
    """Generic saver for JSON files."""
    with open(filename, "w") as f:
        json.dump(data, f, indent=4)

async def fetch_point_valuations(api_key):
    """Fetches real-time point/mile valuations from AwardWallet."""
    url = f"{LOYALTY_API_BASE}/point-mile-values/list"
    headers = {"X-Authentication": api_key}

    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(None, lambda: requests.get(url, headers=headers))
    response.raise_for_status()
    
    # Return as a map: {displayName: valuePerPoint}
    # Values from API are in USD_cents_per_point
    data = response.json()
    return {p['provider']: float(p['average_value']) / 100.0 for p in data.get('providers', [])}

def get_args():
    parser = argparse.ArgumentParser(description="Sync AwardWallet points to Monarch Money.")
    parser.add_argument("--account-id", required=True, help="Monarch Account ID")
    parser.add_argument("--category-name", default="Miscellaneous", help="Monarch Category name for transactions (default: Miscellaneous)")
    parser.add_argument("--dry-run", action="store_true", help="Perform a dry run without applying changes")
    parser.add_argument("--session-file", default="monarch_session.pickle", help="Path to session file")
    parser.add_argument("--point-values", default="point_values.json", help="Path to file containing point value mappings")
    return parser.parse_args()

async def get_category_id(mm, category_name):
    """Retrieves the category ID from the category name."""
    categories = await mm.get_transaction_categories()
    for cat in categories.get('categories', []):
        if cat['name'].lower() == category_name.lower():
            return cat['id']
    raise ValueError(f"Category '{category_name}' not found in Monarch.")

async def get_monarch_client(session_file):
    """Initializes and authenticates the Monarch Money client."""
    mm = MonarchMoney()
    if os.path.exists(session_file):
        mm.load_session(session_file)
    else:
        print("Initiating interactive login...")
        await mm.interactive_login()

        mm.save_session(session_file)
        print(f"Session saved to {session_file}")

    return mm

async def sync():
    args = get_args()
    api_key = os.getenv("AWARDWALLET_API_KEY")
    user_id = os.getenv("AWARDWALLET_USER_ID")
    
    if not api_key or not user_id:
        print("Error: AWARDWALLET_API_KEY and AWARDWALLET_USER_ID must be set in .env.")
        return

    # Initialize Clients
    mm = await get_monarch_client(args.session_file)
    category_id = await get_category_id(mm, args.category_name)

    # Fetch AwardWallet Data
    aw_data_url = f"{AW_API_BASE}/connectedUser/{user_id}"
    response = requests.get(aw_data_url, headers={"X-Authentication": api_key})
    response.raise_for_status()
    aw_data = response.json()

    # Build Valuation Map
    valuations = await fetch_point_valuations(api_key)
    valuations.update(load_json_file(args.point_values))

    # Calculate Totals and Process Transactions
    sync_log = load_json_file(SYNC_LOG_FILE)
    new_transactions = []
    total_value_usd = 0.0
    processed_events = set()

    for acc in aw_data.get('accounts', []):
        name = acc.get('displayName')
        balance = acc.get('balanceRaw', 0)
        val_per_point = valuations.get(name, 0.0)

        if val_per_point == 0.0:
            print(f"Warning: No valuation found for {name}. Defaulting to $0.00.")

        # Add to total account value
        total_value_usd += (balance * val_per_point)

        # Process History
        for hist in acc.get('history', []):
            fields = hist.get('fields', [])

            # Helper to find field value by code
            def get_field_val(code):
                for f in fields:
                    if f.get('code') == code:
                        return f.get('value', {}).get('value')
                return None

            # Extract info
            raw_date = get_field_val('PostingDate')
            description = get_field_val('Description') or 'Unknown Transaction'
            miles_val = get_field_val('Miles') or '0'

            # Clean and parse miles
            miles_str = str(miles_val).replace(',', '').replace('+', '')
            try:
                miles_raw = locale.atof(miles_str)
            except ValueError:
                miles_raw = 0

            # Filter out zero-value transactions or common breakdown descriptions
            breakdown_keywords = ["base points", "bonus", "details"]
            if miles_raw == 0 or any(kw in description.lower() for kw in breakdown_keywords):
                continue

            try:
                date = datetime.strptime(raw_date, "%m/%d/%y").strftime("%Y-%m-%d")
            except (ValueError, TypeError):
                date = datetime.now().strftime("%Y-%m-%d")

            # De-duplication check: ignore if we already have a transaction 
            # for this date and total miles count
            event_key = (name, date, miles_raw)
            if event_key in processed_events:
                continue
            processed_events.add(event_key)

            # Convert to USD redemption value
            txn_amount_usd = miles_raw * val_per_point

            txn = {
                "date": date,
                "amount": txn_amount_usd,
                "merchant": description
            }
            txn_hash = get_transaction_hash(txn)

            if txn_hash not in sync_log:
                new_transactions.append((txn_hash, txn))

    # Apply Changes
    if args.dry_run:
        print(f"--- Dry Run Mode ---")
        print(f"Update: ${total_value_usd:,.2f} USD")
        print(f"New transactions: {len(new_transactions)}")
        return

    # Update balance
    await mm.update_account(account_id=args.account_id, account_balance=float(total_value_usd))
    print(f"Updated account to ${total_value_usd:,.2f} USD.")

    # Add transactions
    for txn_hash, tx in new_transactions:
        try:
            await mm.create_transaction(
                date=tx['date'],
                account_id=args.account_id,
                amount=float(tx['amount']),
                merchant_name=tx['merchant'],
                category_id=category_id,
                update_balance=False
            )
            sync_log[txn_hash] = True
            print(f"Added: {tx['merchant']} (${tx['amount']:,.2f})")
        except Exception as e:
            print(f"Error adding transaction {tx['merchant']}: {e}")

    save_json_file(SYNC_LOG_FILE, sync_log)

if __name__ == "__main__":
    asyncio.run(sync())
