"""Provider codecs: normalize public text and tool requests, preserve opaque replay items."""
from copy import deepcopy
import json
import uuid
from .profiles import normalize_endpoint


def function_tools(tools):
    return [dict(type="function", function=dict(name=t["name"], description=t["description"], parameters=t["parameters"])) for t in tools]


def encode(profile, messages, tools=()):
    kind = profile["adapter"]
    headers = {}
    body = dict(model=profile["model"], stream=profile.get("stream", True))
    if kind in ("openai", "ollama"):
        encoded = []
        for item in messages:
            value = {k: item[k] for k in ("role", "content") if k in item}
            if item.get("calls"):
                value["tool_calls"] = []
                for call in item["calls"]:
                    function = dict(name=call["name"], arguments=call["arguments"] if kind == "ollama" else json.dumps(call["arguments"], ensure_ascii=False))
                    value["tool_calls"].append(dict(function=function, **({"id": call["id"], "type": "function"} if kind == "openai" else {})))
            if item["role"] == "tool":
                value["tool_call_id" if kind == "openai" else "tool_name"] = item["call_id"] if kind == "openai" else item["name"]
            encoded.append(value)
        body["messages"] = encoded
        if tools: body["tools"] = function_tools(tools)
        if kind == "ollama": body["options"] = dict(num_predict=profile["max_tokens"])
        else: body[profile.get("token_parameter", "max_tokens")] = profile["max_tokens"]
        suffix = "/api/chat" if kind == "ollama" else "/chat/completions"
    elif kind == "responses":
        items = []
        for item in messages:
            if item.get("native"):
                items.extend(deepcopy(item["native"]))
            elif item["role"] == "tool":
                items.append(dict(type="function_call_output", call_id=item["call_id"], output=item["content"]))
            else:
                if item.get("content"): items.append(dict(role=item["role"], content=item["content"]))
                for call in item.get("calls", []):
                    items.append(dict(type="function_call", call_id=call["id"], name=call["name"], arguments=json.dumps(call["arguments"], ensure_ascii=False)))
        body.update(input=items, max_output_tokens=profile["max_tokens"], store=False)
        if tools:
            body["tools"] = [dict(type="function", name=t["name"], description=t["description"], parameters=t["parameters"], strict=False) for t in tools]
            body["parallel_tool_calls"] = False
        suffix = "/responses"
    elif kind == "anthropic":
        system = []
        items = []
        for item in messages:
            if item["role"] == "system":
                system.append(item["content"]); continue
            role = "user" if item["role"] == "tool" else item["role"]
            if item["role"] == "tool":
                blocks = [dict(type="tool_result", tool_use_id=item["call_id"], content=item["content"])]
            elif item.get("native"):
                blocks = deepcopy(item["native"])
            else:
                blocks = [dict(type="text", text=item["content"])] if item.get("content") else []
                blocks += [dict(type="tool_use", id=c["id"], name=c["name"], input=c["arguments"]) for c in item.get("calls", [])]
            if not blocks: continue
            if items and items[-1]["role"] == role: items[-1]["content"].extend(blocks)
            else: items.append(dict(role=role, content=blocks))
        body.update(system="\n\n".join(system), messages=items, max_tokens=profile["max_tokens"])
        if tools: body["tools"] = [dict(name=t["name"], description=t["description"], input_schema=t["parameters"]) for t in tools]
        headers["anthropic-version"] = "2023-06-01"
        suffix = "/messages"
    else:
        raise ValueError("Giao thức AI chưa hỗ trợ.")
    endpoint = normalize_endpoint(profile["endpoint"],kind)
    return endpoint if endpoint.endswith(suffix) else endpoint + suffix, headers, body


