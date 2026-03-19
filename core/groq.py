from groq import Groq as GroqClient
from groq import APIStatusError, RateLimitError
from groq.types.chat import ChatCompletion


class Groq:
    def __init__(self, model: str):
        self.client = GroqClient()
        self.model = model

    def add_user_message(self, messages: list, message):
        user_message = {
            "role": "user",
            "content": message.get("content", message)
            if isinstance(message, dict)
            else message,
        }
        messages.append(user_message)

    def add_assistant_message(self, messages: list, message):
        # Handle both ChatCompletion response and dict
        if isinstance(message, ChatCompletion):
            assistant_msg = message.choices[0].message
            if hasattr(assistant_msg, "model_dump"):
                assistant_message = assistant_msg.model_dump(exclude_none=True)
            else:
                assistant_message = {
                    "role": "assistant",
                    "content": assistant_msg.content or "",
                }
            messages.append(assistant_message)
            return
        else:
            content = message.get("content", message) if isinstance(message, dict) else message
        
        assistant_message = {
            "role": "assistant",
            "content": content,
        }
        messages.append(assistant_message)

    def text_from_message(self, message: ChatCompletion):
        if hasattr(message, "choices") and message.choices:
            return message.choices[0].message.content or ""
        return ""
    
    def get_stop_reason(self, message: ChatCompletion) -> str:
        """Get the stop reason from Groq response."""
        if hasattr(message, "choices") and message.choices:
            return message.choices[0].finish_reason or "stop"
        return "stop"

    def _compact_messages(
        self,
        messages: list,
        keep_last: int = 10,
        max_content_chars: int = 1200,
    ) -> list:
        """Keep recent context and trim oversized text blocks for token safety."""
        compacted = []
        for msg in messages[-keep_last:]:
            if not isinstance(msg, dict):
                compacted.append(msg)
                continue

            content = msg.get("content")
            if isinstance(content, str) and len(content) > max_content_chars:
                compacted.append(
                    {
                        **msg,
                        "content": content[:max_content_chars]
                        + "\n...[truncated for token limit]",
                    }
                )
            else:
                compacted.append(msg)

        return compacted

    def chat(
        self,
        messages,
        system=None,
        temperature=1.0,
        stop_sequences=[],
        tools=None,
        thinking=False,
        thinking_budget=1024,
    ) -> ChatCompletion:
        compact_messages = self._compact_messages(
            messages,
            keep_last=8,
            max_content_chars=1000,
        )

        params = {
            "model": self.model,
            # Keep output budget modest to avoid hitting TPM limits.
            "max_tokens": 1024,
            "messages": compact_messages,
            "temperature": temperature,
        }

        if stop_sequences:
            params["stop"] = stop_sequences

        if tools:
            params["tools"] = tools

        if system:
            # Groq doesn't have built-in system parameter, prepend to messages
            messages_with_system = [
                {"role": "system", "content": system}
            ] + compact_messages
            params["messages"] = messages_with_system

        try:
            return self.client.chat.completions.create(**params)
        except RateLimitError:
            # Surface a readable message to the caller instead of raw traceback.
            raise RuntimeError(
                "Groq rate limit reached (daily token quota). Please wait for quota reset or use a different model/account."
            )
        except APIStatusError as err:
            if getattr(err, "status_code", None) != 413:
                raise

            # Retry once with a smaller context and smaller completion budget.
            retry_params = {
                **params,
                "max_tokens": 512,
                "messages": self._compact_messages(params["messages"]),
            }
            return self.client.chat.completions.create(**retry_params)
