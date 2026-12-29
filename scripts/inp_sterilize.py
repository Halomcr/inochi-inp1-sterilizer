#!/usr/bin/env python3
"""Strict round-trip sterilizer for Inochi2D v0.8.6 INP1 (.inp/.inx) files.

Exit codes:
  0: PASS (all gates green, atomic output written if --out supplied)
  2: FAIL (header, bounds, schema, deep-equality, or golden hash violation)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
import tempfile
from typing import Any

from validate_inp_schema import validate

MAGIC_HEADER = b"TRNSRTS\x00"
TEX_TAG = b"TEX_SECT"
EXT_TAG = b"EXT_SECT"
VALID_ENCODINGS = {0, 1, 2}  # 0=PNG, 1=TGA, 2=BC7
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class SterilizeError(ValueError):
    """Raised when any INP1 binary, schema, or round-trip gate fails."""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_textures(blob_bytes: bytes) -> tuple[list[tuple[int, bytes]], bytes]:
    """Parse TEX_SECT + optional trailing EXT_SECT from bytes starting at TEX_SECT."""
    if len(blob_bytes) < 12:
        raise SterilizeError(f"TEX_SECT truncated: got {len(blob_bytes)} bytes, need >= 12")
    if blob_bytes[:8] != TEX_TAG:
        raise SterilizeError(f"Expected {TEX_TAG!r}, got {blob_bytes[:8]!r}")

    count = struct.unpack(">I", blob_bytes[8:12])[0]
    pos = 12
    textures: list[tuple[int, bytes]] = []

    for idx in range(count):
        if pos + 5 > len(blob_bytes):
            raise SterilizeError(f"Texture[{idx}] header truncated at offset {pos}")
        length = struct.unpack(">I", blob_bytes[pos : pos + 4])[0]
        pos += 4
        encoding = blob_bytes[pos]
        if encoding not in VALID_ENCODINGS:
            raise SterilizeError(f"Texture[{idx}] invalid encoding {encoding} (expected 0/1/2)")
        if pos + 1 + length > len(blob_bytes):
            raise SterilizeError(
                f"Texture[{idx}] payload out of bounds: pos={pos}, len={length}, total={len(blob_bytes)}"
            )
        raw = blob_bytes[pos + 1 : pos + 1 + length]
        pos += 1 + length
        textures.append((encoding, raw))

    ext_sect = blob_bytes[pos:]
    if ext_sect and not ext_sect.startswith(EXT_TAG):
        raise SterilizeError(
            f"Unexpected trailing bytes after TEX_SECT (expected empty or {EXT_TAG!r}, got {ext_sect[:8]!r})"
        )
    return textures, ext_sect


def parse_inp(data: bytes) -> tuple[dict[str, Any], list[tuple[int, bytes]], bytes, int]:
    """Parse full INP1 binary payload and return (inp_data, textures, ext_sect, json_len)."""
    if len(data) < 12:
        raise SterilizeError(f"INP header truncated: got {len(data)} bytes, need >= 12")
    if data[:8] != MAGIC_HEADER:
        raise SterilizeError(f"Invalid magic header: expected {MAGIC_HEADER!r}, got {data[:8]!r}")

    json_len = struct.unpack(">I", data[8:12])[0]
    json_end = 12 + json_len
    if json_end > len(data):
        raise SterilizeError(f"JSON payload out of bounds: end={json_end}, total={len(data)}")

    try:
        json_text = data[12:json_end].decode("utf-8")
        inp_data = json.loads(json_text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SterilizeError(f"JSON decode failed: {exc}") from exc

    if not isinstance(inp_data, dict):
        raise SterilizeError("INP JSON root must be an object")

    textures, ext_sect = read_textures(data[json_end:])
    return inp_data, textures, ext_sect, json_len


def serialize_inp(inp_data: dict[str, Any], textures: list[tuple[int, bytes]], ext_sect: bytes) -> bytes:
    """Serialize INP1 payload deterministically."""
    payload = json.dumps(
        inp_data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")

    parts = [
        MAGIC_HEADER,
        struct.pack(">I", len(payload)),
        payload,
        TEX_TAG,
        struct.pack(">I", len(textures)),
    ]
    for encoding, raw in textures:
        parts.append(struct.pack(">I", len(raw)))
        parts.append(struct.pack(">B", encoding))
        parts.append(raw)
    if ext_sect:
        parts.append(ext_sect)
    return b"".join(parts)


def atomic_write(out_path: str, content: bytes) -> None:
    """Commit output atomically via temp file + os.replace()."""
    out_dir = os.path.dirname(os.path.abspath(out_path)) or "."
    os.makedirs(out_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".inp_sterilize_", dir=out_dir)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, out_path)
    except BaseException:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


def sterilize_file(
    in_path: str,
    out_path: str | None = None,
    golden_path: str | None = None,
) -> dict[str, Any]:
    """Run all INP1 sterilizer gates on in_path and return structured report."""
    basename = os.path.basename(in_path)
    if not os.path.isfile(in_path):
        raise SterilizeError(f"Input file not found: {in_path}")

    with open(in_path, "rb") as handle:
        raw_bytes = handle.read()

    if not raw_bytes:
        raise SterilizeError("Input file is empty (0 bytes)")

    raw_sha = sha256_hex(raw_bytes)
    if raw_sha == EMPTY_SHA256:
        raise SterilizeError("Input SHA256 matches empty-file hash")

    # Optional golden hash check keyed by basename
    golden_checked = False
    if golden_path is not None:
        with open(golden_path, "r", encoding="utf-8") as handle:
            golden_map = json.load(handle)
        if not isinstance(golden_map, dict):
            raise SterilizeError("Golden hash file must be a JSON object keyed by basename")
        expected = golden_map.get(basename)
        if not expected:
            raise SterilizeError(f"Golden hash missing for basename {basename!r}")
        if expected == EMPTY_SHA256:
            raise SterilizeError(f"Golden hash for {basename!r} is forbidden empty-file hash")
        if raw_sha != expected:
            raise SterilizeError(f"Golden hash mismatch for {basename}: expected {expected}, got {raw_sha}")
        golden_checked = True

    # Gate 1: parse header, JSON, and textures (with bounds guards)
    inp_data, textures, ext_sect, orig_json_len = parse_inp(raw_bytes)

    # Gate 2: schema validation strictly AFTER read_textures()
    schema_errors = validate(inp_data, textures)
    if schema_errors:
        raise SterilizeError("Schema validation failed:\n  - " + "\n  - ".join(schema_errors))

    # Gate 3: re-serialize and re-parse from scratch using rebuilt_json_len
    rebuilt = serialize_inp(inp_data, textures, ext_sect)
    rt_data, rt_textures, rt_ext, rebuilt_json_len = parse_inp(rebuilt)

    # Gate 4: deep-equality, per-texture SHA256 equality, EXT_SECT byte-equality
    if rt_data != inp_data:
        raise SterilizeError("Round-trip JSON deep-equality mismatch")
    if len(rt_textures) != len(textures):
        raise SterilizeError(
            f"Round-trip texture count mismatch: {len(rt_textures)} != {len(textures)}"
        )
    tex_hashes: list[str] = []
    for idx, ((orig_enc, orig_blob), (rt_enc, rt_blob)) in enumerate(zip(textures, rt_textures)):
        orig_h = sha256_hex(orig_blob)
        rt_h = sha256_hex(rt_blob)
        if orig_enc != rt_enc:
            raise SterilizeError(f"Texture[{idx}] encoding mismatch: {orig_enc} != {rt_enc}")
        if orig_h != rt_h:
            raise SterilizeError(f"Texture[{idx}] SHA256 mismatch: {orig_h} != {rt_h}")
        tex_hashes.append(rt_h)

    if rt_ext != ext_sect:
        raise SterilizeError("Round-trip EXT_SECT byte mismatch")

    # Gate 5: atomic write only after every gate passes
    wrote_out = False
    if out_path is not None:
        atomic_write(out_path, rebuilt)
        wrote_out = True

    return {
        "status": "PASS",
        "file": basename,
        "input_bytes": len(raw_bytes),
        "rebuilt_bytes": len(rebuilt),
        "orig_json_len": orig_json_len,
        "rebuilt_json_len": rebuilt_json_len,
        "texture_count": len(textures),
        "texture_sha256": tex_hashes,
        "ext_sect_bytes": len(ext_sect),
        "golden_checked": golden_checked,
        "output_sha256": sha256_hex(rebuilt),
        "wrote_out": wrote_out,
        "out_path": out_path,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate and round-trip sterilize Inochi2D v0.8.6 INP1 (.inp/.inx) files."
    )
    parser.add_argument("input", help="Path to input .inp or .inx file")
    parser.add_argument("--out", default=None, help="Optional output path (written atomically on PASS)")
    parser.add_argument("--golden", default=None, help="Optional JSON file of golden SHA256 hashes keyed by basename")
    args = parser.parse_args(argv)

    try:
        report = sterilize_file(args.input, out_path=args.out, golden_path=args.golden)
    except SterilizeError as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 2
    except Exception as exc:
        print(json.dumps({"status": "FAIL", "error": f"Unexpected error: {exc}"}, indent=2))
        return 2

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
