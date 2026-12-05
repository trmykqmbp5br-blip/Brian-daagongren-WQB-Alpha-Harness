let currentState = null;
let selectedJobId = null;
let currentTaskFilename = null;
let currentKbPath = "";
let pollTimer = null;

function getScope() {
  return {
    region: document.getElementById("scopeRegion").value,
    delay: parseInt(document.getElementById("scopeDelay").value, 10) || 1,
    universe: document.getElementById("scopeUniverse").value.trim() || "TOP3000",
    dataset: document.getElementById("scopeDataset").value.trim() || "fundamental6",
    max_sims: parseInt(document.getElementById("scopeMaxSims").value, 10) || 16,
    atom_lock: document.getElementById("scopeAtomLock").value === "true",
    dry_run: document.getElementById("dryRunToggle").checked,
  };
}

function switchTab(tabName) {
  ["review", "stage1", "stage2", "stage3", "kb"].forEach((t) => {
    document.getElementById(`tab-${t}`).classList.toggle("hidden", t !== tabName);
    document.getElementById(`tabBtn-${t}`).classList.toggle("active", t === tabName);
  });
  if (tabName === "kb") loadKbDocsList();
  if (tabName === "review") loadReview();
}

const HARNESS_TOKEN = document.querySelector('meta[name=harness-token]')?.content || "";

async function apiGet(url) {
  const r = await fetch(url, { headers: { "X-Harness-Token": HARNESS_TOKEN } });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}

async function apiPost(url, body) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Harness-Token": HARNESS_TOKEN },
    body: JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}

function fmtNum(v, digits = 2) {
  return v === null || v === undefined ? "-" : Number(v).toFixed(digits);
}

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

async function refreshAll() {
  try {
    const sc = getScope();
    const qs = new URLSearchParams({
      region: sc.region,
      dataset: sc.dataset,
      dry_run: String(sc.dry_run),
    });
    const ov = await apiGet(`/api/overview?${qs.toString()}`);
    currentState = ov;
    renderOverview(ov);
  } catch (err) {
    console.error("Refresh failed:", err);
  }
}

