"""Token counting and length-gate helpers for model-ready records."""

from collections.abc import Mapping


QWEN_MODEL_NAME = "Qwen/Qwen3-4B-Instruct-2507"


def _value(record, key, default=None):
    # Old access raised when optional fields such as `rejected` were absent:
    # return record[key]  # mappings
    # return getattr(record, key)  # model objects
    # Use a default so records without rejected answers remain supported.
    if isinstance(record, Mapping):
        return record.get(key, default)  # Return the fallback when the field is missing.
    return getattr(record, key, default)  # Do the same for model objects.


def load_qwen_tokenizer(model_name=QWEN_MODEL_NAME):
    """Load the real tokenizer; Transformers is needed only when called."""
    try:
        from transformers import AutoTokenizer
    except ImportError as error:
        raise RuntimeError(
            "Token counting needs transformers installed in the active environment."
        ) from error

    return AutoTokenizer.from_pretrained(model_name)


def count_chosen_tokens(record, tokenizer):
    # Update: SMPO trains on rejected completions too, so count every candidate.
    """Count the longest chosen/rejected chat example using the real chat template."""
    # Previous implementation counted only the chosen completion and then re-tokenized rendered text:
    # conversation = list(_value(record, "messages")) + [
    #     {"role": "assistant", "content": _value(record, "chosen")}
    # ]
    # rendered = tokenizer.apply_chat_template(conversation, tokenize=False)
    # return len(tokenizer(rendered)["input_ids"])
    # Tokenize each candidate to a plain ID list, then use the longest candidate length.
    messages = list(_value(record, "messages"))  # Keep the shared conversation turns.
    candidates = [_value(record, "chosen")]  # Start with the preferred answer.
    rejected = _value(record, "rejected", []) or []  # Some records have no rejected answers.
    candidates.extend(_value(answer, "text") for answer in rejected)  # Add each rejected answer.

    token_counts = []
    for answer in candidates:
        conversation = messages + [{"role": "assistant", "content": answer}]  # Add this answer to the chat.
        token_ids = tokenizer.apply_chat_template(
            conversation,
            tokenize=True,  # Ask the tokenizer to return token IDs.
            return_dict=False,  # Keep the result as a plain list, not a dictionary.
        )
        token_counts.append(len(token_ids))  # Save this candidate's token count.
    return max(token_counts)  # Use the longest answer for the length check.


def split_by_max_length(records, tokenizer, max_length):
    """Separate records that fit from those over the agreed SFT token limit.

    This function reports overlength records; callers decide how to write the
    report and count the drop reason. It never truncates the text.
    """
    if max_length < 1:
        raise ValueError("max_length must be at least 1")

    kept = []
    too_long = []
    for record in records:
        token_count = count_chosen_tokens(record, tokenizer)
        if token_count > max_length:
            too_long.append({
                "id": _value(record, "id"),
                "token_count": token_count,
                "max_length": max_length,
            })
        else:
            kept.append(record)

    return kept, too_long
