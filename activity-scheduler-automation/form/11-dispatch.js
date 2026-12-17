// ---------- 送到後台（表單 → n8n → 遊戲後台匯入／上線／驗證）----------
// 網頁不直接打 n8n：一律送給 activity-form-server 的 /api/dispatch，由它轉給 n8n。
// 後台網址與帳密都放在 n8n，這邊只看得到環境的代號和名字。
const dispatch = { targets: [], targetsErr: '還沒載入', target: '', jobs: [], loaded: false, loading: false, sending: false, timer: null, open: '', tried: false };
const JOB_ZH = { queued: '排隊中', running: '進行中', done: '完成', failed: '失敗' };
const ACT_STATE_ZH = { imported: '已匯入', skipped: '已存在，跳過', online: '已上線', verified: '驗證過', failed: '失敗', ready: '可以匯入' };
const curTarget = () => dispatch.targets.find(t => t.code === dispatch.target) || null;
// 跑到哪一步 → 進度幾 %。n8n 每做完一段就回報一次，拿最後一段換算。
const STAGE_PCT = { dispatch: 8, login: 20, check: 40, import: 65, online: 85, verify: 92, restore: 96, done: 100, flow: 100 };
const STAGE_ZH = { dispatch: '送給 n8n', login: '登入後台', check: '回查有沒有重複', import: '匯入', online: '上線', verify: '驗證', restore: '還原時間', done: '完成', flow: '中斷' };
function jobProgress(j) {
  if (j.status === 'done' || j.status === 'failed') return { pct: 100, now: j.status === 'done' ? '完成' : '中斷' };
  const evs = (j.result || {}).events || [];
  const last = evs.length ? evs[evs.length - 1] : null;
  const st = last ? last.stage : 'dispatch';
  const pct = (last && typeof last.pct === 'number') ? last.pct : (STAGE_PCT[st] || 8);
  // 匯入中的事件訊息本身就寫著「匯入中 12/30 筆」，直接拿來當狀態文字比階段名有用
  const now = (last && /\d+\/\d+/.test(last.msg || '')) ? last.msg : (STAGE_ZH[st] || st);
  return { pct, now };
}
const jobBusy = j => j.status === 'queued' || j.status === 'running';

async function loadTargets() {
  try {
    const r = await fetch('/api/targets', { cache: 'no-store' });
    if (!r.ok) throw new Error(r.status);
    const j = await r.json();
    dispatch.targets = j.targets || [];
    dispatch.targetsErr = j.error || (dispatch.targets.length ? '' : 'n8n 沒有給任何後台');
  } catch (e) {
    dispatch.targets = []; dispatch.targetsErr = '這個網頁沒有連到表單後台，不能送（單機模式）';
  }
  if (dispatch.targets.length && !curTarget()) dispatch.target = (dispatch.targets.find(t => !t.is_prod) || dispatch.targets[0]).code;
  dispatch.tried = true;
}

async function cancelJob(id) {
  try {
    const r = await fetch(`/api/job/${encodeURIComponent(id)}/cancel`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ by: remote.user || '匿名' }),
    });
    const j = await r.json().catch(() => ({}));
    toast(r.ok ? '已中斷，可以重新送了' : ('中斷失敗：' + (j.error || r.status)));
  } catch (e) { toast('中斷失敗：' + e.message); }
  loadJobs(true);
}

// 多久沒有回報了（分鐘）。n8n 掛掉、或回寫打不到這台時，就會一路往上加
function staleMin(j) {
  const t = (j.updated_at || '').replace(' ', 'T');
  if (!t) return 0;
  const ms = Date.now() - (Date.parse(t + '+08:00') || Date.now());
  return Math.floor(ms / 60000);
}

async function loadJobs(quiet) {
  if (dispatch.loading) return;
  dispatch.loading = true;
  try {
    const r = await fetch('/api/jobs?limit=50', { cache: 'no-store' });
    if (!r.ok) throw new Error(r.status);
    dispatch.jobs = (await r.json()).jobs || [];
  } catch (e) { if (!quiet) toast('抓不到送出記錄：' + e.message); dispatch.jobs = []; }
  dispatch.loaded = true; dispatch.loading = false;
  syncDispatchBox();
  if (view === 'dispatch') renderDispatch(true);
  pollJobs();
}
// 有 job 還在跑就 3 秒問一次；沒有的話只有停在這一頁才慢慢問
function pollJobs() {
  clearTimeout(dispatch.timer);
  const busy = dispatch.jobs.some(j => j.status === 'queued' || j.status === 'running');
  if (!busy && view !== 'dispatch') return;
  dispatch.timer = setTimeout(() => loadJobs(true), busy ? 3000 : 15000);
}

