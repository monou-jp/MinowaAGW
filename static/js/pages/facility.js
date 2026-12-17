/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
(function () {
  var tl = document.getElementById('tl'); if (!tl) return;
  var s = +tl.getAttribute('data-start'), e = +tl.getAttribute('data-end'), date = tl.getAttribute('data-date');
  tl.addEventListener('click', function (ev) {
    var tr = ev.target.closest('.tl-track[data-fid]'); if (!tr || ev.target.closest('.tl-ev')) return;
    var r = tr.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width;
    var mins = Math.floor((s * 60 + x * (e - s) * 60) / 30) * 30;
    var hh = ('0' + Math.floor(mins / 60)).slice(-2), mm = ('0' + mins % 60).slice(-2);
    location.href = '/schedule/new?facility=' + tr.getAttribute('data-fid') + '&date=' + date + '&start=' + hh + ':' + mm + '&back=' + encodeURIComponent('/facility?date=' + date);
  });
})();
