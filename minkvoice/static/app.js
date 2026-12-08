/* MinkVoice — giao diện */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const store = {
  get: (k, d) => { try { const v = localStorage.getItem('mv.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set: (k, v) => localStorage.setItem('mv.' + k, JSON.stringify(v)),
};

let currentJob = null;

/* ---------------- tiện ích ---------------- */
function toast(msg, ok = false) {
  const t = $('#toast');
  t.innerHTML = `<img src="/static/mink/${ok ? 'mung' : 'loi'}.webp" alt=""><span></span>`;
  $('span', t).textContent = msg;
  t.className = 'toast' + (ok ? ' ok' : '');
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.add('hidden'), ok ? 3000 : 9000);
}
function busy(on, text = 'Đang xử lý…', pct = null, onCancel = null) {
  $('#busy').classList.toggle('hidden', !on);
  $('#busy-text').textContent = text;
  $('#busy-bar').parentElement.classList.toggle('hidden', pct === null);
  $('#busy-bar').style.width = `${Math.round((pct || 0) * 100)}%`;
  $('#busy-pct').textContent = pct === null ? '' : `${Math.round(pct * 100)}%`;
  const c = $('#busy-cancel');
  c.classList.toggle('hidden', !onCancel);
  c.disabled = false;
  c.onclick = onCancel ? () => { c.disabled = true; onCancel(); } : null;
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

/* Chạy tác vụ nền: hiện tiến độ %, cho phép huỷ */
async function runTask(url, opts, label) {
  busy(true, label, 0);
  try {
    const { task_id } = await api(url, opts);
    const cancel = () => fetch(`/api/tasks/${task_id}/cancel`, { method: 'POST' });
    for (;;) {
      await sleep(400);
      const t = await api(`/api/tasks/${task_id}`);
      busy(true, t.message || label, t.progress, t.status === 'running' ? cancel : null);
      if (t.status === 'done') return t.result;
      if (t.status === 'error') throw new Error(t.error);
      if (t.status === 'cancelled') throw new Error('Đã huỷ.');
    }
  } finally { busy(false); }
}
const openFolder = body => api('/api/open-folder', {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}),
}).catch(e => toast(e.message));
async function api(url, opts = {}) {
  const res = await fetch(url, opts);
  let data = null;
  try { data = await res.json(); } catch { /* bỏ qua */ }
  if (!res.ok) throw new Error((data && (data.error || data.detail && JSON.stringify(data.detail))) || `Lỗi ${res.status}`);
  return data;
}
const fmtTime = ms => {
  const s = Math.floor(ms / 1000), m = Math.floor(s / 60);
  return `${String(m).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}.${String(Math.floor(ms % 1000 / 100))}`;
};
const fmtDur = ms => {
  const s = Math.round(ms / 1000);
  return s >= 60 ? `${Math.floor(s / 60)} phút ${s % 60} giây` : `${s} giây`;
};
const fileUrl = (job, name, dl) => `/files/jobs/${job}/${encodeURIComponent(name)}${dl ? '?download=1' : ''}`;

/* ---------------- tabs ---------------- */
function showTab(name) {
  $$('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  $$('.panel').forEach(p => p.classList.toggle('active', p.id === 'tab-' + name));
  if (['merge', 'image', 'history'].includes(name)) loadJobs();
  if (name === 'batch') renderBatch();
}
$$('.tab').forEach(b => b.addEventListener('click', () => showTab(b.dataset.tab)));

/* ---------------- giọng đọc ---------------- */
let VOICES = [], VMAP = {}, FXS = [], AGES = {}, REGIONS = {};
const DEFAULT_VOICE = 'edge|vi-VN-HoaiMyNeural';
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const vget = id => VMAP[id] || VMAP[DEFAULT_VOICE] || VOICES[0];
function avatarIcon(v) {
  if (v.fx === 'robot') return 'robot';
  if (v.age === 'tre_em') return 'child';
  if (v.age === 'cao_tuoi') return 'elder';
  if (v.region === 'khac' && v.engine === 'edge') return 'globe';
  return 'person';
}
const avatar = v => `<span class="avatar ${v.gender}">${icon(avatarIcon(v))}</span>`;
const stars = n => `<span class="stars" title="Chất lượng tiếng Việt">${'★'.repeat(n)}${'☆'.repeat(5 - n)}</span>`;
function vtags(v) {
  return [v.gender === 'nu' ? 'Nữ' : 'Nam', AGES[v.age], REGIONS[v.region]]
    .filter(Boolean).map(t => `<span class="tag">${t}</span>`).join('') +
    (v.tier === 'key' ? `<span class="tag key">${v.locked ? 'Cần API key' : 'Cao cấp'}</span>` : '') +
    (v.service === 'offline' && v.locked ? `<span class="tag key">Cần tải về</span>` : '') +
    v.tags.map(t => `<span class="tag key">${t}</span>`).join('');
}
/* tham số gửi lên máy chủ: giọng gốc + chỉnh của giọng nhân vật + chỉnh của người dùng */
function voiceReq(id, rate = 0, pitch = 0, volume = 0, fx = 'auto') {
  const v = vget(id);
  return {
    engine: v.engine, voice: v.voice, volume,
    rate: clamp((v.rate || 0) + rate, -50, 100), pitch: clamp((v.pitch || 0) + pitch, -50, 50),
    fx: fx === 'auto' ? v.fx : fx,
  };
}
function voiceOptions(selected) {
  const groups = {};
  VOICES.filter(v => !v.locked || v.id === selected).forEach(v => (groups[v.group] = groups[v.group] || []).push(v));
  return Object.entries(groups).map(([g, list]) => `<optgroup label="${escapeHtml(g)}">` + list.map(v =>
    `<option value="${escapeHtml(v.id)}" ${v.id === selected ? 'selected' : ''}>${escapeHtml(v.name)}${v.age !== 'thanh_nien' ? ' · ' + AGES[v.age] : ''}</option>`
  ).join('') + '</optgroup>').join('');
}
function renderCurrent() {
  const v = vget($('#voice').value);
  if (!v) return;
  $('#voice-current').innerHTML = `${avatar(v)}<div style="flex:1;min-width:0">
    <div class="vc-name">${escapeHtml(v.name)} ${stars(v.stars)}</div>
    <div>${vtags(v)}</div><div class="vc-meta">${escapeHtml(v.desc)}</div></div>`;
  const fxName = (FXS.find(f => f.id === v.fx) || FXS[0] || {}).name || '';
  $('#fx').options[0].textContent = `Theo giọng đã chọn (${fxName})`;
}
function setMainVoice(id) {
  if (!VMAP[id] || VMAP[id].locked) return;
  if (![...$('#voice').options].some(o => o.value === id)) $('#voice').innerHTML = voiceOptions(id);
  $('#voice').value = id;
  renderCurrent();
  saveSettings();
}

async function loadVoices() {
  const data = await api('/api/voices');
  VOICES = data.voices; FXS = data.fx; AGES = data.ages; REGIONS = data.regions;
  VMAP = Object.fromEntries(VOICES.map(v => [v.id, v]));
  const saved = store.get('settings', {});
  let cur = $('#voice').value || saved.voice || DEFAULT_VOICE;
  if (!VMAP[cur] || VMAP[cur].locked) cur = DEFAULT_VOICE;
  $('#voice').innerHTML = voiceOptions(cur);
  $('#fx').innerHTML = `<option value="auto">Theo giọng đã chọn</option>` +
    FXS.filter(f => f.id).map(f => `<option value="${f.id}">${escapeHtml(f.name)}</option>`).join('') +
    `<option value="">Không hiệu ứng</option>`;
  $('#fx').value = saved.fx ?? 'auto';
  if (!$('#fx').value) $('#fx').value = saved.fx === '' ? '' : 'auto';
  renderCurrent();
  renderSpeakers();
  if (!$('#lib').classList.contains('hidden')) renderLib();
}
$('#voice').addEventListener('change', () => { renderCurrent(); saveSettings(); });
$('#fx').addEventListener('change', saveSettings);

const sliders = [
  ['rate', v => `${v > 0 ? '+' : ''}${v}%`],
  ['pitch', v => `${v > 0 ? '+' : ''}${v} Hz`],
  ['volume', v => `${v > 0 ? '+' : ''}${v}%`],
];
sliders.forEach(([id, f]) => {
  const el = $('#' + id);
  const upd = () => { $(`#${id}-val`).textContent = f(+el.value); updateStats(); saveSettings(); };
  el.addEventListener('input', upd);
});
$('#btn-reset').onclick = () => {
  sliders.forEach(([id]) => { $('#' + id).value = 0; $('#' + id).dispatchEvent(new Event('input')); });
  $('#fx').value = 'auto'; saveSettings();
};

/* ---------------- nhân vật hội thoại ---------------- */
const DEFAULT_SPEAKERS = [
  { name: 'Nữ', voice: 'edge|vi-VN-HoaiMyNeural', rate: 0, pitch: 0 },
  { name: 'Nam', voice: 'edge|vi-VN-NamMinhNeural', rate: 0, pitch: 0 },
  { name: 'Người dẫn', voice: 'p|ke-chuyen', rate: 0, pitch: 0 },
  { name: 'Bé', voice: 'p|be-gai', rate: 0, pitch: 0 },
  { name: 'Ông', voice: 'p|ong-cu', rate: 0, pitch: 0 },
];
let speakers = store.get('speakers', DEFAULT_SPEAKERS);

function renderSpeakers() {
  const list = $('#speaker-list');
  list.innerHTML = '';
  speakers.forEach((sp, i) => {
    if (VOICES.length && (!VMAP[sp.voice] || VMAP[sp.voice].locked)) sp.voice = DEFAULT_VOICE;
    const row = document.createElement('div');
    row.className = 'speaker';
    row.innerHTML = `
      <input value="${escapeHtml(sp.name)}" placeholder="Tên" title="Tên nhân vật">
      <select title="Giọng">${voiceOptions(sp.voice)}</select>
      <input type="number" value="${sp.rate}" min="-50" max="100" step="5" title="Chỉnh tốc độ thêm (%)">
      <button class="ghost" data-a="lib" title="Chọn trong thư viện giọng">${icon('users')}</button>
      <button class="ghost" data-a="del" title="Xoá">${icon('close')}</button>`;
    const [name, voice, rate] = $$('input, select', row);
    name.oninput = () => { sp.name = name.value; store.set('speakers', speakers); };
    voice.onchange = () => { sp.voice = voice.value; store.set('speakers', speakers); };
    rate.oninput = () => { sp.rate = +rate.value || 0; store.set('speakers', speakers); };
    $('[data-a=lib]', row).onclick = () => openLib(i);
    $('[data-a=del]', row).onclick = () => { speakers.splice(i, 1); store.set('speakers', speakers); renderSpeakers(); };
    list.appendChild(row);
  });
}
$('#btn-add-speaker').onclick = () => {
  speakers.push({ name: `Nhân vật ${speakers.length + 1}`, voice: DEFAULT_VOICE, rate: 0, pitch: 0 });
  store.set('speakers', speakers);
  renderSpeakers();
};
$('#dialogue').addEventListener('change', () => {
  $('#speakers').classList.toggle('hidden', !$('#dialogue').checked);
  saveSettings();
});

/* ---------------- thư viện giọng ---------------- */
const lib = { target: 'main', f: { gender: '', age: '', region: '', tier: '', fav: false }, q: '' };
let favs = store.get('favs', []);
const FILTERS = [
  ['gender', 'Giới tính', [['', 'Tất cả'], ['nu', 'Nữ'], ['nam', 'Nam']]],
  ['age', 'Độ tuổi', [['', 'Tất cả'], ['tre_em', 'Trẻ em'], ['thanh_nien', 'Thanh niên'], ['trung_nien', 'Trung niên'], ['cao_tuoi', 'Cao tuổi']]],
  ['region', 'Vùng miền', [['', 'Tất cả'], ['bac', 'Bắc'], ['trung', 'Trung'], ['nam', 'Nam'], ['khac', 'Nước ngoài']]],
  ['tier', 'Nguồn', [['', 'Tất cả'], ['free', 'Miễn phí'], ['key', 'Cao cấp (API key)'], ['offline', 'Offline']]],
];
function openLib(target = 'main') {
  lib.target = target;
  $('#lib').classList.remove('hidden');
  $('#lib-for').textContent = target === 'main' ? 'Chọn giọng đọc chính.'
    : `Chọn giọng cho nhân vật “${speakers[target].name}”.`;
  renderLib();
  setTimeout(() => $('#lib-q').focus(), 50);
}
const closeLib = () => { $('#lib').classList.add('hidden'); libAudio.pause(); };
$('#btn-library').onclick = () => openLib('main');
$('#lib-close').onclick = closeLib;
$('#lib').addEventListener('click', e => { if (e.target.id === 'lib') closeLib(); });
$('#lib-q').addEventListener('input', e => { lib.q = e.target.value; renderLib(); });
function renderLibFilters() {
  $('#lib-filters').innerHTML = FILTERS.map(([k, label, opts]) => `<div class="fg"><span>${label}</span>` +
    opts.map(([v, t]) => `<button data-k="${k}" data-v="${v}" class="${lib.f[k] === v ? 'on' : ''}">${t}</button>`).join('') + '</div>').join('') +
    `<div class="fg"><button data-k="fav" class="${lib.f.fav ? 'on' : ''}">${icon('star')} Yêu thích</button></div>`;
  $$('#lib-filters button').forEach(b => b.onclick = () => {
    if (b.dataset.k === 'fav') lib.f.fav = !lib.f.fav; else lib.f[b.dataset.k] = b.dataset.v;
    renderLib();
  });
}
const fold = s => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd');
function renderLib() {
  renderLibFilters();
  const q = fold(lib.q.trim());
  const cur = lib.target === 'main' ? $('#voice').value : speakers[lib.target]?.voice;
  const list = VOICES.filter(v =>
    (!lib.f.gender || v.gender === lib.f.gender) && (!lib.f.age || v.age === lib.f.age) &&
    (!lib.f.region || v.region === lib.f.region) && (!lib.f.tier || v.tier === lib.f.tier || (lib.f.tier === 'free' && v.tier !== 'key')) &&
    (!lib.f.fav || favs.includes(v.id)) &&
    (!q || fold([v.name, v.desc, v.group, AGES[v.age], REGIONS[v.region], v.gender === 'nu' ? 'nữ' : 'nam'].join(' ')).includes(q)));
  $('#lib-count').textContent = `${list.length} / ${VOICES.length} giọng`;
  let html = '', group = '';
  for (const v of list) {
    if (v.group !== group) { group = v.group; html += `<div class="lib-group">${escapeHtml(group)}</div>`; }
    const fav = favs.includes(v.id);
    html += `<div class="vcard ${v.id === cur ? 'sel' : ''} ${v.locked ? 'locked' : ''}" data-id="${escapeHtml(v.id)}">
      <div class="top">${avatar(v)}<div><div class="nm">${escapeHtml(v.name)}</div>${stars(v.stars)}</div></div>
      <div>${vtags(v)}</div>
      <div class="desc">${escapeHtml(v.desc)}</div>
      <div class="act">${v.locked
        ? (v.service === 'offline' ? `<button data-a="offline">${icon('download')} Tải giọng offline</button>`
          : `<button data-a="key">${icon('key')} Nhập API key</button>`)
        : `<button data-a="play" title="Nghe thử">${icon('play')}</button>`}
        <button data-a="fav" class="fav ${fav ? 'on' : ''}" title="Yêu thích">${icon('star')}</button>
        ${v.locked ? '' : `<button data-a="use" class="use primary">${icon('check')} Chọn</button>`}</div></div>`;
  }
  $('#lib-grid').innerHTML = html || `<div class="lib-empty">Không có giọng nào khớp bộ lọc.</div>`;
  $$('#lib-grid .vcard').forEach(card => {
    const id = card.dataset.id;
    card.querySelectorAll('button').forEach(b => b.onclick = e => {
      e.stopPropagation();
      const a = b.dataset.a;
      if (a === 'use') pickVoice(id);
      else if (a === 'fav') { favs = favs.includes(id) ? favs.filter(x => x !== id) : [...favs, id]; store.set('favs', favs); renderLib(); }
      else if (a === 'play') previewVoice(id, b);
      else if (a === 'offline') { closeLib(); showTab('look'); $('#offline-card').scrollIntoView({ block: 'center' }); }
      else if (a === 'key') { closeLib(); showTab('look'); const inp = $(`#key-${VMAP[id].service}`); if (inp) { inp.scrollIntoView({ block: 'center' }); inp.focus(); } }
    });
    card.ondblclick = () => { if (!VMAP[id].locked) pickVoice(id); };
  });
}
function pickVoice(id) {
  if (lib.target === 'main') setMainVoice(id);
  else { speakers[lib.target].voice = id; store.set('speakers', speakers); renderSpeakers(); }
  closeLib();
  toast(`Đã chọn giọng “${VMAP[id].name}”.`, true);
}
const libAudio = new Audio();
let libPlaying = null;
async function previewVoice(id, btn) {
  if (libPlaying === id && !libAudio.paused) { libAudio.pause(); btn.innerHTML = icon('play'); return; }
  const v = VMAP[id];
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner small"></span>';
  try {
    const text = `Xin chào, mình là ${v.name}. Đây là giọng đọc thử của MinkVoice, hôm nay ngày 15/8, giá chỉ 99.000đ.`;
    const meta = await api('/api/tts', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(buildRequest(text, { voice: voiceReq(id), preview: true, dialogue: false, fmt: 'mp3', split_files: false, dub: 'off' })),
    });
    $$('#lib-grid [data-a=play]').forEach(b => { b.innerHTML = icon('play'); });
    libAudio.src = fileUrl(meta.id, meta.files.audio);
    libAudio.play();
    libPlaying = id;
    btn.innerHTML = icon('stop');
    libAudio.onended = () => { btn.innerHTML = icon('play'); };
  } catch (e) { toast(e.message); btn.innerHTML = icon('play'); } finally { btn.disabled = false; }
}

/* ---------------- API key ---------------- */
/* ---------------- giọng offline ---------------- */
const OFFLINE_NOTE = {
  vivos: 'Bộ giọng cơ bản: 12 nam + 12 nữ, nhiều tông trầm / vừa / cao. Tải khoảng 50 MB (gồm cả chương trình đọc).',
  vais1000: 'Một giọng nữ, mô hình cỡ vừa, âm thanh 22 kHz (cao hơn bộ cơ bản). Tải thêm khoảng 63 MB.',
};
async function loadOffline() {
  const st = await api('/api/offline');
  const box = $('#offline-models');
  if (!st.supported) { box.innerHTML = `<div class="muted">${escapeHtml(st.message)}</div>`; return; }
  box.innerHTML = Object.entries(st.models).map(([id, m]) => `
    <div class="keyrow">
      <div class="kh">${icon('headphones')} ${escapeHtml(m.label)}
        ${m.installed ? `<span class="ok">${icon('check')} Đã cài</span>` : ''}</div>
      <div class="muted small">${escapeHtml(OFFLINE_NOTE[id] || '')}</div>
      <div class="row wrap"><span class="spacer"></span>
        ${m.installed
          ? `<button class="ghost" data-off-del="${id}" title="Gỡ khỏi máy">${icon('trash')} Gỡ</button>`
          : `<button class="primary" data-off-add="${id}">${icon('download')} Tải về (${m.mb} MB)</button>`}</div>
    </div>`).join('');
  $$('[data-off-add]', box).forEach(b => b.onclick = async () => {
    try {
      await runTask('/api/offline/install', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: b.dataset.offAdd }),
      }, 'Đang tải giọng offline…');
      toast('Đã cài giọng offline! Chọn trong thư viện giọng → Nguồn → Offline.', true);
      await loadOffline();
      await loadVoices();
    } catch (e) { toast(e.message); }
  });
  $$('[data-off-del]', box).forEach(b => b.onclick = async () => {
    if (!confirm('Gỡ giọng này khỏi máy? Có thể tải lại bất cứ lúc nào.')) return;
    try {
      await api('/api/offline?model=' + b.dataset.offDel, { method: 'DELETE' });
      await loadOffline();
      await loadVoices();
      toast('Đã gỡ giọng offline.', true);
    } catch (e) { toast(e.message); }
  });
}

