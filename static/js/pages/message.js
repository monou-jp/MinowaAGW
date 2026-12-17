/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
(function () {
  var A = window.AGW;
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-star]'); if (!b) return;
    A.api('/message/' + b.getAttribute('data-star') + '/star', { body: {} }).then(function (j) {
      var svg = b.querySelector('svg'); svg.classList.toggle('text-amber', j.starred); svg.classList.toggle('faint', !j.starred);
    });
  });
})();
