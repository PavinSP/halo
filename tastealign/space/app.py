"""TasteAlign demo Space: base Qwen3-4B vs TasteAlign side by side, plus the writeup.

Env vars (set them in the Space's Settings -> Variables):
  BASE_MODEL     default Qwen/Qwen3-4B-Instruct-2507
  TUNED_MODEL    default tastealign-halo/TasteAlign-Qwen3-4B (the right-hand column)
  SYSTEM_PROMPT  optional override of the format-only system prompt
Both models get the same system prompt, history and sampling settings as the eval (E0 vs E3).
"""
import os
import queue
import threading
from pathlib import Path

import gradio as gr
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, TextIteratorStreamer

from checks import EXAMPLES, SYSTEM_FORMAT, check_line

BASE_MODEL = os.environ.get("BASE_MODEL", "Qwen/Qwen3-4B-Instruct-2507")
TUNED_MODEL = os.environ.get("TUNED_MODEL", "tastealign-halo/TasteAlign-Qwen3-4B")
# The same format-only system prompt as training and the eval (tastealign/response_format.py), unless overridden.
SYSTEM_PROMPT = os.environ.get("SYSTEM_PROMPT") or SYSTEM_FORMAT or (
    "You are a cooking assistant. Before a recommendation, write 'Applying (for <person>): ...' with the "
    "constraints you apply, then 'Dish:', 'Ingredients:', 'How to make it:'. If constraints conflict, "
    "write 'Conflict:' and offer options instead."
)
SAMPLING = dict(do_sample=True, temperature=0.7, top_p=0.8, top_k=20, max_new_tokens=400)
SEED = 0

HERE = Path(__file__).parent


def page(name: str, missing: str) -> str:
    f = HERE / name
    return f.read_text(encoding="utf-8") if f.exists() else missing


_cache = {}


def load(repo_id):
    if repo_id not in _cache:
        tok = AutoTokenizer.from_pretrained(repo_id)
        dtype = torch.bfloat16 if torch.cuda.is_available() else torch.float32
        model = AutoModelForCausalLM.from_pretrained(repo_id, torch_dtype=dtype, device_map="auto")
        _cache[repo_id] = (tok, model.eval())
    return _cache[repo_id]


def generate(repo_id, history, out: queue.Queue, side: int):
    """Start one answer in the background. Puts (side, piece) in `out` as it is written, then (side, None)."""
    if not repo_id or "<" in repo_id:
        out.put((side, "TUNED_MODEL is not set. Add it under the Space's Settings -> Variables."))
        out.put((side, None))
        return
    tok, model = load(repo_id)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + [
        {"role": m["role"], "content": m["content"]} for m in history
    ]
    # Render to text, then tokenize: the same on transformers 4.x and 5.x (5.x returns a dict by default).
    text = tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
    ids = tok(text, return_tensors="pt", add_special_tokens=False)["input_ids"].to(model.device)
    streamer = TextIteratorStreamer(tok, skip_prompt=True, skip_special_tokens=True)

    def run():
        try:
            with torch.no_grad():
                model.generate(ids, pad_token_id=tok.eos_token_id, streamer=streamer, **SAMPLING)
        except Exception as e:                        # show it instead of leaving the page waiting
            streamer.on_finalized_text(f"\n(generation failed: {type(e).__name__})", stream_end=True)

    def forward():
        for piece in streamer:
            out.put((side, piece))
        out.put((side, None))

    threading.Thread(target=run, daemon=True).start()
    threading.Thread(target=forward, daemon=True).start()


def respond(message, rules, base_hist, tuned_hist):
    if not message.strip():
        yield "", base_hist, tuned_hist, "", ""
        return
    user = {"role": "user", "content": message}
    hists = [base_hist + [user], tuned_hist + [user]]
    texts, checks, running = ["", ""], ["", ""], 2
    out: queue.Queue = queue.Queue()

    def view():
        shown = [h + [{"role": "assistant", "content": t or "..."}] for h, t in zip(hists, texts)]
        return "", shown[0], shown[1], checks[0], checks[1]

    yield view()
    repos = [BASE_MODEL, TUNED_MODEL]
    for repo in repos:                                # load both before either one starts writing
        if repo and "<" not in repo:
            load(repo)
    torch.manual_seed(SEED)
    for side, repo in enumerate(repos):               # the two answers are written at the same time
        generate(repo, hists[side], out, side)
    while running:
        side, piece = out.get()
        if piece is None:
            running -= 1
            texts[side] = texts[side].strip()
            if "(generation failed" not in texts[side]:
                checks[side] = check_line(texts[side], rules)
        else:
            texts[side] += piece
        yield view()


with gr.Blocks() as demo:
    gr.Markdown(
        "# TasteAlign: a 4B cooking assistant that keeps track of who wants what\n"
        "**Team lead:** @PavinSP\n\n"
        "Made for the White Circle Halo Competition. Trained with [Halo](https://github.com/whitecircle/halo) "
        "(LoRA SFT). Both columns use the same short system prompt and sampling settings."
    )
    with gr.Tab("Demo"):
        with gr.Row():
            with gr.Column():
                base_chat = gr.Chatbot(label=f"Base: {BASE_MODEL}", height=480)
                base_check = gr.Markdown()
            with gr.Column():
                tuned_chat = gr.Chatbot(label=f"TasteAlign: {TUNED_MODEL}", height=480)
                tuned_check = gr.Markdown()
        msg = gr.Textbox(label="Your message (mention several people and their food preferences)", lines=3)
        rules = gr.Textbox(label="Hard rules to check both answers against (separated by ;), e.g. vegan; no sesame", lines=1)
        with gr.Row():
            send = gr.Button("Send", variant="primary")
            clear = gr.Button("Clear")
        gr.Examples([list(e) for e in EXAMPLES], inputs=[msg, rules])
        outs = [msg, base_chat, tuned_chat, base_check, tuned_check]
        send.click(respond, [msg, rules, base_chat, tuned_chat], outs)
        msg.submit(respond, [msg, rules, base_chat, tuned_chat], outs)
        clear.click(lambda: ("", [], [], "", ""), None, outs)
    with gr.Tab("Results"):
        gr.Markdown(page("results.md", "Results come after the final evaluation."))
    with gr.Tab("Writeup"):
        gr.Markdown(page("writeup.md", "Writeup coming soon."))
    with gr.Tab("Reproduce"):
        gr.Markdown(page("reproduce.md", "Reproduce commands coming soon."))
    with gr.Tab("Platforms used"):
        gr.Markdown(page("platforms_used.md", "Coming soon."))

if __name__ == "__main__":
    demo.launch()
