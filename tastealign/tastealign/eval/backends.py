"""Model backends for the eval. Each has generate_batch(conversations, seed) -> list of texts, and afterwards
last_prompt_tokens: the prompt tokens of each request (None where the backend can't tell).

    HFBackend            transformers (+ peft for --adapter), bf16, left padding, batched sampling. GPU runs.
    VLLMBackend          vLLM, used automatically when `import vllm` works (--backend auto).
    OpenAICompatBackend  any OpenAI-compatible /chat/completions server, e.g. Ollama on a Mac (dev only, free):
                         base_url="http://localhost:11434/v1", model="qwen3:4b-instruct".

Sampling is fixed for every backend (SAMPLING, the Qwen3-2507 recommended values); run.py passes other values only
for dev overrides, and marks such results as not official. torch, transformers, peft and
vllm are imported only when their backend is made, so the module itself is standard library only.
"""
from __future__ import annotations

import importlib.util
import json
import re
import urllib.error
import urllib.request

SAMPLING = dict(temperature=0.7, top_p=0.8, top_k=20, max_new_tokens=400)   # FIXED for all models and runs
_THINK = re.compile(r"<think>.*?</think>\s*", re.S)


class BackendError(RuntimeError):
    pass


def clean(text: str) -> str:
    return _THINK.sub("", text or "").strip()             # drop a reasoning block if the model adds one


class OpenAICompatBackend:
    name = "openai"

    def __init__(self, base_url: str, model: str, api_key: str = "ollama", temperature: float = SAMPLING["temperature"],
                 top_p: float = SAMPLING["top_p"], max_tokens: int = SAMPLING["max_new_tokens"], seed: int | None = None,
                 timeout: float = 300.0, sampling: dict | None = None, **_):
        if sampling:
            temperature, top_p, max_tokens = sampling["temperature"], sampling["top_p"], sampling["max_new_tokens"]
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model, self.api_key = model, api_key
        self.temperature, self.top_p, self.max_tokens, self.seed, self.timeout = temperature, top_p, max_tokens, seed, timeout

    def _payload(self, messages: list[dict], seed: int | None) -> dict:
        body = {"model": self.model, "messages": messages, "temperature": self.temperature, "top_p": self.top_p,
                "max_tokens": self.max_tokens, "stream": False}
        if seed is not None:
            body["seed"] = seed
        return body

    def generate(self, messages: list[dict], seed: int | None = None) -> str:
        seed = self.seed if seed is None else seed
        req = urllib.request.Request(
            self.url, data=json.dumps(self._payload(messages, seed)).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            raise BackendError(f"HTTP {e.code} from {self.url}: {detail}") from e
        except urllib.error.URLError as e:
            raise BackendError(f"cannot reach {self.url}: {e.reason} (is the server running?)") from e
        usage = data.get("usage") if isinstance(data, dict) else None
        self._last_tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise BackendError(f"unexpected reply from {self.url}: {str(data)[:300]}") from e
        return clean(text)

    def generate_batch(self, conversations: list[list[dict]], seed: int | None = None) -> list[str]:
        out, self.last_prompt_tokens = [], []
        for m in conversations:
            self._last_tokens = None
            out.append(self.generate(m, seed))
            self.last_prompt_tokens.append(self._last_tokens)
        return out


class HFBackend:
    """transformers generate in bf16 with left padding; torch.manual_seed(seed) before each seed's run."""
    name = "hf"

    def __init__(self, model: str, adapter: str | None = None, batch_size: int = 32, sampling: dict | None = None, **_):
        self.sampling = sampling or SAMPLING
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model, padding_side="left")
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        self.model = AutoModelForCausalLM.from_pretrained(model, torch_dtype=torch.bfloat16, device_map="auto")
        if adapter:
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, adapter)
        self.model.eval()
        self.batch_size = batch_size

    def generate_batch(self, conversations: list[list[dict]], seed: int | None = None) -> list[str]:
        torch = self.torch
        if seed is not None:
            torch.manual_seed(seed)
        out: list[str] = []
        self.last_prompt_tokens = []
        for i in range(0, len(conversations), self.batch_size):
            prompts = [self.tok.apply_chat_template(m, tokenize=False, add_generation_prompt=True)
                       for m in conversations[i:i + self.batch_size]]
            enc = self.tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to(self.model.device)
            self.last_prompt_tokens += [int(x) for x in enc["attention_mask"].sum(dim=1).tolist()]   # without padding
            with torch.no_grad():
                sp = self.sampling
                greedy = sp["temperature"] == 0
                gen = self.model.generate(**enc, do_sample=not greedy, temperature=None if greedy else sp["temperature"],
                                          top_p=None if greedy else sp["top_p"], top_k=None if greedy else sp["top_k"],
                                          max_new_tokens=sp["max_new_tokens"], pad_token_id=self.tok.pad_token_id)
            new = gen[:, enc["input_ids"].shape[1]:]
            out += [clean(t) for t in self.tok.batch_decode(new, skip_special_tokens=True)]
        return out


class VLLMBackend:
    name = "vllm"

    def __init__(self, model: str, adapter: str | None = None, sampling: dict | None = None, **_):
        self.sampling = sampling or SAMPLING
        from vllm import LLM
        self.adapter = adapter
        self.llm = LLM(model=model, dtype="bfloat16", enable_lora=bool(adapter))

    def generate_batch(self, conversations: list[list[dict]], seed: int | None = None) -> list[str]:
        from vllm import SamplingParams
        sp = self.sampling
        params = SamplingParams(temperature=sp["temperature"], top_p=sp["top_p"], top_k=sp["top_k"],
                                max_tokens=sp["max_new_tokens"], seed=seed)
        kw = {}
        if self.adapter:
            from vllm.lora.request import LoRARequest
            kw["lora_request"] = LoRARequest("adapter", 1, self.adapter)
        res = self.llm.chat(conversations, params, use_tqdm=False, **kw)
        self.last_prompt_tokens = [len(r.prompt_token_ids) if r.prompt_token_ids is not None else None for r in res]
        return [clean(r.outputs[0].text) for r in res]


def vllm_available() -> bool:
    return importlib.util.find_spec("vllm") is not None


def make_backend(name: str, **kw):
    """name: auto (vLLM if importable, else HF) | vllm | hf | openai."""
    if name == "auto":
        name = "vllm" if vllm_available() else "hf"
    if name == "openai":
        return OpenAICompatBackend(**kw)
    if name == "hf":
        return HFBackend(**kw)
    if name == "vllm":
        return VLLMBackend(**kw)
    raise ValueError(f"unknown backend {name!r} (available: auto, vllm, hf, openai)")
