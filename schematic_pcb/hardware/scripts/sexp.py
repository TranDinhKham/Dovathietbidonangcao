"""
sexp.py - Doc/ghi S-expression cua KiCad va lay symbol tu thu vien chuan.

Dung chung cho gen_sch.py. Khong phu thuoc module ngoai.
"""
import os
import re


class QStr(str):
    """Chuoi co dau ngoac kep trong file (de ghi lai dung kieu)."""


def parse(text):
    tokens = re.finditer(r'\s+|\(|\)|"((?:[^"\\]|\\.)*)"|[^\s()"]+', text)
    stack = [[]]
    for m in tokens:
        tok = m.group(0)
        if tok.isspace():
            continue
        if tok == "(":
            stack.append([])
        elif tok == ")":
            node = stack.pop()
            stack[-1].append(node)
        elif tok.startswith('"'):
            raw = m.group(1)
            stack[-1].append(QStr(re.sub(r'\\(.)', lambda x: {'n': '\n', 't': '\t'}.get(x.group(1), x.group(1)), raw)))
        else:
            stack[-1].append(tok)
    assert len(stack) == 1, "ngoac khong can bang"
    return stack[0]


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def dump(node, indent=0):
    """Ghi cay ra text, moi list mot dong neu co list con (giong KiCad)."""
    if not isinstance(node, list):
        return q(node) if isinstance(node, QStr) else str(node)
    pad = "\t" * indent
    head = []
    rest = []
    for i, item in enumerate(node):
        if isinstance(item, list):
            rest = node[i:]
            break
        head.append(dump(item))
    if not rest:
        return pad + "(" + " ".join(head) + ")"
    out = pad + "(" + " ".join(head) + "\n"
    for item in rest:
        if isinstance(item, list):
            out += dump(item, indent + 1) + "\n"
        else:
            out += "\t" * (indent + 1) + dump(item) + "\n"
    return out + pad + ")"


def find(node, key):
    for it in node:
        if isinstance(it, list) and it and it[0] == key:
            return it
    return None


def find_all(node, key):
    return [it for it in node if isinstance(it, list) and it and it[0] == key]


# ---------------------------------------------------------------- thu vien
KICAD_SYM_DIR = os.environ.get("KICAD9_SYMBOL_DIR", r"D:\KiCad\share\kicad\symbols")
_lib_cache = {}


def _load_lib(lib):
    if lib not in _lib_cache:
        path = os.path.join(KICAD_SYM_DIR, lib + ".kicad_sym")
        with open(path, encoding="utf-8") as f:
            tree = parse(f.read())[0]
        _lib_cache[lib] = {s[1]: s for s in find_all(tree, "symbol")}
    return _lib_cache[lib]


def _rename_units(sym, old, new):
    for sub in find_all(sym, "symbol"):
        if sub[1].startswith(old + "_"):
            sub[1] = QStr(new + sub[1][len(old):])


def get_symbol(lib_id):
    """Tra ve symbol da 'flatten' (xu ly extends), ten 'Lib:Name', san sang nhung vao lib_symbols."""
    import copy
    lib, name = lib_id.split(":")
    syms = _load_lib(lib)
    sym = copy.deepcopy(syms[name])
    ext = find(sym, "extends")
    if ext:
        parent = get_symbol(lib + ":" + ext[1])
        child_props = {p[1]: p for p in find_all(sym, "property")}
        flat = [parent[0], QStr(lib_id)]
        for it in parent[2:]:
            if isinstance(it, list) and it[0] == "property" and it[1] in child_props:
                flat.append(child_props.pop(it[1]))
            else:
                flat.append(it)
        # chen cac property chi co o con, truoc cac sub-symbol
        idx = next(i for i, it in enumerate(flat) if isinstance(it, list) and it[0] == "symbol")
        for p in child_props.values():
            flat.insert(idx, p)
            idx += 1
        _rename_units(flat, ext[1] if ":" not in ext[1] else ext[1].split(":")[1], name)
        # ten cha cua sub-symbol da doi khi goi de quy: parent ten lib:ext
        _rename_units(flat, parent[1].split(":")[1], name)
        sym = flat
    sym[1] = QStr(lib_id)
    return sym


def pins(sym):
    """[(number, name, type, x, y, angle, unit)] toa do trong thu vien (truc Y huong len)."""
    out = []
    for sub in find_all(sym, "symbol"):
        unit = int(sub[1].rsplit("_", 2)[-2])
        for p in find_all(sub, "pin"):
            at = find(p, "at")
            out.append((find(p, "number")[1], find(p, "name")[1], p[1],
                        float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0, unit))
    return out
