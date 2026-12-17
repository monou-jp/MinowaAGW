/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
(function () {
  'use strict';
  var A = window.AGW, Dir = A.Dir, esc = A.esc, $ = A.$;
  var dept = A.pageData().dept || 0, current = [];
  Dir.load().then(function () {
    var html = ['<li><a href="#" data-d="0">' + A.icon('users-round', 'sm') + '全職員 <small class="muted">' + Dir.users.length + '</small></a></li>'];
    (function walk(pid, depth) {
      (Dir.children[pid] || []).forEach(function (id) {
        var d = Dir.deptById[id];
        html.push('<li><a href="#" data-d="' + id + '" style="padding-left:' + (8 + depth * 14) + 'px">' + A.icon(depth ? 'corner-down-right' : 'building-2', 'sm') + esc(d.name) + ' <small class="muted">' + Dir.deptTotal(id) + '</small></a></li>');
        walk(id, depth + 1);
      });
    })(0, 0);
    $('#d-tree').innerHTML = html.join('');
    render();
  });
  function render() {
    A.$$('#d-tree a').forEach(function (a) { a.classList.toggle('active', +a.getAttribute('data-d') === dept); });
    var q = $('#d-q').value.trim();
    var list = q ? Dir.search(q, 1000) : (dept ? Dir.usersInDept(dept) : Dir.users.slice());
    if (q && dept) { var ok = {}; Dir.descendants(dept).forEach(function (d) { ok[d] = 1; }); list = list.filter(function (u) { return ok[u.dept]; }); }
    if (!q) list.sort(function (a, b) { var da = Dir.deptById[a.dept] || {}, db = Dir.deptById[b.dept] || {}; return (da.sort || 0) - (db.sort || 0) || a.rank - b.rank || (a.kana < b.kana ? -1 : 1); });
    current = list;
    $('#d-count').textContent = list.length + '名';
    $('#d-body').innerHTML = list.length ? list.map(function (u) {
      return '<tr><td><a class="flex gap-8 row-link" href="/directory/' + u.id + '">' + A.avatar(u) + '<span><b>' + A.highlight(u.name, q) + '</b><br><small class="muted">' + esc(u.kana) + '</small></span></a></td>' +
        '<td><small>' + esc(Dir.deptPath(u.dept)) + '</small></td><td class="hide-sm"><small>' + esc([u.posName, u.job].filter(Boolean).join('・')) + '</small></td>' +
        '<td class="tnum">' + esc(u.ext) + '</td><td class="tnum">' + esc(u.phs) + '</td><td class="hide-sm tnum muted">' + esc(u.empno) + '</td>' +
        '<td class="shrink no-print"><a class="btn sm ghost" href="/message/new?to=u:' + u.id + '" title="メッセージ">' + A.icon('mail', 'sm') + '</a><a class="btn sm ghost" href="/chat/dm/' + u.id + '" title="チャット">' + A.icon('message-circle', 'sm') + '</a></td></tr>';
    }).join('') : '<tr><td colspan="7"><div class="empty sm">該当する職員がいません</div></td></tr>';
  }
  $('#d-tree').addEventListener('click', function (e) { var a = e.target.closest('a'); if (a) { e.preventDefault(); dept = +a.getAttribute('data-d'); render(); } });
  $('#d-q').addEventListener('input', A.debounce(render, 80));
  $('#d-csv').addEventListener('click', function () {
    var rows = [['氏名', 'ふりがな', '所属', '役職', '職種', '内線', 'PHS', '職員番号']].concat(current.map(function (u) { return [u.name, u.kana, Dir.deptPath(u.dept), u.posName, u.job, u.ext, u.phs, u.empno]; }));
    var csv = '﻿' + rows.map(function (r) { return r.map(function (c) { return '"' + String(c || '').replace(/"/g, '""') + '"'; }).join(','); }).join('\r\n');
    var a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' })); a.download = '職員名簿.csv'; a.click();
  });
})();
