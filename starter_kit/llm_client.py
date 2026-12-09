"""One interface for language models: bedrock (personal AWS account), ollama (local) and mock (plumbing tests).

    from llm_client import get_client
    client = get_client("ollama", model="llama3.2:3b")                               # local; 8 GB RAM or more
    client = get_client("bedrock", model_id="<a model you have access to>", region="us-east-1")   # personal account only
    client.chat(system, user)                         -> str
    client.chat_json(system, user)                    -> dict      (asks for JSON, extracts it, retries once)
    client.chat_tools(system, messages, tools)        -> {"content": str, "tool_calls": [{"id", "name", "arguments"}]}

Bedrock is not available in the AWS Academy Learner Lab. If you use it, say so in your report and keep every Learner Lab
component working without it.

Neutral message format for chat_tools (the client converts it to what each provider expects):
    {"role": "user", "content": "..."}
    {"role": "assistant", "content": "...", "tool_calls": [{"id": "c1", "name": "run_sql", "arguments": {"sql": "..."}}]}
    {"role": "tool", "tool_call_id": "c1", "name": "run_sql", "content": "...result as text..."}
tools = [{"name": "run_sql", "description": "...", "parameters": {<JSON schema of the arguments>}}]

Honest status: the conversion functions and the JSON extraction are unit-tested. The calls to Bedrock and Ollama themselves
are only tested against stand-ins, because a kit cannot hold credentials or a model. Try them with one short prompt first.
Model ids and tool support change over time; not every small local model supports tools.
"""
import json
import os
import re
import urllib.request


def extract_json(text):
    """Return the first JSON object found in text (models often wrap JSON in prose or code fences)."""
    s = text.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.S)
    try:
        return json.loads(s)
    except ValueError:
        pass
    start = s.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for j in range(start, len(s)):
            ch = s[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(s[start:j + 1])
                    except ValueError:
                        break
        start = s.find("{", start + 1)
    raise ValueError("no JSON object found in: " + text[:120])


def to_bedrock_messages(messages):
    """Neutral messages -> Bedrock Converse messages. Consecutive tool results are merged into one user message."""
    out = []
    for m in messages:
        if m["role"] == "user":
            out.append({"role": "user", "content": [{"text": m["content"]}]})
        elif m["role"] == "assistant":
            blocks = [{"text": m["content"]}] if m.get("content") else []
            for c in m.get("tool_calls", []):
                blocks.append({"toolUse": {"toolUseId": c["id"], "name": c["name"], "input": c["arguments"]}})
            out.append({"role": "assistant", "content": blocks or [{"text": " "}]})
        elif m["role"] == "tool":
            block = {"toolResult": {"toolUseId": m["tool_call_id"], "content": [{"text": m["content"]}]}}
            if out and out[-1]["role"] == "user" and out[-1]["content"] and "toolResult" in out[-1]["content"][0]:
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
    return out


def to_ollama_messages(system, messages):
    out = [{"role": "system", "content": system}] if system else []
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            out.append({"role": "assistant", "content": m.get("content", ""),
                        "tool_calls": [{"function": {"name": c["name"], "arguments": c["arguments"]}} for c in m["tool_calls"]]})
        elif m["role"] == "tool":
            out.append({"role": "tool", "content": m["content"], "tool_name": m.get("name", "")})
        else:
            out.append({"role": m["role"], "content": m.get("content", "")})
    return out


def _tools_bedrock(tools):
    return {"tools": [{"toolSpec": {"name": t["name"], "description": t.get("description", ""),
                                    "inputSchema": {"json": t.get("parameters", {"type": "object", "properties": {}})}}} for t in tools]}


def _tools_ollama(tools):
    return [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                               "parameters": t.get("parameters", {"type": "object", "properties": {}})}} for t in tools]


class _Base:
    def chat_json(self, system, user, max_tokens=800):
        reply = self.chat(system + "\nReply with one JSON object and nothing else.", user, max_tokens)
        try:
            return extract_json(reply)
        except ValueError:
            reply = self.chat(system + "\nReply with one valid JSON object and nothing else. No prose, no code fences.", user, max_tokens)
            return extract_json(reply)


