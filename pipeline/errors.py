"""Stable failure codes shared by offline commands."""


class PipelineError(Exception):
    def __init__(self, code: int, reason: str, context: str = ""):
        self.code = code
        self.reason = reason
        self.context = context
        super().__init__(f"{reason} {context}".strip())
