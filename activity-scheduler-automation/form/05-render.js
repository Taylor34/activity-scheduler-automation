// ---------- 畫面 ----------
function render() {
  renderIssues(); renderRail();
  if (view === 'overview') renderOverview(); else if (view === 'settings') renderSettings(); else if (view === 'history') renderHistory(); else if (view === 'dispatch') renderDispatch(); else renderEditor();
  document.querySelectorAll('#viewSeg button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === view)));
  const ub = document.querySelector('[data-menu="user"]'); if (ub) { ub.hidden = !remote.on; ub.textContent = `改名字（目前：${remote.user || '未設定'}）`; }
}
function issueLevel(actUid) { let lv = ''; issues.forEach(i => { if (i.act === actUid) { if (i.level === 'error') lv = 'error'; else if (!lv) lv = 'warn'; } }); return lv; }
function renderIssues() {
  const box = $('#issues');
  const errs = issues.filter(i => i.level === 'error').length, warns = issues.length - errs;
  if (!issues.length) { box.className = 'issues ok'; box.innerHTML = `<span class="pill ok">✔ 沒有問題</span><span class="hint">${state.acts.length} 個活動、${state.acts.reduce((s, a) => s + a.funcs.length, 0)} 筆內容，可以匯出。</span>`; return; }
  box.className = 'issues';
  let h = '';
  if (errs) h += `<span class="pill err">✖ ${errs} 個錯誤</span>`;
  if (warns) h += `<span class="pill warn">⚠ ${warns} 個提醒</span>`;
  h += `<span class="hint">${errs ? '有錯誤時不能匯出。' : '提醒不擋匯出，但請看一下。'}</span>`;
  h += `<button type="button" class="toggle" id="toggleIssues">${showIssues ? '收起' : '展開清單'}</button>`;
  if (showIssues) {
    h += '<ul class="issue-list">' + issues.map(i => { const a = actBy(i.act); return `<li><span class="lv ${i.level}"></span><button type="button" data-goto="${i.act}">${esc(actId(a) || '（無 ID）')}</button><span>${esc(i.msg)}</span></li>`; }).join('') + '</ul>';
  }
  box.innerHTML = h;
}
function renderRail() {
  const list = $('#list'); const acts = sortedActs();
  $('#railCount').textContent = acts.length;
  if (!acts.length) { list.innerHTML = '<li class="empty">還沒有活動。按「＋ 新增一期」開始。</li>'; return; }
  let h = '', lastP = '';
  acts.forEach(a => {
    const p = (a.start || '').slice(0, 10) || '未填日期';
    if (p !== lastP) { h += `<li class="period">${esc(p)} 起</li>`; lastP = p; }
    const lv = issueLevel(a.uid);
    h += `<li class="item" data-sel="${a.uid}" aria-current="${a.uid === sel}">
      <span class="chip ${KIND_CLS[a.kind]}">${a.kind}</span>
      <span><span class="id">${esc(actId(a) || '—')}</span><br><span class="sub">${shortDate(a.start)}–${shortDate(a.end)} · ${a.funcs.length} 筆內容</span></span>
      <span class="dot ${lv}"></span></li>`;
  });
  list.innerHTML = h;
}
function typeOptions(cur, blockMain) {
  // blockMain：這個活動別列已經有主遊戲了，主遊戲那幾個選項變灰（一個活動只能一個）
  let h = `<option value="0"${cur ? '' : ' selected'}>選擇活動類型…</option>`;
  GROUPS.forEach(g => {
    const ts = DATA.types.filter(t => t.group === g); if (!ts.length) return;
    h += `<optgroup label="${esc(g)}">` + ts.map(t => `<option value="${t.id}"${t.id === cur ? ' selected' : ''}${blockMain && isMainGame(t.id) && t.id !== cur ? ' disabled title="一個活動只能有一個主遊戲"' : ''}>${esc(typeLabel(t.id))}</option>`).join('') + '</optgroup>';
  });
  if (cur && !TYPE_BY[cur]) h += `<option value="${cur}" selected>⚠ ${cur}（不在 gateway 字典）</option>`;
  return h;
}
function funcCell(a, f) {
  if (!f.type) return '<span class="hint">先選活動類型</span>';
  const t = TYPE_BY[f.type]; const mode = t ? t.mode : 'free';
  if (mode === 'zero') return `<span class="lock">0 <small>伺服器不讀此欄</small></span>`;
  if (mode === 'free') return `<input type="number" class="func${Number(f.func) ? '' : ' bad'}" data-field="func" value="${esc(f.func || '')}" placeholder="功能ID"> <span class="hint">${esc(t && t.hint || '無對照表')}</span>`;
  const list = funcList(f.type); const cur = Number(f.func) || 0; const ok = inList(f.type, cur);
  let h = `<select class="func${ok ? '' : ' bad'}" data-field="func">`;
  h += `<option value="0"${cur ? '' : ' selected'}>${mode === 'must' ? '必選：' : ''}選擇功能ID…（${list.length} 筆）</option>`;
  if (cur && !ok) h += `<option value="${cur}" selected>⚠ ${cur}（不在 ${esc(t.table)}）</option>`;
  h += list.map(o => { const n = noteOf(f.type, o.id); return `<option value="${o.id}"${o.id === cur ? ' selected' : ''}>${o.id}${o.label ? ' · ' + esc(o.label) : ''}${n ? ' · ' + esc(n) : ''}${o.u ? ' ✓現行' : ''}</option>`; }).join('');
  h += '</select>';
  return h;
}
function groupCell(a, f) {
  if (!f.type) return '';
  const g = groupOf(a, f);
  const name = g === 41001 ? '限時招募' : g === 42001 ? '直播活動' : '';
  let h = `<span class="groupv">${g ? `<b class="mono">${g}</b> ${name}` : '<span class="hint">無</span>'}</span>`;
  if (f.groupOverride != null) h += ` <span class="manual">手動</span> <button type="button" class="btn sm" data-act-btn="groupAuto">改回自動</button>`;
  return h;
}
function noteCell(f) {
  if (!f.type) return '';
  return `<input class="note" data-field="note" value="${esc(noteOf(f.type, f.func))}" placeholder="備註" title="跟著這個功能ID 走，所有活動的下拉都會看到">`;
}
function bundleBar(a) {
  const items = [];
  a.funcs.forEach(f => {
    bundlesFor(f.type, f.func).forEach((set, si) => {
      const missing = set.rows.filter(r => !a.funcs.some(x => x.type === r.type && Number(x.func) === r.func));
      const label = `${typeZh(f.type)}${funcMode(f.type) === 'list' ? ' ' + (f.func || '') : ''} → ${set.name}（${set.rows.length} 筆）`;
      items.push(missing.length
        ? `<button type="button" class="btn sm" data-act-btn="bundle" data-row="${f.uid}" data-set="${si}" title="加入：${esc(set.rows.map(r => typeZh(r.type) + ' ' + r.func).join('、'))}">＋ ${esc(label)}</button>`
        : `<span class="btn sm done">✓ ${esc(label)} 已加入</span>`);
    });
  });
  if (!items.length) return '';
  const when = settings().edited ? '最後修改 ' + esc(settings().edited) : '';
  return `<div class="bundles"><span class="lbl">配套</span>${items.join('')}<span class="hint">選主活動時自動加入，換主活動會跟著換。矩陣在「設定」頁${when ? '（' + when + '）' : ''}。<button type="button" class="toggle" data-act-btn="bundleTable">去設定頁</button></span></div>`;
}
function awardCell(f) {
  if (!f.type) return '';
  const l = DATA.awards[f.type] || [];
  if (!l.length) return `<span class="lock">${f.award || 0} <small>${f.award ? '此類型無獎勵群組表' : '此類型無獎勵群組'}</small></span>`;
  let h = `<select class="award" data-field="award"><option value="0"${f.award ? '' : ' selected'}>無（0）</option>`;
  if (f.award && !l.some(x => x.id === f.award)) h += `<option value="${f.award}" selected>⚠ ${f.award}（不屬於此類型）</option>`;
  h += l.map(x => `<option value="${x.id}"${x.id === f.award ? ' selected' : ''}>${x.id}${x.note ? ' · ' + esc(x.note) : ''}</option>`).join('') + '</select>';
  return h;
}
function rankCell(f) {
  if (!f.type) return '';
  const r = rankOf(f);
  let h = r.length ? r.map(x => `<span class="r">${esc(rankName(x[0]))} <b>≤${x[1]}</b></span>`).join('') : '<span class="hint">無榜單</span>';
  if (f.rankOverride) h += ` <span class="manual">手動</span> <button type="button" class="btn sm" data-act-btn="rankAuto">改回自動</button>`;
  return h;
}
function renderEditor() {
  const panel = $('#panel');
  const a = actBy(sel) || sortedActs()[0];
  if (!a) { panel.innerHTML = '<div class="empty">左邊還沒有活動。按「＋ 新增一期」開始。</div>'; return; }
  sel = a.uid;
  const cs = crossSummary(actCross(a));
  let crossHint, crossBad = false;
  if (a.crossAuto) {
    if (crossGroupsFor(a.kind, a.start)) crossHint = `${cs.groups} 組 · 共 ${cs.servers} 台 · 依開始日查「設定 › 跨服分組表」`;
    else { crossHint = `開始日 ${(a.start || '').slice(0, 10) || '（未填）'} 在分組表沒有${a.kind === '抽卡' ? '抽卡' : '一般'}資料（表到 ${sgLast() || '—'}）。到「設定」頁補這一天，或改手動填`; crossBad = true; }
  } else {
    crossHint = cs ? `${cs.groups} 組 · 共 ${cs.servers} 台${cs.dup.length ? ' · 重複：' + cs.dup.join('、') : ''} · 每組用逗號隔開，連號用 -` : '格式不對。例：1-33, 34-36, 37';
    crossBad = !cs || cs.dup.length > 0;
  }
  // 這個活動的問題對到哪幾列、哪幾格：錯誤標紅、提醒標黃
  const lvRow = {}, lvField = {};
  issues.forEach(i => { if (i.act !== a.uid) return; const bump = (m, k) => { m[k] = i.level === 'error' ? 'error' : (m[k] || 'warn'); }; if (i.func) bump(lvRow, i.func); else if (i.field) bump(lvField, i.field); });
  const fcls = k => lvField[k] === 'error' ? ' bad' : lvField[k] === 'warn' ? ' warnf' : '';
  const rows = a.funcs.map((f, i) => `
    <tr data-func="${f.uid}" class="${lvRow[f.uid] === 'error' ? 'row-err' : lvRow[f.uid] === 'warn' ? 'row-warn' : ''}">
      <td class="num">${i + 1}</td>
      <td><select class="type" data-field="type">${typeOptions(f.type, a.funcs.some(x => x !== f && isMainGame(x.type)))}</select></td>
      <td>${funcCell(a, f)}</td>
      <td>${awardCell(f)}</td>
      <td class="rank">${rankCell(f)}</td>
      <td>${groupCell(a, f)}</td>
      <td>${noteCell(f)}</td>
      <td class="rowtools"><button type="button" class="btn icon" data-act-btn="adv" title="時間偏移" aria-expanded="${!!f.adv}">⚙</button><button type="button" class="btn icon" data-act-btn="delFunc" title="刪除這列">✕</button></td>
    </tr>
    <tr class="adv" data-func="${f.uid}"${f.adv ? '' : ' hidden'}><td></td><td colspan="7"><div class="offs">
      <span>act_param 時間偏移（秒，相對活動起迄）</span>
      <label>入口顯示 +<input type="number" data-field="off0" value="${f.off[0]}"></label>
      <label>功能開始 +<input type="number" data-field="off1" value="${f.off[1]}"></label>
      <label>功能結束 +<input type="number" data-field="off2" value="${f.off[2]}"></label>
      <label>入口結束 +<input type="number" data-field="off3" value="${f.off[3]}"></label>
      <span class="hint">act_banner 固定 ["0","0","0","0"]</span>
    </div></td></tr>`).join('');
  panel.innerHTML = `
  <div class="act-card" data-act="${a.uid}">
    <div class="act-head">
      <div class="field kind-seg"><span>類別</span><div class="seg">${KINDS.map(k => `<button type="button" class="${KIND_CLS[k]}" data-kind="${k}" aria-pressed="${k === a.kind}">${k}活動</button>`).join('')}</div></div>
      <label class="field"><span>開始</span><input type="datetime-local" step="60" data-field="start" class="${fcls('time')}" value="${esc(a.start)}"></label>
      <label class="field"><span>結束</span><input type="datetime-local" step="60" data-field="end" class="${fcls('time')}" value="${esc(a.end)}"></label>
      <div class="field"><span>活動 ID ${a.idAuto ? '<span class="tag auto">自動</span>' : '<span class="tag need">手動</span>'}</span>
        <div class="row"><input class="mono${fcls('id')}" data-field="id" value="${esc(actId(a))}" ${a.idAuto ? 'disabled' : ''} maxlength="11" size="13"><button type="button" class="btn sm" data-act-btn="idAuto">${a.idAuto ? '改手動' : '改自動'}</button></div></div>
      <div class="act-tools">
        <button type="button" class="btn" data-act-btn="dup" title="複製這個活動，日期往後推一期（一般／直播 3 天，抽卡 7 天）">複製到下一期</button>
        <button type="button" class="btn danger" data-act-btn="delAct">刪除活動</button>
      </div>
    </div>
    <div class="act-row2">
      <div class="field grow"><span>跨服分組 cross_server ${a.crossAuto ? '<span class="tag auto">自動</span>' : '<span class="tag need">手動</span>'}</span>
        <div class="row"><input data-field="cross" class="${fcls('cross')}" value="${esc(actCross(a))}" ${a.crossAuto ? 'disabled' : ''} placeholder="1-33, 34-36, 37-39, 40"><button type="button" class="btn sm" data-act-btn="crossAuto">${a.crossAuto ? '改手動' : '改自動'}</button></div>
        <span class="hint${crossBad ? ' bad' : ''}" id="crossHint">${esc(crossHint)}</span></div>
      <label class="field"><span>跨服範圍 cross_scope</span><select data-field="scope">${Object.entries(DATA.scope).map(([v, l]) => `<option value="${v}"${Number(v) === a.scope ? ' selected' : ''}>${v} ${esc(l)}</option>`).join('')}</select></label>
      <div class="field grow"><span>備註 remark ${a.remarkAuto ? '<span class="tag auto">自動</span>' : '<span class="tag need">手動</span>'}</span>
        <div class="row"><input data-field="remark" value="${esc(actRemark(a))}" ${a.remarkAuto ? 'disabled' : ''}><button type="button" class="btn sm" data-act-btn="remarkAuto">${a.remarkAuto ? '改手動' : '改自動'}</button></div></div>
    </div>
    <div class="tablewrap"><table class="funcs">
      <colgroup><col class="c-num"><col class="c-type"><col class="c-func"><col class="c-award"><col class="c-rank"><col class="c-group"><col class="c-note"><col class="c-tools"></colgroup>
      <thead><tr><th>#</th><th>活動類型 type</th><th>功能ID func_id</th><th>獎勵群組 award_group</th><th title="由獎勵群組推出">排名類型 rank_type</th><th title="依類別與 type 自動">活動分組</th><th>功能ID 備註</th><th></th></tr></thead>
      <tbody>${rows || `<tr class="${lvField.funcs === 'error' ? 'row-err' : ''}"><td colspan="8" class="empty">還沒有內容。按下面「＋ 新增內容」。</td></tr>`}</tbody>
    </table></div>
    <div class="func-foot">
      <button type="button" class="btn" data-act-btn="addFunc">＋ 新增內容</button>
      <span class="hint">同一活動所有內容共用上面的跨服分組；status、long、reward_at 固定 0。</span>
    </div>
    ${bundleBar(a)}
  </div>`;
}
// 總覽的甘特圖：橫軸一天一格，三種類別各一條，重疊的往下疊
let ovMode = 'list';
let ganttDayW = 0;      // 一天幾 px；0 = 自動塞滿面板寬度
let ganttFitW = 32;     // 最近一次算出來的「塞滿」寬度，給 ＋／－ 當起點
let ganttSel = null;    // 甘特圖上點開的活動 uid
function ganttZoom(dir) {
  if (dir === 'fit') { ganttDayW = 0; return; }
  const cur = ganttDayW || ganttFitW;
  ganttDayW = Math.max(12, Math.min(120, Math.round(cur * (dir === 'in' ? 1.25 : 0.8))));
}
// 活動內容的小標籤（總覽列表和甘特圖展開都用這個）
function funcChips(a) {
  // 一筆內容一個標籤：類型名、功能ID、獎勵群組、活動分組，欄位名都寫出來
  const part = (lbl, v) => `<small>${lbl}</small><span class="mono">${esc(String(v))}</span>`;
  return `<div class="chips">${a.funcs.map(f => `<span class="chip t" title="${esc(typeLabel(f.type))}"><b>${esc(typeZh(f.type) || '?')}</b>${funcMode(f.type) === 'zero' ? '' : part('功能ID', f.func || 0)}${f.award ? part('獎勵群組', f.award) : ''}${groupOf(a, f) ? part('活動分組', groupOf(a, f)) : ''}</span>`).join('')}</div>`;
}
function ganttDetail(a) {
  const lv = issueLevel(a.uid);
  return `<div class="g-detail">
    <div class="g-detail-head"><span class="chip ${KIND_CLS[a.kind]}">${a.kind}</span><b class="mono">${esc(actId(a) || '（無 ID）')}</b>
      <span class="mono">${esc(fmtDT(a.start))} ～ ${esc(fmtDT(a.end))}</span><span>跨服分組 <span class="mono">${esc(actCross(a) || '—')}</span></span>
      <span>${a.funcs.length} 筆內容</span>${lv ? `<span class="dot ${lv}" style="display:inline-block"></span>` : ''}
      <span class="g-detail-tools"><button type="button" class="btn sm" data-edit="${a.uid}">編輯</button><button type="button" class="btn sm" data-gsel="${a.uid}">收合</button></span></div>
    ${a.funcs.length ? funcChips(a) : '<span class="hint">還沒有內容</span>'}</div>`;
}
function ganttHtml(acts) {
  const dated = acts.filter(a => a.start && a.end && toUnix(a.end) >= toUnix(a.start));
  if (!dated.length) return '<div class="empty">還沒有填了日期的活動</div>';
  const dayIdx = s => Math.floor((toUnix(s) + 8 * 3600) / 86400);
  const minD = Math.min(...dated.map(a => dayIdx(a.start))), maxD = Math.max(...dated.map(a => dayIdx(a.end)));
  const nDays = maxD - minD + 1;
  const NAME_W = 64;   // 左邊「一般／直播／抽卡」那一欄的寬度
  const avail = Math.max(600, ($('#panel').clientWidth || 1200) - 60 - NAME_W);
  ganttFitW = Math.max(12, Math.min(64, Math.floor(avail / nDays)));
  const dayW = ganttDayW || ganttFitW;
  const todayD = Math.floor((Date.now() / 1000 + 8 * 3600) / 86400);
  const dateOf = i => new Date((minD + i) * 86400000);
  const lanes = KINDS.map(k => {
    const rows = [];   // 每一列放不重疊的活動
    dated.filter(a => a.kind === k).sort((x, y) => dayIdx(x.start) - dayIdx(y.start)).forEach(a => {
      const s = dayIdx(a.start), e = dayIdx(a.end);
      let r = rows.find(row => row.every(b => e < dayIdx(b.start) || s > dayIdx(b.end)));
      if (!r) { r = []; rows.push(r); }
      r.push(a);
    });
    return { k, rows };
  });
  let head = `<div class="g-days"><div class="g-name" style="width:${NAME_W}px"></div>`;
  for (let i = 0; i < nDays; i++) {
    const d = dateOf(i); const wd = d.getUTCDay(); const isToday = minD + i === todayD;
    head += `<div class="g-day${wd === 0 || wd === 6 ? ' wknd' : ''}${isToday ? ' today' : ''}" style="width:${dayW}px" title="${d.toISOString().slice(0, 10)}">${d.getUTCDate() === 1 || i === 0 ? `<b>${d.getUTCMonth() + 1}/</b>` : ''}${d.getUTCDate()}</div>`;
  }
  head += '</div>';
  // 今天：一整格半透明黃色，放在每條 lane 裡（不會蓋到上面的日期列），蓋在活動條上面但不擋點擊
  const today = (todayD >= minD && todayD <= maxD) ? `<div class="g-today" style="left:${(todayD - minD) * dayW}px;width:${dayW}px"></div>` : '';
  let body = '';
  lanes.forEach(({ k, rows }) => {
    if (!rows.length) return;
    body += `<div class="g-lane"><div class="g-name" style="width:${NAME_W}px"><span class="chip ${KIND_CLS[k]}">${k}</span></div><div class="g-lane-rows" style="width:${nDays * dayW}px">`;
    rows.forEach(row => {
      body += '<div class="g-row">';
      row.forEach(a => {
        const s = dayIdx(a.start), e = dayIdx(a.end);
        const main = a.funcs.find(f => f.type && ![2001, 3001, 4001, 5001].includes(f.type)) || a.funcs[0];
        const tz = main ? typeZh(main.type) || '' : '';
        const label = `${shortDate(a.start)} ${tz}`;   // 條子很短，只放「月/日 主活動」，完整 ID 在滑鼠提示裡
        const lv = issueLevel(a.uid);
        body += `<button type="button" class="g-bar ${KIND_CLS[a.kind]}${lv ? ' ' + lv : ''}${ganttSel === a.uid ? ' sel' : ''}" style="left:${(s - minD) * dayW}px;width:${(e - s + 1) * dayW - 3}px" data-gsel="${a.uid}" title="${esc(actId(a) || '（無 ID）')} ${esc(tz)}\n${esc(fmtDT(a.start))} ～ ${esc(fmtDT(a.end))}\n${a.funcs.length} 筆內容">${esc(label)}</button>`;
      });
      body += '</div>';
    });
    body += `${today}</div></div>`;   // 今天放最後，蓋在活動條上面
  });
  const selAct = ganttSel != null ? dated.find(a => a.uid === ganttSel) : null;
  return `<div class="gantt"><div class="g-scroll" title="按住拖曳可以移動"><div class="g-inner" style="width:${NAME_W + nDays * dayW}px">${head}${body}</div></div>${selAct ? ganttDetail(selAct) : ''}</div>`;
}
function renderOverview() {
  const panel = $('#panel'); const acts = sortedActs();
  const nf = acts.reduce((s, a) => s + a.funcs.length, 0);
  const byKind = KINDS.map(k => `${k} <b>${acts.filter(a => a.kind === k).length}</b>`).join('　');
  const seg = `<div class="seg" style="margin-left:auto"><button type="button" data-ov="list" aria-pressed="${ovMode === 'list'}">列表</button><button type="button" data-ov="gantt" aria-pressed="${ovMode === 'gantt'}">甘特圖</button></div>`;
  if (ovMode === 'gantt') {
    const zoom = `<div class="seg g-zoom"><button type="button" data-gz="out" title="縮小">－</button><button type="button" data-gz="fit" title="塞滿寬度" aria-pressed="${!ganttDayW}">塞滿</button><button type="button" data-gz="in" title="放大">＋</button></div>`;
    panel.innerHTML = `<div class="ov"><div class="ov-head"><h2 style="font-size:15px">總覽</h2><span class="stat">活動 <b>${acts.length}</b>（${byKind}）</span><span class="stat">內容 <b>${nf}</b> 筆</span>${seg}${zoom}</div>${ganttHtml(acts)}</div>`;
    return;
  }
  const rows = acts.map(a => {
    const lv = issueLevel(a.uid);
    return `<tr>
      <td class="mono">${esc(actId(a) || '—')}</td>
      <td><span class="chip ${KIND_CLS[a.kind]}">${a.kind}</span></td>
      <td class="mono">${esc(fmtDT(a.start))}</td><td class="mono">${esc(fmtDT(a.end))}</td>
      <td class="mono">${esc(actCross(a) || '—')}</td>
      <td>${funcChips(a)}</td>
      <td style="white-space:nowrap"><span class="dot ${lv}" style="display:inline-block;margin-right:8px"></span><button type="button" class="btn sm" data-edit="${a.uid}">編輯</button></td>
    </tr>`;
  }).join('');
  panel.innerHTML = `<div class="ov">
    <div class="ov-head"><h2 style="font-size:15px">總覽</h2><span class="stat">活動 <b>${acts.length}</b>（${byKind}）</span><span class="stat">內容 <b>${nf}</b> 筆</span><span class="hint">按右邊「編輯」進編輯頁</span>${seg}</div>
    <div class="tablewrap"><table class="ovt"><thead><tr><th>活動 ID</th><th>類別</th><th>開始</th><th>結束</th><th>跨服分組</th><th>內容（類型 功能ID）</th><th></th></tr></thead>
    <tbody>${rows || '<tr><td colspan="7" class="empty">沒有活動</td></tr>'}</tbody></table></div></div>`;
}
