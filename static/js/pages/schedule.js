/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
(function () {
  'use strict';
  var A = window.AGW, $ = A.$;
  // グループ週表示: 部署とグループの選択は排他
  var gf = $('#g-form');
  if (gf) {
    var ds = gf.querySelector('[name=dept]'), gs = gf.querySelector('[name=g]');
    ds.addEventListener('change', function () { gs.value = ''; gs.disabled = true; });
    gs.addEventListener('change', function () { ds.value = ''; ds.disabled = true; });
    var filt = $('#g-filter');
    filt.addEventListener('input', A.debounce(function () {
      var q = A.norm(filt.value);
      A.$$('.gweek tbody tr[data-key]').forEach(function (tr) { tr.hidden = q && A.norm(tr.getAttribute('data-key')).indexOf(q) < 0; });
    }, 80));
    $('#g-pick').addEventListener('click', function () { $('#g-dialog').showModal(); });
    $('#g-show').addEventListener('click', function () {
      var p = $('#g-dialog [data-picker]')._picker; if (!p) return;
      A.Dir.load().then(function () {
        var ids = A.Dir.expand(p.tokens);
        if (!ids.length) { A.toast('職員を選択してください', 'error'); return; }
        location.href = '/schedule?view=group&date=' + gf.querySelector('[name=date]').value + '&u=' + ids.slice(0, 300).join(',');
      });
    });
  }

  // 予定フォーム
  var form = $('#ev-form');
  if (form) {
    var allDay = $('#all_day');
    var sync = function () { A.$$('.timefield', form).forEach(function (el) { el.style.visibility = allDay.checked ? 'hidden' : ''; }); };
    allDay.addEventListener('change', sync); sync();
    var d1 = form.querySelector('[name=d1]'), d2 = form.querySelector('[name=d2]'), t1 = form.querySelector('[name=t1]'), t2 = form.querySelector('[name=t2]');
    var lastD1 = d1.value;
    d1.addEventListener('change', function () { if (!d2.value || d2.value === lastD1 || d2.value < d1.value) d2.value = d1.value; lastD1 = d1.value; });
    function addMin(t, m) { var p = t.split(':'); var x = (+p[0]) * 60 + (+p[1]) + m; x = Math.min(x, 23 * 60 + 59); return ('0' + Math.floor(x / 60)).slice(-2) + ':' + ('0' + x % 60).slice(-2); }
    var dur = 60;
    t1.addEventListener('change', function () { if (t1.value) t2.value = addMin(t1.value, dur); });
    t2.addEventListener('change', function () { var a = t1.value.split(':'), b = t2.value.split(':'); var d = (b[0] * 60 + +b[1]) - (a[0] * 60 + +a[1]); if (d > 0) dur = d; });
    A.$$('[data-dur]').forEach(function (b) { b.addEventListener('click', function () { dur = +b.getAttribute('data-dur'); if (t1.value) t2.value = addMin(t1.value, dur); d2.value = d1.value; }); });
    var rep = $('#repeat'), uf = $('#until-field');
    if (rep) { var s2 = function () { uf.style.display = rep.value === 'none' ? 'none' : ''; }; rep.addEventListener('change', s2); s2(); }
    var ff = $('#find-free');
    if (ff) ff.addEventListener('click', function () {
      var fd = new FormData(form), body = { date: d1.value, attendees: fd.getAll('attendees') };
      $('#free-result').innerHTML = '<span class="muted small">確認中…</span>';
      A.api('/api/schedule/free', { body: body }).then(function (j) {
        if (!j.free.length) { $('#free-result').innerHTML = '<span class="small text-red">' + d1.value + ' は8:00〜20:00に全員が空いている時間（30分以上）がありません。</span>'; return; }
        $('#free-result').innerHTML = '<div class="small muted mb-8">' + j.count + '名全員が空いている時間（クリックで設定）</div><div class="inline">' + j.free.map(function (f) { return '<button type="button" class="btn sm" data-free="' + f[0] + '-' + f[1] + '">' + f[0] + '〜' + f[1] + '</button>'; }).join('') + '</div>';
      }).catch(function (e) { A.toast(e.message, 'error'); });
    });
    form.addEventListener('click', function (e) {
      var b = e.target.closest('[data-free]'); if (!b) return;
      var p = b.getAttribute('data-free').split('-'); t1.value = p[0]; t2.value = addMin(p[0], Math.min(dur, 600)); if (t2.value > p[1]) t2.value = p[1]; d2.value = d1.value; allDay.checked = false; sync();
    });
  }
})();