async function loadKeys() {
  const { services } = await api('/api/keys');
  $('#keys-list').innerHTML = Object.entries(services).map(([id, s]) => `
    <div class="keyrow">
      <div class="kh">${icon('cloud')} ${escapeHtml(s.name)} ${s.set ? `<span class="ok">${icon('check')} Đã kết nối (${escapeHtml(s.masked)})</span>` : ''}</div>
      <div class="muted small">${escapeHtml(s.hint)}<br>Lấy key tại: <code>${escapeHtml(s.url)}</code></div>
      <div class="row"><input type="password" id="key-${id}" placeholder="${s.set ? 'Nhập key mới để thay' : 'Dán API key vào đây'}" autocomplete="off">
        <button data-save="${id}">${icon('check')} Lưu &amp; kiểm tra</button>
        ${s.set ? `<button class="ghost" data-del="${id}" title="Xoá key">${icon('trash')}</button>` : ''}</div>
      <div class="msg" id="keymsg-${id}"></div>
    </div>`).join('');
  const save = async (id, key) => {
    const msg = $(`#keymsg-${id}`);
    msg.textContent = key ? 'Đang kiểm tra key…' : 'Đang xoá…';
    try {
      const r = await api('/api/keys', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ service: id, key }) });
      await loadKeys();
      $(`#keymsg-${id}`).textContent = r.message;
      if (r.ok && key) toast(r.message, true);
      await loadVoices();
    } catch (e) { msg.textContent = e.message; }
  };
  $$('[data-save]').forEach(b => b.onclick = () => {
    const v = $(`#key-${b.dataset.save}`).value.trim();
    if (!v) { toast('Hãy dán API key trước.'); return; }
    save(b.dataset.save, v);
  });
  $$('[data-del]').forEach(b => b.onclick = () => { if (confirm('Xoá API key này?')) save(b.dataset.del, ''); });
}

