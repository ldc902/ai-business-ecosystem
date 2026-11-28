from __future__ import annotations

import json
from datetime import datetime, timezone

from ai_company.workflows import EnquiryWorkflow, SimulationOutcome


def main() -> None:
    workflow = EnquiryWorkflow(max_attempts=3, retry_delay_seconds=30)
    now = datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)

    submitted = workflow.submit(
        {
            "event_id": "SYN-DEMO-001",
            "idempotency_key": "synthetic-demo:001",
            "category": "sales",
            "summary_code": "product_question",
            "received_at": "2026-11-28T00:00:00+00:00",
        },
        now=now,
    )
    if submitted.status != "accepted" or submitted.item is None:
        raise RuntimeError(f"Synthetic demo event was not accepted: {submitted.issue_codes}")

    workflow.process(
        submitted.item.task_id,
        SimulationOutcome.SUCCESS,
        now=now,
    )
    workflow.approve(
        submitted.item.task_id,
        "DEMO-REVIEWER",
        now=now,
    )
    workflow.simulate_send(submitted.item.task_id, now=now)

    print(json.dumps(workflow.report().to_dict(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
