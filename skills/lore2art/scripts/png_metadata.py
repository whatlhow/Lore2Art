"""Embed Lore2Art provenance as an uncompressed PNG iTXt chunk."""
import json
import struct
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
KEYWORD = b"Lore2Art"


def reference_metadata(value):
    if not isinstance(value, dict) or set(value) != {"reference_libraries", "foundation_libraries"}:
        raise ValueError("图片元数据需要实际使用的引用库和基础库名称")
    for names in value.values():
        if not isinstance(names, list) or any(not isinstance(name, str) or not name.strip() for name in names):
            raise ValueError("资料库名称须为非空文字")
    return {key: list(dict.fromkeys(names)) for key, names in value.items()}


def embed_reference_metadata(data, metadata):
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("图像不是有效的 PNG")
    payload = KEYWORD + b"\0" * 5 + json.dumps(metadata, ensure_ascii=False).encode("utf-8")
    if len(payload) > 65536:
        raise ValueError("Lore2Art 图片元数据超过 64 KiB")
    body = b"iTXt" + payload
    chunk = struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))
    result = bytearray(PNG_SIGNATURE)
    start = len(PNG_SIGNATURE)
    while start + 12 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, start)
        end = start + 12 + size
        if end > len(data):
            break
        if kind == b"IEND" and size == 0:
            result.extend(chunk)
            result.extend(data[start:])
            return bytes(result)
        if kind != b"iTXt" or not data.startswith(KEYWORD + b"\0", start + 8, end - 4):
            result.extend(data[start:end])
        start = end
    raise ValueError("PNG 缺少完整的结束区块")
