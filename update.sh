#!/bin/bash
# ============================================================
#  芯祥 FAE 知识库 → 双端同步一键更新
#  GitHub(存档) + Cloudflare Pages(发布)  互不污染 wiki
#  用法: ./update.sh
# ============================================================
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
PAGE_URL="https://logic-qbu.pages.dev"

echo "=========================================="
echo "  芯祥 FAE 知识库 → 全端同步"
echo "=========================================="

# ---------- 0. 校验前置 ----------
command -v wrangler >/dev/null 2>&1 || { echo "❌ 缺 wrangler: npm i -g wrangler"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "❌ 缺 python3"; exit 1; }
# 登录检查: 只看本地凭据文件, 不走网络。wrangler whoami 要联网查账户列表, 网络抖动时会误报"未登录"
# (2026-09-24: 后台部署多次因 whoami 网络失败误判; 凭据文件存在且含 oauth_token 即视为已登录)
WR_CRED="$HOME/.wrangler/config/default.toml"
if [ ! -f "$WR_CRED" ] || ! grep -q "oauth_token" "$WR_CRED" 2>/dev/null; then
  echo "❌ 未找到 Cloudflare 凭据 ($WR_CRED) → 请先运行: wrangler login"
  exit 1
fi

# ---------- 1. 从本地 wiki 同步/重建数据 ----------
echo ""
echo "📦 Step 1: 从本地 wiki 同步数据..."
if [ -f "$DIR/scripts/sync_from_wiki.py" ]; then
  python3 "$DIR/scripts/sync_from_wiki.py"
else
  echo "  (无 sync_from_wiki.py — 跳过重建, 沿用现有 products.json)"
fi

# 规格书「最新版本号 + 更新日期」：逐份解析 datasheets/*.pdf 的修订记录表
# → data/ds_meta.json，再由 gen_pages.py 注入 products.json(ds_ver/ds_date)
# 与 docs.json(dv/dd)。换新规格书 PDF 后本步自动跟随，无需手工维护。
echo ""
echo "📄 Step 1.2: 提取规格书版本/更新日期..."
if [ -f "$DIR/scripts/extract_ds_meta.py" ]; then
  python3 "$DIR/scripts/extract_ds_meta.py"
else
  echo "  (无 extract_ds_meta.py — 跳过规格书版本提取)"
fi
echo ""
echo "🧩 Step 1.3: 重建栏目页数据 (apps/docs/quality + lite/specs)..."
if [ -f "$DIR/scripts/gen_pages.py" ]; then
  python3 "$DIR/scripts/gen_pages.py"
else
  echo "  (无 gen_pages.py — 跳过栏目页数据重建)"
fi

# 产品目录树 data/catalog.json：首页「产品」页的树读它，不是读 products.json。
# 漏跑这一步的后果：新增型号在搜索/技术文档里能查到，但目录树的款数与型号列表停在上一版
#（2026-11-05 实测：页头 658 而树显示 652，1T45 与 EXS0102GE 不在树里）。
echo ""
echo "📊 Step 1.4b: 重建选型对比与更新记录数据 (specs_cmp / recent)..."
if [ -f "$DIR/scripts/build_cmp_and_recent.py" ]; then
  python3 "$DIR/scripts/build_cmp_and_recent.py" 2>&1 | tail -3
else
  echo "  (无 build_cmp_and_recent.py — 跳过)"
fi
echo ""
echo "🗂 Step 1.4: 重建产品目录树 (catalog.json)..."
if [ -f "$DIR/scripts/gen_catalog.py" ]; then
  python3 "$DIR/scripts/gen_catalog.py" 2>&1 | tail -3
else
  echo "  (无 gen_catalog.py — 跳过目录树重建)"
fi

# P2P 替代数据已按需求彻底摘除（c479ea2：网页端不展示任何竞品信息）：
# side-table(data/p2p_nxp.json、data/p2p_vcc.json)与 data/p2p.json 均已删除，
# gen_p2p 步骤停用 —— 否则每次部署都会在对账处中止。
# 如需恢复竞品展示：先从 b21a09e / f9c4bdc 找回两个 side-table，再启用本步。
# if [ -f "$DIR/scripts/gen_p2p.py" ]; then
#   python3 "$DIR/scripts/gen_p2p.py" || { echo "❌ gen_p2p.py 对账失败, 中止"; exit 1; }
# else
#   echo "  (无 gen_p2p.py — 跳过 p2p.json)"
# fi

cd "$DIR"

# ---------- 2. GitHub 提交 + 推送（单向: 本地 → 远程）----------
echo ""
echo "📤 Step 2: 提交并推送到 GitHub (存档)..."
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git add -A
  if ! git diff --cached --quiet; then
    git commit -q -m "自动同步 $(date '+%Y-%m-%d %H:%M'): wiki → 网页全端发布"
    echo "  ✅ 已提交: $(git log --oneline -1)"
  else
    echo "  ℹ️ 无变更, 跳过提交"
  fi

  if git remote | grep -q '^origin$'; then
    if git push origin main 2>&1 | grep -qE "Everything up-to-date|main -> main"; then
      echo "  ✅ GitHub main 已同步"
    else
      echo "  ⚠️ GitHub push 失败(可能凭据/网络) — 本地提交已保留, 可稍后: git push origin main"
    fi
  else
    echo "  ⚠️ 未配置 GitHub remote — 跳过 GitHub"
  fi
