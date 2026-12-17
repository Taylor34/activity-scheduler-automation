// ---------- 從試算表匯入（表單後台呼叫 gen-activity-import.py 轉換，這裡只負責選來源、預覽）----------
// 表單後台啟動時有給 --sheet-dir 或 --sheet-google 才會有來源；沒有就不顯示「從試算表匯入」按鈕。
const SHEET = { sources: [] };

async function loadSheetSources() {
  try {
    const r = await fetch('/api/sheet/sources', { cache: 'no-store' });
    if (!r.ok) return;
    SHEET.sources = (await r.json()).sources || [];
  } catch (e) { SHEET.sources = []; }
  $('#btnSheet').hidden = !SHEET.sources.length;
}

function bindSheetBox() {
  const src = $('#sheetSrc'), desc = $('#sheetDesc');
  const showDesc = () => { const s = SHEET.sources.find(x => x.id === src.value); desc.textContent = s ? s.desc : ''; };
  src.onchange = showDesc; showDesc();
  $('#sheetGo').onclick = async () => {
    const out = $('#sheetResult'), btn = $('#sheetGo');
    btn.disabled = true; out.innerHTML = '<p class="hint">抓取並轉換中…</p>';
    let j;
    try {
      const r = await fetch('/api/sheet/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ source: src.value }) });
      j = await r.json();
      if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status));
    } catch (e) {
      out.innerHTML = `<p class="sheet-err">抓取失敗：${esc(e.message)}</p>`; btn.disabled = false; return;
    }
    btn.disabled = false;
    $('#impText').value = JSON.stringify(j.acts, null, 1);
    // 和目前表單比對：哪些 ID 已經有（合併時會更新）、哪些是新的
    const have = new Set(state.acts.map(actId));
    const upd = j.acts.filter(a => have.has(String(a._id))).length;
    const li = (cls, arr) => arr.map(x => `<li class="${cls}">${esc(x)}</li>`).join('');
    out.innerHTML = `<p><b>${esc(j.source)}</b>：轉出 ${j.acts.length} 個活動（表單已有同 ID ${upd} 個、新的 ${j.acts.length - upd} 個）。</p>
      ${j.issues.length ? `<p class="sheet-err">需要人工處理 ${j.issues.length} 項（匯入後表單也會標出來）：</p><ul>${li('sheet-err', j.issues)}</ul>` : ''}
      ${j.skipped.length ? `<p class="hint">略過 ${j.skipped.length} 項：</p><ul>${li('hint', j.skipped)}</ul>` : ''}
      <p class="hint">確認下方內容後選匯入方式，按「匯入」。</p>`;
  };
  if (!$('#sheetBox').hidden) $('#sheetGo').focus();
}
