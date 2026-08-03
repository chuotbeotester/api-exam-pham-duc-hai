#!/usr/bin/env python3
"""Validator OpenAPI 3.0 tối giản: cú pháp YAML, $ref nội bộ, và các quy ước bắt buộc."""
import sys
import re
import yaml

VALID_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
# Trường chỉ hợp lệ ở OpenAPI 3.1, không được dùng ở 3.0.x
V31_ONLY_INFO = {"summary"}


def walk(node, path, fn):
    if isinstance(node, dict):
        for k, v in node.items():
            fn(node, path)
            walk(v, f"{path}/{k}", fn)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            walk(v, f"{path}/{i}", fn)


def resolve_pointer(doc, pointer):
    if not pointer.startswith("#/"):
        return None, f"chỉ hỗ trợ $ref nội bộ, gặp: {pointer}"
    cur = doc
    for part in pointer[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None, f"$ref gãy: {pointer}"
    return cur, None


def collect_refs(node, path, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "$ref" and isinstance(v, str):
                out.append((path, v))
            else:
                collect_refs(v, f"{path}/{k}", out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            collect_refs(v, f"{path}/{i}", out)


def check(file):
    errors, warnings = [], []
    with open(file, encoding="utf-8") as f:
        raw = f.read()
    try:
        doc = yaml.safe_load(raw)
    except yaml.YAMLError as e:
        return [f"YAML không parse được: {e}"], []

    # --- cấu trúc gốc
    for key in ("openapi", "info", "paths"):
        if key not in doc:
            errors.append(f"thiếu trường gốc bắt buộc: {key}")
    version = str(doc.get("openapi", ""))
    if not version.startswith("3.0"):
        warnings.append(f"openapi = {version} (script này kiểm theo 3.0.x)")

    info = doc.get("info", {})
    for key in ("title", "version"):
        if key not in info:
            errors.append(f"info thiếu: {key}")
    for key in V31_ONLY_INFO & set(info):
        errors.append(f"info.{key} chỉ hợp lệ ở OpenAPI 3.1, không dùng được ở {version}")
    for key in ("description", "contact", "license"):
        if key not in info:
            warnings.append(f"info thiếu {key} (Spectral sẽ cảnh báo)")

    if "servers" not in doc:
        warnings.append("thiếu servers")

    # --- $ref
    refs = []
    collect_refs(doc, "", refs)
    for path, pointer in refs:
        _, err = resolve_pointer(doc, pointer)
        if err:
            errors.append(f"{path}: {err}")

    # --- component không được dùng tới
    for section in ("schemas", "parameters", "responses", "headers"):
        defined = set((doc.get("components") or {}).get(section, {}))
        used = {p.split("/")[-1] for _, p in refs if f"/components/{section}/" in p}
        for orphan in sorted(defined - used):
            warnings.append(f"components.{section}.{orphan} khai báo nhưng không được tham chiếu")

    # --- operations
    op_ids, tags_declared = {}, {t["name"] for t in doc.get("tags", []) if isinstance(t, dict)}
    tags_used = set()
    for p, item in (doc.get("paths") or {}).items():
        if not p.startswith("/"):
            errors.append(f"path '{p}' phải bắt đầu bằng /")
        # chỉ xét đoạn tĩnh; biến {camelCase} trong template là hợp lệ
        static_part = re.sub(r"\{[^}]*\}", "", p)
        if re.search(r"[A-Z]", static_part):
            warnings.append(f"path '{p}' có chữ hoa ở đoạn tĩnh — nên dùng kebab-case")
        # tham số trong path phải được khai báo
        path_vars = set(re.findall(r"\{([^}]+)\}", p))
        for method, op in (item or {}).items():
            if method in ("parameters", "$ref", "summary", "description", "servers"):
                continue
            if method not in VALID_METHODS:
                errors.append(f"{p}: method không hợp lệ '{method}'")
                continue
            loc = f"{method.upper()} {p}"

            oid = op.get("operationId")
            if not oid:
                errors.append(f"{loc}: thiếu operationId")
            elif oid in op_ids:
                errors.append(f"{loc}: operationId '{oid}' trùng với {op_ids[oid]}")
            else:
                op_ids[oid] = loc

            if not op.get("summary"):
                warnings.append(f"{loc}: thiếu summary")
            if not op.get("description"):
                warnings.append(f"{loc}: thiếu description")

            optags = op.get("tags") or []
            if not optags:
                errors.append(f"{loc}: thiếu tags")
            tags_used.update(optags)

            responses = op.get("responses") or {}
            if not responses:
                errors.append(f"{loc}: thiếu responses")
            if not any(str(c).startswith("2") for c in responses):
                errors.append(f"{loc}: không có phản hồi 2xx")
            if not any(str(c).startswith("4") for c in responses):
                warnings.append(f"{loc}: không có phản hồi 4xx nào")
            for code, resp in responses.items():
                if isinstance(resp, dict) and "$ref" not in resp and not resp.get("description"):
                    errors.append(f"{loc} -> {code}: response thiếu description")

            # gom param của cả path-level lẫn operation-level
            declared = set()
            for src in ((item or {}).get("parameters") or []) + (op.get("parameters") or []):
                if "$ref" in src:
                    src, err = resolve_pointer(doc, src["$ref"])
                    if err:
                        continue
                if src.get("in") == "path":
                    declared.add(src.get("name"))
                if src.get("in") == "path" and src.get("required") is not True:
                    errors.append(f"{loc}: path param '{src.get('name')}' phải có required: true")
            missing = path_vars - declared
            if missing:
                errors.append(f"{loc}: path param chưa khai báo: {sorted(missing)}")

    for t in sorted(tags_used - tags_declared):
        warnings.append(f"tag '{t}' dùng trong operation nhưng không khai báo ở tags gốc")
    for t in sorted(tags_declared - tags_used):
        warnings.append(f"tag '{t}' khai báo nhưng không operation nào dùng")

    # --- security scheme phải tồn tại
    schemes = set(((doc.get("components") or {}).get("securitySchemes") or {}))

    def check_sec(sec, loc):
        for req in sec or []:
            for name in req:
                if name not in schemes:
                    errors.append(f"{loc}: securityScheme '{name}' chưa khai báo")

    check_sec(doc.get("security"), "security (gốc)")
    for p, item in (doc.get("paths") or {}).items():
        for method, op in (item or {}).items():
            if method in VALID_METHODS and isinstance(op, dict):
                check_sec(op.get("security"), f"{method.upper()} {p}")

    # --- schema: array phải có items
    def check_schema(node, path):
        if isinstance(node, dict):
            if node.get("type") == "array" and "items" not in node:
                errors.append(f"{path}: schema type array thiếu items")
            if node.get("type") == "object" and "properties" in node:
                for req in node.get("required", []):
                    if req not in node["properties"] and "allOf" not in node:
                        errors.append(f"{path}: required '{req}' không có trong properties")
            for k, v in node.items():
                check_schema(v, f"{path}/{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                check_schema(v, f"{path}/{i}")

    check_schema((doc.get("components") or {}).get("schemas", {}), "components/schemas")

    return errors, warnings


if __name__ == "__main__":
    total_err = 0
    for f in sys.argv[1:]:
        errs, warns = check(f)
        total_err += len(errs)
        status = "FAIL" if errs else "OK"
        print(f"\n=== {f} — {status} ({len(errs)} lỗi, {len(warns)} cảnh báo)")
        for e in errs:
            print(f"  [LỖI ] {e}")
        for w in warns:
            print(f"  [CB  ] {w}")
    sys.exit(1 if total_err else 0)
