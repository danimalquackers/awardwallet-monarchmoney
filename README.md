# AwardWallet to Monarch Money Sync

This repository contains a set of scripts to sync reward point balances and transaction history from [AwardWallet](https://awardwallet.com) into a [Monarch Money](https://monarchmoney.com) account.

## Features

- **Point to USD Conversion:** Fetches real-time point/mile valuations from the AwardWallet API and calculates the total USD value of your points.
- **Transaction Sync:** Pulls historical reward activity from AwardWallet and mirrors it as transactions in Monarch Money.
- **Valuation Overrides:** Supports custom point valuations via a local `point_values.json` file.

## Prerequisites

- **AwardWallet API Key:** You need an AwardWallet Business API key and connected user ID.
- **Monarch Money Session:** The script uses the `monarchmoneycommunity` package to manage your session.

## Configuration

1. **Environment Variables:** Create a `.env` file in the root directory:
   ```env
   AWARDWALLET_API_KEY=your_api_key
   AWARDWALLET_USER_ID=your_user_id
   ```
2. **Point Valuations:** Optionally create `point_values.json` to override values:
   ```json
   {
     "Alaska Airlines (Atmos Rewards)": 0.0221
   }
   ```

## Usage

### Run Sync

```bash
python3 sync_points.py --account-id <YOUR_MONARCH_ACCOUNT_ID> --category-name "Miscellaneous"
```

### Dry Run

Verify changes without applying them to Monarch:

```bash
python3 sync_points.py --account-id <YOUR_MONARCH_ACCOUNT_ID> --dry-run
```

### Arguments

- `--account-id`: (Required) The ID of the target account in Monarch Money.
- `--category-name`: (Optional) The name of the Monarch category for synced transactions. Defaults to "Miscellaneous".
- `--dry-run`: (Optional) Simulate the process and print results without modifying data.
- `--session-file`: (Optional) Path to your session file (default: `monarch_session.pickle`).
- `--point-values`: (Optional) Path to a file containing mapping overrides for accounts to point redemption values (default: `point_values.json`).

## Security

- **Sensitive Data:** This script handles financial session tokens. Never commit `.env`, `monarch_session.pickle`, or `mm_session.pickle` to version control.
- **Validation:** Always perform a `--dry-run` when updating your configuration or sync logic.
