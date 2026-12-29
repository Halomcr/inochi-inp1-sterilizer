# inochi-inp1-sterilizer

Headless Inochi2D v0.8.6 INP1 (`.inp` / `.inx`) binary serializer, structural schema validator, and strict round-trip sterilizer for VTuber rigging pipelines.

Designed as a portable AI agent skill (`SKILL.md` + zero-dependency Python 3 scripts). Works with Claude Code, Codex, ChatGPT, Hermes, and Gemini skill runners.

## What It Prevents
- Silent binary corruption from stale byte offsets or truncated `TEX_SECT` chunks
- Unresolved `Part.textures`, `Part.masks[].source`, `param[].bindings[].node`, or `SimplePhysics.param` UUIDs
- Invalid mesh layouts (`vertices`/`uv` instead of `verts`/`uvs`, odd array lengths, out-of-range indices, `NaN`/`Inf` floats)
- Overwriting a working `.inp` on a failed export (writes atomically via temp file + `os.replace()`)

## Folder Layout
```text
inochi-inp1-sterilizer/
├── SKILL.md
├── README.md
├── LICENSE
├── scripts/
│   ├── validate_inp_schema.py
│   └── inp_sterilize.py
└── examples/
    ├── make_sample_inp.py
    ├── sample_valid.inp
    ├── sample_broken.inp
    └── sample_output.txt
```

## Quick Start
Requires Python 3.10+ (standard library only, no `pip install` needed).

```bash
# Regenerate test fixtures
python3 examples/make_sample_inp.py

# Validate a valid INP1 file and commit a sterilized copy atomically
python3 scripts/inp_sterilize.py examples/sample_valid.inp --out /tmp/sterilized_valid.inp

# Validate an intentionally broken INP1 file (exits with code 2)
python3 scripts/inp_sterilize.py examples/sample_broken.inp
```

Optional golden hash verification (keyed by `os.path.basename(path)`):
```bash
python3 scripts/inp_sterilize.py model.inp --golden golden_hashes.json --out model_sterilized.inp
```

## Verified Example Output
From `examples/sample_output.txt`:

```text
$ python3 scripts/inp_sterilize.py examples/sample_valid.inp --out /tmp/sterilized_valid.inp
{
  "status": "PASS",
  "file": "sample_valid.inp",
  "input_bytes": 1042,
  "rebuilt_bytes": 1042,
  "orig_json_len": 927,
  "rebuilt_json_len": 927,
  "texture_count": 1,
  "texture_sha256": [
    "c414cd0e204de974f73753c7e28d7638e7b3691bb8b1a2bab6b25bb7fed7ce77"
  ],
  "ext_sect_bytes": 16,
  "golden_checked": false,
  "output_sha256": "da9b9d36e5581dfdc35f69f96e762a404ee33a9b9688e9a98000a9f6c940c79a",
  "wrote_out": true,
  "out_path": "/tmp/sterilized_valid.inp"
}
EXIT_CODE=0

$ python3 scripts/inp_sterilize.py examples/sample_broken.inp
{
  "status": "FAIL",
  "error": "Schema validation failed:\n  - nodes.children[0].textures[0]: texture ID 99 out of range [0, 1) or sentinel 4294967295\n  - nodes.children[1].param: unresolved parameter UUID 9999"
}
EXIT_CODE=2
```

## Installing as an Agent Skill
Copy the `inochi-inp1-sterilizer/` folder (keeping `SKILL.md` at the root and `scripts/` next to it) into your tool's skills directory, or load `SKILL.md` directly in your tool's skill importer.

## Exit Codes
- `0`: PASS (all gates green, atomic output written if `--out` supplied)
- `2`: FAIL (header, bounds, schema, deep-equality, or golden hash violation)

## License
MIT
