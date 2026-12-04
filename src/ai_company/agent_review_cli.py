from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

import httpx

from .agent_artifact_verifier import LocalAgentArtifactVerifier
from .agent_review_client import AgentReviewClient, AgentReviewClientError
from .semantic_acceptance_assessor import LocalOllamaSemanticAssessor
from .agent_review_worker import LocalAgentReviewWorker
from .agent_runtime_cli import _validate_loopback_url
from .credential_cli import _get_hidden_secret, _get_piped_secret
from .credential_store import CredentialStoreError
from .validation_evidence_verifier import LocalValidationEvidenceVerifier


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ecosystem-agent-reviewer",
        description=(
            "Run a bounded local independent evidence-gate reviewer. "
            "It verifies run-scoped artifact bytes and still blocks semantic completion approval."
        ),
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Loopback API URL only (default: http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--semantic-model",
        help="Optional distinct Ollama model tag for advisory per-criterion semantic review.",
    )
    parser.add_argument(
        "--ollama-url",
        default="http://127.0.0.1:11434",
        help="Loopback Ollama URL used only with --semantic-model.",
    )
    parser.add_argument(
        "--semantic-timeout-seconds",
        type=float,
        default=180.0,
        help="Bounded semantic Ollama request timeout (30-300 seconds; default: 180).",
    )
    parser.add_argument(
        "--validation-run-id",
        help=(
            "Optional operator-supplied local validation evidence UUID. "
            "Its pinned branch and commit must exactly match each reviewed run."
        ),
    )
    parser.add_argument("--run-id", help="Optional exact source-bound run UUID to review; other inbox runs are ignored.")
    parser.add_argument("--max-reviews", type=int, default=1)
    parser.add_argument("--credential-stdin", action="store_true", help=argparse.SUPPRESS)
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
            validation_run_id = getattr(args, "validation_run_id", None)
            validation_verifier = (
                LocalValidationEvidenceVerifier(Path.cwd())
                if validation_run_id is not None
                else None
            )

            async def run_worker(semantic_assessor=None):
                review_client = AgentReviewClient(
                    http_client,
                    bearer_token=bearer_token,
                    artifact_verifier=LocalAgentArtifactVerifier(Path.cwd()),
                    semantic_assessor=semantic_assessor,
                    validation_evidence_verifier=validation_verifier,
                    validation_run_id=validation_run_id,
                    target_run_id=getattr(args, "run_id", None),
                )
                worker = LocalAgentReviewWorker(
                    review_client,
                    max_reviews=args.max_reviews,
                    max_idle_polls=args.max_idle_polls,
                    poll_interval_seconds=args.poll_interval_seconds,
                )
                return await worker.run()

            semantic_model = getattr(args, "semantic_model", None)
            if semantic_model:
                ollama_url = getattr(args, "ollama_url", "http://127.0.0.1:11434")
                semantic_timeout_seconds = getattr(args, "semantic_timeout_seconds", 180.0)
                async with httpx.AsyncClient(
                    base_url=ollama_url,
                    timeout=httpx.Timeout(semantic_timeout_seconds, connect=5.0),
                    follow_redirects=False,
                    trust_env=False,
                ) as ollama_http_client:
                    assessor = LocalOllamaSemanticAssessor(
                        ollama_http_client,
                        model_name=semantic_model,
                    )
                    summary = await run_worker(assessor)
            else:
                summary = await run_worker()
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
    print("Verdict: blocked (semantic assessment is advisory; owner acceptance is not approved)")
    print(f"Approval enabled: {summary.approval_enabled}")
    print(f"Code execution enabled: {summary.execution_enabled}")
    for item in summary.outcomes:
        print(
            f"Run {item['run_id']}: blocked "
            f"(artifact_bytes_verified={item.get('artifact_bytes_verified', False)}, "
            f"semantic_assessment={item.get('semantic_assessment_status', 'not_run')}, "
            f"criteria_assessed={item.get('semantic_criteria_assessed', 0)}, "
            f"validation_evidence={item.get('validation_evidence_status', 'not_supplied')}, "
            f"validation_tests={item.get('validation_evidence_test_count')}, "
            f"findings={item['findings_count']}, review_message_id={item['review_message_id']})"
        )
    if summary.reviews_recorded == 0:
        print("No eligible independent-review packets were found before the idle-poll limit.")
    print("The reviewer credential was used in memory only and was not saved by this command.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _validate_loopback_url(args.base_url)
        semantic_model = getattr(args, "semantic_model", None)
        if semantic_model is not None:
            if not isinstance(semantic_model, str) or not semantic_model.strip() or len(semantic_model) > 128:
                raise ValueError("--semantic-model must be a non-empty local Ollama model tag.")
            _validate_loopback_url(getattr(args, "ollama_url", "http://127.0.0.1:11434"))
        if not 30.0 <= args.semantic_timeout_seconds <= 300.0:
            raise ValueError("--semantic-timeout-seconds must be between 30 and 300.")
        if not 1 <= args.max_reviews <= 100:
            raise ValueError("--max-reviews must be between 1 and 100.")
        if not 1 <= args.max_idle_polls <= 60:
            raise ValueError("--max-idle-polls must be between 1 and 60.")
        if not 0.1 <= args.poll_interval_seconds <= 30:
            raise ValueError("--poll-interval-seconds must be between 0.1 and 30.")
        validation_run_id = getattr(args, "validation_run_id", None)
        if validation_run_id is not None:
            try:
                if (
                    not isinstance(validation_run_id, str)
                    or str(uuid.UUID(validation_run_id)) != validation_run_id
                ):
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                raise ValueError("--validation-run-id must be a canonical UUID.") from None
            if args.max_reviews != 1:
                raise ValueError(
                    "--max-reviews must be 1 when --validation-run-id is supplied."
                )
        token = (
            _get_piped_secret()
            if args.credential_stdin
            else _get_hidden_secret(
                "Enter the one-time reviewer agent credential (input hidden): "
            )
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
