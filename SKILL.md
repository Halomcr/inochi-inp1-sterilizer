---
name: inochi-inp1-sterilizer
description: Headless Inochi2D v0.8.6 INP1 (.inp/.inx) binary serializer, structural schema validator, and strict round-trip sterilizer for VTuber rigging pipelines.
---

# Inochi2D INP1 v0.8.6 Sterilizer

Use this skill whenever building, modifying, validating, or exporting Inochi2D v0.8.6 `.inp` or `.inx` puppet files. Target INP1 only (never INP2 / 0.9 and never custom `.aki` containers).

## Bundled Scripts
- `scripts/validate_inp_schema.py`: Standalone structural schema validator for parsed INP1 JSON and texture lists.
- `scripts/inp_sterilize.py`: Strict binary parser, schema validator, round-trip re-serializer, SHA256 checker, and atomic writer.

## Binary Layout (INP1 v0.8.6)
1. **Header:** 8-byte magic `b"TRNSRTS\x00"` + 4-byte big-endian `uint32` JSON byte length.
2. **Payload:** UTF-8 JSON (`ensure_ascii=False, sort_keys=True, separators=(",", ":")`).
3. **Textures:** 8-byte tag `b"TEX_SECT"` + 4-byte big-endian `uint32` count + repeated `[uint32 BE length][uint8 encoding: 0=PNG, 1=TGA, 2=BC7][raw encoded bytes]`.
4. **Vendor Data (optional):** trailing `b"EXT_SECT"` bytes preserved verbatim on round-trip. No custom CRC headers inside the `.inp` bytes.

## Schema Rules (`scripts/validate_inp_schema.py`)
- Walk `inp_data["nodes"]` as a single root dict recursively via `children`. Reject missing, duplicate, non-int, or `bool` UUIDs.
- Validate `meta.thumbnailId` and every `Part.textures` slot (fixed length 3) are non-bool ints in `[0, len(textures))` or sentinel `4294967295`.
- Validate every `Part.mesh`: `verts` and `uvs` (not `vertices`/`uv`) have equal even lengths, `len(indices) % 3 == 0`, indices are non-bool ints in `[0, len(verts)//2)`, and all `verts`, `uvs`, `node["transform"]`, and mesh transforms are finite (`math.isfinite`).
- Validate every `param[].bindings[].node` (top-level `param`, not `parameters`) and `Part.masks[].source` resolves to a real node UUID.
- Walk the node tree for `type == "SimplePhysics"` nodes and verify `param` resolves to a real parameter UUID (or sentinel `4294967295`).

## Sterilizer Hard Gates (`scripts/inp_sterilize.py`)
1. Guard `len(blob_bytes) >= 12` and `pos + 1 + length <= len(blob_bytes)` in `read_textures()`.
2. Run `validate(inp_data, textures)` strictly **after** `read_textures()`.
3. Re-serialize and re-parse `rebuilt` from scratch using `rebuilt_json_len` (never reuse raw offsets).
4. Verify JSON deep-equality, per-texture blob SHA256 equality, and `ext_sect` byte-equality.
5. Key golden hashes by `os.path.basename(path)` (never empty-file hash `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`).
6. Commit `--out <path>` atomically via temp file + `os.replace()`. Never unlink an existing `--out` on failure.

## Usage
```bash
# Validate and print round-trip report without writing output
python3 scripts/inp_sterilize.py model.inp

# Validate, sterilize, and atomically write a clean copy
python3 scripts/inp_sterilize.py model.inp --out model_sterilized.inp

# Optional golden SHA256 map keyed by basename
python3 scripts/inp_sterilize.py model.inp --golden golden_hashes.json --out model_sterilized.inp
```

## Exit Codes
- `0`: PASS (all gates green, atomic output written if `--out` provided)
- `2`: FAIL (header, bounds, schema, deep-equality, or golden hash violation)
