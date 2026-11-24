#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规格书链接门禁（只读）

products.json / data/*.json 里每个 source_label 都必须能在 datasheets/ 找到同名文件。
缺文件的后果：Cloudflare Pages 的 SPA 回退会把「查看」跳转到首页、把「下载」存成
index.html 改名 .pdf → 用户看到「PDF 损坏、打不开」。所以部署前必须硬性拦住。

退出码: 0 = 全部有文件; 1 = 有缺失（部署应中止）
"""
import json
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent
DS = WEB / "datasheets"


def main() -> int:
    actual = {p.name for p in DS.glob("*.pdf")}
    refs = {}
    for f in sorted((WEB / "data").glob("*.json")):
        txt = f.read_text(encoding="utf-8", errors="ignore")
        for name in re.findall(r"[\w\-\u4e00-\u9fff（）()\.]+\.pdf", txt):
            refs.setdefault(name, set()).add(f.name)

    missing = {k: v for k, v in refs.items() if k not in actual}
    print(f"规格书链接检查：引用 {len(refs)} 个 PDF ｜ datasheets/ 实际 {len(actual)} 个 ｜ 缺失 {len(missing)} 个")
    if not missing:
        return 0
    for name, where in sorted(missing.items()):
        # 列出受影响的型号，方便补文件
        models = []
        for f in where:
            try:
                items = json.loads((WEB / "data" / f).read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(items, dict):
                items = items.get("items", [])
            for it in items if isinstance(items, list) else []:
                if isinstance(it, dict) and it.get("source_label") == name:
                    models.append(it.get("model") or it.get("m") or "?")
        print(f"  ❌ 缺文件: {name}  (被 {', '.join(sorted(where))} 引用)")
        if models:
            print(f"     影响型号: {', '.join(sorted(set(models)))}")
    print("\n修复：把 PDF 放进 datasheets/（源文件通常在 ~/项目/资料/wiki/raw/datasheets/），再重跑本脚本。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
