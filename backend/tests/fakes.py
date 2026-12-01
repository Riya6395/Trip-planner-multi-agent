class FakeLLM:
    """Stands in for a chat model.

    result: returned on every call; a list is returned one item per call (for multi-round tests).
    error: raised instead. messages / calls: what the model was sent.
    """

    def __init__(self, result=None, error: Exception | None = None):
        self.result, self.error, self.messages, self.calls = result, error, None, []

    def with_structured_output(self, schema, **kwargs):
        return self

    def invoke(self, messages):
        self.messages = messages
        self.calls.append(messages)
        if self.error:
            raise self.error
        return self.result.pop(0) if isinstance(self.result, list) else self.result

    async def ainvoke(self, messages):
        return self.invoke(messages)


class FakeTools:
    """Stands in for the MCP tool client: canned results per tool, or a ToolCallError."""

    def __init__(self, results: dict | None = None, errors: dict | None = None):
        self.results, self.errors, self.calls = results or {}, errors or {}, []

    async def call(self, name, **args):
        from app.tools.client import ToolCallError

        self.calls.append((name, args))
        if name in self.errors:
            raise ToolCallError(f"{name}: {self.errors[name]}")
        return self.results[name]
