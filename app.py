import csv
import io
import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime

try:
    import requests
except ImportError:
    st.error("requestsライブラリが必要です: pip install requests")
    st.stop()

# ===== 設定 =====
DEFAULT_SPREADSHEET_ID = "1GkvGZY9myxMqghyjnFu1x5o8bjN4ux_etESqWuZBxmU"
GLOSSARY_GID = "1817206033"
TRANSLATION_GID = "0"

LANGUAGES = {
    "en": "英語",
    "ko": "韓国語",
    "zh-TW": "繁体字中国語",
}

# ===== データ取得 =====

def fetch_csv(spreadsheet_id, gid):
    url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/export?format=csv&gid={gid}"
    resp = requests.get(url, allow_redirects=True, timeout=30)
    resp.raise_for_status()
    return resp.content.decode("utf-8-sig")

# ===== パース =====

def parse_glossary(csv_text):
    reader = csv.reader(io.StringIO(csv_text))
    rows = list(reader)
    glossary = []
    for i, row in enumerate(rows[1:], start=2):
        ja = row[1].strip() if len(row) > 1 else ""
        if not ja:
            continue
        glossary.append({
            "row": i,
            "no": row[0].strip() if len(row) > 0 else "",
            "ja": ja,
            "en": row[2].strip() if len(row) > 2 else "",
            "ko": row[4].strip() if len(row) > 4 else "",
            "zh-TW": row[6].strip() if len(row) > 6 else "",
        })
    return glossary

def parse_translations(csv_text):
    reader = csv.reader(io.StringIO(csv_text))
    rows = list(reader)
    translations = []
    for i, row in enumerate(rows[1:], start=2):
        ja = row[1].strip() if len(row) > 1 else ""
        if not ja:
            continue
        translations.append({
            "row": i,
            "no": row[0].strip() if len(row) > 0 else "",
            "ja": ja,
            "zh-TW": row[2].strip() if len(row) > 2 else "",
            "en": row[3].strip() if len(row) > 3 else "",
            "ko": row[4].strip() if len(row) > 4 else "",
        })
    return translations

# ===== チェックロジック =====

def find_glossary_matches(glossary, translations):
    results = []
    for trans in translations:
        ja_text = trans["ja"]
        matched_terms = []
        for term in glossary:
            if not term["ja"]:
                continue
            if term["ja"] in ja_text:
                lang_results = {}
                for lang in ["en", "ko", "zh-TW"]:
                    glossary_word = term[lang]
                    trans_text = trans.get(lang, "")
                    if not glossary_word:
                        status = "no_glossary"
                    elif not trans_text:
                        status = "no_translation"
                    elif glossary_word in trans_text:
                        status = "ok"
                    else:
                        status = "mismatch"
                    lang_results[lang] = {
                        "status": status,
                        "glossary_word": glossary_word,
                        "trans_text_snippet": trans_text[:80] + "…" if len(trans_text) > 80 else trans_text,
                    }
                matched_terms.append({
                    "term": term,
                    "lang_results": lang_results,
                    "has_mismatch": any(v["status"] == "mismatch" for v in lang_results.values()),
                })
        results.append({
            "translation": trans,
            "matched_terms": matched_terms,
            "match_count": len(matched_terms),
            "mismatch_count": sum(1 for t in matched_terms if t["has_mismatch"]),
        })
    return results

def compute_summary(glossary, results):
    found_ja_terms = set()
    for r in results:
        for t in r["matched_terms"]:
            found_ja_terms.add(t["term"]["ja"])
    total_mismatches = sum(r["mismatch_count"] for r in results)
    return {
        "total_glossary_terms": len(glossary),
        "unique_terms_found": len(found_ja_terms),
        "coverage_pct": round(len(found_ja_terms) / len(glossary) * 100, 1) if glossary else 0,
        "total_trans_rows": len(results),
        "total_mismatches": total_mismatches,
    }

# ===== HTML生成（テーブル部分のみ） =====

STATUS_LABEL = {
    "ok":             ("✅ 一致",    "status-ok"),
    "mismatch":       ("❌ 不一致",  "status-mismatch"),
    "no_glossary":    ("－ 訳語なし","status-none"),
    "no_translation": ("⚠️ 翻訳なし","status-warn"),
}

def escape_html(text):
    return (text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))

