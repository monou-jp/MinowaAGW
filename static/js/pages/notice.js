/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
(function () {
  var c = document.getElementById('req-confirm'), d = document.getElementById('due-field');
  if (c && d) { var s = function () { d.style.display = c.checked ? '' : 'none'; }; c.addEventListener('change', s); s(); }
})();
