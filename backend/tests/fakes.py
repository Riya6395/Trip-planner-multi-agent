class FakeLLM:
    """Stands in for a chat model: returns a fixed structured result and records the prompt."""

    def __init__(self, result=None, error: Exception | None = None):
        self.result, self.error, self.messages = result, error, None

    def with_structured_output(self, schema):
        return self

    def invoke(self, messages):
        self.messages = messages
        if self.error:
            raise self.error
        return self.result
