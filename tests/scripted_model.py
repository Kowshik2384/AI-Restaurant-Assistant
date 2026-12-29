import json

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult


def call(name, **args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": name}])


class ScriptedModel(BaseChatModel):
    """Plays back prepared replies, streaming text and tool calls like a real model."""

    replies: list

    @property
    def _llm_type(self):
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(generations=[ChatGeneration(message=self.replies.pop(0))])

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        reply = self.replies.pop(0)
        for index, tool_call in enumerate(reply.tool_calls):
            chunk = {**tool_call, "args": json.dumps(tool_call["args"]), "index": index}
            yield ChatGenerationChunk(message=AIMessageChunk("", tool_call_chunks=[chunk]))
        for word in reply.text.split(" ") if reply.text else []:
            yield ChatGenerationChunk(message=AIMessageChunk(word + " "))
