#!/usr/bin/env python3
"""Save one successful and one failed/handoff run for the submission pack."""

from __future__ import annotations

import json
from pathlib import Path

from app.agents.decision import rebuild_day_schedule
from app.runner import reset_system, run_visit

OUT = Path("outputs")


def main() -> None:
    reset_system()
    success = run_visit(
        "V09",
        [
            {"type": "dtmf", "value": "1"},
            {
                "type": "speech",
                "value": "Fridge is not cooling. Landmark is SV Road signal. Slot 09:00-11:00 is fine.",
            },
        ],
    )
    failed = run_visit("V07", [{"type": "speech", "value": "How much will the repair cost?"}])
    OUT.mkdir(exist_ok=True)
    (OUT / "trace_success.json").write_text(json.dumps(success, indent=2, default=str), encoding="utf-8")
    (OUT / "trace_failed_or_handoff.json").write_text(json.dumps(failed, indent=2, default=str), encoding="utf-8")
    rebuild_day_schedule()
    print("Wrote outputs/trace_success.json and outputs/trace_failed_or_handoff.json")
    print("Upload the same two runs to LangSmith after setting LANGCHAIN_API_KEY.")


if __name__ == "__main__":
    main()
