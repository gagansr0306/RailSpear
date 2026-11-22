// RailSpear interface options: text size and colour theme (saved in the browser)
(function () {
  var root = document.documentElement;
  var KEY = 'railspear-ui';
  var sizes = [87.5, 100, 112.5, 125];                 // percent of the normal text size
  var themes = ['system', 'light', 'dark', 'contrast']; // system = follow the device setting
  var state = { fs: 1, theme: 'system' };
  var select = document.getElementById('theme');

  try {
    var saved = JSON.parse(localStorage.getItem(KEY) || 'null');
    if (saved) {
      if (typeof saved.fs === 'number' && saved.fs >= 0 && saved.fs < sizes.length) state.fs = saved.fs;
      if (themes.indexOf(saved.theme) > -1) state.theme = saved.theme;
      else if (saved.contrast) state.theme = 'contrast';
    }
  } catch (e) { /* storage not available: use defaults */ }

  function apply() {
    root.style.fontSize = sizes[state.fs] + '%';
    if (state.theme === 'system') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', state.theme);
    select.value = state.theme;
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* ignore */ }
  }

  document.querySelectorAll('[data-fs]').forEach(function (b) {
    b.addEventListener('click', function () {
      var step = parseInt(b.getAttribute('data-fs'), 10);
      state.fs = step === 0 ? 1 : Math.min(sizes.length - 1, Math.max(0, state.fs + step));
      apply();
    });
  });
  select.addEventListener('change', function () { state.theme = select.value; apply(); });
  apply();
})();