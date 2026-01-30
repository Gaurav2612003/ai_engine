import re
import tiktoken

tokenizer = tiktoken.get_encoding("cl100k_base")

def _normalize(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return text.strip()

def _split_by_structure(text: str) -> list[str]:
    text = re.sub(r"\n{3,}", "\n\n", text)
    blocks = re.split(
        r"\n(?=[A-Z][^\n]{3,80}\n)|\n\n+",
        text
    )
    return [b.strip() for b in blocks if len(b.strip()) > 15]

def _merge_small_blocks(blocks: list[str], min_tokens: int = 300) -> list[str]:
    merged = []
    buffer = ""

    for block in blocks:
        buffer = buffer + "\n\n" + block if buffer else block
        if len(tokenizer.encode(buffer)) >= min_tokens:
            merged.append(buffer.strip())
            buffer = ""

    if buffer.strip():
        merged.append(buffer.strip())

    return merged

def chunk_text(text: str, max_tokens: int = 900, overlap: int = 250) -> list[str]:
    overlap = min(overlap, max_tokens // 2)
    blocks = _split_by_structure(text)
    merged_blocks = _merge_small_blocks(blocks)
    final_chunks = []

    for block in merged_blocks:
        block = _normalize(block)
        tokens = tokenizer.encode(block)

        if len(tokens) <= max_tokens:
            final_chunks.append(block)
            continue

        start = 0
        while start < len(tokens):
            end = start + max_tokens
            final_chunks.append(tokenizer.decode(tokens[start:end]))
            start = end - overlap

    return final_chunks
