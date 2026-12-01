from __future__ import annotations

import asyncio
from pathlib import Path
import sys
from time import perf_counter


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from ai_company.llm.contracts import GenerationRequest, ProviderError
from ai_company.llm.ollama_local import OllamaLocalProvider


MODEL = "qwen3:1.7b"
EXPECTED_RESPONSE = "LOCAL_ADAPTER_OK"


async def run_smoke_test() -> int:
    provider = OllamaLocalProvider(model=MODEL, timeout_seconds=120)
    started = perf_counter()

    try:
        response = await provider.generate(
            GenerationRequest(
                system_prompt=(
                    "You are performing a bounded local adapter smoke test. "
                    "Follow the user instruction exactly. Do not add an explanation."
                ),
                user_prompt=(
                    f"Reply with exactly: {EXPECTED_RESPONSE} /no_think"
                ),
                max_output_tokens=64,
            )
        )
    finally:
        await provider.close()

    elapsed_seconds = perf_counter() - started
    actual_response = response.text.strip()
    passed = actual_response == EXPECTED_RESPONSE

    print(f"provider={response.provider}")
    print(f"model={response.model}")
    print(f"elapsed_seconds={elapsed_seconds:.3f}")
    print(f"prompt_tokens={response.usage.input_tokens}")
    print(f"completion_tokens={response.usage.output_tokens}")
    print(f"total_tokens={response.usage.total_tokens}")
    print(f"response={actual_response}")
    print(f"result={'passed' if passed else 'unexpected_response'}")

    return 0 if passed else 2


def main() -> int:
    try:
        return asyncio.run(run_smoke_test())
    except ProviderError as exc:
        print("result=failed")
        print(f"error_code={exc.code}")
        print(f"error_type={exc.error_type or 'unknown'}")
        return 1
    except KeyboardInterrupt:
        print("result=interrupted")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