function renderOverview(ov) {
  const c = ov.counts || {};
  document.getElementById("stOs").textContent = c.os_active ?? 0;
  document.getElementById("stBanned").textContent = `${c.banned_90d_fields ?? 0} / ${c.seen_fields ?? 0}`;
  document.getElementById("stSeeds").textContent = c.pending_seeds ?? 0;
  document.getElementById("stPromising").textContent = c.promising_or_blue ?? 0;
  document.getElementById("stBlue").textContent = c.marked_blue ?? 0;
  document.getElementById("stTasks").textContent = c.pending_tasks ?? 0;
  const kbs = ov.kb_stats || {};
  document.getElementById("stKb").textContent = `${(kbs.layer1_prescriptions || 0) + (kbs.decision_tree_prescriptions || 0)} / ${kbs.memory_notes || 0}`;

  const ab = document.getElementById("authBadge");
  if (ov.auth && ov.auth.connected) {
    ab.className = "badge badge-green";
    ab.textContent = ov.auth.message;
  } else {
    ab.className = "badge badge-yellow";
    ab.textContent = (ov.auth && ov.auth.message) || "未验证登录";
  }

  // Pending mailbox tasks
  const tasksBox = document.getElementById("pendingTasksList");
  const clearBtn = document.getElementById("clearAllTasksBtn");
  const ptasks = ov.pending_tasks || [];
  if (clearBtn) clearBtn.style.display = ptasks.length ? "inline-flex" : "none";
  if (!ptasks.length) {
    tasksBox.innerHTML = `<span style="font-size:0.8rem;color:var(--text2);">当前无待回填的零 Key 任务文件。</span>`;
  } else {
    tasksBox.innerHTML = ptasks
      .map(
        (t) =>
          `<div style="display:inline-flex;align-items:center;gap:2px;">
             <button class="btn btn-warning btn-sm" style="border-top-right-radius:0;border-bottom-right-radius:0;" onclick="openTaskModal('${esc(t.filename)}')">📩 ${esc(t.task_type)} · ${esc(t.filename)}</button>
             <button class="btn btn-warning btn-sm" style="border-top-left-radius:0;border-bottom-left-radius:0;padding:4px 8px;color:var(--red);" title="删除该任务" onclick="deleteTask('${esc(t.filename)}', event)">✕</button>
           </div>`
      )
      .join("");
  }

  // Stage 1: Probes & Seeds
  const probesTb = document.getElementById("probesTbody");
  probesTb.innerHTML =
    (ov.probes || [])
      .map((p) => {
        let rec = "";
        try {
          rec = (JSON.parse(p.probe_details_json || "{}").recommended_ops || []).join(", ");
        } catch (_) {}
        return `<tr>
          <td class="mono">${esc(p.field_id)}</td>
          <td>${esc(p.update_frequency ? "PROBED" : "")}</td>
          <td>${fmtNum((p.base_coverage || 0) * 100, 1)}%</td>
          <td>${fmtNum((p.nonzero_coverage || 0) * 100, 1)}%</td>
          <td><span class="badge badge-blue">${esc(p.update_frequency)}</span></td>
          <td class="mono">${esc(rec)}</td>
        </tr>`;
      })
      .join("") || `<tr><td colspan="6" style="color:var(--text2);">暂无探针记录，点击上方按钮可零 AI 探测字段更新频率。</td></tr>`;

  const seedsTb = document.getElementById("seedsTbody");
  seedsTb.innerHTML =
    (ov.seeds || [])
      .map(
        (s) => `<tr>
          <td>#${s.id}</td>
          <td>${esc(s.dataset_id)}</td>
          <td class="mono">${esc(s.expression)}</td>
          <td>${esc(s.hypothesis)}</td>
          <td>${s.times_explored}</td>
          <td>${fmtNum(s.best_sharpe)}</td>
        </tr>`
      )
      .join("") || `<tr><td colspan="6" style="color:var(--text2);">暂无待测裸信号种子，请先点击 prepare-seeds。</td></tr>`;

  // Stage 2: Optimization Runs
  const optTb = document.getElementById("optRunsTbody");
  optTb.innerHTML =
    (ov.optimization_runs || [])
      .map((r) => {
        const passBadge = r.delta_gate_passed
          ? `<span class="badge badge-green">PASS</span>`
          : `<span class="badge badge-red">NO</span>`;
        return `<tr>
          <td class="mono">${esc(r.parent_alpha_id)} → ${esc(r.child_alpha_id || "-")}</td>
          <td><span class="badge badge-purple">${esc(r.symptom_code)}</span></td>
          <td>#${r.slot_index} ${esc(r.slot_type)} · <code>${esc(r.tactic_signature)}</code></td>
          <td>${fmtNum(r.parent_sharpe)} → <b>${fmtNum(r.child_sharpe)}</b> (${fmtNum(r.delta_sharpe, 2)})</td>
          <td>${fmtNum(r.delta_margin_bps, 2)}</td>
          <td>${r.ra_cleared ? "✅" : "-"}</td>
          <td>${passBadge}</td>
          <td class="mono">${esc(r.child_expression)}</td>
        </tr>`;
      })
      .join("") || `<tr><td colspan="8" style="color:var(--text2);">暂无症状优化记录。</td></tr>`;

  // Stage 3: Reports & Alphas Pool
  const repBar = document.getElementById("reportsBar");
  repBar.innerHTML = (ov.reports || [])
    .slice(0, 6)
    .map((rp) => `<button class="btn btn-outline btn-sm" onclick="openReport('${esc(rp.name)}')">📄 ${esc(rp.name)}</button>`)
    .join("");

  const alphasTb = document.getElementById("alphasTbody");
  alphasTb.innerHTML =
    (ov.alphas || [])
      .map((a) => {
        const st = a.status || "SIMULATED";
        const cls = st === "BLUE" ? "badge-blue" : st === "PROMISING" ? "badge-green" : st === "REJECTED" || st === "ERROR" ? "badge-red" : "badge-yellow";
        const aid = a.alpha_id || "";
        const optBtn = aid
          ? `<button class="btn btn-outline btn-sm" onclick="quickOptimize('${esc(aid)}')">改写</button>
             <button class="btn btn-primary btn-sm" onclick="markAlphaBlue('${esc(aid)}')">标蓝</button>`
          : "-";
        return `<tr>
          <td class="mono"><b>${esc(aid || "-")}</b></td>
          <td>T${a.tier ?? 0}</td>
          <td><span class="badge ${cls}">${esc(st)}</span></td>
          <td><b>${fmtNum(a.sharpe)}</b></td>
          <td>${fmtNum(a.fitness)}</td>
          <td>${fmtNum(a.turnover, 3)}</td>
          <td>${fmtNum(a.margin, 1)}</td>
          <td>${a.fail_ra_count ?? 0}</td>
          <td>${fmtNum(a.self_corr, 3)}</td>
          <td>${fmtNum(a.rank_sign_ratio, 2)}</td>
          <td>${fmtNum(a.prod_corr, 3)}</td>
          <td class="mono">${esc(a.expression)}</td>
          <td style="white-space:nowrap;">${optBtn}</td>
        </tr>`;
      })
      .join("") || `<tr><td colspan="13" style="color:var(--text2);">当前作用域下暂无回测记录。</td></tr>`;

  // Jobs & logs
  const jobs = ov.jobs || [];
  const pills = document.getElementById("jobPills");
  if (jobs.length && !selectedJobId) selectedJobId = jobs[0].job_id;
  pills.innerHTML = jobs
    .map((j) => {
      const stCls = j.status === "RUNNING" ? "running" : j.status === "DONE" ? "done" : "error";
      return `<div class="job-pill ${stCls}" onclick="selectJob('${j.job_id}')">[${j.status}] ${esc(j.label)}</div>`;
    })
    .join("");

  const activeJob = jobs.find((j) => j.job_id === selectedJobId) || jobs[0];
  if (activeJob) {
    document.getElementById("jobLogBox").textContent = (activeJob.logs || []).join("\n");
  }
}

