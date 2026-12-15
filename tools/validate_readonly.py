"""Live read-only validation utility (Milestone G).

DISABLED BY DEFAULT. Running this against a real device requires ALL of:
  --i-authorise-live  (explicit flag)
plus a confirmed device IP.

Performs exactly the four evidence-supported read-only operations of
research/docs/live-validation-plan.md with conservative spacing. No writes,
no scans, no retries beyond two.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "src"))

from pydielle.device import DielleClient, discover
from pydielle.exceptions import DielleError
from pydielle.protocols import get_adapter, split_frame

REQUEST_SPACING_S = 2.0
STEPS = [
    ("2ways", '["2WC","1","0310"]'),
    ("syevo", '["SEC","3","I30001000000000000","I30002000000000000","I30017000000000000"]'),
    ("syevo", '["SEL","0"]'),
]


async def main() -> int:
    parser = argparse.ArgumentParser(description="Dielle live read-only validation")
    parser.add_argument("--host", required=True, help="Confirmed controller IP")
    parser.add_argument("--family", choices=["auto", "syevo", "2ways"], default="auto")
    parser.add_argument("--i-authorise-live", action="store_true")
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args()

    if not args.i_authorise_live:
        print("REFUSED: live validation requires --i-authorise-live")
        return 2

    results = []
    if args.family in ("auto", "2ways"):
        # step 0: discovery first (harmless broadcast, listens passively)
        print("[discovery] broadcasting CF4 '0' and listening 6 s...")
        try:
            replies = await discover(timeout=6.0)
            for r in replies:
                print(f"  found device id={r.device_id} ip={r.ip}")
            results.append(("discovery", [r.__dict__ for r in replies]))
        except DielleError as err:
            print(f"  discovery failed: {err}")

    adapter_family = args.family if args.family != "auto" else None
    for family, frame in STEPS:
        if adapter_family and family != adapter_family:
            continue
        await asyncio.sleep(REQUEST_SPACING_S)
        print(f"[{family}] sending {frame}")
        client = DielleClient(args.host, response_timeout=args.timeout)
        if family == "2ways":
            client.adapter = get_adapter("2ways")
        else:
            client.adapter = get_adapter("syevo")
        try:
            async with client:
                reply = await client._pool.request(args.host, 80, frame)
            fields = split_frame(reply)
            print(f"  reply: {json.dumps(fields)[:300]}")
            results.append((family, fields))
        except DielleError as err:
            print(f"  FAILED: {err}")
            results.append((family, {"error": str(err)}))

    print("\n=== sanitised evidence ===")
    print(json.dumps(results, indent=2, default=str)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
