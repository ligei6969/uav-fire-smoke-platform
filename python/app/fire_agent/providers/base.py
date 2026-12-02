from abc import ABC, abstractmethod

from ..models import ProviderResult


class ModelProvider(ABC):
    name = "abstract"
    model = "unspecified"

    @abstractmethod
    async def generate_structured(self, context: dict) -> ProviderResult:
        """Return validated structured output with actual token usage if known."""
