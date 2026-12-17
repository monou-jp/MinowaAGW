/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
/* チャット: 表示中のルームだけを、表示中のタブだけで差分ポーリングする */
(function () {
  'use strict';
  var A = window.AGW, $ = A.$, esc = A.esc, D = A.pageData();
  var roomsBox = $('#rooms');
  $('#room-q').addEventListener('input', function () {
    var q = A.norm(this.value);
    A.$$('#rooms .room').forEach(function (r) { r.hidden = q && A.norm(r.getAttribute('data-key')).indexOf(q) < 0; });
  });
  $('#dm-btn').addEventListener('click', function () { $('#dm-dialog').showModal(); });
  $('#dm-go').addEventListener('click', function () { var p = $('#dm-dialog [data-picker]')._picker; if (p && p.tokens[0]) location.href = '/chat/dm/' + p.tokens[0].slice(2); });

  if (!D.room) return;
  var rid = D.room.id, log = $('#log'), body = $('#body'), lastId = 0, firstId = null, lastDay = null, lastUser = null, lastTime = null, since = null;

  function linkify(s) { return esc(s).replace(/(https?:\/\/[^\s<>"']+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>'); }
  function postHtml(p, prev) {
    var day = p.t.slice(0, 10), mine = p.u === A.ME;
    var cont = prev && prev.u === p.u && prev.t.slice(0, 10) === day && (Date.parse(p.t.replace(' ', 'T')) - Date.parse(prev.t.replace(' ', 'T'))) < 5 * 60000;
    var h = '';
    if (!prev || prev.t.slice(0, 10) !== day) {
      var d = new Date(day + 'T00:00:00');
      h += '<div class="day-sep"><span>' + (d.getMonth() + 1) + '月' + d.getDate() + '日（' + '日月火水木金土'.charAt(d.getDay()) + '）</span></div>';
      cont = false;
    }
    var u = A.Dir.byId[p.u] || { id: p.u, name: p.n };
    h += '<div class="post' + (mine ? ' mine' : '') + (cont ? ' cont' : '') + '" data-id="' + p.id + '">' +
      (cont ? '<span class="avatar-ph"></span>' : A.avatar({ id: p.u, name: p.n }, 'sm')) +
      '<div class="body"><div class="who"><b>' + esc(p.n) + '</b>' + p.t.slice(11) + '</div>' +
      '<div class="bubble">' + (p.d ? '<span class="deleted">このメッセージは削除されました</span>' : linkify(p.b)) + '</div>' +
      '<div class="small muted">' + (cont ? p.t.slice(11) : '') + (p.e && !p.d ? '（編集済み）' : '') +
      ((mine || D.room.admin) && !p.d ? ' <span class="tools"><button class="link sm" data-edit="' + p.id + '">編集</button> <button class="link sm" data-del="' + p.id + '">削除</button></span>' : '') + '</div></div></div>';
    return h;
  }
  var lastPost = null;
  function append(posts) {
    var atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
    var html = '';
    posts.forEach(function (p) { if (p.id <= lastId) return; html += postHtml(p, lastPost); lastPost = p; lastId = p.id; if (firstId === null) firstId = p.id; });
    if (html) { log.insertAdjacentHTML('beforeend', html); if (atBottom || posts.some(function (p) { return p.u === A.ME; })) log.scrollTop = log.scrollHeight; }
  }
  function renderAll(posts, more) {
    lastPost = null; lastId = 0; firstId = posts.length ? posts[0].id : null; log.innerHTML = '';
    if (more) log.innerHTML = '<div class="center"><button class="btn sm ghost" id="more">さらに前を表示</button></div>';
    if (!posts.length) log.insertAdjacentHTML('beforeend', '<div class="empty sm">最初のメッセージを送りましょう</div>');
    append(posts); log.scrollTop = log.scrollHeight;
  }
  A.Dir.load().catch(function () {}).then(function () { renderAll(D.room.posts, D.room.more); });

  log.addEventListener('click', function (e) {
    if (e.target.id === 'more') {
      var oldest = collect()[0];
      A.api('/api/chat/' + rid + '/posts?before=' + (oldest ? oldest.id : 0)).then(function (j) {
        var h = log.scrollHeight;
        renderAll(j.posts.concat(collect()), j.more);
        log.scrollTop = log.scrollHeight - h;
      });
    }
    var ed = e.target.closest('[data-edit]'), del = e.target.closest('[data-del]');
    if (ed) {
      var id = +ed.getAttribute('data-edit'), p = find(id); if (!p) return;
      var nb = window.prompt('メッセージを編集', p.b); if (nb === null || !nb.trim()) return;
      A.api('/api/chat/post/' + id + '/edit', { body: { body: nb } }).then(function (j) { replace(j.post); });
    }
    if (del) {
      if (!window.confirm('このメッセージを削除しますか？')) return;
      A.api('/api/chat/post/' + del.getAttribute('data-del') + '/edit', { body: { 'delete': '1' } }).then(function (j) { replace(j.post); });
    }
  });
  var known = {};
  function collect() { return Object.keys(known).map(Number).sort(function (a, b) { return a - b; }).map(function (k) { return known[k]; }); }
  function find(id) { return known[id]; }
  var _append = append;
  append = function (posts) { posts.forEach(function (p) { known[p.id] = p; }); _append(posts); };
  function replace(p) { known[p.id] = p; renderAll(collect(), false); }

  function send() {
    var text = body.value.trim(); if (!text) return;
    body.value = ''; body.style.height = '40px';
    A.api('/api/chat/' + rid + '/post', { body: { body: text } }).then(function (j) { append([j.post]); })
      .catch(function (e) { A.toast(e.message, 'error'); body.value = text; });
  }
  $('#send').addEventListener('submit', function (e) { e.preventDefault(); send(); });
  body.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
  body.addEventListener('input', function () { body.style.height = '40px'; body.style.height = Math.min(160, body.scrollHeight) + 'px'; });

  // 差分ポーリング（非表示タブでは停止）
  var interval = Math.max(3, D.poll || 5) * 1000, busy = false;
  function poll() {
    if (busy || document.visibilityState !== 'visible') return;
    busy = true;
    A.api('/api/chat/' + rid + '/posts?after=' + lastId + (since ? '&since=' + since : '')).then(function (j) {
      since = j.now;
      if (j.posts.length) append(j.posts);
      if (j.edits && j.edits.length) j.edits.forEach(replace);
      A.$$('#rooms .room').forEach(function (r) { var id = +r.getAttribute('data-room'); var u = r.querySelector('.unread'); if (u) u.hidden = id === rid || j.unread.indexOf(id) < 0; });
    }).catch(function () {}).then(function () { busy = false; });
  }
  setInterval(poll, interval);
  document.addEventListener('visibilitychange', poll);
  body.focus();
})();