def build_row_html(result):
    trans = result["translation"]
    matched_terms = result["matched_terms"]
    match_count = result["match_count"]
    has_any_mismatch = result["mismatch_count"] > 0

    ja_display = trans["ja"]
    badge_match = f'<span class="badge badge-match">🔍 {match_count}件一致</span>' if match_count > 0 else '<span class="no-match">－</span>'
    badge_mismatch = f'<span class="badge badge-mismatch">❌ {result["mismatch_count"]}件不一致</span>' if has_any_mismatch else ""

    if not matched_terms:
        detail_html = '<span class="no-match">グロッサリー用語なし</span>'
    else:
        blocks = []
        for t in matched_terms:
            term = t["term"]
            cls = "term-block has-mismatch" if t["has_mismatch"] else "term-block"
            lang_lines = []
            for lang, lang_name in LANGUAGES.items():
                lr = t["lang_results"][lang]
                label, css_cls = STATUS_LABEL.get(lr["status"], ("?", ""))
                gw = lr["glossary_word"] or "（なし）"
                snippet = lr["trans_text_snippet"]
                lang_lines.append(
                    f'<div><span class="{css_cls}">{label}</span> '
                    f'<strong>{lang_name}</strong>: 用語「<em>{escape_html(gw)}</em>」'
                    + (f'<div class="snippet">翻訳: {escape_html(snippet)}</div>' if snippet else '')
                    + '</div>'
                )
            blocks.append(
                f'<div class="{cls}">'
                f'<div><span class="term-tag">JA: {escape_html(term["ja"])}</span></div>'
                + "".join(lang_lines)
                + "</div>"
            )
        detail_html = "".join(blocks)

    row_attr = (
        f'data-match-count="{match_count}" '
        f'data-has-mismatch="{"1" if has_any_mismatch else "0"}" '
        f'data-ja-text="{escape_html(ja_display.lower())}"'
    )

    return (
        f'<tr {row_attr}>'
        f'<td class="row-no">{trans["row"]}</td>'
        f'<td class="row-no">{escape_html(trans["no"])}</td>'
        f'<td class="lang-text">{escape_html(ja_display)}</td>'
        f'<td class="lang-text">{escape_html(trans.get("zh-TW", ""))}</td>'
        f'<td class="lang-text">{escape_html(trans.get("ko", ""))}</td>'
        f'<td class="lang-text">{escape_html(trans.get("en", ""))}</td>'
        f'<td>{badge_match} {badge_mismatch}</td>'
        f'<td>{detail_html}</td>'
        f'</tr>'
    )

