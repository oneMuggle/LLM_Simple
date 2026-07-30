---
name: deepseek-usage
description: Check DeepSeek account balance and usage information via the official API.
when_to_use: Use when user asks "查看DeepSeek余额", "DeepSeek用了多少额度", "查一下DeepSeek消费", "check deepseek balance"
allowed-tools:
  - run_shell
argument-hint: "[api_key (optional — reads from config if not provided)]"
arguments:
  - api_key
---

# DeepSeek Balance & Usage Check

Query DeepSeek account balance via the official API.

## Prerequisites

A DeepSeek API Key. Priority order:
1. The `$api_key` argument if provided
2. Environment variable `DEEPSEEK_API_KEY`
3. Ask the user to provide one

## Steps

### 1. Get API Key
Try the environment variable first, then `$api_key`, then ask user.

### 2. Query balance
```bash
curl -s -X GET 'https://api.deepseek.com/user/balance' \
  -H 'Accept: application/json' \
  -H 'Authorization: Bearer <API_KEY>'
```

Expected response:
```json
{
  "is_available": true,
  "balance_infos": [
    {
      "currency": "CNY",
      "total_balance": "110.00",
      "granted_balance": "10.00",
      "topped_up_balance": "100.00"
    }
  ]
}
```

### 3. Display results
Format clearly for the user:

```
DeepSeek Account Info
Status: [available/unavailable]

Balance (CNY):
  Total:      xxx.xx
  Recharged:  xxx.xx
  Granted:    xxx.xx

Usage details: https://platform.deepseek.com/usage
```
