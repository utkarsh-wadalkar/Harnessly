import pytest

from packages.connection import Connection
from packages.providers import CompletionRequest, CompletionResult, Provider, ProviderError


class FakeProvider(Provider):
    """Scripted connection: returns queued replies, records requests."""
    id = "fake"
    display_name = "Fake"
    kind = "api"

    def __init__(self, replies, reported_model="fake-model-1"):
        self.replies = list(replies)
        self.requests: list[CompletionRequest] = []
        self.reported_model = reported_model

    def detect(self):
        raise NotImplementedError

    def complete(self, request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, ProviderError):
            raise reply
        return CompletionResult(text=reply, provider_id=self.id, model=self.reported_model)


@pytest.fixture
def make_connection():
    def make(replies, reported_model="fake-model-1", model=None):
        provider = FakeProvider(replies, reported_model)
        return Connection(provider, model), provider
    return make
