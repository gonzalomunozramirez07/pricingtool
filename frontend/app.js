// PricingIQ — single-file SPA. Vanilla JS to keep the prototype portable.
const $ = (sel, root = document) => root.querySelector(sel);
const root = document.getElementById('app');

const state = {
  token: localStorage.getItem('piq_token') || null,
  user: JSON.parse(localStorage.getItem('piq_user') || 'null'),
  view: 'workspaces',
  workspaces: [],
  activeWorkspace: null,
  projects: [],
  activeProject: null,
  objectives: [],
  documents: [],
  notes: [],
  dataPoints: [],
  runs: [],
  activeRun: null,
  busy: false,
  error: '',
};

async function api(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (state.token) headers['Authorization'] = `Bearer ${state.token}`;
  if (opts.body && !(opts.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, { ...opts, headers });
  if (!res.ok) {
    let detail = '';
    try { detail = (await res.json()).detail; } catch {}
    throw new Error(detail || `${res.status} ${res.statusText}`);
  }
  const ct = res.headers.get('content-type') || '';
  return ct.includes('json') ? res.json() : res.text();
}

function save() {
  if (state.token) localStorage.setItem('piq_token', state.token); else localStorage.removeItem('piq_token');
  if (state.user) localStorage.setItem('piq_user', JSON.stringify(state.user)); else localStorage.removeItem('piq_user');
}

function logout() {
  state.token = null; state.user = null; save(); state.view = 'auth';
  render();
}

// -------------- render --------------
function render() {
  root.innerHTML = '';
  root.appendChild(topbar());
  const wrap = el('div', 'wrap');
  if (state.error) {
    const e = el('div', 'card err'); e.textContent = state.error; wrap.appendChild(e);
  }
  if (!state.token) wrap.appendChild(renderAuth());
  else if (state.view === 'workspaces') wrap.appendChild(renderWorkspaces());
  else if (state.view === 'workspace') wrap.appendChild(renderWorkspace());
  else if (state.view === 'project') wrap.appendChild(renderProject());
  root.appendChild(wrap);
}

function topbar() {
  const bar = el('div', 'topbar');
  bar.appendChild(el('div', 'brand', 'PricingIQ'));
  const right = el('div', 'row');
  if (state.user) {
    right.appendChild(el('span', 'who', `${state.user.email} · ${state.user.system_role}`));
    const b = el('button'); b.textContent = 'Sign out'; b.onclick = logout; right.appendChild(b);
  }
  bar.appendChild(right);
  return bar;
}

// -------------- auth --------------
function renderAuth() {
  const c = el('div', 'card');
  c.appendChild(el('h2', '', 'Sign in or create an account'));
  const form = el('div'); form.style.display = 'grid'; form.style.gap = '10px';
  const email = inputRow('Email', 'email');
  const pw = inputRow('Password', 'password');
  const name = inputRow('Full name (for signup)', 'full_name');
  const role = document.createElement('select');
  ['client','cpa_reviewer','cpa_admin'].forEach(r => {
    const o = document.createElement('option'); o.value = r; o.textContent = r; role.appendChild(o);
  });
  const roleWrap = el('div'); roleWrap.appendChild(el('label','','System role (signup)'));
  roleWrap.appendChild(role);
  form.append(email.wrap, pw.wrap, name.wrap, roleWrap);
  const row = el('div', 'row');
  const login = el('button'); login.textContent = 'Log in';
  const signup = el('button', 'secondary'); signup.textContent = 'Sign up';
  row.append(login, signup);
  form.append(row);
  c.append(form);

  login.onclick = async () => {
    try {
      const r = await api('/api/auth/login', { method: 'POST', body: { email: email.input.value, password: pw.input.value }});
      state.token = r.access_token; state.user = { id: r.user_id, email: r.email, system_role: r.system_role };
      save(); state.view = 'workspaces'; await refreshWorkspaces(); render();
    } catch (e) { state.error = e.message; render(); }
  };
  signup.onclick = async () => {
    try {
      const r = await api('/api/auth/signup', { method: 'POST', body: {
        email: email.input.value, password: pw.input.value,
        full_name: name.input.value, system_role: role.value,
      }});
      state.token = r.access_token; state.user = { id: r.user_id, email: r.email, system_role: r.system_role };
      save(); state.view = 'workspaces'; await refreshWorkspaces(); render();
    } catch (e) { state.error = e.message; render(); }
  };
  return c;
}

// -------------- workspaces --------------
async function refreshWorkspaces() {
  state.workspaces = await api('/api/workspaces');
}
function renderWorkspaces() {
  const c = el('div');
  const head = el('div', 'card');
  head.appendChild(el('h2', '', 'Workspaces (one per business)'));
  const form = el('div'); form.style.display='grid'; form.style.gap = '10px';
  const name = inputRow('Workspace name', 'text');
  const biz = inputRow('Business legal name', 'text');
  const ind = inputRow('Industry (optional)', 'text');
  form.append(name.wrap, biz.wrap, ind.wrap);
  const btn = el('button'); btn.textContent = 'Create workspace';
  btn.onclick = async () => {
    try {
      await api('/api/workspaces', { method: 'POST', body: {
        name: name.input.value, business_name: biz.input.value, industry: ind.input.value,
      }});
      await refreshWorkspaces(); render();
    } catch (e) { state.error = e.message; render(); }
  };
  form.append(btn);
  head.append(form);
  c.append(head);

  const list = el('div', 'card');
  list.appendChild(el('h2', '', 'Your workspaces'));
  if (!state.workspaces.length) list.appendChild(el('p', 'muted', 'No workspaces yet.'));
  state.workspaces.forEach(ws => {
    const row = el('div', 'list-item');
    row.appendChild(el('h4', '', ws.business_name + ' — ' + ws.name));
    row.appendChild(el('div', 'meta', (ws.industry || 'No industry') + ' · created ' + new Date(ws.created_at).toLocaleDateString()));
    row.onclick = async () => {
      state.activeWorkspace = ws;
      await refreshProjects();
      state.view = 'workspace'; render();
    };
    list.appendChild(row);
  });
  c.append(list);
  return c;
}

// -------------- workspace --------------
async function refreshProjects() {
  state.projects = await api(`/api/workspaces/${state.activeWorkspace.id}/projects`);
  state.objectives = await api('/api/objectives');
}
function renderWorkspace() {
  const c = el('div');
  const back = el('button', 'secondary'); back.textContent = '← All workspaces';
  back.onclick = () => { state.view = 'workspaces'; render(); };
  c.appendChild(back);

  const head = el('div', 'card');
  head.appendChild(el('h2', '', state.activeWorkspace.business_name + ' — Projects'));
  const name = inputRow('Project name', 'text');
  const btn = el('button'); btn.textContent = 'New project';
  btn.onclick = async () => {
    if (!name.input.value.trim()) return;
    await api(`/api/workspaces/${state.activeWorkspace.id}/projects`, {
      method: 'POST', body: { name: name.input.value, pricing_objective: '' }
    });
    await refreshProjects(); render();
  };
  const form = el('div', 'row'); form.append(name.wrap, btn);
  head.append(form); c.append(head);

  const list = el('div', 'card');
  list.appendChild(el('h2', '', 'Projects'));
  if (!state.projects.length) list.appendChild(el('p', 'muted', 'No projects yet.'));
  state.projects.forEach(p => {
    const row = el('div', 'list-item');
    row.appendChild(el('h4', '', p.name));
    row.appendChild(el('div', 'meta', `Objective: ${p.pricing_objective || '—'} · created ${new Date(p.created_at).toLocaleDateString()}`));
    row.onclick = async () => {
      state.activeProject = p;
      await refreshProject();
      state.view = 'project'; render();
    };
    list.appendChild(row);
  });
  c.append(list);
  return c;
}

// -------------- project --------------
async function refreshProject() {
  const pid = state.activeProject.id;
  [state.documents, state.notes, state.dataPoints, state.runs] = await Promise.all([
    api(`/api/projects/${pid}/documents`),
    api(`/api/projects/${pid}/notes`),
    api(`/api/projects/${pid}/data_points`),
    api(`/api/projects/${pid}/runs`),
  ]);
  state.activeRun = state.runs[0] || null;
}
function renderProject() {
  const c = el('div');
  const back = el('button', 'secondary'); back.textContent = '← Workspace';
  back.onclick = () => { state.view = 'workspace'; render(); };
  c.appendChild(back);

  const head = el('div', 'card');
  head.appendChild(el('h2', '', state.activeProject.name));
  head.appendChild(el('div', 'muted', `Workspace: ${state.activeWorkspace.business_name}`));
  c.appendChild(head);

  // Inputs
  const inputs = el('div', 'card');
  inputs.appendChild(el('h2', '', '1 · Inputs'));
  const drop = el('div', 'drop');
  drop.textContent = 'Drop PDF / DOCX / XLSX / CSV / TXT here or click to browse';
  const file = document.createElement('input'); file.type='file'; file.className='hidden';
  drop.appendChild(file);
  drop.onclick = () => file.click();
  drop.ondragover = e => { e.preventDefault(); drop.classList.add('active'); };
  drop.ondragleave = () => drop.classList.remove('active');
  drop.ondrop = async e => { e.preventDefault(); drop.classList.remove('active'); if (e.dataTransfer.files[0]) await upload(e.dataTransfer.files[0]); };
  file.onchange = async () => { if (file.files[0]) await upload(file.files[0]); };
  async function upload(f) {
    try {
      const form = new FormData(); form.append('file', f);
      drop.textContent = 'Uploading ' + f.name + '...';
      await api(`/api/projects/${state.activeProject.id}/upload`, { method: 'POST', body: form });
      await refreshProject(); render();
    } catch (e) { state.error = e.message; render(); }
  }
  inputs.appendChild(drop);

  const noteArea = document.createElement('textarea');
  noteArea.placeholder = 'Paste raw text, notes, emails, prices, anything...';
  inputs.appendChild(el('label','','Pasted notes'));
  inputs.appendChild(noteArea);
  const addNote = el('button'); addNote.textContent = 'Attach note';
  addNote.onclick = async () => {
    if (!noteArea.value.trim()) return;
    await api(`/api/projects/${state.activeProject.id}/notes`, { method: 'POST', body: { content: noteArea.value }});
    await refreshProject(); render();
  };
  inputs.appendChild(addNote);

  const docList = el('div'); docList.style.marginTop='10px';
  state.documents.forEach(d => {
    const item = el('div'); item.style.fontSize='13px';
    item.textContent = `📄 ${d.filename} (${d.parse_status})`;
    docList.appendChild(item);
  });
  state.notes.forEach(n => {
    const item = el('div'); item.style.fontSize='13px';
    item.textContent = '📝 Note: ' + n.content.slice(0,80) + (n.content.length>80?'…':'');
    docList.appendChild(item);
  });
  inputs.appendChild(docList);
  c.appendChild(inputs);

  // Objective selection
  const obj = el('div', 'card');
  obj.appendChild(el('h2', '', '2 · Pricing objective'));
  const grid = el('div'); grid.style.display = 'grid'; grid.style.gridTemplateColumns = '1fr 1fr'; grid.style.gap = '10px';
  let selected = state.activeProject.pricing_objective || '';
  state.objectives.forEach(o => {
    const card = el('div', 'objective-card' + (selected === o.id ? ' selected' : ''));
    card.appendChild(el('h4', '', o.label));
    card.appendChild(el('p', '', o.description));
    card.onclick = () => {
      selected = o.id;
      grid.querySelectorAll('.objective-card').forEach(x => x.classList.remove('selected'));
      card.classList.add('selected');
    };
    grid.appendChild(card);
  });
  obj.appendChild(grid);
  c.appendChild(obj);

  // Extracted data
  const dpc = el('div', 'card');
  dpc.appendChild(el('h2', '', '3 · Extracted business data'));
  if (!state.dataPoints.length) {
    dpc.appendChild(el('p', 'muted', 'No data extracted yet. Add inputs and run a generation to populate.'));
  } else {
    const tbl = el('table');
    const thead = el('thead'); const trh = el('tr');
    ['Category','Key','Value','Unit','Confidence','Flag'].forEach(h => trh.appendChild(el('th','',h)));
    thead.appendChild(trh); tbl.appendChild(thead);
    const tb = el('tbody');
    state.dataPoints.forEach(d => {
      const tr = el('tr');
      tr.appendChild(el('td','',d.category));
      tr.appendChild(el('td','',d.key));
      tr.appendChild(el('td','', d.value_number ?? d.value_text));
      tr.appendChild(el('td','',d.unit));
      tr.appendChild(el('td','',d.confidence.toFixed(2)));
      const flag = el('td'); if (d.needs_review) flag.appendChild(el('span','pill warn','needs review'));
      tr.appendChild(flag);
      tb.appendChild(tr);
    });
    tbl.appendChild(tb);
    dpc.appendChild(tbl);
  }
  c.appendChild(dpc);

  // Generate
  const gen = el('div', 'card');
  gen.appendChild(el('h2','','4 · Generate pricing recommendation'));
  const genBtn = el('button'); genBtn.textContent = state.busy ? 'Generating…' : 'Generate recommendation';
  genBtn.disabled = state.busy;
  genBtn.onclick = async () => {
    if (!selected) { state.error='Pick a pricing objective.'; render(); return; }
    state.busy = true; state.error=''; render();
    try {
      await api(`/api/projects/${state.activeProject.id}/runs`, { method:'POST', body:{ pricing_objective: selected }});
      await refreshProject();
    } catch (e) { state.error = e.message; }
    state.busy = false; render();
  };
  gen.appendChild(genBtn);
  c.appendChild(gen);

  // Version history + active run
  const hist = el('div', 'card');
  hist.appendChild(el('h2','','5 · Version history'));
  if (!state.runs.length) hist.appendChild(el('p','muted','No runs yet.'));
  state.runs.forEach(r => {
    const row = el('div','list-item' + (state.activeRun && state.activeRun.id===r.id?' active':''));
    row.appendChild(el('h4','', `v${r.version_number} · ${r.pricing_objective}`));
    row.appendChild(el('div','meta', new Date(r.created_at).toLocaleString() + ' · ' + r.status));
    row.onclick = () => { state.activeRun = r; render(); };
    hist.appendChild(row);
  });
  c.appendChild(hist);

  if (state.activeRun) {
    c.appendChild(renderRun(state.activeRun));
  }
  return c;
}

function renderRun(run) {
  const c = el('div','card');
  c.appendChild(el('h2','', `Run v${run.version_number}`));
  const dl = el('a'); dl.href = `/api/runs/${run.id}/download`;
  dl.textContent = '⬇ Download Excel workbook'; c.appendChild(dl);

  const sumLabel = el('h3','','Summary'); sumLabel.style.marginTop = '14px';
  c.appendChild(sumLabel);
  const sum = el('div','summary-box'); sum.textContent = run.summary_markdown || '(no summary)';
  c.appendChild(sum);

  const out = run.output_json || {};
  if ((out.recommendations || []).length) {
    c.appendChild(el('h3','','Recommendations'));
    const tbl = el('table');
    const thead = el('thead'); const trh = el('tr');
    ['Item','Type','Unit','Conservative','Target','Premium','Margin %'].forEach(h => trh.appendChild(el('th','',h)));
    thead.appendChild(trh); tbl.appendChild(thead);
    const tb = el('tbody');
    out.recommendations.forEach(r => {
      const tr = el('tr');
      [r.item_name, r.item_type, r.unit, '$'+r.conservative_price, '$'+r.target_price, '$'+r.premium_price, r.expected_margin_pct+'%'].forEach(v => tr.appendChild(el('td','',v)));
      tb.appendChild(tr);
    });
    tbl.appendChild(tb); c.appendChild(tbl);
  }
  if ((out.scenarios||[]).length) {
    c.appendChild(el('h3','','Scenarios'));
    const tbl = el('table'); const thead=el('thead'); const trh=el('tr');
    ['Scenario','Blended revenue','Blended margin %','Volume','Revenue Δ'].forEach(h => trh.appendChild(el('th','',h)));
    thead.appendChild(trh); tbl.appendChild(thead);
    const tb = el('tbody');
    out.scenarios.forEach(s => {
      const tr = el('tr');
      [s.scenario, '$'+s.blended_revenue, s.blended_margin_pct+'%', s.volume_assumption, '$'+s.revenue_delta_vs_current].forEach(v => tr.appendChild(el('td','',v)));
      tb.appendChild(tr);
    });
    tbl.appendChild(tb); c.appendChild(tbl);
  }
  if ((out.warnings||[]).length) {
    c.appendChild(el('h3','','Warnings'));
    out.warnings.forEach(w => {
      const p = el('div'); p.appendChild(el('span','pill warn',w.severity));
      p.appendChild(document.createTextNode(' ' + w.text));
      c.appendChild(p);
    });
  }
  if ((out.assumptions||[]).length) {
    c.appendChild(el('h3','','Assumptions'));
    out.assumptions.forEach(a => {
      const p = el('div'); p.textContent = '• ' + a.text;
      c.appendChild(p);
    });
  }
  return c;
}

// ---------- helpers ----------
function el(tag, cls='', text='') {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text) e.textContent = text;
  return e;
}
function inputRow(labelText, type) {
  const wrap = el('div');
  wrap.appendChild(el('label','',labelText));
  const input = document.createElement('input');
  input.type = type;
  wrap.appendChild(input);
  return { wrap, input };
}

// -------- init --------
(async function init() {
  if (state.token) {
    try { await refreshWorkspaces(); state.view = 'workspaces'; }
    catch { logout(); return; }
  } else { state.view = 'auth'; }
  render();
})();
