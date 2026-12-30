#!/usr/bin/env python3
import json

from app.runner import run_test_cases

if __name__ == "__main__":
    payload = run_test_cases()
    print(json.dumps({"passed": payload["passed"], "total": payload["total"]}, indent=2))
    for row in payload["results"]:
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"[{mark}] Case {row['id']}: {row['title']} -> {row['call_outcome']} human={row['needs_human']}")
