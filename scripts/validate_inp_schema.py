#!/usr/bin/env python3
"""Structural schema validator for Inochi2D v0.8.6 INP1 puppet JSON."""

from __future__ import annotations

import math
from typing import Any

SENTINEL_NONE = 4294967295


class SchemaValidationError(ValueError):
    """Raised when an INP1 puppet fails structural schema checks."""


def _is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_finite_numbers(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, bool):
        errors.append(f"{path}: unexpected bool {value!r} where finite number required")
        return
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            errors.append(f"{path}: non-finite number {value!r}")
        return
    if isinstance(value, list):
        for idx, item in enumerate(value):
            _check_finite_numbers(item, f"{path}[{idx}]", errors)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _check_finite_numbers(item, f"{path}.{key}", errors)
        return
    errors.append(f"{path}: expected finite number/container, got {type(value).__name__}")


def _check_tex_slot(value: Any, tex_count: int, path: str, errors: list[str]) -> None:
    if not _is_strict_int(value):
        errors.append(f"{path}: texture ID must be non-bool int, got {value!r}")
        return
    if value == SENTINEL_NONE:
        return
    if not (0 <= value < tex_count):
        errors.append(f"{path}: texture ID {value} out of range [0, {tex_count}) or sentinel {SENTINEL_NONE}")


