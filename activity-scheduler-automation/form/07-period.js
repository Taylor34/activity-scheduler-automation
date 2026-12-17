// ---------- 新增一期（像試算表按 +）----------
// src 給了就把那個活動的內容整份複製過來（類型、功能ID、獎勵群組、偏移），沒給就放骨架
function scaffold(kind, src) {
  const a = newAct(kind);
  if (src) {
    a.funcs = src.funcs.map(f => { const x = newFunc(kind, f.type); x.func = f.func; x.award = f.award; x.groupOverride = f.groupOverride == null ? null : f.groupOverride; x.off = (f.off || [0, 0, 0, 0]).slice(); x.rankOverride = f.rankOverride ? JSON.parse(JSON.stringify(f.rankOverride)) : null; return x; });
    return a;
  }
  if (kind === '直播') { const f = newFunc(kind, 42001); a.funcs.push(f); syncBundle(a, f, 0, 0); }
  else if (kind === '抽卡') a.funcs.push(newFunc(kind, 41001));
  else a.funcs.push(newFunc(kind, 0));
  return a;
}
function openNewPeriod() {
  const lastOf = k => sortedActs().filter(a => a.kind === k).slice(-1)[0];
  const plan = KINDS.map(k => { const l = lastOf(k); return { k, l, start: l && l.start ? shiftLocal(l.start, periodDays(k)) : '' }; });
  const preview = (k, st) => { const c = crossFor(k, st); return c ? `跨服分組 ${c}` : `<span style="color:var(--err)">跨服分組表沒有 ${(st || '').slice(0, 10) || '這天'}，建立後要手動填或到設定頁補</span>`; };
  const tplOpts = k => sortedActs().filter(a => a.kind === k).reverse().map(a => `<option value="${a.uid}">${esc(actId(a) || '（無 ID）')} ${esc(shortDate(a.start))}–${esc(shortDate(a.end))} · ${a.funcs.length} 筆</option>`).join('');
  const rows = plan.map(p => `<tr><td><label><input type="checkbox" data-pk="${p.k}" checked> <span class="chip ${KIND_CLS[p.k]}">${p.k}活動</span></label></td>
    <td><input type="datetime-local" step="60" data-ps="${p.k}" value="${esc(p.start)}"></td>
    <td><select data-pt="${p.k}"><option value="">不複製，只放骨架</option>${tplOpts(p.k)}</select></td>
    <td class="hint" data-pv="${p.k}">${p.start ? preview(p.k, p.start) : ''}</td></tr>`).join('');
  openDlg('新增一期', `<p class="hint">和試算表按「+」一樣：一般／直播從上一期開始日 +3 天，抽卡 +7 天。結束日、活動 ID、跨服分組自動。「複製內容自」選一期，那期的內容會整份複製進來；不選就只放骨架，選好主遊戲後配套自動加入。</p>
    <div class="tablewrap"><table class="help"><thead><tr><th>建立</th><th>開始</th><th>複製內容自</th><th>自動帶入</th></tr></thead><tbody>${rows}</tbody></table></div>`,
    `<button type="button" class="btn" data-close>取消</button><button type="button" class="btn primary" id="periodOk">建立</button>`);
  dlg.querySelectorAll('[data-ps]').forEach(inp => inp.addEventListener('input', () => { const pv = dlg.querySelector(`[data-pv="${inp.dataset.ps}"]`); if (pv) pv.innerHTML = inp.value ? preview(inp.dataset.ps, inp.value) : ''; }));
  $('#periodOk').onclick = () => {
    const made = [];
    KINDS.forEach(k => {
      const cb = dlg.querySelector(`[data-pk="${k}"]`), inp = dlg.querySelector(`[data-ps="${k}"]`), tp = dlg.querySelector(`[data-pt="${k}"]`);
      if (!cb.checked || !inp.value) return;
      const src = tp && tp.value ? actBy(Number(tp.value)) : null;
      const a = scaffold(k, src); a.start = inp.value; a.end = defaultEnd(k, a.start);
      if (!crossGroupsFor(k, a.start)) { const l = lastOf(k); a.crossAuto = false; a.cross = l ? actCross(l) : ''; }
      state.acts.push(a); made.push(a);
    });
    dlg.close();
    if (made.length) { sel = made[0].uid; view = 'edit'; }
    commit();
  };
}
function addBlankAct() {
  const last = sortedActs().slice(-1)[0];
  const a = newAct('一般');
  if (last && last.end) {
    a.start = shiftLocal(last.end, 1, 0, 0); a.end = defaultEnd(a.kind, a.start);
    if (!crossGroupsFor(a.kind, a.start)) { a.crossAuto = false; a.cross = actCross(last); }
  }
  state.acts.push(a); sel = a.uid; view = 'edit'; commit();
}
