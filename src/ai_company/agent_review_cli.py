from __future__ import annotations

import argparse
import asyncio
import httpx
import sys

from .agent_review_client import AgentReviewClient, AgentReviewClientError
from .agent_review_worker import LocalAgentReviewWorker
from .agent_runtime_cli import _validate_loopback_url
from .credential_cli import _get_hidden_secret
from .credential_store import CredentialStoreError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ecosystem-agent-reviewer",
        description=(
            "Run a bounded local criterion-evidence indexer. "
            "It records exact lexical quote anchors while keeping every criterion unresolved."
        ),
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Loopback API URL only (default: http://127.0.0.1:8000).",
    )
    parser.add_argument("--max-reviews", type=int, default=1)
    parser.add_argument("--max-idle-polls", type=int, default=3)
    parser.add_argument("--poll-interval-seconds", type=float, default=2.0)
    return parser


async def _run(args: argparse.Namespace, bearer_token: str) -> int:
    try:
        async with httpx.AsyncClient(
            base_url=args.base_url,
            timeout=httpx.Timeout(15.0, connect=5.0),
            follow_redirects=False,
            trust_env=False,
        ) as http_client:
            review_client = AgentReviewClient(http_client, bearer_token=bearer_token)
            worker = LocalAgentReviewWorker(
                review_client,
                max_reviews=args.max_reviews,
                max_idle_polls=args.max_idle_polls,
                poll_interval_seconds=args.poll_interval_seconds,
            )
            summary = await worker.run()
    except httpx.HTTPStatusError as exc:
        print(
            f"Local API rejected the reviewer request (HTTP {exc.response.status_code}); "
            "response content was not printed.",
            file=sys.stderr,
        )
        return 1
    except httpx.RequestError:
        print(
            "The loopback API request failed. Confirm that the local API is running.",
            file=sys.stderr,
        )
        return 1
    except (ValueError, AgentReviewClientError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Local reviewer stopped safely ({type(exc).__name__}).", file=sys.stderr)
        return 1

    print("Independent evidence-gate reviewer finished.")
    print(f"Reviews recorded: {summary.reviews_recorded}")
    print("Verdict: blocked (lexical anchors are not semantic review or approval)")
    print(f"Approval enabled: {summary.approval_enabled}")
    print(f"Code execution enabled: {summary.execution_enabled}")
    print("All acceptance criteria remain unresolved; inspect source-linked findings before any human decision.")
    for item in summary.outcomes:
        print(
            f"Run {item['run_id']}: blocked "
            f"(findings={item['findings_count']}, review_message_id={item['review_message_id']})"
        )
    if summary.reviews_recorded == 0:
        print("No eligible independent-review packets were found before the idle-poll limit.")
    print("The reviewer credential was used in memory only and was not saved by this command.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _validate_loopback_url(args.base_url)
        if not 1 <= args.max_reviews <= 100:
            raise ValueError("--max-reviews must be between 1 and 100.")
        if not 1 <= args.max_idle_polls <= 60:
            raise ValueError("--max-idle-polls must be between 1 and 60.")
        if not 0.1 <= args.poll_interval_seconds <= 30:
            raise ValueError("--poll-interval-seconds must be between 0.1 and 30.")
        token = _get_hidden_secret(
            "Enter the one-time reviewer agent credential (input hidden): "
        )
        return asyncio.run(_run(args, token))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except CredentialStoreError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("Independent review cancelled. No review was recorded.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