/* ---------------- soạn thảo ---------------- */
const TEMPLATES = {
  'Quảng cáo sản phẩm': `Bạn đang tìm một chiếc máy lọc không khí vừa êm, vừa tiết kiệm điện?

Giới thiệu MinkAir X2 — lọc sạch 99,97% bụi mịn PM2.5 chỉ trong 15 phút, phù hợp phòng 40m2.
[ngắt 0.5s]
Chỉ 2.490.000đ, giảm ngay 20% trong tuần này. Đặt hàng ngay hôm nay, giao nhanh trong 2h tại TP.HCM!`,
  'Tin tức': `Chào mừng quý vị đến với bản tin sáng ngày 07/12/2026.

Theo số liệu mới công bố, GDP quý III tăng 7,4% so với cùng kỳ năm trước. Nhiệt độ tại Hà Nội hôm nay dao động từ 18 đến 24°C.

Cảm ơn quý vị đã theo dõi. Hẹn gặp lại trong bản tin tiếp theo.`,
  'Review / tóm tắt phim': `Một người đàn ông bình thường bỗng phát hiện ra mình có thể nghe được suy nghĩ của người khác.
[ngắt 0.5s]
Nhưng món quà ấy nhanh chóng biến thành lời nguyền, khi anh nghe thấy một âm mưu có thể thay đổi cả thành phố...

Hãy cùng mình tóm tắt bộ phim này chỉ trong 5 phút nhé!`,
  'Hội thoại gia đình (nhiều giọng)': `Người dẫn: Chiều chủ nhật, cả nhà quây quần bên mâm cơm.
Bé: Ông ơi, hồi xưa ông đi học có xa không ạ?
Ông: Xa lắm cháu ạ. Ngày ấy ông phải đi bộ hơn 5km, qua cả một con sông.
Nữ: Thế nên con phải chăm học, đừng phụ công ông nhé!
Nam: Cuối tuần này cả nhà mình về quê thăm ngôi trường cũ của ông đi.
[ngắt 0.7s]
Bé: Yeah! Con đi, con đi!`,
  'Kể chuyện / audio truyện': `Ngày xửa ngày xưa, ở một làng nhỏ ven sông, có một cô bé tên là Mai.

Mỗi sáng, Mai đều dậy từ lúc 5h để giúp mẹ ra chợ bán rau. [ngắt 0.7s] Một hôm, trên đường đi, cô bé nhặt được một chiếc hộp gỗ nhỏ, bên trong phát ra ánh sáng lấp lánh...`,
  'Video hướng dẫn': `Xin chào các bạn! Trong video hôm nay, mình sẽ hướng dẫn các bạn 3 bước để tạo giọng đọc cho video.

Bước 1: dán kịch bản vào ô văn bản.
Bước 2: chọn giọng đọc và tốc độ phù hợp.
Bước 3: bấm Tạo giọng nói, rồi ghép vào video của bạn.

Nếu thấy hữu ích, đừng quên like và đăng ký kênh nhé!`,
};
$('#template').innerHTML += Object.keys(TEMPLATES).map(k => `<option>${k}</option>`).join('');
$('#template').onchange = e => {
  const k = e.target.value;
  if (!k) return;
  const ta = $('#text');
  if (ta.value.trim() && !confirm('Thay văn bản hiện tại bằng mẫu?')) { e.target.value = ''; return; }
  ta.value = TEMPLATES[k];
  if (k.startsWith('Hội thoại')) { $('#dialogue').checked = true; $('#dialogue').dispatchEvent(new Event('change')); }
  e.target.value = '';
  updateStats();
};

