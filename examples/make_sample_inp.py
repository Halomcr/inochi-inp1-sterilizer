#!/usr/bin/env python3
"""Generate minimal valid and intentionally broken INP1 v0.8.6 fixtures."""

from __future__ import annotations

import base64
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

from inp_sterilize import EXT_TAG, serialize_inp  # noqa: E402
from validate_inp_schema import SENTINEL_NONE  # noqa: E402

# Valid 1x1 transparent PNG
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def build_valid_sample() -> dict:
    return {
        "meta": {
            "name": "sample_minimal_puppet",
            "version": "1.0-alpha",
            "author": "the-outlet-vtuber",
            "thumbnailId": 0,
        },
        "nodes": {
            "uuid": 1,
            "name": "Root",
            "type": "Node",
            "enabled": True,
            "zsort": 0.0,
            "transform": {
                "trans": [0.0, 0.0, 0.0],
                "rot": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0],
            },
            "children": [
                {
                    "uuid": 2,
                    "name": "Body",
                    "type": "Part",
                    "enabled": True,
                    "zsort": 0.0,
                    "transform": {
                        "trans": [0.0, 0.0, 0.0],
                        "rot": [0.0, 0.0, 0.0],
                        "scale": [1.0, 1.0],
                    },
                    "textures": [0, SENTINEL_NONE, SENTINEL_NONE],
                    "mesh": {
                        "verts": [-1.0, -1.0, 1.0, -1.0, 0.0, 1.0],
                        "uvs": [0.0, 0.0, 1.0, 0.0, 0.5, 1.0],
                        "indices": [0, 1, 2],
                        "origin": [0.0, 0.0],
                    },
                    "masks": [],
                    "children": [],
                },
                {
                    "uuid": 3,
                    "name": "HairPhysics",
                    "type": "SimplePhysics",
                    "enabled": True,
                    "zsort": 0.0,
                    "param": 100,
                    "transform": {
                        "trans": [0.0, 0.0, 0.0],
                        "rot": [0.0, 0.0, 0.0],
                        "scale": [1.0, 1.0],
                    },
                    "children": [],
                },
            ],
        },
        "param": [
            {
                "uuid": 100,
                "name": "Hair:: Sway",
                "is_vec2": False,
                "min": [-1.0, 0.0],
                "max": [1.0, 0.0],
                "defaults": [0.0, 0.0],
                "bindings": [
                    {
                        "node": 2,
                        "param_name": "zSort",
                    }
                ],
            }
        ],
    }


def main() -> None:
    valid_data = build_valid_sample()
    textures = [(0, PNG_1X1)]
    ext_sect = EXT_TAG + b"\x00\x00\x00\x04demo"

    valid_path = os.path.join(SCRIPT_DIR, "sample_valid.inp")
    with open(valid_path, "wb") as handle:
        handle.write(serialize_inp(valid_data, textures, ext_sect))

    broken_data = build_valid_sample()
    broken_data["nodes"]["children"][0]["textures"] = [99, SENTINEL_NONE, SENTINEL_NONE]
    broken_data["nodes"]["children"][1]["param"] = 9999
    broken_path = os.path.join(SCRIPT_DIR, "sample_broken.inp")
    with open(broken_path, "wb") as handle:
        handle.write(serialize_inp(broken_data, textures, b""))

    print(f"Wrote {valid_path} and {broken_path}")


if __name__ == "__main__":
    main()