else
  echo "  ⚠️ 非 git 仓库 — 跳过 GitHub 步骤"
fi

# ---------- 3. Cloudflare Pages 部署（发布）----------
echo ""
echo "🎯 Step 1.5: 应用域注入已停用 (2026-09-24)"
echo "  原因: inject_applications.py 会把 40 条中文精编 applications 覆盖为"
echo "  含 ◼ PUA/题头噪音的 PDF 原文 (与全库 630 条中文口径不一致)。"
echo "  如需恢复, 先清洗 raw_apps_authoritative.json 再启用本步。"
# python3 "$DIR/scripts/inject_applications.py" 2>&1 | tail -3

# 静态资源版本戳：用内容 md5 前 8 位自动更新 index.html 的 ?v=
# （2026-11-06 教训：改完 unified.js 忘了 bump 版本，浏览器跑旧 JS，
#   新加的「更新记录」导航点了是空白——因为旧代码里没有这个页面分支。）
echo ""
echo "📘 Step 1.7: 渲染应用指南（wiki applications → guides/ + guides.json）..."
if [ -f "$DIR/scripts/build_guides.py" ]; then
  python3 "$DIR/scripts/build_guides.py" 2>&1 | head -2
else
  echo "  (无 build_guides.py — 跳过)"
fi

echo ""
echo "🧱 Step 1.8: 参数分块（index.json + specs/chunk-*.json）+ 对账门禁..."
if [ -f "$DIR/scripts/build_chunks.py" ]; then
  # 2026-11-20 修：原先 `cmd | tail -3 || exit 1` 的退出码取的是 tail（永远 0），门禁形同虚设
  if ! python3 "$DIR/scripts/build_chunks.py" > /tmp/xx_build_chunks.log 2>&1; then
    tail -6 /tmp/xx_build_chunks.log
    echo "❌ 分块构建失败，已中止部署（数据未发布）"; exit 1
  fi
  tail -3 /tmp/xx_build_chunks.log
  if ! python3 "$DIR/scripts/build_chunks.py" --check > /tmp/xx_check_chunks.log 2>&1; then
    tail -6 /tmp/xx_check_chunks.log
    echo "❌ 分块校验失败，已中止部署"; exit 1
  fi
  tail -2 /tmp/xx_check_chunks.log
else
  echo "  (无 build_chunks.py — 跳过)"
fi

echo ""
echo "🏷 Step 1.6: 静态资源版本戳（内容哈希）..."
python3 - "$DIR" <<'PY'
import sys, re, hashlib
from pathlib import Path
site = Path(sys.argv[1])
idx = site / "index.html"
if not idx.exists():
    sys.exit(0)
s = idx.read_text(encoding="utf-8")
changed = []
for f in ("unified.js", "style.css", "app.js"):
    fp = site / f
    if not fp.exists():
        continue
    ver = hashlib.md5(fp.read_bytes()).hexdigest()[:8]
    new = re.sub(re.escape(f) + r"\?v=[A-Za-z0-9]+", f + "?v=" + ver, s)
    if new != s:
        changed.append((f, ver))
        s = new
if changed:
    idx.write_text(s, encoding="utf-8")
    for f, v in changed:
        print(f"  {f} -> v={v}")
else:
    print("  （版本戳已是最新，无变化）")
PY

# 规格书链接门禁：products.json 引用的每份 PDF 必须真的在 datasheets/。
# 缺文件时 Cloudflare Pages 的 SPA 回退会返回首页 HTML → 「查看」跳首页、「下载」存成
# index.html 改名 .pdf，用户看到「PDF 损坏打不开」。部署前硬拦，别再靠人眼发现。
echo ""
echo "🔗 Step 1.9: 规格书链接门禁..."
if [ -f "$DIR/scripts/check_ds_links.py" ]; then
  python3 "$DIR/scripts/check_ds_links.py" || { echo "❌ 规格书链接缺失 — 已中止部署（把 PDF 补进 datasheets/ 后重跑）"; exit 1; }
else
  echo "  (无 check_ds_links.py — 跳过门禁)"
fi

echo ""
echo "📤 Step 2: 提交并推送 GitHub + 部署 Cloudflare (双端)..."
bash "$DIR/scripts/deploy.sh"

# ---------- 4. 完成 ----------
echo ""
echo "=========================================="
echo "  ✅ 更新完成!"
echo "  📦 GitHub 存档: https://github.com/jiuzihe36/fae-knowledge-web"
echo "  🌐 发布站点:   $PAGE_URL"
echo "=========================================="