$$('[data-insert]').forEach(b => b.onclick = () => {
  const ta = $('#text');
  const s = ta.selectionStart, e = ta.selectionEnd;
  const ins = ' ' + b.dataset.insert + ' ';
  ta.value = ta.value.slice(0, s) + ins + ta.value.slice(e);
  ta.focus();
  ta.selectionStart = ta.selectionEnd = s + ins.length;
  updateStats();
});
$('#btn-clear').onclick = () => { if (confirm('Xoá toàn bộ văn bản?')) { $('#text').value = ''; updateStats(); } };

function updateStats() {
  const text = $('#text').value;
  const clean = text.replace(/\[[^\]]*\]/g, ' ');
  const words = (clean.match(/[\p{L}\p{N}]+/gu) || []).length;
  const pauses = [...text.matchAll(/\[\s*(?:ngắt|dừng|nghỉ|pause|break)\s*(\d+(?:[.,]\d+)?)\s*(ms|s)?/gi)]
    .reduce((a, m) => a + (m[2] === 'ms' ? +m[1].replace(',', '.') / 1000 : +m[1].replace(',', '.')), 0);
  const rate = 1 + (+$('#rate').value) / 100;
  const sec = words / (3.6 * rate) + pauses;
  $('#stats').textContent = `${text.length.toLocaleString('vi')} ký tự · ${words.toLocaleString('vi')} từ · ~${fmtDur(sec * 1000)}`;
  store.set('draft', text);
}
$('#text').addEventListener('input', updateStats);

$('#btn-preview-norm').onclick = async () => {
  const box = $('#norm-preview');
  if (!box.classList.contains('hidden')) { box.classList.add('hidden'); return; }
  try {
    const data = await api('/api/normalize', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: $('#text').value, custom_dict: dictEntries(), normalize: $('#normalize').checked }),
    });
    box.textContent = data.text || '(trống)';
    box.classList.remove('hidden');
  } catch (e) { toast(e.message); }
};

/* ---------------- cài đặt ---------------- */
function saveSettings() {
  store.set('settings', {
    voice: $('#voice').value, fx: $('#fx').value, dubSpeed: $('#dub-speed').value, rate: +$('#rate').value, pitch: +$('#pitch').value, volume: +$('#volume').value,
    normalize: $('#normalize').checked, loudnorm: $('#loudnorm').checked, paraPause: $('#para-pause').value,
    dialogue: $('#dialogue').checked, showSpeaker: $('#show-speaker').checked, fmt: $('#fmt').value,
    subMax: $('#sub-max').value, split: $('#split-files').checked,
  });
}
function loadSettings() {
  const s = store.get('settings', {});
  if (s.rate !== undefined) { $('#rate').value = s.rate; $('#pitch').value = s.pitch; $('#volume').value = s.volume; }
  sliders.forEach(([id, f]) => { $(`#${id}-val`).textContent = f(+$('#' + id).value); });
  if (s.normalize !== undefined) $('#normalize').checked = s.normalize;
  if (s.loudnorm !== undefined) $('#loudnorm').checked = s.loudnorm;
  if (s.paraPause) $('#para-pause').value = s.paraPause;
  $('#dialogue').checked = !!s.dialogue;
  $('#speakers').classList.toggle('hidden', !s.dialogue);
  $('#show-speaker').checked = !!s.showSpeaker;
  if (s.fmt) $('#fmt').value = s.fmt;
  if (s.subMax) $('#sub-max').value = s.subMax;
  $('#split-files').checked = !!s.split;
  if (s.dubSpeed) $('#dub-speed').value = s.dubSpeed;
  $('#text').value = store.get('draft', '');
  updateStats();
}
['#dub-speed', '#normalize', '#loudnorm', '#para-pause', '#show-speaker', '#fmt', '#sub-max', '#split-files']
  .forEach(s => $(s).addEventListener('change', saveSettings));

function buildRequest(text, extra = {}) {
  return {
    text,
    title: $('#title').value,
    voice: voiceReq($('#voice').value, +$('#rate').value, +$('#pitch').value, +$('#volume').value, $('#fx').value),
    dialogue: $('#dialogue').checked,
    speakers: speakers.filter(s => s.name.trim()).map(s => ({ name: s.name, ...voiceReq(s.voice, s.rate || 0, s.pitch || 0) })),
    normalize: $('#normalize').checked,
    custom_dict: dictEntries(),
    paragraph_pause_ms: +$('#para-pause').value,
    fmt: $('#fmt').value,
    loudnorm: $('#loudnorm').checked,
    split_files: $('#split-files').checked,
    sub_max_chars: +$('#sub-max').value,
    show_speaker: $('#show-speaker').checked,
    dub: 'auto',
    dub_max_speed: +$('#dub-speed').value,
    ...extra,
  };
}

/* ---------------- tạo giọng ---------------- */
$('#btn-sample').onclick = async () => {
  const sample = 'Xin chào, đây là giọng đọc thử của MinkVoice. Hôm nay là ngày 15/8, giá chỉ 99.000đ.';
  const btn = $('#btn-sample');
  btn.disabled = true;
  try {
    const meta = await api('/api/tts', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(buildRequest(sample, { preview: true, dialogue: false, fmt: 'mp3', split_files: false, dub: 'off' })),
    });
    const a = $('#sample-audio');
    a.src = fileUrl(meta.id, meta.files.audio);
    a.classList.remove('hidden');
    a.play();
  } catch (e) { toast(e.message); } finally { btn.disabled = false; }
};

$('#btn-generate').onclick = async () => {
  const text = $('#text').value;
  if (!text.trim()) { toast('Hãy nhập văn bản trước.'); return; }
  try {
    const meta = await runTask('/api/tts', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(buildRequest(text)),
    }, 'Đang tạo giọng nói…');
    showResult(meta);
    toast('Đã tạo xong giọng nói!', true);
    mink('mung', `Xong rồi! ${fmtDur(meta.duration_ms)} giọng đọc và ${meta.cues.length} câu phụ đề. Bấm vào từng câu để nghe lại nhé.`);
  } catch (e) { toast(e.message); }
};

