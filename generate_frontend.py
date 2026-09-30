# -*- coding: utf-8 -*-
from pathlib import Path

SRC = Path(r"c:\Users\AdministratorB\Desktop\trouble\용접기_트러블슈팅_대응_시스템_1.html")
if not SRC.exists():
    SRC = Path(__file__).resolve().parent / "data" / "source" / SRC.name
OUT = Path(__file__).resolve().parent / "templates" / "app.html"

html = SRC.read_text(encoding="utf-8")
d0 = html.find("const DATA = ")
d1 = html.find("\nconst IMAGES = ")
i1 = html.find("\nfunction renderBlockDiagram")
if d0 < 0 or d1 < 0 or i1 < 0:
    raise SystemExit("prototype markers not found")

head = html[:d0]
tail = html[i1:]

# add history tab if missing from nav
if 'data-view="history"' not in head:
    head = head.replace(
        '<button data-view="daily" data-en="Daily Inspection">일상 점검</button>',
        '<button data-view="daily" data-en="Daily Inspection">일상 점검</button>\n'
        '  <button data-view="history" data-en="Past Service History Search">과거 AS 이력</button>',
    )

# admin login link next to language toggle
if 'href="/login"' not in head:
    head = head.replace(
        '<button id="langToggle" class="lang-toggle" type="button">EN</button>',
        '<a href="/login" class="lang-toggle" style="text-decoration:none;margin-left:8px;">Admin</a>\n'
        '  <button id="langToggle" class="lang-toggle" type="button">EN</button>',
    )

loader = """
let DATA = {models:[], groups:[], history:[], common:{machineIssues:[], weldDefects:[], dailyCheck:[]}};
const IMAGES = {
  block: "/static/img/block.png",
  block_en: "/static/img/block_en.png",
  pcb: "/static/img/pcb.jpg",
  pcb_en: "/static/img/pcb_en.png",
  panel: "/static/img/panel.jpg",
  panel_en: "/static/img/panel_en.png"
};
function withFallback(ko, en){
  const e = (en||'').trim();
  if (e) return e;
  if (!(ko||'').trim()) return '';
  return ko + (LANG==='en' ? ' (Translation pending)' : '');
}
"""

# Patch EN lookups in tail to use fallback for empty EN
# Keep original behavior otherwise.

boot = """
document.addEventListener('DOMContentLoaded', async () => {
  try {
    const res = await fetch('/api/app-data');
    const payload = await res.json();
    DATA = payload.data || payload;
    if (DATA.modelTags && typeof MODEL_TAG_EN !== 'undefined') {
      Object.assign(MODEL_TAG_EN, DATA.modelTags);
    }
  } catch (e) {
    console.error(e);
  }
  if (typeof renderBlockDiagram === 'function') renderBlockDiagram();
  if (typeof renderModelChips === 'function') renderModelChips();
  if (typeof renderResults === 'function') renderResults();
  if (typeof renderCommonTables === 'function') renderCommonTables();
  if (typeof renderDaily === 'function') renderDaily();
  if (typeof renderDuty === 'function') renderDuty();
  if (typeof renderCableTable1 === 'function') renderCableTable1();
  if (typeof renderCableTable2 === 'function') renderCableTable2();
  if (typeof renderHistoryResults === 'function') renderHistoryResults();
});
"""

# Remove immediate inits that run before DATA is loaded
for stmt in [
    "renderBlockDiagram();",
    "renderModelChips();\nrenderResults();\nrenderCommonTables();\nrenderDaily();",
    "renderDuty();",
    "renderCableTable1();",
    "renderCableTable2();",
]:
    tail = tail.replace(stmt, "")

# Enhance EN field usage with fallback in renderResults / wizard / tables
tail = tail.replace(
    "(LANG === 'en' && c.cause_en) ? c.cause_en : c.cause",
    "(LANG === 'en') ? withFallback(c.cause, c.cause_en) : c.cause",
)
tail = tail.replace(
    "(LANG === 'en' && c.action_en) ? c.action_en : c.action",
    "(LANG === 'en') ? withFallback(c.action, c.action_en) : c.action",
)
tail = tail.replace(
    "(LANG === 'en' && s.symptom_en) ? s.symptom_en : s.symptom",
    "(LANG === 'en') ? withFallback(s.symptom, s.symptom_en) : s.symptom",
)
tail = tail.replace(
    "(LANG === 'en' && it.symptom_en) ? it.symptom_en : it.symptom",
    "(LANG === 'en') ? withFallback(it.symptom, it.symptom_en) : it.symptom",
)

# history render: support EN + empty cause
old_hist_row = """    rows += `<tr>
      <td class="col-model" style="white-space:nowrap;" data-title="1" data-label="접수번호">${escapeHtml(it.code)}</td>
      <td data-label="날짜">${escapeHtml(it.date)}</td>
      <td data-label="장비명">${escapeHtml(it.model)}</td>
      <td data-label="증상">${escapeHtml(it.symptom) || '<span style="color:#bbb;">-</span>'}</td>
      <td data-label="수리내용">${escapeHtml(it.repair)}</td>
    </tr>`;"""
new_hist_row = """    const hs = LANG==='en' ? withFallback(it.symptom, it.symptom_en) : (it.symptom||'');
    const hr = LANG==='en' ? withFallback(it.repair, it.repair_en) : (it.repair||'');
    const hc = LANG==='en' ? withFallback(it.cause, it.cause_en) : (it.cause||'');
    rows += `<tr>
      <td class="col-model" style="white-space:nowrap;" data-title="1" data-label="접수번호">${escapeHtml(it.code)}</td>
      <td data-label="장비명">${escapeHtml(it.model)}</td>
      <td data-label="증상">${escapeHtml(hs) || '<span style="color:#bbb;">-</span>'}</td>
      <td data-label="원인">${escapeHtml(hc) || '<span style="color:#bbb;">-</span>'}</td>
      <td data-label="수리내용">${escapeHtml(hr)}</td>
    </tr>`;"""
tail = tail.replace(old_hist_row, new_hist_row)
tail = tail.replace(
    '<th style="width:15%">접수번호</th><th style="width:9%">날짜</th><th style="width:16%">장비명</th><th style="width:18%">증상</th><th style="width:42%">수리내용</th>',
    '<th style="width:12%">접수번호</th><th style="width:16%">장비명</th><th style="width:20%">증상</th><th style="width:16%">원인</th><th style="width:36%">수리내용</th>',
)

# allow history list without requiring query (but still cap)
tail = tail.replace("if (!q){ return; } // don't render all 543 by default, keep it light", "if (!q && items.length > 80){ items = items.slice(0, 80); }")

# new cause highlight in search table
tail = tail.replace(
    "rows += `<tr><td data-title=\"1\" data-label=\"${t('causeCol')}\">${escapeHtml(causeTxt)}</td>",
    "rows += `<tr${c.isNew ? ' class=\"row-new\"' : ''}><td data-title=\"1\" data-label=\"${t('causeCol')}\">${c.isNew ? '<span class=\"cell-new\">NEW</span> ' : ''}${escapeHtml(causeTxt)}</td>",
)

final = head + loader + tail
# insert boot before </script> last
idx = final.rfind("</script>")
final = final[:idx] + boot + final[idx:]

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(final, encoding="utf-8")
print("wrote", OUT, "bytes", OUT.stat().st_size)
