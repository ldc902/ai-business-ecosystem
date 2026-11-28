from __future__ import annotations

import asyncio
import json

from ai_company.worker_service import WorkerService


async def main() -> int:
    service = WorkerService("./data/ai_company.sqlite3")
    try:
        if not service.settings.demo_mode:
            print("This example is demo-only. Set DEMO_MODE=true before running it.")
            return 2

        item = service.enqueue_council_review(
            {
                "objective": (
                    "Assess whether a small service business has a recurring enquiry "
                    "handoff problem worth validating."
                ),
                "constraints": [
                    "Use synthetic example wording only",
                    "Do not contact customers or publish anything",
                    "Do not spend money",
                ],
                "data_scope": "public_business_information",
                "provider_sharing_consent": True,
                "evidence_claim_ids": [],
            },
            idempotency_key="example:queued-council-review:001",
        )
        await service.run_once()
        saved = service.queue.get(item.id)
        if saved is None:
            raise RuntimeError("The queued council job disappeared.")

        result = saved.result or {}
        print(
            json.dumps(
                {
                    "job_id": saved.id,
                    "status": saved.status,
                    "attempts": saved.attempts,
                    "demo_mode": service.settings.demo_mode,
                    "executive_decision": result.get("executive_decision"),
                    "live_model_calls": result.get("collaboration", {}).get(
                        "live_model_calls", 0
                    ),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0 if saved.status == "succeeded" else 1
    finally:
        await service.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