function showResult(meta) {
  currentJob = meta;
  $('#result').classList.remove('hidden');
  $('#result-title').textContent = meta.title;
  $('#result-info').textContent = `${fmtDur(meta.duration_ms)} · ${meta.cues.length} câu phụ đề · ${meta.created}`;
  const f = meta.files;
  $('#player').src = fileUrl(meta.id, f.audio);
  $('#dl-audio').href = fileUrl(meta.id, f.audio, 1);
  $('#dl-srt').href = fileUrl(meta.id, f.srt, 1);
  $('#dl-vtt').href = fileUrl(meta.id, f.vtt, 1);
  $('#dl-zip').href = fileUrl(meta.id, f.zip, 1);
  const box = $('#cues');
  box.innerHTML = '';
  activeCue = -1;
  const frag = document.createDocumentFragment();
  meta.cues.forEach(c => {
    const d = document.createElement('div');
    d.className = 'cue';
    d.innerHTML = `<time>${fmtTime(c.start)}</time><div>${c.speaker && meta.speakers.length ? `<span class="spk">${escapeHtml(c.speaker)}</span>` : ''}${escapeHtml(c.text)}</div>`;
    d.onclick = () => { $('#player').currentTime = c.start / 1000; $('#player').play(); };
    frag.appendChild(d);
  });
  box.appendChild(frag);
  $('#result').scrollIntoView({ behavior: 'smooth', block: 'start' });
}
let activeCue = -1;
$('#player').addEventListener('timeupdate', () => {
  if (!currentJob) return;
  const t = $('#player').currentTime * 1000, cues = currentJob.cues;
  let lo = 0, hi = cues.length - 1, idx = -1;  // tìm nhị phân: mượt cả khi có hàng nghìn câu
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (cues[mid].start <= t) { idx = mid; lo = mid + 1; } else hi = mid - 1;
  }
  if (idx >= 0 && t >= cues[idx].end) idx = -1;
  if (idx === activeCue) return;
  const box = $('#cues');
  if (activeCue >= 0 && box.children[activeCue]) box.children[activeCue].classList.remove('active');
  if (idx >= 0 && box.children[idx]) {
    box.children[idx].classList.add('active');
    box.children[idx].scrollIntoView({ block: 'nearest' });
  }
  activeCue = idx;
});
const escapeHtml = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

$('#go-merge').onclick = () => { showTab('merge'); };
$('#open-job').onclick = () => currentJob && openFolder({ job_id: currentJob.id });
$('#btn-folder').onclick = () => openFolder({});
$('#btn-exit').onclick = async () => {
  if (!confirm('Thoát MinkVoice?')) return;
  try { await fetch('/api/shutdown', { method: 'POST' }); } catch { /* đã tắt */ }
  document.body.innerHTML = '<p style="text-align:center;margin-top:20vh">MinkVoice đã tắt. Bạn có thể đóng cửa sổ này.</p>';
};
$('#go-image').onclick = () => { showTab('image'); };

/* ---------------- lịch sử + chọn giọng cho video ---------------- */
async function loadJobs() {
  let jobs = [];
  try { jobs = (await api('/api/jobs')).jobs; } catch (e) { toast(e.message); return; }
  const opts = jobs.length
    ? jobs.map(j => `<option value="${j.id}">${escapeHtml(j.title)} — ${fmtDur(j.duration_ms)} (${j.created})</option>`).join('')
    : '<option value="">Chưa có giọng nói nào — hãy tạo ở tab đầu tiên</option>';
  $$('.job-select').forEach(sel => {
    const prev = sel.value;
    sel.innerHTML = opts;
    if (currentJob && jobs.some(j => j.id === currentJob.id)) sel.value = currentJob.id;
    else if (prev && jobs.some(j => j.id === prev)) sel.value = prev;
  });
  const list = $('#history-list');
  list.innerHTML = jobs.length ? '' : `<div class="empty"><img class="mink-img" src="/static/mink/ngu.webp" alt="">
    <span class="muted">Chưa có bản ghi nào… Mink ngủ một chút đây. Tạo giọng nói đầu tiên ở tab “Tạo giọng nói” nhé!</span></div>`;
  jobs.forEach(j => {
    const el = document.createElement('div');
    el.className = 'hist';
    el.innerHTML = `
      <div><div class="t">${escapeHtml(j.title)}</div>
        <div class="muted small">${j.created} · ${fmtDur(j.duration_ms)} · ${j.chars.toLocaleString('vi')} ký tự</div></div>
      <div class="actions">
        <button class="small" data-a="open">${icon('play')} Mở lại</button>
        <button class="small" data-a="folder" title="Mở thư mục">${icon('folder')}</button>
        <a class="btn small" href="${fileUrl(j.id, j.files.audio, 1)}">${icon('download')} Âm thanh</a>
        <a class="btn small" href="${fileUrl(j.id, j.files.srt, 1)}">${icon('cc')} SRT</a>
        <a class="btn small" href="${fileUrl(j.id, j.files.zip, 1)}">${icon('box')} ZIP</a>
        <button class="small" data-a="del" title="Xoá">${icon('trash')}</button>
      </div>
      <audio controls preload="none" src="${fileUrl(j.id, j.files.audio)}"></audio>`;
    $('[data-a=open]', el).onclick = async () => {
      const meta = await api('/api/jobs/' + j.id);
      $('#text').value = meta.text;
      $('#title').value = meta.title;
      updateStats();
      showTab('tts');
      showResult(meta);
    };
    $('[data-a=folder]', el).onclick = () => openFolder({ job_id: j.id });
    $('[data-a=del]', el).onclick = async () => {
      if (!confirm('Xoá bản ghi này?')) return;
      await api('/api/jobs/' + j.id, { method: 'DELETE' });
      if (currentJob && currentJob.id === j.id) currentJob = null;
      loadJobs();
    };
    list.appendChild(el);
  });
}
$('#btn-refresh').onclick = loadJobs;

/* ---------------- kéo thả file ---------------- */
function setupDrop(labelSel) {
  const label = $(labelSel);
  const input = $('input', label);
  const span = $('span', label);
  const def = span.textContent;
  const upd = () => {
    const f = input.files[0];
    label.classList.toggle('has-file', !!f);
    span.textContent = f ? `✔ ${f.name} (${(f.size / 1048576).toFixed(1)} MB)` : def;
  };
  input.addEventListener('change', upd);
  label.addEventListener('dragover', e => { e.preventDefault(); label.classList.add('over'); });
  label.addEventListener('dragleave', () => label.classList.remove('over'));
  label.addEventListener('drop', e => {
    e.preventDefault();
    label.classList.remove('over');
    if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; upd(); }
  });
}
setupDrop('#merge-drop');
setupDrop('#img-drop');

$$('.substyle').forEach(box => {
  box.appendChild($('#substyle-tpl').content.cloneNode(true));
  if (box.dataset.prefix === 'img') {
    $('[name=position]', box).value = 'middle';
    $('[name=box]', box).checked = true;
  }
});
function subFields(prefix, fd) {
  const box = $(`.substyle[data-prefix=${prefix}]`);
  fd.append('sub_mode', $('[name=mode]', box).value);
  fd.append('sub_position', $('[name=position]', box).value);
  fd.append('sub_size', $('[name=size]', box).value || 0);
  fd.append('sub_color', $('[name=color]', box).value);
  fd.append('sub_box', $('[name=box]', box).checked);
}

[['mv-voice', '%'], ['mv-orig', '%'], ['mv-music', '%'], ['img-music-vol', '%', 'img-music-val']].forEach(([id, u, valId]) => {
  const el = $('#' + id);
  el.addEventListener('input', () => { $('#' + (valId || id + '-val')).textContent = el.value + u; });
});

