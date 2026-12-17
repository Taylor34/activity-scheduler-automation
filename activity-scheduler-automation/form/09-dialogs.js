// ---------- 對話框 ----------
const dlg = $('#dlg');
function openDlg(title, body, foot) {
  dlg.innerHTML = `<div class="dlg-head"><h2>${title}</h2><button type="button" class="btn sm x" data-close>關閉</button></div><div class="dlg-body">${body}</div>${foot ? `<div class="dlg-foot">${foot}</div>` : ''}`;
  dlg.showModal();
}
dlg.addEventListener('click', e => { if (e.target === dlg || e.target.closest('[data-close]')) dlg.close(); });
function ask(msg, onOk) {
  openDlg('請確認', `<p>${msg}</p>`, `<button type="button" class="btn" data-close>取消</button><button type="button" class="btn primary" id="askOk">確定</button>`);
  $('#askOk').onclick = () => { dlg.close(); onOk(); };
}
function copyText(txt, msgEl) {
  const done = ok => { msgEl.textContent = ok ? '已複製到剪貼簿' : '複製失敗，請手動全選複製'; };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(() => done(true), () => done(false));
  else { const ta = $('textarea', dlg); ta.select(); try { done(document.execCommand('copy')); } catch (e) { done(false); } }
}
function openExport() {
  issues = validate(state.acts);
  const errs = issues.filter(i => i.level === 'error').length;
  if (errs) { showIssues = true; render(); openDlg('還不能匯出', `<p>有 ${errs} 個錯誤。請先看上方清單修正，再匯出。</p>`); return; }
  const arr = toJson(sortedActs());
  const txt = formatJson(arr);
  const canSend = dispatch.targets.length > 0;
  openDlg('匯出 act_import.json', `<p class="hint">${state.acts.length} 個活動。可以直接「送到後台」讓 n8n 匯入，或存成 <span class="mono">act_import.json</span> 自己處理（放到 <span class="mono">temp/</span>（本工具目錄下），再跑 act-import-to-xlsx.py 產 xlsx 搬到 csvdata/Backend）。</p><textarea class="code" readonly>${esc(txt)}</textarea>${dispatchBoxHtml()}`,
    `<span class="msg" id="expMsg"></span><button type="button" class="btn" id="expCopy">複製</button><button type="button" class="btn${canSend ? '' : ' primary'}" id="expDl">下載 act_import.json</button>${canSend ? '<button type="button" class="btn primary" id="dpSend">送到後台</button>' : ''}`);
  $('#expCopy').onclick = () => copyText(txt, $('#expMsg'));
  $('#expDl').onclick = () => {
    try {
      const blob = new Blob([txt], { type: 'application/json' }); const u = URL.createObjectURL(blob);
      const el = document.createElement('a'); el.href = u; el.download = 'act_import.json'; document.body.appendChild(el); el.click(); el.remove();
      setTimeout(() => URL.revokeObjectURL(u), 2000); $('#expMsg').textContent = '已開始下載。若沒反應，請改用「複製」。';
    } catch (e) { $('#expMsg').textContent = '這個環境不能下載，請用「複製」。'; }
  };
  bindDispatchBox(arr, $('#expMsg'));
}
function openImport(fromSheet) {
  const sheetOn = SHEET.sources.length > 0;
  const sheetBox = sheetOn ? `<div class="sheet-box"${fromSheet ? '' : ' hidden'} id="sheetBox">
      <p class="hint">從企劃的試算表抓排程：表單後台用 gen-activity-import.py 轉成活動，結果先放到下面讓你看過，按「匯入」才會進表單。</p>
      <div class="sheet-row"><select id="sheetSrc">${SHEET.sources.map(s => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('')}</select>
      <button type="button" class="btn" id="sheetGo">抓取</button></div>
      <p class="hint" id="sheetDesc"></p>
      <div id="sheetResult"></div>
    </div>` : '';
  openDlg(fromSheet && sheetOn ? '從試算表匯入' : '匯入 act_import.json', `${sheetBox}
    <p class="hint">${fromSheet && sheetOn ? '抓取後的活動 JSON：' : '貼上後台匯出的 Activity JSON 陣列，或之前這個表單匯出的檔。'}remark 開頭是「共服一般／直播／抽卡活動」會用來判斷類別，否則看活動 ID 最後一位。</p>
    <textarea class="code" id="impText" placeholder="[ { &quot;_id&quot;: 26082408261, ... } ]"></textarea>
    <div class="radio"><label><input type="radio" name="impMode" value="replace"${fromSheet ? '' : ' checked'}> 取代目前全部</label><label><input type="radio" name="impMode" value="append"> 加在現有活動後面</label><label><input type="radio" name="impMode" value="merge"${fromSheet ? ' checked' : ''}> 依活動 ID 合併（同 ID 更新、新的加入、其餘不動）</label></div>`,
    `<span class="msg" id="impMsg"></span><button type="button" class="btn" data-close>取消</button><button type="button" class="btn primary" id="impOk">匯入</button>`);
  if (sheetOn) bindSheetBox();
  $('#impOk').onclick = () => {
    let arr;
    try { arr = JSON.parse($('#impText').value); } catch (e) { $('#impMsg').textContent = 'JSON 格式錯誤：' + e.message; return; }
    if (!Array.isArray(arr)) { $('#impMsg').textContent = '最外層必須是陣列 [ ... ]'; return; }
    const acts = fromJson(arr);
    const mode = document.querySelector('input[name="impMode"]:checked').value;
    if (mode === 'merge') {
      // 同 ID 的沿用原本那筆的 key，後台會當成「修改」記一版，異動記錄看得到改了什麼
      let upd = 0, add = 0;
      const byId = new Map(state.acts.map(x => [actId(x), x]));
      acts.forEach(n => {
        const o = byId.get(actId(n));
        if (o) { n.uid = o.uid; n.key = o.key; state.acts[state.acts.indexOf(o)] = n; upd++; }
        else { state.acts.push(n); add++; }
      });
      toast(`合併完成：更新 ${upd} 個、新增 ${add} 個，其餘 ${state.acts.length - upd - add} 個沒動`);
    } else {
      state.acts = mode === 'replace' ? acts : state.acts.concat(acts);
    }
    sel = acts[0] ? acts[0].uid : sel; dlg.close(); commit();
  };
}
function openHelp() {
  const row = (f, tag, how) => `<tr><td>${f}</td><td><span class="tag ${tag}">${{ auto: '自動', need: '要填', opt: '選填' }[tag]}</span></td><td>${how}</td></tr>`;
  openDlg('欄位說明：哪些要填、哪些自動', `<table class="help"><thead><tr><th>欄位</th><th></th><th>怎麼來的</th></tr></thead><tbody>
    ${row('類別', 'need', '一般／直播／抽卡。決定活動 ID 最後一位（1／2／3）、備註開頭、活動分組預設值。')}
    ${row('開始、結束', 'need', '台北時間。匯出時轉 unix 秒。')}
    ${row('跨服分組 cross_server', 'auto', '依活動開始日查企劃的「活動排程老服分組」分頁：一般／直播看「一般活動分服」列，抽卡看「抽卡活動分服」列。這就是排程表 F3／L3／Q3 那三個 XLOOKUP。查不到就要改手動，填「1-33, 34-36」這種寫法。同一活動所有內容共用。')}
    ${row('活動類型 type', 'need', '清單來自 gameserver/common/actty/const.go 的 ReturnActMap，和 gateway /get-act-rank 一樣。')}
    ${row('功能ID func_id', 'need', '依 type 決定去哪張 csvdata 表選：例如 1001～1012 選 GeneralActivityDB 裡 shopType 等於該 type 的列、2001 選 TaskLimitTimeGroupDB、4001／5001 選 ShopCashGroupDB。7001、8001～8016（8009 除外）、8018～8020 伺服器不讀，鎖 0。8009 必選 ShopCashGroupDB、8017 必選 BanquetRankDB。')}
    ${row('配套', 'auto', '選了主遊戲、抽卡套組或直播，配套自動加進活動；換主活動配套跟著換。同 type 已經有一列時，把那列的功能ID 換成配套的值。矩陣在「設定」頁，企劃可以改。')}
    ${row('新增一期', 'auto', '和試算表按「+」一樣：一般／直播從上一期開始日 +3 天、抽卡 +7 天，結束日、活動 ID、跨服分組都自動。')}
    ${row('記錄', 'auto', '後台每存一次都記一步：誰、幾點、哪個活動、改了什麼。「記錄」頁看得到，最新的一步可以撤銷，更早的可以還原到那一版。撤銷本身也算一步，所以撤銷可以再撤銷。')}
    ${row('獎勵群組 award_group', 'opt', '來自 GeneralActivityRewardDB 的 group 欄。編號規則 2 + type 五位 + 序號，所以能依 type 過濾。只有一個時自動選好；直播 42001 依功能ID 自動對（4200105 → 2420015）。')}
    ${row('排名類型 rank_type', 'auto', '由獎勵群組推出：該 group 在 GeneralActivityRewardDB 裡有哪些榜單類型、各自最大名次。目前 csvdata 的 47 個群組全部和後台現有資料一致。')}
    ${row('活動分組 act_param[4]', 'auto', '依類別和 type 自動：抽卡活動裡的 4001／5001 是 41001，直播活動裡的是 42001，其他 0。不能手改；匯入的資料不一樣時會標「手動」，可改回自動。')}
    ${row('功能ID 備註', 'opt', '每一列旁邊可以給那個功能ID 寫備註，例如「節慶獎勵版」。備註跟著功能ID 走，所有活動的下拉選單都會顯示，大家共用。')}
    ${row('同 type 只能一筆', 'auto', '一個活動裡同一個活動類型只能有一列。選到已經有的類型會被擋下來。')}
    ${row('一個活動一個主遊戲', 'auto', '一般活動主遊戲（1001～1012）一個活動只能有一個，選第二個會被擋下來。要換主遊戲直接改那一列的類型，老服配套四筆的功能ID 會跟著換。')}
    ${row('時間偏移 act_param[0..3]', 'opt', '入口顯示、功能開始、功能結束、入口結束相對活動起迄的秒數。預設 0。在每列的 ⚙ 裡。')}
    ${row('活動 ID _id', 'auto', '年 2 位 + 開始月日 + 結束月日 + 類別碼。例：2026-08-24～08-26 的一般活動是 26082408261。可改手動。')}
    ${row('備註 remark', 'auto', '「共服一般活動 2026-08-24~2026-08-26 第一筆內容的類型名」。可改手動。')}
    ${row('跨服範圍 cross_scope', 'opt', '1 單服／2 雙服／3 多服。企劃 2026-08-27 定案一律 3。')}
    ${row('act_banner、status、long、reward_at', 'auto', '固定 ["0","0","0","0"]、0、0、0。匯入後台一律是編輯中，要上線再用後台開。')}
  </tbody></table>
  <p class="hint">和舊流程的差別：以前排程表只填功能ID 和名稱，產檔工具要靠前綴、名稱、Google 對照表「反推」type。這裡 type 是第一個選的，功能ID 只能從該 type 的表裡選，就不用反推、也不會填錯。</p>`);
}
