/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
/* Minowa AGW — 共通スクリプト（依存ライブラリなし）
 * - 名簿は1回だけ取得してlocalStorageにキャッシュし、検索・絞り込みはすべてブラウザ内で行う
 * - バッジ更新のポーリングは表示中のタブ1つだけが行い、他のタブはlocalStorage経由で結果を共有
 */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var meta = function (n) { var m = document.querySelector('meta[name="' + n + '"]'); return m ? m.content : ''; };
  var CSRF = meta('csrf');
  var ME = parseInt(meta('me') || '0', 10);
  var ASSET_V = meta('asset-v');
  var ls = {
    get: function (k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* 容量超過・プライベートモード */ } },
    del: function (k) { try { localStorage.removeItem(k); } catch (e) {} }
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function icon(name, cls) {
    return '<svg class="i ' + (cls || '') + '" aria-hidden="true"><use href="/static/icons.svg?v=' + ASSET_V + '#' + name + '"></use></svg>';
  }
  function hue(id) { return (id * 47) % 360; }
  function avatar(u, size) {
    return '<span class="avatar ' + (size || 'sm') + '" style="--h:' + hue(u.id) + '">' + esc((u.name || '?').charAt(0)) + '</span>';
  }

  // ------------------------------------------------------------------ fetch
  function api(url, opts) {
    opts = opts || {};
    var headers = { 'X-Requested-With': 'fetch', 'X-CSRF-Token': CSRF, 'Accept': 'application/json' };
    var body = opts.body;
    if (body && !(body instanceof FormData) && typeof body === 'object') {
      var fd = new URLSearchParams();
      Object.keys(body).forEach(function (k) {
        var v = body[k];
        if (Array.isArray(v)) v.forEach(function (x) { fd.append(k, x); }); else if (v != null) fd.append(k, v);
      });
      body = fd;
    }
    return fetch(url, { method: opts.method || (body ? 'POST' : 'GET'), headers: headers, body: body, credentials: 'same-origin' })
      .then(function (r) {
        if (r.status === 401) { location.href = '/login?next=' + encodeURIComponent(location.pathname + location.search); throw new Error('login'); }
        return r.json().then(function (j) { if (!r.ok || j.ok === false) { throw new Error(j.error || ('エラー ' + r.status)); } return j; });
      });
  }

  function toast(msg, kind, href) {
    var box = $('#toasts'); if (!box) return;
    var t = document.createElement(href ? 'a' : 'div');
    t.className = 'toast' + (kind === 'error' ? ' error' : '');
    if (href) { t.href = href; t.style.textDecoration = 'none'; }
    t.innerHTML = icon(kind === 'error' ? 'circle-alert' : (kind === 'bell' ? 'bell' : 'circle-check')) + '<span>' + esc(msg) + '</span>';
    box.appendChild(t);
    setTimeout(function () { t.style.transition = 'opacity .3s'; t.style.opacity = '0'; setTimeout(function () { t.remove(); }, 320); }, kind === 'bell' ? 7000 : 3500);
  }

  // ------------------------------------------------------------------ 文字の正規化（検索用）
  // 全角/半角・カタカナ/ひらがな・大小文字・空白の違いを吸収する
  function norm(s) {
    s = String(s || '');
    if (s.normalize) s = s.normalize('NFKC');
    s = s.toLowerCase().replace(/[ァ-ヶ]/g, function (c) { return String.fromCharCode(c.charCodeAt(0) - 0x60); });
    return s.replace(/[\s　・\-－ー()（）]/g, '');
  }
  function highlight(text, q) {
    text = String(text || '');
    if (!q) return esc(text);
    var nq = norm(q.split(/\s+/)[0]); if (!nq) return esc(text);
    // 原文中の一致位置を正規化文字ごとに探す（簡易）
    for (var i = 0; i < text.length; i++) {
      for (var j = i + 1; j <= Math.min(text.length, i + nq.length + 4); j++) {
        if (norm(text.slice(i, j)) === nq) {
          return esc(text.slice(0, i)) + '<mark>' + esc(text.slice(i, j)) + '</mark>' + esc(text.slice(j));
        }
      }
    }
    return esc(text);
  }

  // 職種の読み（「かんごし」「やくざいし」でも検索できるように）
  var JOB_KANA = { '医師': 'いし', '看護師': 'かんごし', '准看護師': 'じゅんかんごし', '看護補助者': 'かんごほじょしゃ', '薬剤師': 'やくざいし',
    '診療放射線技師': 'しんりょうほうしゃせんぎし', '臨床検査技師': 'りんしょうけんさぎし', '理学療法士': 'りがくりょうほうし', '作業療法士': 'さぎょうりょうほうし',
    '言語聴覚士': 'げんごちょうかくし', '管理栄養士': 'かんりえいようし', '臨床工学技士': 'りんしょうこうがくぎし', '医療ソーシャルワーカー': 'いりょうそーしゃるわーかー msw',
    '医療事務': 'いりょうじむ', '事務員': 'じむいん', 'システムエンジニア': 'しすてむえんじにあ se', '助産師': 'じょさんし', '保健師': 'ほけんし', '歯科医師': 'しかいし',
    '歯科衛生士': 'しかえいせいし', '介護福祉士': 'かいごふくしし', '社会福祉士': 'しゃかいふくしし', '精神保健福祉士': 'せいしんほけんふくしし', '視能訓練士': 'しのうくんれんし' };

  // ------------------------------------------------------------------ 名簿（Directory）
  var Dir = {
    ready: null, users: [], byId: {}, depts: [], deptById: {}, children: {}, groups: [], groupById: {}, positions: {}, myGroups: null,
    load: function () {
      if (this.ready) return this.ready;
      var v = meta('dir-version') || '0';
      var cached = ls.get('agw.dir');
      var self = this;
      if (cached && cached.v === v && cached.d) {
        this.ready = Promise.resolve(this._build(cached.d));
      } else {
        this.ready = fetch('/api/directory?v=' + encodeURIComponent(v), { credentials: 'same-origin' })
          .then(function (r) { if (!r.ok) throw new Error('directory'); return r.json(); })
          .then(function (d) { ls.set('agw.dir', { v: v, d: d }); return self._build(d); });
      }
      return this.ready;
    },
    _build: function (d) {
      var self = this;
      d.positions.forEach(function (p) { self.positions[p[0]] = { id: p[0], name: p[1], rank: p[2] }; });
      this.depts = d.depts.map(function (r) { return { id: r[0], name: r[1], kana: r[2], parent: r[3], sort: r[4], manager: r[5] }; });
      this.depts.forEach(function (x) { self.deptById[x.id] = x; (self.children[x.parent || 0] = self.children[x.parent || 0] || []).push(x.id); });
      this.depts.forEach(function (x) { x.path = self.deptPath(x.id); x.key = norm(x.name + ' ' + x.kana + ' ' + x.path); });
      this.users = d.users.map(function (r) {
        var u = { id: r[0], name: r[1], kana: r[2], dept: r[3], pos: r[4], job: r[5], ext: r[6], phs: r[7], empno: r[8], login: r[9] };
        var dp = self.deptById[u.dept];
        u.deptName = dp ? dp.name : '';
        u.posName = self.positions[u.pos] ? self.positions[u.pos].name : '';
        u.rank = self.positions[u.pos] ? self.positions[u.pos].rank : 99;
        u.key = norm([u.name, u.kana, u.deptName, dp ? dp.path + ' ' + dp.kana : '', u.posName, u.job, JOB_KANA[u.job] || '', u.ext, u.phs, u.empno, u.login].join(' '));
        u.nkey = norm(u.name + u.kana);
        self.byId[u.id] = u;
        return u;
      });
      this.groups = d.groups.map(function (g) { var x = { id: g[0], name: g[1], members: g[2], key: norm(g[1]) }; self.groupById[x.id] = x; return x; });
      this.deptCounts = {};
      this.users.forEach(function (u) { self.deptCounts[u.dept] = (self.deptCounts[u.dept] || 0) + 1; });
      return this;
    },
    deptPath: function (id) {
      var names = [], seen = {}, d = this.deptById[id];
      while (d && !seen[d.id]) { seen[d.id] = 1; names.unshift(d.name); d = this.deptById[d.parent]; }
      return names.join(' / ');
    },
    descendants: function (id) {
      var out = [], stack = [id], seen = {};
      while (stack.length) { var x = stack.pop(); if (seen[x]) continue; seen[x] = 1; out.push(x); (this.children[x] || []).forEach(function (c) { stack.push(c); }); }
      return out;
    },
    usersInDept: function (id, deep) {
      var ids = {}; (deep === false ? [id] : this.descendants(id)).forEach(function (d) { ids[d] = 1; });
      return this.users.filter(function (u) { return ids[u.dept]; });
    },
    deptTotal: function (id) { var self = this; return this.descendants(id).reduce(function (s, d) { return s + (self.deptCounts[d] || 0); }, 0); },
    loadMyGroups: function () {
      var self = this;
      if (this.myGroups) return Promise.resolve(this.myGroups);
      return api('/api/my-groups').then(function (j) {
        self.myGroups = j.groups.map(function (g) { return { id: g[0], name: g[1], members: g[2], key: norm(g[1]), mine: true }; });
        self.myGroups.forEach(function (g) { self.groupById[g.id] = g; });
        return self.myGroups;
      }).catch(function () { self.myGroups = []; return []; });
    },
    search: function (q, limit) {
      var terms = String(q || '').split(/[\s　]+/).map(norm).filter(Boolean);
      if (!terms.length) return [];
      var res = [];
      for (var i = 0; i < this.users.length; i++) {
        var u = this.users[i], ok = true;
        for (var t = 0; t < terms.length; t++) { if (u.key.indexOf(terms[t]) < 0) { ok = false; break; } }
        if (!ok) continue;
        var score = u.nkey.indexOf(terms[0]) === 0 ? 0 : (u.nkey.indexOf(terms[0]) > 0 ? 1 : 2);
        if (u.empno && norm(u.empno) === terms[0]) score = -1;
        res.push([score, u.rank, u]);
      }
      res.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1] || (a[2].kana < b[2].kana ? -1 : 1); });
      return res.slice(0, limit || 50).map(function (r) { return r[2]; });
    },
    searchDepts: function (q, limit) {
      var t = norm(q); if (!t) return [];
      return this.depts.filter(function (d) { return d.key.indexOf(t) >= 0; }).slice(0, limit || 8);
    },
    searchGroups: function (q, limit) {
      var t = norm(q); if (!t) return [];
      var all = this.groups.concat(this.myGroups || []);
      return all.filter(function (g) { return g.key.indexOf(t) >= 0; }).slice(0, limit || 6);
    },
    tokenInfo: function (tok) {
      if (tok === 'all') return { tok: tok, type: 'all', label: '全職員', count: this.users.length };
      var k = tok.charAt(0), id = parseInt(tok.slice(2), 10);
      if (k === 'u') { var u = this.byId[id]; return u ? { tok: tok, type: 'user', label: u.name, sub: u.deptName, count: 1 } : { tok: tok, type: 'user', label: '（退職・無効）', count: 0 }; }
      if (k === 'd') { var d = this.deptById[id]; return d ? { tok: tok, type: 'dept', label: d.name, count: this.deptTotal(id) } : null; }
      if (k === 'g') { var g = this.groupById[id]; return g ? { tok: tok, type: 'group', label: g.name, count: g.members.length, mine: g.mine } : { tok: tok, type: 'group', label: 'グループ', count: 0 }; }
      return null;
    },
    expand: function (tokens) {
      var self = this, set = {};
      tokens.forEach(function (tok) {
        if (tok === 'all') self.users.forEach(function (u) { set[u.id] = 1; });
        var k = tok.charAt(0), id = parseInt(tok.slice(2), 10);
        if (k === 'u' && self.byId[id]) set[id] = 1;
        if (k === 'd') self.usersInDept(id).forEach(function (u) { set[u.id] = 1; });
        if (k === 'g' && self.groupById[id]) self.groupById[id].members.forEach(function (m) { if (self.byId[m]) set[m] = 1; });
      });
      return Object.keys(set).map(Number);
    }
  };

  // ------------------------------------------------------------------ ドロップダウン・共通UI
  document.addEventListener('click', function (e) {
    var tog = e.target.closest('[data-dropdown-toggle]');
    $$('.dropdown.open').forEach(function (d) { if (!tog || d !== tog.closest('[data-dropdown]')) { if (!d.contains(e.target) || tog) d.classList.remove('open'); } });
    if (tog) { e.preventDefault(); tog.closest('[data-dropdown]').classList.toggle('open'); }

    var act = e.target.closest('[data-action]');
    if (!act) return;
    var a = act.getAttribute('data-action');
    if (a === 'toggle-sidebar') { document.body.classList.toggle('nav-open'); }
    else if (a === 'close-sidebar') { document.body.classList.remove('nav-open'); }
    else if (a === 'dismiss') { act.closest('.alert').remove(); }
    else if (a === 'back') { if (history.length > 1) { e.preventDefault(); history.back(); } }
    else if (a === 'palette') { Palette.open(); }
    else if (a === 'load-notifications') { loadNotifications(); }
    else if (a === 'read-all-notifications') {
      api('/api/notifications/read', { body: {} }).then(function () { if (act.getAttribute('data-reload')) location.reload(); else { loadNotifications(true); Poll.now(); } });
    }
    else if (a === 'print') { window.print(); }
    else if (a === 'close-dialog') { var d = act.closest('dialog'); if (d) d.close(); }
  });

  document.addEventListener('submit', function (e) {
    var f = e.target;
    var sb = e.submitter;
    var msg = (sb && (sb.getAttribute('data-confirm') || sb.getAttribute('data-confirm-btn'))) || f.getAttribute('data-confirm');
    if (msg && !window.confirm(msg)) { e.preventDefault(); return; }
    // 二重送信防止
    if (!f.hasAttribute('data-no-lock')) {
      setTimeout(function () { $$('button[type=submit]', f).forEach(function (b) { b.disabled = true; }); }, 0);
      setTimeout(function () { $$('button[type=submit]', f).forEach(function (b) { b.disabled = false; }); }, 6000);
    }
  });

  document.addEventListener('change', function (e) {
    if (e.target.matches('[data-check-all]')) {
      var n = e.target.getAttribute('data-check-all'), f = e.target.form || document;
      $$('input[type=checkbox][name="' + n + '"]', f).forEach(function (c) { if (!c.disabled) c.checked = e.target.checked; });
    }
    if (e.target.matches('[data-autosubmit]')) { var f = e.target.form; if (f) f.submit(); }
  });

  // テーブルの絞り込み（data-filter-table="#id"、行の data-text を検索）
  $$('[data-filter-table]').forEach(function (inp) {
    var table = $(inp.getAttribute('data-filter-table')); if (!table) return;
    var counter = $('[data-filter-count="' + inp.getAttribute('data-filter-table') + '"]');
    var rows = $$('tbody tr', table).map(function (tr) { return [tr, norm(tr.getAttribute('data-text') || tr.textContent)]; });
    inp.addEventListener('input', function () {
      var terms = inp.value.split(/[\s\u3000]+/).map(norm).filter(Boolean), n = 0;
      rows.forEach(function (r) { var ok = terms.every(function (t) { return r[1].indexOf(t) >= 0; }); r[0].hidden = !ok; if (ok) n++; });
      if (counter) counter.textContent = n + '名';
    });
  });

  $$('[data-autohide]').forEach(function (el) { if (el.classList.contains('success') || el.classList.contains('info')) setTimeout(function () { el.style.transition = 'opacity .4s'; el.style.opacity = '0'; setTimeout(function () { el.remove(); }, 400); }, 5000); });

  // ------------------------------------------------------------------ 通知ドロップダウン
  var notifLoadedAt = 0;
  function loadNotifications(force) {
    if (!force && Date.now() - notifLoadedAt < 15000) return;
    notifLoadedAt = Date.now();
    var box = $('#notif-list'); if (!box) return;
    api('/api/notifications').then(function (j) {
      if (!j.items.length) { box.innerHTML = '<div class="empty sm">通知はありません</div>'; return; }
      var ic = { notice: 'megaphone', wf: 'stamp', schedule: 'calendar-days', survey: 'clipboard-list', chat: 'messages-square', system: 'info' };
      box.innerHTML = j.items.map(function (n) {
        return '<a class="notif-item' + (n.unread ? ' unread' : '') + '" href="/n/' + n.id + '">' + icon(ic[n.kind] || 'bell') +
          '<span><span class="t">' + esc(n.title) + '</span><small>' + esc(n.ago) + '</small></span></a>';
      }).join('');
    }).catch(function () { box.innerHTML = '<div class="empty sm">読み込めませんでした</div>'; });
  }

  // ------------------------------------------------------------------ バッジのポーリング
  var Poll = {
    interval: Math.max(20, parseInt(meta('poll') || '60', 10)) * 1000,
    timer: null, lastNotif: ls.get('agw.lastNotif') || 0,
    start: function () {
      if (!ME) return;
      var self = this;
      window.addEventListener('storage', function (e) { if (e.key === 'agw.poll') { var v = ls.get('agw.poll'); if (v && v.u === ME) self.apply(v.d, true); } });
      document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'visible') self.tick(); });
      this.timer = setInterval(function () { self.tick(); }, this.interval);
    },
    tick: function () {
      if (document.visibilityState !== 'visible') return;   // 非表示タブは通信しない
      var c = ls.get('agw.poll');
      if (c && c.u === ME && Date.now() - c.t < this.interval * 0.8) return;  // 他のタブが取得済み
      this.now();
    },
    now: function () {
      var self = this;
      ls.set('agw.poll', { u: ME, t: Date.now(), d: null });
      api('/api/poll').then(function (j) { ls.set('agw.poll', { u: ME, t: Date.now(), d: j }); self.apply(j); }).catch(function () {});
    },
    apply: function (j, fromOtherTab) {
      if (!j) return;
      var c = j.counts || {};
      $$('[data-badge]').forEach(function (el) {
        var k = el.getAttribute('data-badge'); if (!k) return;
        var n = c[k] || 0;
        el.textContent = n > 99 ? '99+' : n; el.hidden = !n;
      });
      var total = (c.msg || 0) + (c.notif || 0) + (c.chat || 0);
      document.title = document.title.replace(/^\(\d+\) /, '');
      if (total) document.title = '(' + total + ') ' + document.title;
      if (j.latest && j.latest.id > this.lastNotif) {
        if (this.lastNotif && !fromOtherTab) toast(j.latest.title, 'bell', '/n/' + j.latest.id);
        this.lastNotif = j.latest.id; ls.set('agw.lastNotif', j.latest.id);
        notifLoadedAt = 0;
      }
      if (j.dv && j.dv !== meta('dir-version')) {
        // 名簿が更新された → 次回の名簿利用時に再取得
        var m = document.querySelector('meta[name="dir-version"]'); if (m) m.content = j.dv;
        Dir.ready = null;
      }
      document.dispatchEvent(new CustomEvent('agw:poll', { detail: j }));
    }
  };

  // ------------------------------------------------------------------ 在席のクイック変更
  function setPresence(data) {
    return api('/api/presence', { body: data }).then(function (j) {
      var chip = $('#my-presence');
      if (chip) { chip.setAttribute('data-status', j.status); chip.querySelector('.dot').className = 'dot st-' + j.status; chip.querySelector('.lbl').textContent = j.label; }
      $$('.presence-opt').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-set-presence') === j.status); });
      document.dispatchEvent(new CustomEvent('agw:presence', { detail: j }));
      toast('在席状況を「' + j.label + '」にしました');
      return j;
    }).catch(function (e) { toast(e.message, 'error'); });
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-set-presence]');
    if (b) { setPresence({ status: b.getAttribute('data-set-presence') }); var d = b.closest('[data-dropdown]'); if (d) d.classList.remove('open'); }
    if (e.target.closest('[data-action="save-presence-note"]')) {
      setPresence({ note: $('#presence-note').value, until: $('#presence-until').value });
      var dd = e.target.closest('[data-dropdown]'); if (dd) dd.classList.remove('open');
    }
  });
  (function () { var chip = $('#my-presence'); if (chip) $$('.presence-opt').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-set-presence') === chip.getAttribute('data-status')); }); })();

  // ------------------------------------------------------------------ 検索パレット（Ctrl+K または /）
  var PAGES = [
    ['ホーム', '/', 'house', 'ほーむ ダッシュボード top'], ['スケジュール', '/schedule', 'calendar-days', 'すけじゅーる 予定 カレンダー'],
    ['予定を追加', '/schedule/new', 'calendar-plus', 'よてい 新規 作成'], ['部署の週間予定', '/schedule?view=group', 'calendar-range', 'ぐるーぷ 部署 週間'],
    ['施設・備品予約', '/facility', 'door-open', 'しせつ 会議室 予約 備品'], ['在席・行き先ボード', '/presence', 'map-pin', 'ざいせき 行き先 所在'],
    ['通達・回覧', '/notice', 'megaphone', 'つうたつ 回覧 掲示板 お知らせ'], ['通達を作成', '/notice/new', 'megaphone', 'つうたつ 新規'],
    ['メッセージ', '/message', 'mail', 'めっせーじ メール 受信箱'], ['メッセージを送る', '/message/new', 'send', 'めっせーじ 新規 送信'],
    ['チャット', '/chat', 'messages-square', 'ちゃっと'], ['申請・承認', '/workflow', 'stamp', 'しんせい しょうにん ワークフロー 稟議'],
    ['申請する', '/workflow/new', 'file-plus', 'しんせい 休暇 時間外 インシデント 物品'], ['文書管理', '/docs', 'folder-open', 'ぶんしょ 規程 マニュアル 様式'],
    ['アンケート', '/survey', 'clipboard-list', 'あんけーと 調査'], ['職員名簿', '/directory', 'contact', 'めいぼ 内線 PHS 電話帳'],
    ['通知', '/notifications', 'bell', 'つうち'], ['個人設定', '/me/settings', 'sliders-horizontal', 'せってい'],
    ['パスワード変更', '/me/password', 'key-round', 'ぱすわーど'], ['マイグループ', '/me/groups', 'users', 'ぐるーぷ 宛先']
  ].map(function (p) { return { label: p[0], href: p[1], icon: p[2], key: norm(p[0] + p[3]) }; });

  var Palette = {
    dlg: null, sel: 0, items: [],
    open: function () {
      this.dlg = this.dlg || $('#palette'); if (!this.dlg) return;
      var q = $('#palette-q'); q.value = '';
      if (!this.dlg.open) this.dlg.showModal();
      this.render(''); q.focus();
      Dir.load().then(function () { if (Palette.dlg.open) Palette.render(q.value); });
    },
    render: function (q) {
      var html = [], items = [], self = this, nq = norm(q);
      var pages = PAGES.filter(function (p) { return !nq || p.key.indexOf(nq) >= 0; }).slice(0, nq ? 5 : 8);
      if (q && Dir.users.length) {
        var users = Dir.search(q, 8);
        if (users.length) {
          html.push('<div class="pal-sec">職員</div>');
          users.forEach(function (u) {
            items.push('/directory/' + u.id);
            html.push('<div class="pal-item" data-i="' + (items.length - 1) + '">' + avatar(u) +
              '<div class="grow"><b>' + highlight(u.name, q) + '</b> <small style="display:inline">' + esc(u.kana) + '</small><small>' +
              esc([u.deptName, u.posName || u.job].filter(Boolean).join('・')) + (u.ext ? '　内線 ' + esc(u.ext) : '') + (u.phs ? '　PHS ' + esc(u.phs) : '') + '</small></div>' +
              '<span class="acts"><a href="/message/new?to=u:' + u.id + '">メッセージ</a><a href="/chat/dm/' + u.id + '">チャット</a><a href="/schedule?view=group&u=' + u.id + '">予定</a></span></div>');
          });
        }
        var depts = Dir.searchDepts(q, 4);
        if (depts.length) {
          html.push('<div class="pal-sec">部署</div>');
          depts.forEach(function (d) {
            items.push('/directory?dept=' + d.id);
            html.push('<div class="pal-item" data-i="' + (items.length - 1) + '"><span class="room-ic">' + icon('building-2') + '</span><div class="grow"><b>' + highlight(d.name, q) + '</b><small>' + esc(d.path) + '・' + Dir.deptTotal(d.id) + '名</small></div>' +
              '<span class="acts"><a href="/presence?dept=' + d.id + '">在席</a><a href="/schedule?view=group&dept=' + d.id + '">週間予定</a></span></div>');
          });
        }
      }
      if (pages.length) {
        html.push('<div class="pal-sec">機能</div>');
        pages.forEach(function (p) { items.push(p.href); html.push('<div class="pal-item" data-i="' + (items.length - 1) + '"><span class="room-ic">' + icon(p.icon) + '</span><div class="grow"><b>' + esc(p.label) + '</b></div></div>'); });
      }
      if (!items.length) html.push('<div class="empty sm">「' + esc(q) + '」に一致する項目はありません</div>');
      $('#palette-results').innerHTML = html.join('');
      this.items = items; this.sel = 0; this.mark();
    },
    mark: function () { var self = this; $$('#palette-results .pal-item').forEach(function (el) { el.classList.toggle('sel', +el.getAttribute('data-i') === self.sel); if (+el.getAttribute('data-i') === self.sel) el.scrollIntoView({ block: 'nearest' }); }); },
    go: function (i) { if (this.items[i]) location.href = this.items[i]; }
  };
  document.addEventListener('keydown', function (e) {
    var tag = (e.target.tagName || '').toLowerCase();
    var typing = tag === 'input' || tag === 'textarea' || tag === 'select' || e.target.isContentEditable;
    if ((e.key === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) { e.preventDefault(); Palette.open(); }
  });
  (function () {
    var q = $('#palette-q'); if (!q) return;
    var t;
    q.addEventListener('input', function () { clearTimeout(t); t = setTimeout(function () { Palette.render(q.value); }, 60); });
    q.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown') { e.preventDefault(); Palette.sel = Math.min(Palette.items.length - 1, Palette.sel + 1); Palette.mark(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); Palette.sel = Math.max(0, Palette.sel - 1); Palette.mark(); }
      else if (e.key === 'Enter') { e.preventDefault(); Palette.go(Palette.sel); }
    });
    $('#palette-results').addEventListener('click', function (e) {
      if (e.target.closest('a')) return;
      var it = e.target.closest('.pal-item'); if (it) Palette.go(+it.getAttribute('data-i'));
    });
    $('#palette').addEventListener('click', function (e) { if (e.target.id === 'palette') e.target.close(); });
  })();

  // ------------------------------------------------------------------ 公開
  function pageData() { var el = document.getElementById('page-data'); try { return el ? JSON.parse(el.textContent) : {}; } catch (e) { return {}; } }
  function debounce(fn, ms) { var t; return function () { var a = arguments, s = this; clearTimeout(t); t = setTimeout(function () { fn.apply(s, a); }, ms || 120); }; }

  window.AGW = { pageData: pageData, debounce: debounce, $: $, $$: $$, api: api, toast: toast, esc: esc, icon: icon, avatar: avatar, norm: norm, highlight: highlight,
    Dir: Dir, Poll: Poll, ls: ls, ME: ME, CSRF: CSRF, setPresence: setPresence };

  Poll.start();
})();
