"""Versioned, immutable system prompts. Publish a new key instead of editing one."""

_COMMON = (
    "Map every document you find to an item of the checklist and report its first and last "
    "page. Page numbers are global to the packet: use the numbers given in the labels, never "
    "restart at 1. Use only checklist ids. Pages that belong to no checklist item (covers, "
    "separators, blank or unreadable pages) go to `unmatched` with a short reason. Every page "
    "must end up in exactly one document or in `unmatched`. Return the answer only through the "
    "structured output tool."
)

SYSTEM_PROMPTS: dict[str, dict[str, str]] = {
    "multimodal": {
        "v1": ("You split a multi-document packet into documents by looking at images of its pages. " + _COMMON),
    },
    "text": {
        "v1": (
            "You split a multi-document packet into documents by reading the text of its pages "
            "(text layer or OCR; low-quality pages are marked and may contain recognition "
            "errors). " + _COMMON
        ),
    },
}


def get_system_prompt(strategy: str, version: str) -> str:
    try:
        return SYSTEM_PROMPTS[strategy][version]
    except KeyError:
        raise ValueError(
            f"unknown prompt {strategy!r}/{version!r}; available: { {k: sorted(v) for k, v in SYSTEM_PROMPTS.items()} }"
        ) from None
