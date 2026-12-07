/* Áp dụng giao diện ngay khi mở (trước khi vẽ trang) để không bị nháy màu */
(function () {
  const load = (k, d) => { try { const v = localStorage.getItem('mv.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } };
  const dark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)');
  window.MV_APPEAR_DEFAULT = { theme: 'auto', radius: null, fs: 15, font: '', dim: 45, blur: true, lite: false, mink: true };
  window.applyAppearance = function (a) {
    a = Object.assign({}, window.MV_APPEAR_DEFAULT, a || load('appearance', {}));
    const html = document.documentElement;
    html.dataset.theme = a.theme === 'auto' ? (dark && dark.matches ? 'dem' : 'glass') : a.theme;
    const st = html.style;
    a.radius === null ? st.removeProperty('--radius') : st.setProperty('--radius', a.radius + 'px');
    st.setProperty('--fs', a.fs + 'px');
    a.font ? st.setProperty('--font', a.font) : st.removeProperty('--font');
    const wall = load('wall', null);
    html.classList.toggle('has-wall', !!wall);
    wall ? st.setProperty('--wall', `url("${wall}")`) : st.removeProperty('--wall');
    st.setProperty('--wall-dim', a.dim / 100);
    html.classList.toggle('wall-blur', !!a.blur && !a.lite);
    html.classList.toggle('lite', !!a.lite);
    html.classList.toggle('no-mink', !a.mink);
    return a;
  };
  window.applyAppearance();
  if (dark && dark.addEventListener) dark.addEventListener('change', () => window.applyAppearance());
})();
