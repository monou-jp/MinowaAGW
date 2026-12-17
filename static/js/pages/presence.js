/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
/* 在席ボード: 名簿（キャッシュ）＋在席データ（軽量JSON）をブラウザ側で結合・絞り込み */
(function () {
  'use strict';
  var A = window.AGW, Dir = A.Dir, esc = A.esc, $ = A.$;
  var D = A.pageData();
  var rows = {}, labels = {}, filterSt = '', layout = A.ls.get('agw.presence.layout') || 'card';
  D.statuses.forEach(function (s) { labels[s[0]] = s[1]; });
  function setRows(list) { rows = {}; list.forEach(function (r) { rows[r[0]] = { st: r[1], note: r[2], until: r[3], upd: r[4] }; }); }
  setRows(D.rows);

  var selDept = $('#p-dept'), q = $('#p-q'), deep = $('#p-deep'), board = $('#p-board');

  Dir.load().then(function () {
    var opts = ['<option value="0">全職員（' + Dir.users.length + '名）</option>'];
    (function walk(pid, depth) {
      (Dir.children[pid] || []).forEach(function (id) {
        var d = Dir.deptById[id];
        opts.push('<option value="' + id + '">' + '　'.repeat(depth) + esc(d.name) + '（' + Dir.deptTotal(id) + '）</option>');
        walk(id, depth + 1);
      });
    })(0, 0);
    selDept.innerHTML = opts.join('');
    var saved = A.ls.get('agw.presence.dept');
    selDept.value = String(D.dept || saved || 0);
    if (!selDept.value) selDept.value = '0';
    render();
  });

  function users() {
    var dept = +selDept.value, list;
    if (q.value.trim()) {
      var nq = A.norm(q.value);
      list = Dir.users.filter(function (u) { var r = rows[u.id] || {}; return u.key.indexOf(nq) >= 0 || A.norm(r.note).indexOf(nq) >= 0; });
      if (dept) { var ok = {}; (deep.checked ? Dir.descendants(dept) : [dept]).forEach(function (d) { ok[d] = 1; }); list = list.filter(function (u) { return ok[u.dept]; }); }
    } else list = dept ? Dir.usersInDept(dept, deep.checked) : Dir.users;
    return list;
  }

  function render() {
    var list = users(), counts = {};
    list.forEach(function (u) { var st = (rows[u.id] || {}).st || 'off'; counts[st] = (counts[st] || 0) + 1; });
    $('#p-summary').innerHTML = '<button type="button" class="' + (!filterSt ? 'on' : '') + '" data-st="">すべて ' + list.length + '</button>' +
      D.statuses.map(function (s) { return counts[s[0]] ? '<button type="button" class="' + (filterSt === s[0] ? 'on' : '') + '" data-st="' + s[0] + '"><i class="dot st-' + s[0] + '"></i>' + esc(s[1]) + ' ' + counts[s[0]] + '</button>' : ''; }).join('');
    if (filterSt) list = list.filter(function (u) { return ((rows[u.id] || {}).st || 'off') === filterSt; });
    // 部署 → 役職 → ふりがな順
    list = list.slice().sort(function (a, b) {
      var da = Dir.deptById[a.dept] || {}, db = Dir.deptById[b.dept] || {};
      return (da.sort || 0) - (db.sort || 0) || (a.dept || 0) - (b.dept || 0) || a.rank - b.rank || (a.kana < b.kana ? -1 : 1);
    });
    if (!list.length) { board.className = ''; board.innerHTML = '<div class="card"><div class="empty">該当する職員がいません</div></div>'; return; }
    if (layout === 'table') {
      board.className = 'card';
      board.innerHTML = '<div class="table-wrap"><table class="table compact"><thead><tr><th>氏名</th><th class="hide-sm">所属・役職</th><th>状況</th><th>行き先・用件</th><th>戻り</th><th class="hide-sm">内線/PHS</th><th class="hide-sm">更新</th></tr></thead><tbody>' +
        list.map(function (u) {
          var r = rows[u.id] || { st: 'off' };
          return '<tr data-uid="' + u.id + '"><td><a href="/directory/' + u.id + '" class="row-link"><b>' + esc(u.name) + '</b></a></td><td class="hide-sm"><small>' + esc(u.deptName) + (u.posName ? '・' + esc(u.posName) : '') + '</small></td>' +
            '<td class="nowrap"><i class="dot st-' + r.st + '"></i> ' + esc(labels[r.st] || '') + '</td><td>' + esc(r.note || '') + '</td><td class="nowrap">' + esc(r.until || '') + '</td>' +
            '<td class="hide-sm nowrap"><small>' + esc([u.ext, u.phs].filter(Boolean).join(' / ')) + '</small></td><td class="hide-sm nowrap"><small class="muted">' + esc(r.upd || '') + '</small></td></tr>';
        }).join('') + '</tbody></table></div>';
      return;
    }
    board.className = 'pboard';
    var html = [], lastDept = null, grouped = !q.value.trim();
    list.forEach(function (u) {
      if (grouped && u.dept !== lastDept) {
        lastDept = u.dept;
        var dp = Dir.deptById[u.dept];
        html.push('<div class="p-dept">' + A.icon('building-2', 'sm') + esc(dp ? dp.name : '所属なし') + '<small>' + esc(dp ? Dir.deptPath(dp.id) : '') + '</small></div>');
      }
      var r = rows[u.id] || { st: 'off' };
      html.push('<div class="pcard' + (r.st === 'off' || r.st === 'leave' ? ' off' : '') + '" data-uid="' + u.id + '">' + A.avatar(u, '') +
        '<div class="grow"><b><a href="/directory/' + u.id + '" style="color:inherit">' + esc(u.name) + '</a></b><small>' + esc([u.posName, u.job].filter(Boolean).join('・')) +
        (u.ext ? '　内線' + esc(u.ext) : '') + (u.phs ? '　PHS' + esc(u.phs) : '') + '</small>' +
        (r.note || r.until ? '<div class="note">' + esc(r.note || '') + (r.until ? '<span class="muted">（' + esc(r.until) + '戻り）</span>' : '') + '</div>' : '') + '</div>' +
        '<div class="right"><span class="st"><i class="dot st-' + r.st + '"></i>' + esc(labels[r.st] || '') + '</span><small class="muted">' + esc(r.upd || '') + '</small></div></div>');
    });
    board.innerHTML = html.join('');
  }

  selDept.addEventListener('change', function () { A.ls.set('agw.presence.dept', selDept.value); render(); });
  deep.addEventListener('change', render);
  q.addEventListener('input', A.debounce(render, 100));
  $('#p-summary').addEventListener('click', function (e) { var b = e.target.closest('[data-st]'); if (b) { filterSt = b.getAttribute('data-st'); render(); } });
  A.$$('[data-layout]').forEach(function (b) {
    b.classList.toggle('active', b.getAttribute('data-layout') === layout);
    b.addEventListener('click', function () { layout = b.getAttribute('data-layout'); A.ls.set('agw.presence.layout', layout); A.$$('[data-layout]').forEach(function (x) { x.classList.toggle('active', x === b); }); render(); });
  });

  // 自分の変更を即時反映
  document.addEventListener('agw:presence', function (e) { var j = e.detail; rows[j.uid] = { st: j.status, note: j.note, until: j.until, upd: '今' }; render(); });

  // 管理者は他の職員の在席を代理で更新できる
  if (D.canEdit) board.addEventListener('dblclick', function (e) {
    var c = e.target.closest('[data-uid]'); if (!c) return;
    var uid = +c.getAttribute('data-uid'), u = Dir.byId[uid];
    var keys = D.statuses.map(function (s) { return s[0]; });
    var ans = window.prompt(u.name + ' さんの状況を番号で入力（代理更新）\n' + D.statuses.map(function (s, i) { return (i + 1) + ': ' + s[1]; }).join('  '));
    var st = keys[parseInt(ans, 10) - 1]; if (!st) return;
    A.api('/api/presence', { body: { uid: uid, status: st } }).then(function (j) { rows[uid] = { st: j.status, note: j.note, until: j.until, upd: '今' }; render(); });
  });

  // 定期更新（表示中のみ・バッジ更新と同じ間隔）
  var lastFetch = Date.now();
  function refresh() {
    if (document.visibilityState !== 'visible' || Date.now() - lastFetch < 30000) return;
    lastFetch = Date.now();
    A.api('/api/presence').then(function (j) { setRows(j.rows); render(); $('#p-updated').textContent = new Date().toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' }) + ' 更新'; });
  }
  setInterval(refresh, 60000);
  document.addEventListener('visibilitychange', refresh);
})();
