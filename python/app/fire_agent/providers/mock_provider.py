from ..models import ProviderResult
from ..rules import baseline
from .base import ModelProvider


class MockModelProvider(ModelProvider):
    name = "mock"
    model = "offline-fixture-v1"

    async def generate_structured(self, context):
        result = baseline(context)
        result.safety_notes.append("Mock 测试输出，不是实际大模型分析。")
        return ProviderResult(output=result, input_tokens=0, output_tokens=0)