class Decoder:
    def __init__(self, kind):
        self.kind = kind
        self.text = ""
        self.usage = {}
        self.terminal = False
        self.truncated = False
        self.calls = {}
        self.native = []
        self.blocks = {}

    def tool(self, index, identity=None, name=None, arguments=None, *, append=False):
        call = self.calls.setdefault(index, dict(id=identity or uuid.uuid4().hex, name="", arguments=""))
        if identity: call["id"] = identity
        if name: call["name"] = name
        if arguments is not None:
            if isinstance(arguments, dict): call["arguments"] = deepcopy(arguments)
            elif append and isinstance(call["arguments"], str): call["arguments"] += arguments
            else: call["arguments"] = arguments

    def consume(self, value):
        before = len(self.text)
        if not isinstance(value, dict) or value.get("error") or value.get("type") == "error":
            raise ValueError("AI trả về lỗi giao thức/model.")
        if self.kind == "openai":
            choice = (value.get("choices") or [{}])[0]
            message = choice.get("delta", choice.get("message", {}))
            self.text += message.get("content") or ""
            for i, call in enumerate(message.get("tool_calls") or []):
                function = call.get("function", {})
                self.tool(call.get("index", i), call.get("id"), function.get("name"), function.get("arguments"), append="delta" in choice)
            reason = choice.get("finish_reason")
            if reason: self.terminal = True
            self.truncated |= reason in ("length", "content_filter")
            if isinstance(value.get("usage"), dict): self.usage = value["usage"]
        elif self.kind == "ollama":
            message = value.get("message", {})
            self.text += message.get("content") or ""
            for i, call in enumerate(message.get("tool_calls") or []):
                function = call.get("function", {})
                self.tool(function.get("index", i), call.get("id"), function.get("name"), function.get("arguments"))
            if value.get("done"):
                self.terminal = True
                self.truncated |= value.get("done_reason") == "length"
                self.usage = {k: value[k] for k in ("prompt_eval_count", "eval_count") if k in value}
        elif self.kind == "responses":
            event = value.get("type", "")
            if event == "response.output_text.delta": self.text += value.get("delta", "")
            if event in ("response.output_item.added", "response.output_item.done"):
                item = value.get("item", {})
                if item.get("type") == "function_call":
                    self.tool(value.get("output_index", 0), item.get("call_id"), item.get("name"), item.get("arguments", ""))
            if event == "response.function_call_arguments.delta":
                self.tool(value.get("output_index", 0), arguments=value.get("delta", ""), append=True)
            response = value.get("response", value if "output" in value else None)
            if event in ("response.failed", "response.incomplete"):
                self.truncated = True; self.terminal = True
            if response and (event == "response.completed" or "output" in value):
                self.terminal = response.get("status") in ("completed", None)
                self.truncated |= response.get("status") in ("failed", "incomplete")
                self.native = deepcopy(response.get("output", []))
                text = []
                for i, item in enumerate(self.native):
                    if item.get("type") == "function_call": self.tool(i, item.get("call_id"), item.get("name"), item.get("arguments", ""))
                    if item.get("type") == "message":
                        text += [c.get("text", "") for c in item.get("content", []) if c.get("type") == "output_text"]
                if text: self.text = "".join(text)
                self.usage = response.get("usage") or {}
        elif self.kind == "anthropic":
            event = value.get("type", "")
            if event == "message_start": self.usage.update(value.get("message", {}).get("usage", {}))
            if event == "content_block_start":
                index = value["index"]; self.blocks[index] = deepcopy(value["content_block"])
                block = self.blocks[index]
                if block.get("type") == "text": self.text += block.get("text", "")
                if block.get("type") == "tool_use": self.tool(index, block.get("id"), block.get("name"), block.get("input") or "")
            if event == "content_block_delta":
                index = value["index"]; delta = value["delta"]; block = self.blocks[index]
                if delta.get("type") == "text_delta":
                    part = delta.get("text", ""); self.text += part; block["text"] = block.get("text", "") + part
                elif delta.get("type") == "input_json_delta": self.tool(index, arguments=delta.get("partial_json", ""), append=True)
                elif delta.get("type") == "thinking_delta": block["thinking"] = block.get("thinking", "") + delta.get("thinking", "")
                elif delta.get("type") == "signature_delta": block["signature"] = block.get("signature", "") + delta.get("signature", "")
            if event == "message_delta":
                self.truncated |= value.get("delta", {}).get("stop_reason") in ("max_tokens", "refusal")
                self.usage.update(value.get("usage", {}))
            if event == "message_stop": self.terminal = True
            if event == "message" or ("content" in value and "stop_reason" in value):
                self.blocks = {i: deepcopy(b) for i, b in enumerate(value["content"])}
                self.text = "".join(b.get("text", "") for b in value["content"] if b.get("type") == "text")
                for i, b in self.blocks.items():
                    if b.get("type") == "tool_use": self.tool(i, b.get("id"), b.get("name"), b.get("input", {}))
                self.usage = value.get("usage", {}); self.terminal = True
                self.truncated |= value.get("stop_reason") in ("max_tokens", "refusal")
        if not isinstance(self.text, str): raise ValueError("AI trả nội dung không đúng định dạng.")
        return self.text[before:]

    def finalized_calls(self):
        result = []
        seen = set()
        if len(self.calls) > 12: raise ValueError("AI yêu cầu quá nhiều công cụ trong một lượt.")
        for index, call in sorted(self.calls.items()):
            arguments = call["arguments"]
            if isinstance(arguments, str): arguments = json.loads(arguments or "{}")
            if not isinstance(arguments, dict) or not call["name"] or call["id"] in seen:
                raise ValueError("Yêu cầu công cụ thiếu tên, trùng ID hoặc sai JSON.")
            seen.add(call["id"])
            result.append(dict(call, arguments=arguments))
            if self.kind == "anthropic" and index in self.blocks: self.blocks[index]["input"] = arguments
        if self.kind == "anthropic": self.native = [self.blocks[i] for i in sorted(self.blocks)]
        return result
