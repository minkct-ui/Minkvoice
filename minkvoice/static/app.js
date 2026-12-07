/* MinkVoice — giao diện */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const store = {
  get: (k, d) => { try { const v = localStorage.getItem('mv.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set: (k, v) => localStorage.setItem('mv.' + k, JSON.stringify(v)),
};

let ENGINES = [];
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
}
$$('.tab').forEach(b => b.addEventListener('click', () => showTab(b.dataset.tab)));

/* ---------------- giọng đọc ---------------- */
function voiceOptions(selected) {
  return ENGINES.map(e => `<optgroup label="${e.name}">` +
    e.voices.map(v => {
      const val = `${e.id}|${v.id}`;
      return `<option value="${val}" ${val === selected ? 'selected' : ''}>${v.name}</option>`;
    }).join('') + '</optgroup>').join('');
}
function splitVoice(val) {
  const [engine, ...rest] = (val || 'edge|vi-VN-HoaiMyNeural').split('|');
  return { engine, voice: rest.join('|') };
}

async function loadVoices() {
  const data = await api('/api/voices');
  ENGINES = data.engines;
  const saved = store.get('settings', {});
  $('#voice').innerHTML = voiceOptions(saved.voice || 'edge|vi-VN-HoaiMyNeural');
  renderSpeakers();
}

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
};

/* ---------------- nhân vật hội thoại ---------------- */
const DEFAULT_SPEAKERS = [
  { name: 'Nữ', voice: 'edge|vi-VN-HoaiMyNeural', rate: 0, pitch: 0 },
  { name: 'Nam', voice: 'edge|vi-VN-NamMinhNeural', rate: 0, pitch: 0 },
  { name: 'Người dẫn', voice: 'edge|vi-VN-NamMinhNeural', rate: -5, pitch: -4 },
];
let speakers = store.get('speakers', DEFAULT_SPEAKERS);

function renderSpeakers() {
  const list = $('#speaker-list');
  list.innerHTML = '';
  speakers.forEach((sp, i) => {
    const row = document.createElement('div');
    row.className = 'speaker';
    row.innerHTML = `
      <input value="${sp.name.replace(/"/g, '&quot;')}" placeholder="Tên" title="Tên nhân vật">
      <select title="Giọng">${voiceOptions(sp.voice)}</select>
      <input type="number" value="${sp.rate}" min="-50" max="100" step="5" title="Tốc độ (%)">
      <button title="Xoá">✕</button>`;
    const [name, voice, rate] = $$('input, select', row);
    name.oninput = () => { sp.name = name.value; store.set('speakers', speakers); };
    voice.onchange = () => { sp.voice = voice.value; store.set('speakers', speakers); };
    rate.oninput = () => { sp.rate = +rate.value || 0; store.set('speakers', speakers); };
    $('button', row).onclick = () => { speakers.splice(i, 1); store.set('speakers', speakers); renderSpeakers(); };
    list.appendChild(row);
  });
}
$('#btn-add-speaker').onclick = () => {
  speakers.push({ name: `Nhân vật ${speakers.length + 1}`, voice: 'edge|vi-VN-HoaiMyNeural', rate: 0, pitch: 0 });
  store.set('speakers', speakers);
  renderSpeakers();
};
$('#dialogue').addEventListener('change', () => {
  $('#speakers').classList.toggle('hidden', !$('#dialogue').checked);
  saveSettings();
});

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
  'Hội thoại 2 người': `Nữ: Anh ơi, cuối tuần này mình đi đâu chơi nhỉ?
Nam: Hay là mình lên Đà Lạt đi em, nghe nói đang mùa hoa dã quỳ đó.
Nữ: Ý hay đó! Nhưng mà đi xe khách hay máy bay hả anh?
Nam: Đi máy bay cho nhanh, khoảng 1 tiếng là tới rồi.
[ngắt 1s]
Người dẫn: Và thế là chuyến đi Đà Lạt bắt đầu...`,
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
  if (k === 'Hội thoại 2 người') { $('#dialogue').checked = true; $('#dialogue').dispatchEvent(new Event('change')); }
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
    voice: $('#voice').value, rate: +$('#rate').value, pitch: +$('#pitch').value, volume: +$('#volume').value,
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
  $('#text').value = store.get('draft', '');
  updateStats();
}
['#voice', '#normalize', '#loudnorm', '#para-pause', '#show-speaker', '#fmt', '#sub-max', '#split-files']
  .forEach(s => $(s).addEventListener('change', saveSettings));

function buildRequest(text, extra = {}) {
  const v = splitVoice($('#voice').value);
  return {
    text,
    title: $('#title').value,
    voice: { ...v, rate: +$('#rate').value, pitch: +$('#pitch').value, volume: +$('#volume').value },
    dialogue: $('#dialogue').checked,
    speakers: speakers.filter(s => s.name.trim()).map(s => ({ name: s.name, ...splitVoice(s.voice), rate: s.rate || 0, pitch: s.pitch || 0, volume: 0 })),
    normalize: $('#normalize').checked,
    custom_dict: dictEntries(),
    paragraph_pause_ms: +$('#para-pause').value,
    fmt: $('#fmt').value,
    loudnorm: $('#loudnorm').checked,
    split_files: $('#split-files').checked,
    sub_max_chars: +$('#sub-max').value,
    show_speaker: $('#show-speaker').checked,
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
      body: JSON.stringify(buildRequest(sample, { preview: true, dialogue: false, fmt: 'mp3', split_files: false })),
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
const escapeHtml = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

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
        <button class="small" data-a="open">✎ Mở lại</button>
        <button class="small" data-a="folder" title="Mở thư mục">📂</button>
        <a class="btn small" href="${fileUrl(j.id, j.files.audio, 1)}">⬇ Âm thanh</a>
        <a class="btn small" href="${fileUrl(j.id, j.files.srt, 1)}">⬇ SRT</a>
        <a class="btn small" href="${fileUrl(j.id, j.files.zip, 1)}">⬇ ZIP</a>
        <button class="small" data-a="del">✕</button>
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
      <td><input type="text" value="${escapeHtml(d.to)}"></td><td><button>✕</button></td>`;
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
  'Mẹo: máy yếu thì bật “Chế độ nhẹ” trong tab Giao diện.',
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
        <div class="tc-panel"><div class="tc-line"></div><div class="tc-line s"></div><div class="tc-btn"></div></div></div>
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
loadVoices().catch(e => toast('Không tải được danh sách giọng: ' + e.message));