function selectJob(jid) {
  selectedJobId = jid;
  if (currentState) renderOverview(currentState);
}

async function runCliJob(command, extra) {
  try {
    const sc = getScope();
    const res = await apiPost("/api/jobs/run", { ...sc, ...extra, command });
    selectedJobId = res.job.job_id;
    startShortPolling();
    await refreshAll();
  } catch (err) {
    alert(`启动任务失败: ${err.message}`);
  }
}

function runProbeFields() {
  const fields = document.getElementById("probeFieldsInput").value.trim();
  runCliJob("probe-fields", { fields, limit_fields: 2 });
}

function runPrepareOptimize() {
  const alpha_id = document.getElementById("optAlphaId").value.trim() || null;
  const slots = parseInt(document.getElementById("optSlots").value, 10) || 4;
  runCliJob("prepare-optimize", { alpha_id, slots });
}

function quickOptimize(alphaId) {
  switchTab("stage2");
  document.getElementById("optAlphaId").value = alphaId;
  runPrepareOptimize();
}

function runPrepareAudit() {
  const skip_prod_corr = document.getElementById("skipProdCorrChk").checked;
  runCliJob("prepare-audit", { skip_prod_corr });
}

async function checkAuth(opts = {}) {
  const { silent = false } = opts;
  try {
    const sc = getScope();
    const res = await apiPost("/api/auth", { region: sc.region, sync_os: true });
    if (!silent) alert(res.auth.message);
    await refreshAll();
    return res;
  } catch (err) {
    if (!silent) alert(`鉴权失败: ${err.message}`);
    return null;
  }
}

