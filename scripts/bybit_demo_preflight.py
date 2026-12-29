"""Read-only Bybit Demo Trading account preflight for KINGS.

This script never places, amends, or cancels orders and never requests
withdrawals or transfers. It prints only redacted permission/account metadata.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kings.bybit_account import BybitDemoAccountClient, BybitDemoAccountError


async def main(credentials_file: str) -> int:
    client = None
    try:
        client = BybitDemoAccountClient.from_credentials_file(credentials_file)
        result = await client.preflight()
        print(json.dumps(result, indent=2))
        return 0
    except BybitDemoAccountError as exc:
        print(json.dumps({
            "environment": "BYBIT_DEMO",
            "authenticated": False,
            "execution_enabled": False,
            "error": str(exc),
        }, indent=2))
        return 1
    finally:
        if client is not None:
            await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="KINGS read-only Bybit Demo preflight")
    parser.add_argument("--credentials-file", required=True)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.credentials_file)))
