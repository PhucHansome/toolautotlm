"""refactor_guard.py - khoa hanh vi khi refactor.

Muc dich: chung minh refactor chi DI CHUYEN code, khong sua logic.
- `dump`  : chup AST cua moi ham trong 7 module goc (truoc refactor)
- `check` : so tung AST voi cay hien tai (sau refactor)

So sanh AST (bo qua indent/vi tri/file), nen di chuyen nguyen khoi se pass.
ALLOWLIST: cac ham duoc phep khac vi da thay __file__ -> APP_ROOT.
"""
import ast
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PC = os.path.dirname(HERE)
BASELINE_DIR = os.path.join(HERE, "refactor_baseline")
BASELINE_JSON = os.path.join(HERE, "refactor_baseline_api.json")

SOURCE_FILES = (
    "gui.py", "team_manager.py", "pc_bot.py", "pc_controller.py",
    "pc_capture.py", "pc_inject.py", "vision.py",
)

# Ham duoc phep doi than (thay __file__ bang hang so duong dan).
ALLOWED_DIFF = {
    "TeamManager._resolve_asset_path",
    "MainWindow._test_capture",
    "MainWindow._restart_process",
    # doi TeamManager._static(...) -> TenMixin._static(...) (cung ham)
    "TeamManager._wait",
    "TeamManager._parse_location_from_text",
    # alias class attr: doi RHS sang mixin tuong ung (cung function object)
    "TeamManager.@attr:execute_step_doi_ngu_then_quan_doan",
    "TeamManager.@attr:run_phase_1",
    "TeamManager.@attr:run_phase_2",
}
# Ham o cap module duoc phep doi.
ALLOWED_DIFF_MODULE = set()

EXCLUDE_DIRS = {"_backup", "build", "dist", "_probe", "__pycache__",
                "tesseract_bin", "assets", "templates", "logs", "screenshots"}


def _parse(path):
    with open(path, encoding="utf-8") as f:
        return ast.parse(f.read(), filename=path)


def dump_file(path):
    tree = _parse(path)
    classes, funcs, assigns = {}, {}, {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = {}
            for ch in node.body:
                if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods[ch.name] = ast.dump(ch, include_attributes=False)
                elif isinstance(ch, (ast.Assign, ast.AnnAssign)):
                    methods[f"@attr:{_target_name(ch)}"] = ast.dump(
                        ch, include_attributes=False)
            classes[node.name] = methods
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs[node.name] = ast.dump(node, include_attributes=False)
    return {"classes": classes, "functions": funcs}


def _target_name(node):
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, ast.Assign):
        return ",".join(t.id for t in node.targets if isinstance(t, ast.Name))
    return "?"


def iter_py_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in filenames:
            if fn.endswith(".py") and fn != "refactor_guard.py":
                yield os.path.join(dirpath, fn)


def cmd_dump():
    data = {}
    for fn in SOURCE_FILES:
        path = os.path.join(BASELINE_DIR, fn)
        data[fn] = dump_file(path)
    with open(BASELINE_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f)
    total = sum(len(c) for d in data.values() for c in d["classes"].values())
    total += sum(len(d["functions"]) for d in data.values())
    print(f"[dump] {len(data)} file, {total} ham -> {BASELINE_JSON}")


def _flatten_current():
    """Tra ve: dump -> [(file, class, name)], method theo class, va base."""
    by_dump, by_class, by_bases = {}, {}, {}
    for path in iter_py_files(PC):
        try:
            tree = _parse(path)
        except SyntaxError as e:
            print(f"[check] SYNTAX ERROR {path}: {e}")
            raise
        rel = os.path.relpath(path, PC)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                by_bases[node.name] = [b.id for b in node.bases
                                       if isinstance(b, ast.Name)]
                by_class.setdefault(node.name, {})
                for ch in node.body:
                    if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        d = ast.dump(ch, include_attributes=False)
                        by_dump.setdefault(d, []).append(
                            (rel, node.name, ch.name))
                        by_class[node.name].setdefault(
                            ch.name, []).append(rel)
                    elif isinstance(ch, (ast.Assign, ast.AnnAssign)):
                        d = ast.dump(ch, include_attributes=False)
                        by_dump.setdefault(d, []).append(
                            (rel, node.name, "@attr:" + _target_name(ch)))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                d = ast.dump(node, include_attributes=False)
                by_dump.setdefault(d, []).append((rel, "<module>", node.name))
    return by_dump, by_class, by_bases


def cmd_check():
    with open(BASELINE_JSON, encoding="utf-8") as f:
        base = json.load(f)
    by_dump, by_class, by_bases = _flatten_current()

    def methods_of(cls, seen=None):
        """Gop method cua class + cac mixin cha (class ghep sau refactor)."""
        seen = seen or set()
        if cls in seen or cls not in by_class:
            return set()
        seen.add(cls)
        names = set(by_class[cls])
        for b in by_bases.get(cls, []):
            names |= methods_of(b, seen)
        return names

    # Dem so lan xuat hien cua tung AST o baseline (co the trung giua 2 class)
    base_count = {}
    for data in base.values():
        for methods in data["classes"].values():
            for dump in methods.values():
                base_count[dump] = base_count.get(dump, 0) + 1
        for dump in data["functions"].values():
            base_count[dump] = base_count.get(dump, 0) + 1

    missing, duplicated, allowed_missing = [], [], []
    for fn, data in base.items():
        for cls, methods in data["classes"].items():
            for name, dump in methods.items():
                hits = by_dump.get(dump, [])
                qname = f"{cls}.{name}"
                if not hits:
                    if qname in ALLOWED_DIFF:
                        allowed_missing.append(qname)
                    else:
                        missing.append((fn, qname))
        for name, dump in data["functions"].items():
            hits = by_dump.get(dump, [])
            if not hits:
                if name in ALLOWED_DIFF_MODULE:
                    allowed_missing.append(fn + "::" + name)
                else:
                    missing.append((fn, "module::" + name))

    def in_scope(rel):
        return rel in SOURCE_FILES or rel.replace("\\", "/").startswith("tlapp/")

    for dump, expected in base_count.items():
        hits = [h for h in by_dump.get(dump, []) if in_scope(h[0])]
        if len(hits) > expected:
            duplicated.append((hits[0][0], hits[0][2], hits))

    # Class ghep: so ten method (khong tinh @attr) voi baseline
    name_problems = []
    for fn, data in base.items():
        for cls, methods in data["classes"].items():
            base_names = {m for m in methods if not m.startswith("@attr:")}
            if cls not in by_class:
                name_problems.append(f"{cls}: KHONG TIM THAY CLASS")
                continue
            cur = methods_of(cls)
            lost = base_names - cur
            if lost:
                name_problems.append(f"{cls}: thieu {sorted(lost)}")

    print(f"[check] ham thieu   : {len(missing)}")
    for fn, q in missing[:40]:
        print(f"   MISSING {fn} :: {q}")
    print(f"[check] ham trung lap: {len(duplicated)}")
    for fn, q, hits in duplicated[:40]:
        print(f"   DUP {fn} :: {q} -> {[f'{h[0]}:{h[1]}' for h in hits]}")
    print(f"[check] class thieu method: {len(name_problems)}")
    for p in name_problems[:40]:
        print("   " + p)
    if allowed_missing:
        print(f"[check] cho phep khac (da sua duong dan): {allowed_missing}")

    ok = not missing and not duplicated and not name_problems
    print("[check] KET QUA:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "dump":
        cmd_dump()
    elif cmd == "check":
        sys.exit(cmd_check())
    else:
        print("usage: refactor_guard.py dump|check")
        sys.exit(2)