def build_full_html(results):
    rows_html = "\n".join(build_row_html(r) for r in results)
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: 'Segoe UI','Yu Gothic UI',sans-serif; font-size:13px; background:#fff; }}

  .filter-bar {{ display:flex; gap:8px; padding:8px; flex-wrap:wrap; align-items:center; background:#f8f9fa; border-bottom:1px solid #e0e0e0; position:sticky; top:0; z-index:10; }}
  .filter-bar label {{ font-size:0.82rem; font-weight:600; }}
  .filter-bar select, .filter-bar input {{ padding:4px 8px; border:1px solid #ccc; border-radius:5px; font-size:0.82rem; }}

  .table-wrapper {{ overflow-x:auto; }}
  .results-table {{ width:max-content; min-width:100%; border-collapse:collapse; table-layout:fixed; }}
  .results-table thead {{ background:#f1f3f9; position:sticky; top:41px; z-index:9; }}
  .results-table th {{ position:relative; padding:8px 12px; text-align:left; font-size:0.78rem; color:#555; border-bottom:1px solid #ddd; white-space:nowrap; overflow:hidden; user-select:none; }}
  .results-table td {{ padding:8px 12px; font-size:0.78rem; border-bottom:1px solid #f0f0f0; vertical-align:top; overflow:hidden; }}
  .results-table tr:hover td {{ background:#fafbff; }}

  .resizer {{ position:absolute; right:0; top:0; width:5px; height:100%; cursor:col-resize; background:transparent; }}
  .resizer:hover, .resizer.active {{ background:#1a73e8; }}

  .row-no {{ font-size:0.72rem; color:#aaa; }}
  .lang-text {{ word-break:break-all; white-space:pre-wrap; }}
  .term-tag {{ display:inline-block; background:#e8f0fe; color:#1a73e8; border-radius:4px; padding:1px 6px; font-size:0.74rem; margin:2px; }}
  .term-block {{ margin-bottom:6px; border-left:3px solid #e0e0e0; padding-left:7px; }}
  .term-block.has-mismatch {{ border-left-color:#e53935; }}
  .status-ok {{ color:#2e7d32; font-weight:600; }}
  .status-mismatch {{ color:#e53935; font-weight:600; }}
  .status-none {{ color:#999; }}
  .status-warn {{ color:#f57c00; font-weight:600; }}
  .snippet {{ font-size:0.72rem; color:#777; margin-top:2px; word-break:break-all; }}
  .no-match {{ color:#bbb; font-size:0.78rem; }}
  .badge {{ display:inline-block; border-radius:10px; padding:2px 8px; font-size:0.72rem; font-weight:700; }}
  .badge-match {{ background:#e8f0fe; color:#1a73e8; }}
  .badge-mismatch {{ background:#fce8e6; color:#c62828; }}
</style>
</head>
<body>
<div class="filter-bar">
  <label>フィルター:</label>
  <select id="filterMode" onchange="applyFilter()">
    <option value="all">すべて</option>
    <option value="matched">グロッサリー一致あり</option>
    <option value="mismatch">不一致あり</option>
    <option value="no_match">一致なし</option>
  </select>
  <input type="text" id="searchBox" placeholder="日本語テキストで検索…" oninput="applyFilter()" style="min-width:200px">
</div>
<div class="table-wrapper">
<table class="results-table" id="resultsTable">
<colgroup>
  <col style="width:45px"><col style="width:55px">
  <col style="width:270px"><col style="width:250px">
  <col style="width:250px"><col style="width:250px">
  <col style="width:120px"><col style="width:380px">
</colgroup>
<thead><tr>
  <th>行<span class="resizer"></span></th>
  <th>No.<span class="resizer"></span></th>
  <th>日本語<span class="resizer"></span></th>
  <th>繁体字中国語 (zh-TW)<span class="resizer"></span></th>
  <th>韓国語 (ko)<span class="resizer"></span></th>
  <th>英語 (en)<span class="resizer"></span></th>
  <th>グロッサリー一致<span class="resizer"></span></th>
  <th>各言語チェック<span class="resizer"></span></th>
</tr></thead>
<tbody>
{rows_html}
</tbody>
</table>
</div>
<script>
function applyFilter() {{
  const mode = document.getElementById('filterMode').value;
  const search = document.getElementById('searchBox').value.toLowerCase();
  document.querySelectorAll('#resultsTable tbody tr').forEach(tr => {{
    const mc = parseInt(tr.dataset.matchCount||'0');
    const hm = tr.dataset.hasMismatch==='1';
    const jt = (tr.dataset.jaText||'').toLowerCase();
    let show = true;
    if (mode==='matched' && mc===0) show=false;
    if (mode==='mismatch' && !hm) show=false;
    if (mode==='no_match' && mc>0) show=false;
    if (search && !jt.includes(search)) show=false;
    tr.style.display = show?'':'none';
  }});
}}
(function() {{
  const table = document.getElementById('resultsTable');
  const cols = table.querySelectorAll('col');
  let dragging=false, startX=0, startW=0, colIdx=-1;
  table.querySelectorAll('th .resizer').forEach((r,i) => {{
    r.addEventListener('mousedown', e => {{
      dragging=true; colIdx=i; startX=e.clientX;
      startW=cols[i].offsetWidth||parseInt(cols[i].style.width);
      r.classList.add('active');
      document.body.style.cursor='col-resize';
      e.preventDefault();
    }});
  }});
  document.addEventListener('mousemove', e => {{
    if(!dragging) return;
    cols[colIdx].style.width = Math.max(40, startW+(e.clientX-startX))+'px';
  }});
  document.addEventListener('mouseup', () => {{
    if(!dragging) return;
    dragging=false; document.body.style.cursor='';
    table.querySelectorAll('th .resizer').forEach(r=>r.classList.remove('active'));
  }});
}})();
</script>
</body>
</html>"""

# ===== Streamlit UI =====

st.set_page_config(page_title="グロッサリーチェッカー", page_icon="📋", layout="wide")

st.title("📋 グロッサリーチェッカー")
st.markdown("「翻訳」タブの各言語テキストがグロッサリーと一致しているか確認するツール")

with st.sidebar:
    st.header("設定")
    spreadsheet_id = st.text_input(
        "スプレッドシートID",
        value=DEFAULT_SPREADSHEET_ID,
        help="Google SheetsのURLの /d/ と /edit の間の文字列"
    )
    run = st.button("✅ チェック実行", type="primary", use_container_width=True)

if run:
    with st.spinner("データを取得中..."):
        try:
            glossary_csv = fetch_csv(spreadsheet_id, GLOSSARY_GID)
            translation_csv = fetch_csv(spreadsheet_id, TRANSLATION_GID)
        except Exception as e:
            st.error(f"データ取得エラー: {e}\nスプレッドシートが「リンクを知っている人が閲覧可能」になっているか確認してください。")
            st.stop()

    glossary = parse_glossary(glossary_csv)
    translations = parse_translations(translation_csv)

    with st.spinner("チェック実行中..."):
        results = find_glossary_matches(glossary, translations)
        summary = compute_summary(glossary, results)

    # サマリー
    st.subheader("📊 サマリー")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("グロッサリー用語数", summary["total_glossary_terms"])
    c2.metric("翻訳行数", summary["total_trans_rows"])
    c3.metric("見つかった用語数", summary["unique_terms_found"])
    c4.metric("カバレッジ", f"{summary['coverage_pct']}%")
    c5.metric("不一致件数", summary["total_mismatches"],
              delta=f"-{summary['total_mismatches']}" if summary["total_mismatches"] > 0 else None,
              delta_color="inverse")

    # 結果テーブル
    st.subheader("📄 チェック結果")
    html = build_full_html(results)
    components.html(html, height=700, scrolling=True)
else:
    st.info("左のサイドバーで「チェック実行」を押してください。")