/* ---------------- ghép video ---------------- */
$('#btn-merge').onclick = async () => {
  const job = $('#merge-job').value;
  const video = $('#merge-video').files[0];
  if (!job) { toast('Chưa có giọng nói — hãy tạo ở tab “Tạo giọng nói”.'); return; }
  if (!video) { toast('Hãy chọn video cần ghép.'); return; }
  const fd = new FormData();
  fd.append('job_id', job);
  fd.append('video', video);
  const music = $('#merge-music').files[0];
  if (music) fd.append('music', music);
  fd.append('voice_volume', $('#mv-voice').value / 100);
  fd.append('original_volume', $('#mv-orig').value / 100);
  fd.append('music_volume', $('#mv-music').value / 100);
  fd.append('duck', $('#mv-duck').checked);
  fd.append('voice_delay', $('#mv-delay').value || 0);
  fd.append('fit', $('#mv-fit').value);
  fd.append('max_height', $('#mv-height').value);
  subFields('mv', fd);
  try {
    const r = await runTask('/api/video/merge', { method: 'POST', body: fd }, 'Đang tải video lên…');
    $('#merge-result').classList.remove('hidden');
    $('#merge-player').src = r.url;
    $('#merge-dl').href = r.url + '?download=1';
    $('#merge-open').onclick = () => openFolder({ video_id: r.video_id });
    $('#merge-result').scrollIntoView({ behavior: 'smooth' });
    toast('Ghép video xong!', true);
  } catch (e) { toast(e.message); }
};

/* ---------------- video từ ảnh ---------------- */
$('#btn-image').onclick = async () => {
  const job = $('#img-job').value;
  if (!job) { toast('Chưa có giọng nói — hãy tạo ở tab “Tạo giọng nói”.'); return; }
  const fd = new FormData();
  fd.append('job_id', job);
  const img = $('#img-file').files[0];
  if (img) fd.append('image', img);
  const music = $('#img-music').files[0];
  if (music) fd.append('music', music);
  fd.append('aspect', $('#img-aspect').value);
  fd.append('bg_color', $('#img-bg').value);
  fd.append('zoom', $('#img-zoom').checked);
  fd.append('music_volume', $('#img-music-vol').value / 100);
  subFields('img', fd);
  try {
    const r = await runTask('/api/video/from-image', { method: 'POST', body: fd }, 'Đang dựng video…');
    $('#image-result').classList.remove('hidden');
    $('#image-player').src = r.url;
    $('#image-dl').href = r.url + '?download=1';
    $('#image-open').onclick = () => openFolder({ video_id: r.video_id });
    $('#image-result').scrollIntoView({ behavior: 'smooth' });
    toast('Tạo video xong!', true);
  } catch (e) { toast(e.message); }
};

