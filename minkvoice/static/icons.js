/* MinkVoice — bộ icon SVG tự vẽ. Mỗi chủ đề tô icon theo phong cách riêng qua biến CSS:
   --ic-stroke, --ic-w (độ dày nét), --ic-fill / --ic-fill-op (mảng màu "duotone"),
   --ic-glow (phát sáng), --ic-badge* (nền huy hiệu quanh icon).
   Phần có class "d" là mảng màu, phần còn lại là nét vẽ. */
(function () {
  const I = {
    mic: '<rect class="d" x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M9 21h6"/>',
    film: '<rect class="d" x="3" y="5" width="18" height="14" rx="2.5"/><path d="M7.5 5v14M16.5 5v14M3 9.5h4.5M3 14.5h4.5M16.5 9.5H21M16.5 14.5H21"/>',
    image: '<rect class="d" x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="9" cy="9.5" r="1.8"/><path d="M21 16l-5-5-9 9"/>',
    book: '<path class="d" d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 0 6.5 21H20v-3M9 8h7M9 11.5h5"/>',
    clock: '<circle class="d" cx="12" cy="12" r="9"/><path d="M12 7v5l3.2 2"/>',
    palette: '<path class="d" d="M12 3a9 9 0 1 0 0 18c1.2 0 1.8-.8 1.8-1.7 0-1.3-1-1.5-1-2.6 0-1 .8-1.7 1.8-1.7H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3z"/><circle class="dot" cx="7.5" cy="11.5" r="1.3"/><circle class="dot" cx="10" cy="7.3" r="1.3"/><circle class="dot" cx="15" cy="7.3" r="1.3"/>',
    folder: '<path class="d" d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    power: '<path d="M12 3v8M7.1 6.3a8 8 0 1 0 9.8 0"/>',
    template: '<path class="d" d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>',
    pause: '<rect class="d" x="6" y="5" width="4" height="14" rx="1.2"/><rect class="d" x="14" y="5" width="4" height="14" rx="1.2"/>',
    eye: '<path class="d" d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3"/><path class="d" d="M6 7l1 13h10l1-13"/>',
    volume: '<path class="d" d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/>',
    reset: '<path d="M4 12a8 8 0 1 0 2.4-5.7M4 4v4.5h4.5"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    download: '<path d="M12 4v11M7 10.5l5 5 5-5M4 17v2.5A1.5 1.5 0 0 0 5.5 21h13a1.5 1.5 0 0 0 1.5-1.5V17"/>',
    upload: '<path d="M12 16V5M7 9.5l5-5 5 5M4 17v2.5A1.5 1.5 0 0 0 5.5 21h13a1.5 1.5 0 0 0 1.5-1.5V17"/>',
    box: '<path class="d" d="M4 7.5L12 3l8 4.5v9L12 21l-8-4.5z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    refresh: '<path d="M20 12a8 8 0 1 1-2.4-5.7M20 4v4.5h-4.5"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    star: '<path class="d" d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/>',
    play: '<path class="d" d="M8 5.5v13l10.5-6.5z"/>',
    stop: '<rect class="d" x="6" y="6" width="12" height="12" rx="2"/>',
    lock: '<rect class="d" x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5v-3a4 4 0 0 1 8 0v3"/>',
    key: '<circle class="d" cx="8" cy="15" r="4.5"/><path d="M11.3 11.7L20 3M17 6l2.5 2.5M14.5 8.5l2 2"/>',
    headphones: '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect class="d" x="3" y="14" width="4.5" height="7" rx="1.8"/><rect class="d" x="16.5" y="14" width="4.5" height="7" rx="1.8"/>',
    fileIn: '<path class="d" d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5M12 11v6M9.5 14.5L12 17l2.5-2.5"/>',
    wand: '<path d="M4 20L14.5 9.5"/><path class="d" d="M15 4l1-2 1 2 2 1-2 1-1 2-1-2-2-1z"/><path d="M19.5 11v3M18 12.5h3M8 3.5v3M6.5 5h3"/>',
    cc: '<rect class="d" x="3" y="5" width="18" height="14" rx="3"/><path d="M10.5 10.2a2.3 2.3 0 1 0 0 3.6M17 10.2a2.3 2.3 0 1 0 0 3.6"/>',
    sparkle: '<path class="d" d="M12 3l2 6.5 6.5 2.5-6.5 2-2 7-2-7-6.5-2L10 9.5z"/>',
    person: '<circle class="d" cx="12" cy="8" r="4"/><path class="d" d="M4.5 20.5a7.5 7.5 0 0 1 15 0z"/>',
    child: '<circle class="d" cx="12" cy="12" r="6.5"/><path d="M9.6 11.2v.01M14.4 11.2v.01M10 14.5c1.2 1 2.8 1 4 0M12 5.5c0-1.6 1.8-2.3 3-1.4"/>',
    elder: '<circle class="d" cx="11" cy="7.5" r="3.8"/><path class="d" d="M4 20.5a7 7 0 0 1 11.5-5.4"/><path d="M18 13.5v7.5M18 13.5c0-1.6 2.6-1.6 2.6 0"/>',
    robot: '<rect class="d" x="5" y="8" width="14" height="11" rx="2.5"/><path d="M12 4.5V8M9.5 12.5v.01M14.5 12.5v.01M9.5 16h5"/><circle cx="12" cy="3.5" r="1"/>',
    globe: '<circle class="d" cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    keyboard: '<rect class="d" x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
    search: '<circle class="d" cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    cloud: '<path class="d" d="M7 18a4.5 4.5 0 0 1-.5-9 6 6 0 0 1 11.5 1.5A3.75 3.75 0 0 1 17.5 18z"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    monitor: '<rect class="d" x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    music: '<path d="M9 18V5l11-2v13"/><circle class="d" cx="6.5" cy="18" r="2.5"/><circle class="d" cx="17.5" cy="16" r="2.5"/>',
    users: '<circle class="d" cx="9" cy="8" r="3.5"/><path class="d" d="M2.5 20a6.5 6.5 0 0 1 13 0z"/><path d="M15.5 4.8a3.5 3.5 0 0 1 0 6.4M18 14.2a6.5 6.5 0 0 1 3.5 5.8"/>',
    heart: '<path class="d" d="M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.3 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10z"/>',
    layers: '<path class="d" d="M12 3l9 5-9 5-9-5z"/><path d="M3 12.5l9 5 9-5M3 16.5l9 5 9-5"/>',
    gauge: '<path class="d" d="M4 16a8 8 0 1 1 16 0z"/><path d="M12 16l4-5"/>',
  };
  window.MV_ICONS = I;
  window.icon = (name, cls = '') =>
    `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${I[name] || I.sparkle}</svg>`;
  /* Thay mọi <i data-i="tên"> bằng icon. Gọi lại được cho phần HTML mới thêm. */
  window.paintIcons = (root = document) => {
    root.querySelectorAll('i[data-i]:not([data-done])').forEach(el => {
      el.classList.add('ib');
      el.innerHTML = window.icon(el.dataset.i);
      el.dataset.done = '1';
    });
  };
  /* Dải màu dùng chung cho nét icon (chủ đề Hoàng hôn, Anime, Kính mờ...) */
  document.addEventListener('DOMContentLoaded', () => {
    document.body.insertAdjacentHTML('afterbegin',
      '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>' +
      '<linearGradient id="ic-grad" x1="0" y1="0" x2="1" y2="1">' +
      '<stop offset="0" style="stop-color:var(--ic-g1, currentColor)"/>' +
      '<stop offset="1" style="stop-color:var(--ic-g2, currentColor)"/></linearGradient></defs></svg>');
    window.paintIcons();
  });
})();