async function openRadarModal() {
  try {
    const sc = getScope();
    const rep = await apiPost("/api/radar", { dry_run: sc.dry_run });
    document.getElementById("infoModalTitle").textContent = "🧭 账号金字塔高乘数缺口与活跃比赛雷达";
    document.getElementById("infoModalPre").textContent = JSON.stringify(rep, null, 2);
    document.getElementById("infoModal").classList.add("show");
  } catch (err) {
    alert(`雷达扫描失败: ${err.message}`);
  }
}

async function openReport(name) {
  try {
    const res = await apiGet(`/api/report?name=${encodeURIComponent(name)}`);
    document.getElementById("infoModalTitle").textContent = `📄 报表预览 · ${res.name}`;
    document.getElementById("infoModalPre").textContent = res.content;
    document.getElementById("infoModal").classList.add("show");
  } catch (err) {
    alert(`读取报表失败: ${err.message}`);
  }
}

async function openTaskModal(filename) {
  try {
    const res = await apiGet(`/api/tasks/detail?filename=${encodeURIComponent(filename)}`);
    currentTaskFilename = res.filename;
    document.getElementById("taskModalTitle").textContent = `📩 零 Key 任务包 · ${res.filename}`;
    document.getElementById("taskEnvelopePre").textContent = JSON.stringify(res.envelope, null, 2);
    document.getElementById("taskResultTextarea").value = "";
    document.getElementById("taskModal").classList.add("show");
  } catch (err) {
    alert(`打开任务包失败: ${err.message}`);
  }
}

function copyTaskEnvelope() {
  const txt = document.getElementById("taskEnvelopePre").textContent;
  navigator.clipboard.writeText(txt);
}

async function deleteTask(filename, ev) {
  if (ev) ev.stopPropagation();
  try {
    await apiPost("/api/tasks/delete", { filename });
    await refreshAll();
  } catch (err) {
    alert(`删除任务失败: ${err.message}`);
  }
}

async function deleteCurrentModalTask() {
  if (!currentTaskFilename) return;
  await deleteTask(currentTaskFilename);
  closeModal("taskModal");
}

async function clearAllTasks() {
  const cnt = (currentState?.pending_tasks || []).length;
  if (!cnt) return;
  if (!confirm(`确认清空全部 ${cnt} 个待处理任务文件？`)) return;
  try {
    await apiPost("/api/tasks/delete", { clear_all: true });
    await refreshAll();
  } catch (err) {
    alert(`清空任务失败: ${err.message}`);
  }
}

async function submitTaskResult() {
  try {
    const sc = getScope();
    const result_json = document.getElementById("taskResultTextarea").value.trim();
    if (!result_json) {
      alert("请先粘贴 JSON 结果");
      return;
    }
    const res = await apiPost("/api/tasks/submit", {
      filename: currentTaskFilename,
      result_json,
      dry_run: sc.dry_run,
      max_sims: sc.max_sims,
    });
    closeModal("taskModal");
    selectedJobId = res.job.job_id;
    startShortPolling();
    await refreshAll();
  } catch (err) {
    alert(`提交回填失败: ${err.message}`);
  }
}

async function markAlphaBlue(alphaId) {
  const sc = getScope();
  const modeLabel = sc.dry_run ? "Dry-Run 本地演练库" : "真实 WQB 平台（仅标蓝，绝不 Submit）";
  if (!confirm(`确认将 ${alphaId} 在 [${modeLabel}] 标记为 BLUE？`)) return;
  try {
    await apiPost("/api/alphas/mark-blue", { alpha_id: alphaId, dry_run: sc.dry_run });
    await refreshAll();
  } catch (err) {
    alert(`标蓝失败: ${err.message}`);
  }
}

