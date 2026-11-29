import asyncio

from ai_company.config import ProviderConfig
from ai_company.providers import LLMGateway


class _FakeAsyncClient:
    def __init__(self) -> None:
        self.closed = False

    async def close(self) -> None:
        self.closed = True


def test_gateway_close_closes_wrapped_provider_client():
    config = ProviderConfig(
        name="openai",
        base_url="https://api.openai.com/v1",
        api_key="test-key",
        model="test-model",
    )
    gateway = LLMGateway({"openai": config}, demo_mode=False)
    guarded_provider = gateway._guarded_providers["openai"]
    adapter = guarded_provider._provider
    fake_client = _FakeAsyncClient()
    adapter._client = fake_client

    asyncio.run(gateway.close())

    assert fake_client.closed is True


def test_gateway_close_is_safe_in_demo_mode():
    gateway = LLMGateway({}, demo_mode=True)

    asyncio.run(gateway.close())
