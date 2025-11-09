import json
from typing import Any

import requests

from task.models.message import Message
from task.models.role import Role
from task.tools.base import BaseTool


class OpenAIClient:

    def __init__(self, model: str, api_key: str, tools: list[BaseTool] | None = None):
        if not api_key or api_key.strip() == "":
            raise ValueError("API key cannot be null or empty")
        self._model = model
        self._api_key = f"Bearer {api_key}"
        self._tools_dict: dict[str, BaseTool] = {tool.name: tool for tool in tools} or {}
        self._tools_schemas: list[str] = [tool.openai_schema for tool in tools] or []
        self.__endpoint = "https://api.openai.com/v1/chat/completions"

        # print(self.__endpoint)
        # print(json.dumps(self._tools_schemas, indent=4))

    def get_completion(self, messages: list[Message], print_request: bool = True) -> Message:

        headers = {
            "Authorization": self._api_key,
            "Content-Type": "application/json"
        }
        request_data = {
            "model": self._model,
            "messages": [msg.to_dict() for msg in messages],
            "tools": self._tools_schemas,
        }

        # if print_request:
        #     print(self.__endpoint)
        #     print("REQUEST:", json.dumps({"messages": [msg.to_dict() for msg in messages]}, indent=2))

        response = requests.post(url=self.__endpoint, headers=headers, json=request_data)

        if response.status_code == 200:
            data = response.json()

            choices = data.get("choices", [])
            if choices:
                choice = choices[0]
                # print("RESPONSE:", json.dumps(choice, indent=2))
                # print("-" * 100)

                message_data = choice["message"]
                content = message_data.get("content", "")
                tool_calls = message_data.get("tool_calls")

                ai_response = Message(role=Role.AI, content=content, tool_calls=tool_calls)

                if choice["finish_reason"] == "tool_calls" and tool_calls:
                    messages.append(ai_response)
                    tool_messages = self._process_tool_calls(tool_calls)
                    messages.extend(tool_messages)
                    return self.get_completion(messages=messages, print_request=True)
                else:
                    return ai_response
            raise ValueError("No Choice has been present in the response")
        else:
            raise Exception(f"HTTP {response.status_code}: {response.text}")

    def _process_tool_calls(self, tool_calls: list[dict[str, Any]]) -> list[Message]:
        """Process tool calls and add results to messages."""
        tool_messages = []
        for tool_call in tool_calls:
            tool_call_id = tool_call["id"]
            function = tool_call["function"]
            function_name = function["name"]
            arguments = json.loads(function["arguments"])

            tool_execution_result = self._call_tool(function_name, arguments)

            tool_messages.append(Message(
                role=Role.TOOL,
                name=function_name,
                tool_call_id=tool_call_id,
                content=tool_execution_result
            ))

            # print(f"FUNCTION '{function_name}'\n{tool_execution_result}\n{'-' * 50}")

            # FYI: It is important to provide `tool_call_id` in TOOL Message. By `tool_call_id` LLM make a  relation
            #      between Assistant message `tool_calls[i][id]` and message in history.
            #      In case if no Tool message presented in history (no message at all or with different tool_call_id),
            #      then LLM with answer with Error (that not find tool message with specified id).

        return tool_messages

    def _call_tool(self, function_name: str, arguments: dict[str, Any]) -> str:
        tool = self._tools_dict.get(function_name)
        if tool:
            return tool.execute(arguments)

        print(f"Unknown function: {function_name}")