class BedrockClient(_Base):
    def __init__(self, model_id=None, region=None, client=None):
        if client is None:
            import boto3
            client = boto3.client("bedrock-runtime", region_name=region or os.environ.get("AWS_REGION", "us-east-1"))
        self.rt = client
        self.model_id = model_id or os.environ["BEDROCK_MODEL_ID"]       # pick a model you have access to; ids change over time

    def chat(self, system, user, max_tokens=500):
        r = self.rt.converse(modelId=self.model_id, system=[{"text": system}],
                             messages=[{"role": "user", "content": [{"text": user}]}],
                             inferenceConfig={"maxTokens": max_tokens, "temperature": 0.0})
        return r["output"]["message"]["content"][0]["text"]

    def chat_tools(self, system, messages, tools, max_tokens=800):
        r = self.rt.converse(modelId=self.model_id, system=[{"text": system}], messages=to_bedrock_messages(messages),
                             toolConfig=_tools_bedrock(tools), inferenceConfig={"maxTokens": max_tokens, "temperature": 0.0})
        text, calls = "", []
        for b in r["output"]["message"]["content"]:
            if "text" in b:
                text += b["text"]
            if "toolUse" in b:
                u = b["toolUse"]
                calls.append({"id": u["toolUseId"], "name": u["name"], "arguments": u.get("input", {})})
        usage = r.get("usage", {})
        return {"content": text, "tool_calls": calls, "tokens": usage.get("inputTokens", 0) + usage.get("outputTokens", 0)}


class OllamaClient(_Base):
    def __init__(self, model="llama3.2:3b", host="http://localhost:11434"):
        self.model, self.host = model, host

    def _post(self, body):
        req = urllib.request.Request(self.host + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(req, timeout=180))

    def chat(self, system, user, max_tokens=500):
        body = {"model": self.model, "stream": False, "options": {"temperature": 0, "num_predict": max_tokens},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        return self._post(body)["message"]["content"]

    def chat_tools(self, system, messages, tools, max_tokens=800):
        body = {"model": self.model, "stream": False, "options": {"temperature": 0, "num_predict": max_tokens},
                "messages": to_ollama_messages(system, messages), "tools": _tools_ollama(tools)}
        r = self._post(body)
        msg = r["message"]
        calls = []
        for i, c in enumerate(msg.get("tool_calls", []) or []):
            args = c["function"].get("arguments", {})
            if isinstance(args, str):
                args = json.loads(args or "{}")
            calls.append({"id": "call%d" % i, "name": c["function"]["name"], "arguments": args})
        return {"content": msg.get("content", ""), "tool_calls": calls, "tokens": r.get("prompt_eval_count", 0) + r.get("eval_count", 0)}


class MockClient(_Base):
    """Plumbing test only. chat() answers with the first context block if there is one (<<CONTEXT id=..>> ... <<END>>), else 'mock'.
    chat_tools() replays `script`, a list of replies shaped like chat_tools results, then ends with a plain text reply."""

    def __init__(self, script=None, replies=None):
        self.script = list(script or [])
        self.replies = list(replies or [])
        self.calls = []

    def chat(self, system, user, max_tokens=500):
        self.calls.append((system, user))
        if self.replies:
            return self.replies.pop(0)
        m = re.search(r"<<CONTEXT id=(\S+).*?>>\n(.*?)\n<<END>>", user, re.S)
        return "%s [%s]" % (m.group(2)[:300], m.group(1)) if m else "mock"

    def chat_tools(self, system, messages, tools, max_tokens=800):
        self.calls.append((system, messages))
        if self.script:
            return self.script.pop(0)
        return {"content": "mock answer", "tool_calls": [], "tokens": 0}


def get_client(provider="mock", **kw):
    return {"bedrock": BedrockClient, "ollama": OllamaClient, "mock": MockClient}[provider](**kw)