def validate(inp_data: dict[str, Any], textures: list[tuple[int, bytes]]) -> list[str]:
    """Validate INP1 parsed JSON against textures. Returns a list of error strings."""
    errors: list[str] = []
    if not isinstance(inp_data, dict):
        return ["root: inp_data must be a JSON object"]

    tex_count = len(textures)

    # meta.thumbnailId
    meta = inp_data.get("meta")
    if isinstance(meta, dict) and "thumbnailId" in meta:
        _check_tex_slot(meta["thumbnailId"], tex_count, "meta.thumbnailId", errors)

    # Walk nodes as a single root dict recursively via children
    root = inp_data.get("nodes")
    if not isinstance(root, dict):
        errors.append("nodes: must be a single root dict (not list/missing)")
        return errors

    node_uuids: set[int] = set()
    all_nodes: list[tuple[str, dict[str, Any]]] = []

    def walk(node: Any, path: str) -> None:
        if not isinstance(node, dict):
            errors.append(f"{path}: node must be dict, got {type(node).__name__}")
            return

        uuid = node.get("uuid")
        if not _is_strict_int(uuid):
            errors.append(f"{path}.uuid: missing, non-int, or bool UUID ({uuid!r})")
        elif uuid in node_uuids:
            errors.append(f"{path}.uuid: duplicate node UUID {uuid}")
        else:
            node_uuids.add(uuid)

        if "transform" in node:
            _check_finite_numbers(node["transform"], f"{path}.transform", errors)

        all_nodes.append((path, node))

        children = node.get("children", [])
        if children is not None:
            if not isinstance(children, list):
                errors.append(f"{path}.children: must be list, got {type(children).__name__}")
            else:
                for idx, child in enumerate(children):
                    walk(child, f"{path}.children[{idx}]")

    walk(root, "nodes")

    # Collect top-level param UUIDs (not "parameters")
    if "parameters" in inp_data:
        errors.append("root.parameters: found legacy/invalid key 'parameters'; use top-level 'param'")

    param_uuids: set[int] = set()
    params = inp_data.get("param", [])
    if not isinstance(params, list):
        errors.append("param: must be a list")
        params = []

    for p_idx, param in enumerate(params):
        p_path = f"param[{p_idx}]"
        if not isinstance(param, dict):
            errors.append(f"{p_path}: must be dict")
            continue
        p_uuid = param.get("uuid")
        if not _is_strict_int(p_uuid):
            errors.append(f"{p_path}.uuid: missing, non-int, or bool UUID ({p_uuid!r})")
        elif p_uuid in param_uuids:
            errors.append(f"{p_path}.uuid: duplicate parameter UUID {p_uuid}")
        else:
            param_uuids.add(p_uuid)

        bindings = param.get("bindings", [])
        if not isinstance(bindings, list):
            errors.append(f"{p_path}.bindings: must be a list")
            continue
        for b_idx, binding in enumerate(bindings):
            b_path = f"{p_path}.bindings[{b_idx}]"
            if not isinstance(binding, dict):
                errors.append(f"{b_path}: must be dict")
                continue
            target_node = binding.get("node")
            if not _is_strict_int(target_node) or target_node not in node_uuids:
                errors.append(f"{b_path}.node: unresolved node UUID {target_node!r}")

    # Part and SimplePhysics checks
    for n_path, node in all_nodes:
        ntype = node.get("type")

        if ntype == "Part":
            slots = node.get("textures")
            if not isinstance(slots, list) or len(slots) != 3:
                errors.append(f"{n_path}.textures: Part must have fixed length 3 list, got {slots!r}")
            else:
                for s_idx, slot in enumerate(slots):
                    _check_tex_slot(slot, tex_count, f"{n_path}.textures[{s_idx}]", errors)

            mesh = node.get("mesh")
            if not isinstance(mesh, dict):
                errors.append(f"{n_path}.mesh: Part must define mesh dict")
            else:
                if "vertices" in mesh or "uv" in mesh:
                    errors.append(f"{n_path}.mesh: invalid keys 'vertices'/'uv'; use 'verts' and 'uvs'")
                verts = mesh.get("verts")
                uvs = mesh.get("uvs")
                indices = mesh.get("indices")

                if not isinstance(verts, list) or len(verts) % 2 != 0:
                    errors.append(f"{n_path}.mesh.verts: must be even-length list")
                    vert_count = 0
                else:
                    _check_finite_numbers(verts, f"{n_path}.mesh.verts", errors)
                    vert_count = len(verts) // 2

                if not isinstance(uvs, list) or len(uvs) % 2 != 0:
                    errors.append(f"{n_path}.mesh.uvs: must be even-length list")
                else:
                    _check_finite_numbers(uvs, f"{n_path}.mesh.uvs", errors)
                    if isinstance(verts, list) and len(verts) != len(uvs):
                        errors.append(
                            f"{n_path}.mesh: verts length ({len(verts)}) != uvs length ({len(uvs)})"
                        )

                if not isinstance(indices, list) or len(indices) % 3 != 0:
                    errors.append(f"{n_path}.mesh.indices: must be list with length divisible by 3")
                else:
                    for i_idx, idx_val in enumerate(indices):
                        if not _is_strict_int(idx_val):
                            errors.append(
                                f"{n_path}.mesh.indices[{i_idx}]: non-int or bool index {idx_val!r}"
                            )
                        elif not (0 <= idx_val < vert_count):
                            errors.append(
                                f"{n_path}.mesh.indices[{i_idx}]: index {idx_val} out of range [0, {vert_count})"
                            )

                for m_key in ("origin", "transform"):
                    if m_key in mesh:
                        _check_finite_numbers(mesh[m_key], f"{n_path}.mesh.{m_key}", errors)

            masks = node.get("masks", [])
            if masks is not None:
                if not isinstance(masks, list):
                    errors.append(f"{n_path}.masks: must be a list")
                else:
                    for m_idx, mask in enumerate(masks):
                        m_path = f"{n_path}.masks[{m_idx}]"
                        if not isinstance(mask, dict):
                            errors.append(f"{m_path}: must be dict")
                            continue
                        src = mask.get("source")
                        if not _is_strict_int(src) or src not in node_uuids:
                            errors.append(f"{m_path}.source: unresolved node UUID {src!r}")

        elif ntype == "SimplePhysics":
            sp_param = node.get("param")
            if not _is_strict_int(sp_param):
                errors.append(f"{n_path}.param: SimplePhysics param must be non-bool int, got {sp_param!r}")
            elif sp_param != SENTINEL_NONE and sp_param not in param_uuids:
                errors.append(f"{n_path}.param: unresolved parameter UUID {sp_param!r}")

    return errors


def assert_valid(inp_data: dict[str, Any], textures: list[tuple[int, bytes]]) -> None:
    """Validate and raise SchemaValidationError if any rule fails."""
    errors = validate(inp_data, textures)
    if errors:
        raise SchemaValidationError("\n".join(errors))
