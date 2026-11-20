#!/usr/bin/env python3
"""从本地 wiki 同步数据到 products.json（增量更新）"""
import json, os, re, glob
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent        # 站点根目录（脚本可随目录搬移）
WEB = HERE
# 本地 wiki 知识库（权威源）：项目归拢到 ~/项目/ 后旧路径 ~/wiki 已不存在
_WIKI_CANDIDATES = [Path.home() / "项目" / "资料" / "wiki", Path.home() / "wiki"]
WIKI = next((p for p in _WIKI_CANDIDATES if p.is_dir()), _WIKI_CANDIDATES[0])
RAW_DIR = WIKI / "raw" / "datasheets"
ENTITIES_DIR = WIKI / "entities"
PRODUCTS_FILE = WEB / "data" / "products.json"

def parse_entity_specs(slug):
    """从实体页电气特性全集解析 specs"""
    ef = ENTITIES_DIR / f"{slug}.md"
    if not ef.exists():
        return []
    content = ef.read_text(encoding="utf-8")
    m = re.search(r"## 电气特性全集\n(.*?)(?=\n## 封装|\n## 应用|\n## 参见|\Z)", content, re.S)
    if not m:
        return []
    sec = m.group(1)
    specs = []
    src = re.search(r"提取自 (\S+\.pdf)", sec)
    sl = src.group(1) if src else None
    for line in sec.split("\n"):
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.split("|")]
        cells = [c for c in cells if c]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if cells[0] in ("符号", "参数"):
            continue
        if len(cells) == 3:
            specs.append({"param": cells[0], "value": cells[2], "source_label": sl})
        elif len(cells) >= 4:
            specs.append({"param": f"{cells[0]}|{cells[1]}", "value": cells[-1], "source_label": sl})
    return specs

def get_info(raw_name):
    ln = raw_name.lower()
    if "ems" in ln:
        return "模拟开关", "EMS"
    elif "exs" in ln:
        return "电平转换器", "EXS"
    elif "el" in ln:
        return "逻辑芯片", "EL"
    return "逻辑芯片", "EM74"

def main():
    print("📦 从 wiki 同步数据...")
    existing = json.loads(PRODUCTS_FILE.read_text(encoding="utf-8")) if PRODUCTS_FILE.exists() else []
    have_models = set(x["model"] for x in existing)
    print(f"   现有: {len(existing)} 条")
    
    raw_files = sorted(glob.glob(str(RAW_DIR / "*.json")))
    new_count = 0
    
    for rp in raw_files:
        rn = os.path.basename(rp)
        rd = json.loads(Path(rp).read_text(encoding="utf-8"))
        sl = rd.get("source_basename", rn)
        pkgs = rd.get("packages", [])
        pns = rd.get("part_numbers", [])
        
        # 从文件名提取型号（当 part_numbers 为空时）
        if not pns:
            m = re.match(r"^([A-Z0-9]+)_", rn)
            if m:
                pns = [m.group(1)]
        
        if not pns:
            continue
        
        # 护栏（2026-11-05）：一份规格书含多个 part_number（双变体，如 EM74LVC1T45/EM74LVCH1T45）时，
        # 只要其中任一型号已在库（精确或同前缀带尾缀），就视为该实体已入库，**不再生成裸名占位**
        # ——否则会给另一个变体加一条 package=BGA-6/voltage=None/function=其他 的脏条目。
        if len(pns) > 1 and any(
                any(m == pn or m.startswith(pn) for m in have_models) for pn in pns):
            continue

        family, series = get_info(rn)
        # 2026-11-20 修：slug 原先直接用 spec 文件名（em74lvc1g157-product-ds-v0-1），
        # 与实体页命名（em74lvc1g157.md）对不上 → parse_entity_specs 永远返回空。
        # 改成按候选依次试探，命中实体页即用。
        _cands = [rn.split("_")[0].lower(),
                  sl.replace(".pdf", "").lower().replace("_", "-")]
        _cands += [str(x).lower() for x in pns]
        slug = next((c for c in _cands if (ENTITIES_DIR / f"{c}.md").exists()), _cands[0])
        specs = parse_entity_specs(slug)
        
        # 交叉组合 part_numbers × packages
        models_pkgs = []
        pairs = rd.get("ordering_pairs")  # 2026-11-20：订购表一一对应时优先用它，避免 4×4 笛卡尔积
        if isinstance(pairs, list) and pairs:
            for it in pairs:
                pn = (it or {}).get("pn") or ""
                pkg = (it or {}).get("pkg") or "未知"
                if pn:
                    models_pkgs.append((pn, pkg))
        elif pns and pkgs:
            for pn in pns:
                for pkg in pkgs:
                    models_pkgs.append((pn, pkg))
        elif pns:
            for pn in pns:
                models_pkgs.append((pn, "未知"))
        
        def covered(pn, existing):
            """跳过裸占位：已有带封装后缀的真实订购码变体时不再补裸名
            （2026-09-21 清洗策略；否则每次同步会把 244 条占位加回来）"""
            if pn in existing:
                return True
            if '-' in pn:
                core, grade = pn.split('-', 1)
                if any(m.startswith(core) and m.endswith('-' + grade) for m in existing):
                    return True
            return any(m.startswith(pn) and m != pn for m in existing)

        for model, pkg in models_pkgs:
            if model in have_models or covered(model, have_models):
                continue
            new_id = 20000 + len(existing) + new_count
            existing.append({
                "id": new_id, "model": model, "family": family,
                "series": series, "function": "其他",
                "description": rd.get("title_line", ""),
                "package": pkg, "package_size": None,
                "voltage": None, "pin_image": None,
                "logic_type": "CMOS", "temp_range": None,
                "source_document_id": None, "source_label": sl,
                "specs": specs
            })
            have_models.add(model)
            new_count += 1
    
    PRODUCTS_FILE.write_text(json.dumps(existing, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ 新增 {new_count} 条, 总计 {len(existing)} 条")

if __name__ == "__main__":
    main()