async function sendToBackend(acts, options, msgEl) {
  if (dispatch.sending) return;
  dispatch.sending = true;
  const btn = $('#dpSend', dlg); if (btn) btn.disabled = true;
  const say = t => { if (msgEl) msgEl.textContent = t; };
  say('送出中…');
  try {
    // 一次送全部，後端會自己切批餵給 n8n（每批一次執行），網頁關掉也會繼續跑完
    const r = await fetch('/api/dispatch', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target: dispatch.target, acts, options, by: remote.user || '匿名' }),
    });
    const j = await r.json().catch(() => ({}));
    if (r.status === 409) { say(j.error || '還有一筆在跑，等它跑完再送'); dispatch.sending = false; loadJobs(true); return; }
    if (!r.ok) { say('送不出去：' + (j.error || r.status)); dispatch.sending = false; if (btn) btn.disabled = false; return; }
    dlg.close();
    toast(`已送出 ${acts.length} 筆到「${(curTarget() || {}).name || dispatch.target}」，會分批跑，可以關掉這頁`);
    view = 'dispatch'; dispatch.open = j.job_id || ''; render(); loadJobs(true);
  } catch (e) { say('送不出去：' + e.message); if (btn) btn.disabled = false; }
  dispatch.sending = false;
}

// ---- 匯出對話框裡的「送到後台」區塊 ----
function dispatchBoxHtml() {
  if (!dispatch.targets.length) return `<div class="dp-send off"><b>送到後台</b><span class="hint">${esc(dispatch.tried ? (dispatch.targetsErr || '不能用') : '正在問後台有哪些環境…')}</span><button type="button" class="btn sm" id="dpRetry">重試</button></div>`;
  const opts = dispatch.targets.map(t => `<option value="${esc(t.code)}"${t.code === dispatch.target ? ' selected' : ''}>${esc(t.name)}${t.is_prod ? ' ⚠' : ''}</option>`).join('');
  const t = curTarget() || {};
  return `<div class="dp-send">
    <b>送到後台</b>
    <label class="dp-f"><span>環境</span><select id="dpTarget">${opts}</select></label>
    <label class="dp-f" title="只做登入和回查，確認 n8n 連得到這個後台，不會寫入任何東西"><input type="checkbox" id="dpDry"> 只測連線</label>
    <label class="dp-f"><input type="checkbox" id="dpOnline" checked> 匯入後直接上線</label>
    <label class="dp-f" id="dpVerifyWrap"><input type="checkbox" id="dpVerify"${t.allow_verify ? ' checked' : ' disabled'}> 上線後驗證</label>
    <span class="hint" id="dpHint"></span>
    <span class="dp-busy" id="dpBusy" hidden></span>
  </div>`;
}
function dispatchHintText() {
  const t = curTarget() || {};
  if (t.is_prod) return '正式機：只做「回查 → 匯入 → 上線」，不會為了驗證去動活動時間。';
  return t.allow_verify
    ? '驗證＝把活動時間暫時調到現在讓 logic 生效，用 protobuftester 試跑，跑完把時間改回原本的排程。只有本地／測試機能做。'
    : '這個環境不能做調時間驗證。';
}
// 對話框開著時，有 job 在跑就把送出鈕鎖起來（loadJobs 回來後也會再叫一次）
function syncDispatchBox() {
  const btn = $('#dpSend', dlg); if (!btn || !dlg.open) return;
  const busy = dispatch.jobs.find(j => jobBusy(j) && j.target === dispatch.target);
  const note = $('#dpBusy', dlg);
  btn.disabled = !!busy || dispatch.sending;
  if (note) {
    note.hidden = !busy;
    if (busy) note.innerHTML = `「${esc(busy.target_name || busy.target)}」還有一筆在跑（${esc(busy.created_by)} 於 ${esc((busy.created_at || '').slice(5, 16))} 送出，${esc(jobProgress(busy).now)}）。等它跑完再送。`;
  }
}