async function loadKbDocsList() {
  try {
    const res = await apiGet("/api/kb/docs");
    const box = document.getElementById("kbDocsList");
    const docs = res.docs || [];
    box.innerHTML = docs
      .map(
        (d) =>
          `<div class="kb-doc-item ${d.rel_path === currentKbPath ? "active" : ""}" onclick="openKbDoc('${esc(d.rel_path)}')">[${esc(d.group)}] ${esc(d.name)}</div>`
      )
      .join("");
    if (!currentKbPath && docs.length) {
      openKbDoc(docs[0].rel_path);
    }
  } catch (err) {
    console.error(err);
  }
}

async function openKbDoc(relPath) {
  try {
    const res = await apiGet(`/api/kb/doc?path=${encodeURIComponent(relPath)}`);
    currentKbPath = res.path;
    document.getElementById("kbCurrentPath").textContent = `kb/${res.path}`;
    document.getElementById("kbEditor").value = res.content;
    document.getElementById("kbSaveHint").textContent = "";
    loadKbDocsList();
  } catch (err) {
    alert(`读取文档失败: ${err.message}`);
  }
}

async function saveCurrentKbDoc() {
  if (!currentKbPath) return;
  try {
    const content = document.getElementById("kbEditor").value;
    await apiPost("/api/kb/doc", { path: currentKbPath, content });
    document.getElementById("kbSaveHint").textContent = "✅ 已保存并立即对后续检索生效";
  } catch (err) {
    alert(`保存失败: ${err.message}`);
  }
}

async function testKbRetrieve() {
  try {
    const sc = getScope();
    const sym = document.getElementById("kbTestSymptom").value;
    const qs = new URLSearchParams({ region: sc.region, category: sc.dataset, symptom: sym });
    const res = await apiGet(`/api/kb/query?${qs.toString()}`);
    document.getElementById("infoModalTitle").textContent = `🔍 症状处方召回预览 · ${sym}`;
    document.getElementById("infoModalPre").textContent = JSON.stringify(res, null, 2);
    document.getElementById("infoModal").classList.add("show");
  } catch (err) {
    alert(`查询失败: ${err.message}`);
  }
}

function closeModal(id) {
  document.getElementById(id).classList.remove("show");
}

function startShortPolling() {
  if (pollTimer) clearInterval(pollTimer);
  let ticks = 0;
  pollTimer = setInterval(async () => {
    ticks += 1;
    await refreshAll();
    const running = (currentState?.jobs || []).some((j) => j.status === "RUNNING");
    if (!running || ticks > 30) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }, 1200);
}

async function loadDatasets() {
  try {
    const sc = getScope();
    const data = await apiGet(`/api/datasets?region=${encodeURIComponent(sc.region)}&delay=${sc.delay}&universe=${encodeURIComponent(sc.universe)}`);
    const sel = document.getElementById("scopeDataset");
    if (!sel || !data.items) return;
    const current = sel.value || "fundamental6";
    sel.innerHTML = data.items.map((d) => `<option value="${esc(d.id)}">${esc(d.label)}</option>`).join("");
    if (Array.from(sel.options).some((o) => o.value === current)) sel.value = current;
  } catch (e) { console.error(e); }
}

window.addEventListener("DOMContentLoaded", async () => {
  await loadDatasets();
  await refreshAll();
  await checkAuth({ silent: true });  // auto-connect with configured credentials; no popup on failure
});


let reviewItems = [];

function applyReviewMode() {
  // P0-1: the "approve" button must never look the same in rehearsal and live.
  const dry = document.getElementById("dryRunToggle").checked;
  const banner = document.getElementById("reviewModeBanner");
  const approveAll = document.getElementById("reviewApproveAllBtn");
  if (banner) {
    banner.className = "mode-banner " + (dry ? "mode-banner-dry" : "mode-banner-live");
    banner.innerHTML = dry
      ? '🛡️ <b>当前为演练库（Dry-Run）</b>：点击“通过”只会把状态写进演练库，<b>不会</b>提交到 BRAIN OS。需要实盘提交时，请到顶栏取消勾选“Dry-Run 演练模式”。'
      : '🔴 <b>实盘提交模式</b>：本轮“通过”会把 Alpha 提交到 BRAIN OS。每个 Alpha 会先校验五维体检卡，并弹出二次确认。';
  }
  if (approveAll) {
    approveAll.textContent = dry ? '演练通过（Dry-Run，不提交实盘）' : '全部通过并提交实盘';
    approveAll.className = dry ? 'btn btn-primary btn-sm' : 'btn btn-danger btn-sm';
  }
}

