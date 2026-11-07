"""Versioned, immutable prompts. Publish a new key instead of editing an existing one."""

PROMPTS: dict[str, str] = {
    "v1": (
        "You split a multi-document packet into documents. Map every document you find to an "
        "item of the checklist and report its first and last page. Page numbers are global "
        "to the packet. Use only checklist ids. Pages that belong to no item go to "
        "`unmatched` with a short reason. Answer with JSON: "
        '{"documents":[{"item_id":str,"page_start":int,"page_end":int}],'
        '"unmatched":[{"page_start":int,"page_end":int,"reason":str}]}'
    ),
}


def get_prompt(version: str) -> str:
    try:
        return PROMPTS[version]
    except KeyError:
        raise ValueError(f"unknown prompt {version!r}; available: {sorted(PROMPTS)}") from None