function bindDispatchBox(acts, msgEl) {
  const retry = $('#dpRetry', dlg);
  if (retry) { retry.onclick = () => { retry.disabled = true; loadTargets().then(() => { dlg.close(); openExport(); }); }; return; }
  const selEl = $('#dpTarget', dlg); if (!selEl) return;
  const dry = $('#dpDry', dlg);
  const sync = () => {
    dispatch.target = selEl.value;
    const t = curTarget() || {}; const v = $('#dpVerify', dlg); const on = $('#dpOnline', dlg);
    v.disabled = !t.allow_verify || dry.checked; if (v.disabled) v.checked = false;
    on.disabled = dry.checked;                       // 只測連線就什麼都不寫
    $('#dpSend', dlg).textContent = dry.checked ? '測連線' : '送到後台';
    $('#dpHint', dlg).textContent = dry.checked
      ? '只做登入和回查，確認 n8n 連得到這個後台、帳密也對，不會匯入也不會改任何東西。接新環境時先跑這個。'
      : dispatchHintText();
  };
  selEl.addEventListener('change', () => { sync(); syncDispatchBox(); });
  dry.addEventListener('change', sync); sync();
  loadJobs(true);          // 問一下現在有沒有人在送
  $('#dpSend', dlg).onclick = () => sendToBackend(acts, {
    online: !dry.checked && $('#dpOnline', dlg).checked,
    verify: !dry.checked && $('#dpVerify', dlg).checked,
    dry_run: dry.checked,
  }, msgEl);
}

// ---- 「送出」頁 ----
// 整批都沒成功才叫「失敗」；有成功的、只是其中幾筆要人處理，講「要處理」比較不會誤讀
function jobPill(j) {
  const s = j.status;
  if (s !== 'failed') return `<span class="pill ${s === 'done' ? 'ok' : 'run'}">${JOB_ZH[s] || esc(s)}</span>`;
  const good = ((j.result || {}).acts || []).filter(a => a.state && a.state !== 'failed').length;
  return `<span class="pill bad">${good ? '要處理' : '失敗'}</span>`;
}
function actStateCls(s) { return s === 'failed' ? 'bad' : s === 'skipped' ? 'skip' : 'ok'; }
function notRestored(j) { return ((j.result || {}).acts || []).filter(a => a.verify && a.verify.time_restored === false); }

function jobDetailHtml(j) {
  const res = j.result || {}; const acts = res.acts || []; const evs = res.events || [];
  const rows = acts.map(a => {
    const v = a.verify || null;
    const vtxt = !v ? '—' : (v.ok ? `✔ ${esc((v.checked || []).join('、') || '通過')}` : `✘ ${esc(v.error || '沒過')}`);
    return `<tr><td class="mono">${esc(a._id)}</td><td><span class="tag ${actStateCls(a.state)}">${ACT_STATE_ZH[a.state] || esc(a.state || '?')}</span></td>
      <td>${esc(a.msg || '')}${a.warn ? `<br><span class="dp-warntext">⚠ ${esc(a.warn)}</span>` : ''}</td>
      <td>${vtxt}${v && v.time_restored === false ? ' <b class="bad">時間沒改回去</b>' : ''}</td></tr>`;
  }).join('');
  const ev = evs.map(e => `<li><span class="mono">${esc((e.at || '').slice(5, 16))}</span> ${e.ok === false ? '✘' : '✔'} ${esc(e.stage || '')}：${esc(e.msg || '')}</li>`).join('');
  return `<tr class="dp-detail"><td colspan="6"><div class="dp-detail-in">
    <div class="tablewrap"><table class="ovt"><thead><tr><th>活動 ID</th><th>結果</th><th>說明</th><th>驗證</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="4" class="empty">n8n 還沒回報每一筆的結果</td></tr>'}</tbody></table></div>
    <ol class="dp-ev">${ev || '<li class="empty">還沒有進度</li>'}</ol></div></td></tr>`;
}