function _confirmLiveSubmit() {
  if (document.getElementById("dryRunToggle").checked) return true;
  return confirm('⚠️ 即将把所选 Alpha 提交到 BRAIN OS 实盘。\n\n提交会消耗当日配额，且无法撤回。\n确认继续？');
}

async function loadReview() {
  applyReviewMode();
  try {
    const sc = getScope();
    const data = await apiGet('/api/review/list?region=' + encodeURIComponent(sc.region) + '&dry_run=' + sc.dry_run);
    reviewItems = data.items || [];
    document.getElementById('reviewBadge').textContent = String(reviewItems.length);
    const tbody = document.getElementById('reviewTable');
    if (!tbody) return;
    const badge = (st) => '<span class="badge badge-' + (['PASS','PROCEED'].includes(String(st)) ? 'green' : 'yellow') + '">' + esc(st || 'UNKNOWN') + '</span>';
    tbody.innerHTML = reviewItems.map((it, i) => '<tr>' +
      '<td><input type="checkbox" class="review-check" data-i="' + i + '" /></td>' +
      '<td>' + esc(it.alpha_id) + '</td><td>' + esc(it.expression) + '</td>' +
      '<td>' + esc(it.region) + '/' + esc(it.dataset) + '</td>' +
      '<td>' + fmtNum(it.sharpe) + '</td><td>' + fmtNum(it.delta_sharpe, 4) + '</td>' +
      '<td>' + fmtNum(it.score, 4) + '</td>' +
      '<td>' + (['base_gate','end_gate','pc_sc','robust','skeptic'].map((d) => d + ':' + badge(it.health_card && it.health_card.dimensions && it.health_card.dimensions[d] ? it.health_card.dimensions[d].status : 'UNKNOWN')).join(' ')) + '</td>' +
      '<td>' + (it.submit_enabled ? '✅可提交' : '⛔缺项') + '</td>' +
      '<td><a href="' + esc(it.url) + '" target="_blank">打开</a></td></tr>').join('');
    document.querySelectorAll('.review-check').forEach((el) => {
      const it = reviewItems[parseInt(el.dataset.i,10)];
      if (it && it.submit_enabled === false) { el.disabled = true; el.title = '五维体检卡未全绿，禁止提交'; }
    });
  } catch (e) { console.error(e); }
}

async function reviewDecide(items, decision) {
  if (!items.length) return;
  if (decision === 'APPROVED' && !_confirmLiveSubmit()) return;
  if (decision === 'REJECTED_BY_USER') {
    const reason = prompt('拒绝理由（可留空）：') || '';
    items.forEach((it) => { it.reason = reason; });
  }
  const sc = getScope();
  await apiPost('/api/review/decide', { items, dry_run: sc.dry_run });
  await loadReview();
  await refreshAll();
}

function _reviewPayload(it, decision) {
  return {alpha_id: it.alpha_id, decision, reason: it.reason || '', campaign_dir: it.campaign_dir || ''};
}
function reviewDecideAll(decision) { reviewDecide(reviewItems.map((it) => _reviewPayload(it, decision)), decision); }
function reviewDecideSelected(decision) {
  const picked = Array.from(document.querySelectorAll('.review-check:checked')).map((el) => _reviewPayload(reviewItems[parseInt(el.dataset.i,10)], decision));
  reviewDecide(picked, decision);
}
