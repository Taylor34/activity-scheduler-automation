// Code 節點「收尾」：把驗證腳本的結果併回每一筆活動，回寫表單，收掉這個 job。
// 走「不驗證」那條線時也會經過這裡（Execute Command 沒跑，$json 就沒有 stdout）。
const http = this.helpers.httpRequest.bind(this);
const flow = $('匯入與上線').first().json;
const cmd = $json || {};
const callback = flow.callback;
const token = flow.callback_token;

const report = async (patch) => {
  if (!callback) return;
  try { await http({ method: 'POST', url: callback, headers: { 'X-Job-Token': token }, body: patch, json: true }); }
  catch (e) { /* ignore */ }
};

const result = flow.result || { acts: [], summary: {} };
if (!flow.need_verify) {
  await report({ status: flow.ok === false ? 'failed' : 'done', result });
  return [{ json: { job_id: flow.job_id, status: 'done' } }];
}

// 驗證腳本約定：log 走 stderr，最後一行 stdout 是結果 JSON
let verify = null, parseErr = '';
const lines = String(cmd.stdout || '').split('\n').map(s => s.trim()).filter(Boolean);
for (let i = lines.length - 1; i >= 0 && !verify; i--) {
  if (lines[i][0] !== '{') continue;
  try { verify = JSON.parse(lines[i]); } catch (e) { parseErr = e.message; }
}
if (!verify) {
  await report({
    status: 'done', result,
    event: { stage: 'verify', ok: false, msg: `驗證沒有給出結果（exit ${cmd.exitCode}）：${parseErr || String(cmd.stderr || '').slice(-300) || '沒有輸出'}` },
  });
  return [{ json: { job_id: flow.job_id, status: 'done', verify: false } }];
}

const vacts = verify.acts || [];
const acts = (result.acts || []).map(a => {
  const v = vacts.find(x => String(x._id) === String(a._id));
  if (!v) return a;
  return Object.assign({}, a, {
    state: v.ok ? 'verified' : a.state,      // 沒過不代表沒上線，狀態就留在 online
    msg: v.ok ? a.msg + '，驗證通過' : a.msg + '，驗證沒過',
    verify: v,
  });
});
const bad = vacts.filter(v => v.time_restored === false);
const summary = Object.assign({}, result.summary, {
  verified: vacts.filter(v => v.ok).length,
  verify_failed: vacts.filter(v => !v.ok).length,
  not_restored: bad.length,
});
await report({
  status: bad.length ? 'failed' : 'done',
  result: { acts, summary },
  event: {
    stage: 'verify', ok: !bad.length,
    msg: bad.length
      ? `有 ${bad.length} 筆活動的時間沒改回去，要手動處理`
      : `驗證完成：過 ${summary.verified} 筆、沒過 ${summary.verify_failed} 筆，時間都改回去了`,
  },
});
return [{ json: { job_id: flow.job_id, status: bad.length ? 'failed' : 'done' } }];