function renderDispatch(fromLoad) {
  const panel = $('#panel');
  if (!dispatch.loaded && !fromLoad) { panel.innerHTML = '<div class="empty">載入中…</div>'; loadJobs(); return; }
  const warn = dispatch.jobs.flatMap(j => notRestored(j).map(a => ({ j, a })));
  const rows = dispatch.jobs.map(j => {
    const res = j.result || {}; const jacts = res.acts || [];
    const parts = ['verified', 'online', 'imported', 'ready', 'skipped', 'failed']
      .map(k => { const n = jacts.filter(a => a.state === k).length; return n ? `${ACT_STATE_ZH[k]} ${n}` : ''; })
      .filter(Boolean);
    const nr = notRestored(j).length;
    if (nr) parts.push(`時間沒還原 ${nr}`);
    const brief = parts.length ? parts.join(' · ') : `${j.count} 筆`;
    const open = dispatch.open === j.id;
    return `<tr><td class="mono">${esc((j.created_at || '').slice(5, 16))}</td><td>${esc(j.created_by)}</td>
      <td>${esc(j.target_name || j.target)}</td><td class="mono">${j.count}${j.batch ? ` <span class="hint">(第 ${j.batch.i}/${j.batch.n} 批)</span>` : ''}</td>
      <td>${jobPill(j)} <span class="hint">${esc(brief)}</span>${(j.options || {}).verify ? ' <span class="tag opt">含驗證</span>' : ''}${(j.options || {}).dry_run ? ' <span class="tag opt">只測連線</span>' : ''}
        ${jobBusy(j) ? `<div class="dp-bar" title="${esc(jobProgress(j).now)}"><span style="width:${jobProgress(j).pct}%"></span></div>
          <span class="hint">${esc(jobProgress(j).now)}　${jobProgress(j).pct}%${staleMin(j) >= 1 ? `　·　已經 ${staleMin(j)} 分鐘沒有動靜${staleMin(j) >= 5 ? '，等一下會自動收掉' : ''}` : ''}</span>` : ''}</td>
      <td><button type="button" class="btn sm" data-dp="open" data-id="${esc(j.id)}">${open ? '收起' : '看細節'}</button>
        ${jobBusy(j) ? `<button type="button" class="btn sm danger" data-dp="cancel" data-id="${esc(j.id)}" title="不再等 n8n 回報。n8n 那邊停不掉，但你可以重新送">中斷</button>` : ''}</td></tr>`
      + (open ? jobDetailHtml(j) : '');
  }).join('');
  panel.innerHTML = `<div class="ov">
    <div class="ov-head"><h2 style="font-size:15px">送出記錄</h2><span class="stat">最近 <b>${dispatch.jobs.length}</b> 次</span>
      <span class="hint">在「匯出」對話框選環境按「送到後台」。這裡看 n8n 跑到哪、每一筆是匯入成功、已存在跳過、還是失敗。</span>
      <button type="button" class="btn sm" data-dp="refresh" style="margin-left:auto">重新整理</button></div>
    ${warn.length ? `<div class="dp-warn"><b>有 ${warn.length} 筆活動的時間還停在測試值，要處理</b>
      <p>驗證會把活動時間暫時調成「5 分鐘前 ~ 30 分鐘後」讓伺服器算成進行中，測完再改回原本排程。
        下面這幾筆<b>改回去那一步失敗了</b>——它們現在對玩家來說是開著的，要把時間改回排程才會恢復正常。</p>
      <ul>${warn.map(w => {
        const v = w.a.verify || {};
        return `<li><span class="mono">${esc(w.a._id)}</span>　要改回：<span class="mono">${esc(v.orig_start || '?')} ~ ${esc(v.orig_end || '?')}</span>
          ${v.restore_error ? `<br><span class="hint">失敗原因：${esc(v.restore_error)}</span>` : ''}</li>`;
      }).join('')}</ul>
      <p><b>系統會自己再試</b>：n8n 那台有掃尾排程，之後每次跑都會再還原一次，後台恢復正常就會自動改回去。
        等不了、或想馬上確認就用下面兩種方式。</p>
      <ol>
        <li>開後台的活動管理，找到上面的活動 ID，把開始／結束時間改回右邊那組值，狀態保持「上線」。</li>
        <li>或在跑 n8n 的那台機器上，立刻掃一次：
          <br><span class="mono">bash &lt;本工具目錄&gt;/verify/sweep-restore.sh</span></li>
      </ol>
      <span class="hint">時間改回去之後，掃尾會回報一聲，<b>這個紅框會自己消失</b>、狀態也從「要處理」變回「完成」。
        上面「驗證沒過」的記錄會留著——那是當時確實發生的事。</span></div>` : ''}
    <div class="tablewrap"><table class="ovt"><thead><tr><th>時間</th><th>誰</th><th>送去哪</th><th>筆數</th><th>狀態</th><th></th></tr></thead>
    <tbody>${rows || '<tr><td colspan="6" class="empty">還沒有送出記錄</td></tr>'}</tbody></table></div></div>`;
  pollJobs();
}

loadTargets();