/* ---------------- từ điển phát âm ---------------- */
const DEFAULT_DICT = [
  { from: 'YouTube', to: 'diu túp' },
  { from: 'TikTok', to: 'tích tóc' },
  { from: 'Facebook', to: 'phây búc' },
  { from: 'Shopee', to: 'sốp pi' },
  { from: 'livestream', to: 'lai trim' },
  { from: 'review', to: 'ri viu' },
  { from: 'video', to: 'vi đi ô' },
  { from: 'online', to: 'on lai' },
  { from: 'sale', to: 'seo' },
  { from: 'iPhone', to: 'ai phôn' },
  { from: 'MinkVoice', to: 'minh voi' },
];
let dict = store.get('dict', DEFAULT_DICT);
const dictEntries = () => dict.filter(d => d.from.trim());
function renderDict() {
  const body = $('#dict-body');
  body.innerHTML = '';
  dict.forEach((d, i) => {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td><input type="text" value="${escapeHtml(d.from)}"></td>
      <td><input type="text" value="${escapeHtml(d.to)}"></td><td><button class="ghost" title="Xoá">${icon('close')}</button></td>`;
    const [a, b] = $$('input', tr);
    a.oninput = () => { d.from = a.value; store.set('dict', dict); };
    b.oninput = () => { d.to = b.value; store.set('dict', dict); };
    $('button', tr).onclick = () => { dict.splice(i, 1); store.set('dict', dict); renderDict(); };
    body.appendChild(tr);
  });
}
$('#btn-dict-add').onclick = () => { dict.push({ from: '', to: '' }); store.set('dict', dict); renderDict(); $$('#dict-body input').at(-2).focus(); };
$('#btn-dict-reset').onclick = () => { if (confirm('Khôi phục từ điển mẫu? (mất các từ bạn đã thêm)')) { dict = structuredClone(DEFAULT_DICT); store.set('dict', dict); renderDict(); } };
$('#btn-dict-export').onclick = () => {
  const blob = new Blob([JSON.stringify(dict, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'tu-dien-phat-am.json';
  a.click();
};
$('#dict-import').onchange = async e => {
  try {
    const data = JSON.parse(await e.target.files[0].text());
    if (!Array.isArray(data)) throw new Error();
    dict = data.filter(d => d && typeof d.from === 'string').map(d => ({ from: d.from, to: String(d.to || '') }));
    store.set('dict', dict);
    renderDict();
    toast(`Đã nhập ${dict.length} từ.`, true);
  } catch { toast('File từ điển không hợp lệ.'); }
};

/* ---------------- linh vật Mink ---------------- */
const TIPS = [
  'Mẹo: dòng trống giữa hai đoạn tạo một nhịp nghỉ. Muốn dừng lâu hơn thì chèn [ngắt 1s].',
  'Mẹo: bấm “Xem văn bản sẽ đọc” để kiểm tra cách đọc số, ngày tháng và tiền.',
  'Mẹo: có từ đọc sai? Thêm vào tab Từ điển phát âm rồi tạo lại, các câu cũ được lấy từ bộ nhớ nên rất nhanh.',
  'Mẹo: bật “Hội thoại nhiều giọng” rồi viết Nam: … / Nữ: … để mỗi người một giọng.',
  'Mẹo: video TikTok nên chọn phụ đề “Ngắn — 50 ký tự” trong mục Nâng cao.',
  'Mẹo: máy yếu thì bật “Chế độ nhẹ” trong tab Cài đặt.',
  'Mẹo: bấm “Thư viện giọng” (Ctrl+L) để lọc giọng theo nam/nữ, trẻ em, người già, vùng miền và nghe thử.',
  'Mẹo: kéo thả file .srt vào ô văn bản để lồng tiếng đúng mốc thời gian của phụ đề.',
  'Mẹo: mục “Hiệu ứng giọng” biến mọi giọng thành loa phường, radio, robot, thì thầm…',
  'Mẹo: kéo thả file Word (.docx) hoặc .txt vào ô văn bản để nhập nhanh kịch bản.',
  'Mẹo: Ctrl+Enter để tạo giọng nói ngay, không cần chuột.',
];
function mink(pose, text) {
  $('#tip-img').src = `/static/mink/${pose}.webp`;
  $('#tip-text').textContent = text;
}
const randomTip = () => mink('nghi', TIPS[Math.floor(Math.random() * TIPS.length)]);

/* ---------------- giao diện (theme) ---------------- */
const THEMES = [
  ['auto', 'Tự động', 'Theo sáng/tối của Windows'],
  ['dem', 'Đêm', 'Tối, dịu mắt (mặc định)'],
  ['vietnam', 'Việt Nam', 'Giấy dó, đỏ cờ, vàng sao'],
  ['sen', 'Sen & Lúa', 'Xanh ngọc, hồng sen'],
  ['kawaii', 'Kawaii tím', 'Pastel, bo tròn dễ thương'],
  ['demsao', 'Đêm sao', 'Trời sao, hồng & xanh pastel'],
  ['anime', 'Hoàng hôn Anime', 'Tím chiều, hồng anh đào'],
  ['neon', 'Neon Cyber', 'Đen, lưới phát sáng'],
  ['neu', 'Neumorphism Be', 'Khối nổi mềm, xanh rêu'],
  ['hoanghon', 'Hoàng hôn núi', 'Mận chín, cam ấm'],
  ['glass', 'Kính trong', 'Glassmorphism xanh băng'],
  ['pastel', 'Pastel mơ màng', 'Màu nước, ánh nắng'],
];
let appear = Object.assign({}, window.MV_APPEAR_DEFAULT, store.get('appearance', {}));
function saveAppear() { store.set('appearance', appear); window.applyAppearance(appear); syncAppearUI(); }
function renderThemes() {
  $('#theme-grid').innerHTML = THEMES.map(([id, name, desc]) => {
    const t = id === 'auto' ? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dem' : 'glass') : id;
    return `<button class="theme-card" data-id="${id}" data-theme="${t}">
      <div class="tc-bg"><div class="tc-top"><i></i><i></i><i></i></div>
        <div class="tc-panel"><div class="tc-ics">${['mic', 'film', 'headphones', 'star'].map(n => `<span class="badge-ic">${icon(n)}</span>`).join('')}</div><div class="tc-line"></div><div class="tc-line s"></div><div class="tc-btn"></div></div></div>
      <span class="tc-name">${name}<small>${desc}</small></span></button>`;
  }).join('');
  $$('.theme-card').forEach(c => c.onclick = () => { appear.theme = c.dataset.id; saveAppear(); });
}
function syncAppearUI() {
  $$('.theme-card').forEach(c => c.classList.toggle('selected', c.dataset.id === appear.theme));
  const r = appear.radius;
  $('#ap-radius').value = r === null ? parseInt(getComputedStyle(document.documentElement).getPropertyValue('--radius')) || 14 : r;
  $('#ap-radius-val').textContent = r === null ? 'Theo chủ đề' : `${r}px`;
  $('#ap-fs').value = appear.fs;
  $('#ap-font').value = appear.font;
  $('#wall-dim').value = appear.dim;
  $('#wall-dim-val').textContent = `${appear.dim}%`;
  $('#wall-blur').checked = appear.blur;
  $('#ap-lite').checked = appear.lite;
  $('#ap-mink').checked = appear.mink;
  const wall = store.get('wall', null);
  const pv = $('#wall-preview');
  pv.style.backgroundImage = wall ? `url("${wall}")` : '';
  pv.textContent = wall ? '' : 'Chưa có ảnh nền';
}
$('#ap-radius').oninput = e => { appear.radius = +e.target.value; saveAppear(); };
$('#ap-fs').onchange = e => { appear.fs = +e.target.value; saveAppear(); };
$('#ap-font').onchange = e => { appear.font = e.target.value; saveAppear(); };
$('#wall-dim').oninput = e => { appear.dim = +e.target.value; saveAppear(); };
$('#wall-blur').onchange = e => { appear.blur = e.target.checked; saveAppear(); };
$('#ap-lite').onchange = e => { appear.lite = e.target.checked; saveAppear(); };
$('#ap-mink').onchange = e => { appear.mink = e.target.checked; saveAppear(); };
$('#btn-shortcut').onclick = () => api('/api/shortcut', { method: 'POST' })
  .then(() => toast('Đã tạo lối tắt MinkVoice ngoài Desktop!', true)).catch(e => toast(e.message));
$('#ap-reset').onclick = () => { appear = Object.assign({}, window.MV_APPEAR_DEFAULT); saveAppear(); };
$('#wall-remove').onclick = () => { localStorage.removeItem('mv.wall'); saveAppear(); };
$('#wall-file').onchange = async e => {
  const f = e.target.files[0];
  if (!f) return;
  try {
    // Thu nhỏ ảnh còn tối đa 1920px, nén JPEG -> nhẹ, nền vẽ nhanh
    const img = await createImageBitmap(f);
    const k = Math.min(1, 1920 / Math.max(img.width, img.height));
    const cv = document.createElement('canvas');
    cv.width = Math.round(img.width * k);
    cv.height = Math.round(img.height * k);
    cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
    store.set('wall', cv.toDataURL('image/jpeg', 0.82));
    saveAppear();
    toast('Đã đặt ảnh nền!', true);
  } catch { toast('Không đọc được ảnh này, hãy thử ảnh JPG/PNG khác.'); }
  e.target.value = '';
};

/* ---------------- nhập file & lồng tiếng theo phụ đề ---------------- */
const SUB_RE = /^﻿?\s*(WEBVTT|\d+\s*\r?\n\s*(\d{1,2}:)?\d{1,2}:\d{2}[,.]\d{1,3}\s*-->|(\d{1,2}:)?\d{1,2}:\d{2}[,.]\d{1,3}\s*-->)/;
function updateDubBar() {
  const text = $('#text').value;
  const on = SUB_RE.test(text);
  $('#dub-bar').classList.toggle('hidden', !on);
  if (on) {
    const n = (text.match(/-->/g) || []).length;
    const last = [...text.matchAll(/-->\s*((\d{1,2}):)?(\d{1,2}):(\d{2})/g)].pop();
    const end = last ? (+(last[2] || 0) * 3600 + +last[3] * 60 + +last[4]) * 1000 : 0;
    $('#dub-info').textContent = `${n} câu thoại, dài ${fmtDur(end)}`;
  }
}
$('#text').addEventListener('input', () => { clearTimeout(updateDubBar._t); updateDubBar._t = setTimeout(updateDubBar, 250); });
async function importFile(f) {
  if (!f) return;
  const fd = new FormData();
  fd.append('file', f);
  try {
    const r = await api('/api/import', { method: 'POST', body: fd });
    const ta = $('#text');
    if (ta.value.trim() && !confirm(`Thay văn bản hiện tại bằng nội dung của “${f.name}”?`)) return;
    ta.value = r.text;
    if (!$('#title').value) $('#title').value = f.name.replace(/\.[^.]+$/, '');
    updateStats(); updateDubBar();
    toast(r.subtitles ? `Đã nhập phụ đề “${f.name}” — sẽ lồng tiếng đúng mốc thời gian.` : `Đã nhập “${f.name}”.`, true);
    mink(r.subtitles ? 'doc' : 'mung', r.subtitles
      ? 'File phụ đề nè! Mình sẽ đọc từng câu đúng thời điểm, câu nào dài quá thì đọc nhanh hơn một chút.'
      : `Đã nhập ${r.text.length.toLocaleString('vi')} ký tự. Kiểm tra lại rồi bấm Tạo giọng nói nhé!`);
  } catch (e) { toast(e.message); }
}
$('#import-file').onchange = e => { importFile(e.target.files[0]); e.target.value = ''; };
{
  const ta = $('#text');
  ta.addEventListener('dragover', e => { if ([...e.dataTransfer.types].includes('Files')) { e.preventDefault(); ta.classList.add('dragover'); } });
  ta.addEventListener('dragleave', () => ta.classList.remove('dragover'));
  ta.addEventListener('drop', e => {
    ta.classList.remove('dragover');
    if (e.dataTransfer.files.length) { e.preventDefault(); importFile(e.dataTransfer.files[0]); }
  });
}

/* ---------------- tạo hàng loạt ---------------- */
let batch = [];
const BATCH_MAX = 200;
function batchVoiceLabel() {
  const v = VMAP[$('#voice').value];
  const fxOpt = $('#fx').value && $('#fx').selectedOptions[0];
  const parts = [`Giọng: ${v ? v.name : 'chưa chọn'}`];
  if (fxOpt) parts.push(fxOpt.textContent);
  if ($('#dialogue').checked) parts.push('hội thoại nhiều giọng');
  parts.push('định dạng ' + $('#fmt').value.toUpperCase());
  return parts.join(' · ');
}
function renderBatch() {
  const box = $('#batch-list');
  $('#batch-voice').textContent = batchVoiceLabel();
  const chars = batch.reduce((a, b) => a + b.text.length, 0);
  $('#batch-count').textContent = batch.length ? `${batch.length} mục · ${chars.toLocaleString('vi')} ký tự` : '';
  $('#batch-run').disabled = !batch.length;
  if (!batch.length) {
    box.innerHTML = `<div class="batch-empty">${icon('upload')}
      <span class="muted">Kéo thả file vào đây, hoặc bấm “Thêm file”. Chọn được nhiều file một lúc.</span></div>`;
    return;
  }
  box.innerHTML = '';
  batch.forEach((it, i) => {
    const row = document.createElement('div');
    row.className = 'brow';
    row.innerHTML = `<span class="bnum">${i + 1}</span>
      <div class="bmain"><input type="text" maxlength="200" placeholder="Tên file">
        <div class="muted small bsnip"></div></div>
      <span class="muted small bmeta">${it.text.length.toLocaleString('vi')} ký tự${it.subs ? ' <span class="tag key">phụ đề</span>' : ''}</span>
      <button class="ghost small" data-a="up" title="Đưa lên trên">${icon('arrow', 'up')}</button>
      <button class="ghost small" data-a="del" title="Bỏ khỏi danh sách">${icon('close')}</button>`;
    const inp = $('input', row);
    inp.value = it.title;
    inp.oninput = () => { it.title = inp.value; };
    const snip = it.subs  // phụ đề: chỉ hiện lời thoại, bỏ số thứ tự và mốc thời gian
      ? it.text.split('\n').filter(l => l.trim() && !/^\s*(\d+|WEBVTT.*|.*-->.*)\s*$/.test(l)).join(' ')
      : it.text;
    $('.bsnip', row).textContent = snip.replace(/\s+/g, ' ').slice(0, 160);
    const up = $('[data-a=up]', row);
    up.disabled = i === 0;
    up.onclick = () => { [batch[i - 1], batch[i]] = [batch[i], batch[i - 1]]; renderBatch(); };
    $('[data-a=del]', row).onclick = () => { batch.splice(i, 1); renderBatch(); };
    box.appendChild(row);
  });
}
function batchAdd(title, text) {
  if (!text.trim()) return false;
  if (batch.length >= BATCH_MAX) { toast(`Tối đa ${BATCH_MAX} mục mỗi lượt.`); return false; }
  batch.push({ title: title.slice(0, 200), text, subs: SUB_RE.test(text) });
  return true;
}
async function batchFiles(files) {
  let n = 0;
  const errs = [];
  for (const f of files) {
    const fd = new FormData();
    fd.append('file', f);
    try {
      const r = await api('/api/import', { method: 'POST', body: fd });
      if (batchAdd(f.name.replace(/\.[^.]+$/, ''), r.text)) n++;
      else if (!r.text.trim()) errs.push(`${f.name}: file trống`);
    } catch (e) { errs.push(`${f.name}: ${e.message}`); }
  }
  renderBatch();
  if (errs.length) toast('Không nhập được ' + errs.join('; '));
  else if (n) toast(`Đã thêm ${n} file.`, true);
}
$('#batch-files').onchange = e => { batchFiles([...e.target.files]); e.target.value = ''; };
{
  const zone = $('#tab-batch'), list = $('#batch-list');
  zone.addEventListener('dragover', e => {
    if ([...e.dataTransfer.types].includes('Files')) { e.preventDefault(); list.classList.add('dragover'); }
  });
  zone.addEventListener('dragleave', e => { if (!zone.contains(e.relatedTarget)) list.classList.remove('dragover'); });
  zone.addEventListener('drop', e => {
    list.classList.remove('dragover');
    if (e.dataTransfer.files.length) { e.preventDefault(); batchFiles([...e.dataTransfer.files]); }
  });
}
$('#batch-from-text').onclick = () => {
  const parts = $('#text').value.split(/^[ \t]*-{3,}[ \t]*$/m).map(p => p.trim()).filter(Boolean);
  if (!parts.length) { toast('Ô soạn thảo đang trống.'); return; }
  const base = $('#title').value.trim();
  let n = 0;
  parts.forEach((p, i) => {
    const first = p.split('\n')[0].replace(/^[#\s]+/, '').trim().slice(0, 60);
    const title = parts.length > 1 ? (first || `${base || 'Phần'} ${i + 1}`) : (base || first);
    if (batchAdd(title, p)) n++;
  });
  renderBatch();
  if (parts.length > 1) toast(`Đã tách thành ${n} mục.`, true);
  else toast('Đã thêm 1 mục. Mẹo: đặt một dòng chỉ có --- giữa các phần để tách thành nhiều file.', true);
};
$('#batch-clear').onclick = () => {
  if (batch.length && !confirm('Xoá cả danh sách?')) return;
  batch = [];
  renderBatch();
};
$('#batch-run').onclick = async () => {
  if (!batch.length) return;
  const req = buildRequest('', { items: batch.map(b => ({ title: b.title, text: b.text })) });
  try {
    const r = await runTask('/api/batch', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(req),
    }, 'Đang tạo hàng loạt…');
    showBatchResult(r);
    toast(r.failed ? `Xong ${r.ok} mục, ${r.failed} mục lỗi.` : `Đã tạo xong ${r.ok} file!`, !r.failed);
    mink('mung', `Xong ${r.ok} file, tổng cộng ${fmtDur(r.duration_ms)} giọng đọc. Bấm “Tải tất cả (ZIP)” để lấy một lần nhé!`);
  } catch (e) { toast(e.message); }
};
function showBatchResult(r) {
  $('#batch-result').classList.remove('hidden');
  $('#batch-sum').textContent = `${r.ok} file · ${fmtDur(r.duration_ms)}${r.failed ? ` · ${r.failed} lỗi` : ''}`;
  $('#batch-zip').href = fileUrl(r.id, r.zip, 1);
  const out = $('#batch-out');
  out.innerHTML = '';
  r.items.forEach((it, i) => {
    const el = document.createElement('div');
    el.className = 'hist' + (it.ok ? '' : ' bad');
    el.innerHTML = it.ok
      ? `<div><div class="t">${i + 1}. ${escapeHtml(it.title)}</div><div class="muted small">${fmtDur(it.duration_ms)}</div></div>
        <div class="actions">
          <a class="btn small" href="${fileUrl(it.id, it.files.audio, 1)}">${icon('download')} Âm thanh</a>
          <a class="btn small" href="${fileUrl(it.id, it.files.srt, 1)}">${icon('cc')} SRT</a>
        </div>
        <audio controls preload="none" src="${fileUrl(it.id, it.files.audio)}"></audio>`
      : `<div><div class="t">${i + 1}. ${escapeHtml(it.title)}</div><div class="small berr">${escapeHtml(it.error)}</div></div>`;
    out.appendChild(el);
  });
  $('#batch-result').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

/* ---------------- phím tắt ---------------- */
document.addEventListener('keydown', e => {
  const k = e.key.toLowerCase();
  if (e.key === 'Escape') { if (!$('#lib').classList.contains('hidden')) closeLib(); return; }
  if (!$('#busy').classList.contains('hidden')) return;
  if (e.ctrlKey && e.key === 'Enter') { e.preventDefault(); showTab('tts'); $('#btn-generate').click(); }
  else if (e.ctrlKey && !e.shiftKey && k === 'l') { e.preventDefault(); showTab('tts'); openLib('main'); }
  else if (e.ctrlKey && !e.shiftKey && k === 'o') { e.preventDefault(); showTab('tts'); $('#import-file').click(); }
  else if (e.ctrlKey && e.shiftKey && k === 'p') { e.preventDefault(); showTab('tts'); $('#btn-preview-norm').click(); }
  else if (e.altKey && k === 'n') { e.preventDefault(); $('#btn-sample').click(); }
  else if (e.altKey && /^[1-7]$/.test(e.key)) { e.preventDefault(); showTab(['tts', 'merge', 'image', 'batch', 'dict', 'history', 'look'][+e.key - 1]); }
});

/* ---------------- khởi động ---------------- */
renderThemes();
syncAppearUI();
const ping = () => fetch('/api/ping', { method: 'POST' }).catch(() => {});
ping();
setInterval(ping, 20000);  // nhịp tim: app tự tắt khi bạn đóng hết cửa sổ
api('/api/info').then(i => {
  $('#foot').innerHTML = `MinkVoice ${i.version} · Dữ liệu lưu tại <a href="#" id="foot-folder">${escapeHtml(i.data_dir)}</a>`;
  $('#foot-folder').onclick = e => { e.preventDefault(); openFolder({}); };
  $('#btn-shortcut').classList.toggle('hidden', !i.can_shortcut);
}).catch(() => {});
loadSettings();
renderDict();
updateDubBar();
loadVoices().catch(e => toast('Không tải được danh sách giọng: ' + e.message));
loadKeys().catch(() => {});
loadOffline().catch(() => {});
