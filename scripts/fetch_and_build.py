#!/usr/bin/env python3
"""每日券码机器人核心：拉公共接口 → 归档 JSON → 重建 index.html。
接口连续失败或三平台全缺时非零退出，保留昨天的页面不覆盖。"""
import json, re, sys, time, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

API = "https://agskills.moontai.top/coupon/takeout"
SOURCE_REPO = "https://github.com/moooai/takeout-coupon"
ROOT = Path(__file__).resolve().parent.parent
TZ_BJ = timezone(timedelta(hours=8))
REQUIRED = ["美团隐藏外卖券列表", "饿了么/淘宝闪购隐藏外卖券列表", "京东隐藏外卖券列表"]

TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex">
<title>今日外卖券 · __DATE__</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{background:#fff;color:#111;font:16px/24px -apple-system,BlinkMacSystemFont,"PingFang SC","Helvetica Neue",sans-serif;padding:24px 16px 48px;max-width:480px;margin:0 auto}
h1{font-size:24px;line-height:32px;font-weight:600}
.date,.tip{color:#666;font-size:12px;line-height:20px}
.date{margin-top:4px}
.tip{margin-top:12px}
.group{margin-top:28px}
.group h2{font-size:16px;font-weight:600;padding-bottom:8px;border-bottom:1px solid #e5e5e5}
.item{padding:16px 0;border-bottom:1px solid #e5e5e5}
.item .t{font-weight:600;overflow-wrap:anywhere}
.item .tag{font-size:12px;line-height:20px;color:#666;margin-left:8px;font-weight:400}
.item button{display:block;width:100%;min-height:48px;margin-top:12px;background:#fff;border:1px solid #8c8c8c;border-radius:4px;font:inherit;color:#333333;cursor:pointer}
.item button:active{background:#f2f2f2}
.item button.copied{background:#333333;border-color:#333333;color:#fff}
.item button:focus-visible,.manual-code:focus-visible{outline:2px solid #111;outline-offset:2px}
.feedback{font-size:12px;line-height:20px;color:#555}
.feedback:not(:empty){margin-top:8px}
.manual-code{display:block;width:100%;margin-top:4px;padding:8px;border:1px solid #999;border-radius:4px;font:inherit;font-size:12px;line-height:20px;color:#111;background:#fff}
.manual-code[hidden]{display:none}
.secondary{margin-top:32px}
.secondary h2{font-size:16px;line-height:24px;padding-bottom:8px;border-bottom:1px solid #e5e5e5}
.secondary h3{margin-top:12px;font-size:12px;line-height:20px;font-weight:600;color:#666}
.compact{display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:8px;align-items:center;padding:4px 0}
.compact .t{font-size:12px;line-height:20px;font-weight:500;color:#444}
.compact .tag{display:block;margin-left:0}
.compact button{width:auto;min-width:80px;min-height:44px;margin-top:0;padding:0 8px;font-size:12px}
.compact .feedback,.compact .manual-code{grid-column:1/-1}
footer{margin-top:32px;font-size:12px;color:#666;line-height:20px}
footer a{color:inherit}
</style>
</head>
<body>
<h1>今日外卖券</h1>
<div class="date" id="date"></div>
<p class="tip">复制口令后，打开对应 App 按提示领取。__MISSING__</p>
<div id="list"></div>
<section class="secondary" id="secondary" aria-labelledby="secondary-title" hidden>
  <h2 id="secondary-title">限领与付费入口</h2>
</section>
<footer>入口来自第三方聚合渠道（<a href="__SOURCE__">moooai/takeout-coupon</a>），可能带推广归因；入口≠已领到，实际面额与资格以 App 内为准。</footer>
<script id="data" type="application/json">__DATA__</script>
<script>
var DATA = JSON.parse(document.getElementById('data').textContent);
document.getElementById('date').textContent = DATA.date + '（北京时间）';
var list = document.getElementById('list');
var secondary = document.getElementById('secondary');
DATA.groups.forEach(function (g) {
  var sec = document.createElement('section');
  sec.className = 'group';
  var h = document.createElement('h2');
  h.textContent = g.name;
  sec.appendChild(h);
  var compactGroup = document.createElement('div');
  var compactHeading = document.createElement('h3');
  compactHeading.textContent = g.name;
  compactGroup.appendChild(compactHeading);

  g.items.forEach(function (it) {
    var compact = it.kind === 'paid' || it.kind === 'limited';
    var item = couponItem(it, compact);
    (compact ? compactGroup : sec).appendChild(item);
  });
  if (sec.childElementCount > 1) list.appendChild(sec);
  if (compactGroup.childElementCount > 1) {
    secondary.appendChild(compactGroup);
    secondary.hidden = false;
  }
});

function couponItem(it, compact) {
  var item = document.createElement('div');
  item.className = compact ? 'item compact' : 'item';
  var title = document.createElement('div');
  title.className = 't';
  title.textContent = it.t;
  if (it.tag) {
    var tag = document.createElement('span');
    tag.className = 'tag';
    tag.textContent = it.tag;
    title.appendChild(tag);
  }
  var button = document.createElement('button');
  button.type = 'button';
  button.textContent = '复制口令';
  var feedback = document.createElement('p');
  feedback.className = 'feedback';
  feedback.setAttribute('role', 'status');
  var manualCode = document.createElement('textarea');
  manualCode.className = 'manual-code';
  manualCode.setAttribute('aria-label', '手动复制口令');
  manualCode.readOnly = true;
  manualCode.rows = 2;
  manualCode.hidden = true;
  manualCode.value = it.code;
  var copying = false;

  button.addEventListener('click', async function () {
    if (copying) return;
    copying = true;
    feedback.textContent = '正在复制…';
    try {
      if (it.code && await copyCode(it.code)) {
        button.textContent = '再次复制';
        button.classList.add('copied');
        feedback.textContent = '已复制 ✓ ' + (it.g || '打开对应 App 领取。');
        manualCode.hidden = true;
        if (feedback.animate && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
          feedback.animate([{opacity: 0.5}, {opacity: 1}], {duration: 180});
        }
      } else {
        button.textContent = '重试复制';
        button.classList.remove('copied');
        feedback.textContent = it.code ? '自动复制失败。可重试，或长按下方口令手动复制。' : '暂无可复制的口令。';
        manualCode.hidden = !it.code;
      }
    } finally {
      copying = false;
    }
  });
  item.appendChild(title);
  item.appendChild(button);
  item.appendChild(feedback);
  item.appendChild(manualCode);
  return item;
}

async function copyCode(text) {
  if (window.isSecureContext && navigator.clipboard) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_) {
      // Some in-app browsers expose the API but deny clipboard writes.
    }
  }
  var active = document.activeElement;
  var field = document.createElement('textarea');
  field.value = text;
  field.readOnly = true;
  field.style.cssText = 'position:fixed;top:0;left:0;opacity:0;pointer-events:none';
  document.body.appendChild(field);
  try {
    field.focus({preventScroll: true});
    field.select();
    field.setSelectionRange(0, field.value.length);
    return document.execCommand('copy');
  } catch (_) {
    return false;
  } finally {
    field.remove();
    if (active) active.focus({preventScroll: true});
  }
}
</script>
</body>
</html>
"""


def fetch(retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(API, headers={"User-Agent": "takeout-coupons-bot/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                if r.status != 200:
                    raise RuntimeError(f"HTTP {r.status}")
                return json.loads(r.read().decode())
        except Exception as e:
            last = e
            print(f"拉取失败({i + 1}/{retries}): {e}", flush=True)
            if i < retries - 1:
                time.sleep(5)
    raise SystemExit(f"接口连续 {retries} 次失败: {last}")


def build_groups(raw):
    platforms = [
        ("美团外卖", raw.get("美团隐藏外卖券列表") or []),
        ("淘宝闪购", raw.get("饿了么/淘宝闪购隐藏外卖券列表") or []),
        ("京东外卖", raw.get("京东隐藏外卖券列表") or []),
    ]
    groups, missing = [], []
    for name, items in platforms:
        if not items:
            missing.append(name)
            continue
        out, seen = [], set()
        for it in items:
            title = re.sub(r"[🔥✨]+$", "", it.get("title", "")).strip()
            code = it.get("coupon_code", "")
            kind = "free"
            tag = ""
            if "神券包" in title or "年卡" in title:
                kind, tag = "paid", "付费入口"
            elif any(k in title for k in ("新客", "夜宵", "学生", "宵夜")):
                kind, tag = "limited", "资格／时段受限"
            elif code in seen:
                tag = "与本平台其他入口同码"
            seen.add(code)
            guide = it.get("guideline", "")
            if "搜索" in guide:
                tag = (tag + " " if tag else "") + "首页搜索框输入"
            out.append({"t": title, "kind": kind, "tag": tag, "code": code, "g": guide})
        groups.append({"name": name, "items": out})
    return groups, missing


def main():
    now = datetime.now(TZ_BJ)
    date_label = f"{now:%m-%d}"
    raw = fetch()
    empty = [k for k in REQUIRED if not raw.get(k)]
    if len(empty) == len(REQUIRED):
        raise SystemExit(f"接口三平台全部缺失，疑似结构变更：{list(raw)}")
    data_dir = ROOT / "data"
    data_dir.mkdir(exist_ok=True)
    (data_dir / "latest.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1) + "\n")
    (data_dir / f"{now:%Y-%m-%d}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1) + "\n")

    groups, missing = build_groups(raw)
    total = sum(len(g["items"]) for g in groups)
    data_json = json.dumps({"date": date_label, "groups": groups},
                           ensure_ascii=False, separators=(",", ":"))
    assert "</" not in data_json, "数据含 </ 序列"
    note = f"<br>今日接口未返回：{'、'.join(missing)}。" if missing else ""
    html = (TEMPLATE.replace("__DATE__", date_label)
                    .replace("__MISSING__", note)
                    .replace("__SOURCE__", SOURCE_REPO)
                    .replace("__DATA__", data_json))
    (ROOT / "index.html").write_text(html)
    print(f"OK {now:%Y-%m-%d} 共 {total} 条：" +
          " ".join(f"{g['name']}{len(g['items'])}" for g in groups) +
          (f"（未返回：{'、'.join(missing)}）" if missing else ""))


if __name__ == "__main__":
    main()
