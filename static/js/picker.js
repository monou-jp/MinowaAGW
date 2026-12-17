/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
/* 宛先ピッカー: 職員・部署・グループを検索して選択する。
 * 名簿はブラウザ内のキャッシュ（AGW.Dir）を使うため、入力ごとの通信は発生しない。
 * <div data-picker data-name="to" data-mode="multi|single" ...> を自動で初期化する。 */
(function () {
  'use strict';
  var A = window.AGW, Dir = A.Dir, esc = A.esc, icon = A.icon;

  function Picker(el) {
    this.el = el;
    this.name = el.getAttribute('data-name');
    this.single = el.getAttribute('data-mode') === 'single';
    this.allowAll = el.getAttribute('data-allow-all') === '1' && !this.single;
    this.allowGroups = el.getAttribute('data-allow-groups') !== '0' && !this.single;
    this.usersOnly = el.getAttribute('data-users-only') === '1' || this.single;
    this.required = el.getAttribute('data-required') === '1';
    this.placeholder = el.getAttribute('data-placeholder') || '検索';
    this.tokens = (el.getAttribute('data-value') || '').split(',').filter(Boolean);
    this.exclude = (el.getAttribute('data-exclude') || '').split(',').filter(Boolean).map(Number);
    this.sel = 0; this.opts = [];
    el._picker = this;
    var self = this;
    Dir.load().then(function () { return self.allowGroups ? Dir.loadMyGroups() : null; }).then(function () { self.build(); })
      .catch(function () { el.querySelector('.picker').innerHTML = '<span class="text-red small">名簿を読み込めませんでした。再読み込みしてください。</span>'; });
  }

  Picker.prototype.build = function () {
    var self = this, el = this.el;
    var box = el.querySelector('.picker');
    box.innerHTML = '<span class="pk-chips" style="display:contents"></span><input type="text" class="picker-input" autocomplete="off" placeholder="' + esc(this.placeholder) + '">' +
      '<button type="button" class="btn sm ghost picker-browse">' + icon('list-tree', 'sm') + '一覧から選ぶ</button>';
    if (!this.single) {
      this.summary = document.createElement('div'); this.summary.className = 'picker-summary';
      box.parentNode.insertBefore(this.summary, box.nextSibling);
    }
    this.input = box.querySelector('.picker-input');
    this.chips = box.querySelector('.pk-chips');
    this.pop = document.createElement('div'); this.pop.className = 'picker-pop'; this.pop.hidden = true;
    box.appendChild(this.pop);
    box.addEventListener('click', function (e) { if (e.target === box) self.input.focus(); });
    box.querySelector('.picker-browse').addEventListener('click', function () { Browser.open(self); });
    this.input.addEventListener('input', function () { self.suggest(); });
    this.input.addEventListener('focus', function () { if (self.input.value) self.suggest(); });
    this.input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown') { e.preventDefault(); self.move(1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); self.move(-1); }
      else if (e.key === 'Enter') { if (!self.pop.hidden && self.opts.length) { e.preventDefault(); self.pick(self.opts[self.sel]); } else if (self.input.value) e.preventDefault(); }
      else if (e.key === 'Escape') { self.pop.hidden = true; }
      else if (e.key === 'Backspace' && !self.input.value && self.tokens.length) { self.remove(self.tokens[self.tokens.length - 1]); }
    });
    this.input.addEventListener('blur', function () { setTimeout(function () { self.pop.hidden = true; }, 180); });
    this.pop.addEventListener('mousedown', function (e) { e.preventDefault(); });
    this.pop.addEventListener('click', function (e) { var o = e.target.closest('.picker-opt'); if (o) self.pick(self.opts[+o.getAttribute('data-i')]); });
    this.chips.addEventListener('click', function (e) { var b = e.target.closest('[data-rm]'); if (b) self.remove(b.getAttribute('data-rm')); });
    var form = el.closest('form');
    if (form && this.required) form.addEventListener('submit', function (e) {
      if (!self.tokens.length) { e.preventDefault(); e.stopImmediatePropagation(); A.toast('宛先・対象者を選択してください', 'error'); self.input.focus(); }
    }, true);
    this.render();
  };

  Picker.prototype.suggest = function () {
    var q = this.input.value.trim(), self = this, opts = [];
    if (!q) { this.pop.hidden = true; return; }
    var nq = A.norm(q);
    if (this.allowAll && ('全職員ぜんいんall'.indexOf(nq) >= 0 || A.norm('全員').indexOf(nq) === 0)) opts.push({ tok: 'all', html: '<span class="room-ic">' + icon('users-round') + '</span><span class="grow"><b>全職員</b> <small>' + Dir.users.length + '名</small></span>' });
    if (this.allowGroups) Dir.searchGroups(q, 5).forEach(function (g) {
      opts.push({ tok: 'g:' + g.id, html: '<span class="room-ic">' + icon('users') + '</span><span class="grow"><b>' + A.highlight(g.name, q) + '</b> <small>' + g.members.length + '名</small></span><span class="tag">' + (g.mine ? 'マイグループ' : 'グループ') + '</span>' });
    });
    if (!this.single) Dir.searchDepts(q, 5).forEach(function (d) {
      opts.push({ tok: 'd:' + d.id, dept: d.id, html: '<span class="room-ic">' + icon('building-2') + '</span><span class="grow"><b>' + A.highlight(d.name, q) + '</b> <small>' + esc(d.path) + '</small></span><span class="tag">部署・' + Dir.deptTotal(d.id) + '名</span>' });
    });
    Dir.search(q, 30).forEach(function (u) {
      if (self.exclude.indexOf(u.id) >= 0) return;
      opts.push({ tok: 'u:' + u.id, html: A.avatar(u) + '<span class="grow"><b>' + A.highlight(u.name, q) + '</b> <small>' + esc(u.kana) + '</small><br><small>' +
        esc([u.deptName, u.posName, u.job].filter(Boolean).join('・')) + '</small></span><span class="tag">' + (u.empno ? 'No.' + esc(u.empno) : '') + '</span>' });
    });
    this.opts = opts; this.sel = 0;
    if (!opts.length) { this.pop.innerHTML = '<div class="empty sm">該当する職員・部署がありません</div>'; this.pop.hidden = false; return; }
    this.pop.innerHTML = opts.map(function (o, i) {
      return '<div class="picker-opt' + (self.tokens.indexOf(o.tok) >= 0 ? ' picked' : '') + '" data-i="' + i + '">' + o.html + '</div>';
    }).join('');
    this.pop.hidden = false; this.move(0);
  };
  Picker.prototype.move = function (d) {
    this.sel = Math.max(0, Math.min(this.opts.length - 1, this.sel + d));
    var self = this;
    Array.prototype.forEach.call(this.pop.querySelectorAll('.picker-opt'), function (el, i) { el.classList.toggle('sel', i === self.sel); if (i === self.sel) el.scrollIntoView({ block: 'nearest' }); });
  };
  Picker.prototype.pick = function (o) {
    if (!o) return;
    if (o.dept && this.usersOnly) { this.addMany(Dir.usersInDept(o.dept).map(function (u) { return 'u:' + u.id; })); }
    else this.add(o.tok);
    this.input.value = ''; this.pop.hidden = true; this.input.focus();
  };
  Picker.prototype.add = function (tok) {
    if (this.single) this.tokens = [tok];
    else if (tok === 'all') this.tokens = ['all'];
    else if (this.tokens.indexOf(tok) < 0) { this.tokens = this.tokens.filter(function (t) { return t !== 'all'; }); this.tokens.push(tok); }
    this.render(true);
  };
  Picker.prototype.addMany = function (toks) {
    var self = this;
    toks.forEach(function (t) { if (self.tokens.indexOf(t) < 0) self.tokens.push(t); });
    this.render(true);
  };
  Picker.prototype.remove = function (tok) { this.tokens = this.tokens.filter(function (t) { return t !== tok; }); this.render(true); };
  Picker.prototype.set = function (toks) { this.tokens = toks.slice(); this.render(true); };

  Picker.prototype.render = function (changed) {
    var self = this;
    // hidden inputs
    Array.prototype.forEach.call(this.el.querySelectorAll('input[type=hidden][name="' + this.name + '"]'), function (i) { i.remove(); });
    this.tokens.forEach(function (t) { var i = document.createElement('input'); i.type = 'hidden'; i.name = self.name; i.value = t; self.el.appendChild(i); });
    var cls = { user: '', dept: 'dept', group: 'group', all: 'all' };
    this.chips.innerHTML = this.tokens.map(function (t) {
      var inf = Dir.tokenInfo(t); if (!inf) return '';
      return '<span class="chip ' + cls[inf.type] + '" title="' + esc(inf.sub || '') + '"><span>' + esc(inf.label) + '</span>' +
        (inf.type !== 'user' ? '<small>' + inf.count + '名</small>' : '') + '<button type="button" data-rm="' + t + '" aria-label="削除">' + icon('x') + '</button></span>';
    }).join('');
    this.input.placeholder = this.tokens.length ? (this.single ? '' : '追加で検索…') : this.placeholder;
    if (this.single) this.input.style.display = this.tokens.length ? 'none' : '';
    if (this.summary) {
      var n = Dir.expand(this.tokens).length;
      this.summary.innerHTML = this.tokens.length ? ('対象：<b>' + n + '名</b>' + (this.tokens.length > 1 ? '<button type="button" class="link sm" data-clear>すべて解除</button>' : '')) : '';
      var c = this.summary.querySelector('[data-clear]'); if (c) c.onclick = function () { self.set([]); };
    }
    if (changed) this.el.dispatchEvent(new CustomEvent('picker:change', { bubbles: true, detail: { tokens: this.tokens.slice(), users: Dir.expand(this.tokens) } }));
  };

  // ------------------------------------------------------------------ 一覧から選ぶ（モーダル）
  var Browser = {
    dlg: null, picker: null, node: null, temp: [],
    ensure: function () {
      if (this.dlg) return;
      var d = document.createElement('dialog'); d.className = 'pk-modal';
      d.innerHTML = '<div class="modal-head"><h3>宛先・メンバーを選択</h3><button type="button" class="icon-btn" data-action="close-dialog">' + icon('x') + '</button></div>' +
        '<div class="pk-layout"><div class="pk-tree"></div><div class="pk-main"><div class="pk-search"><div class="input-icon grow">' + icon('search') +
        '<input class="input sm" type="text" placeholder="この一覧を絞り込み（氏名・ふりがな・職種・職員番号）"></div></div><div class="pk-bar"></div><div class="pk-users"></div></div><div class="pk-sel"></div></div>' +
        '<div class="modal-foot"><span class="grow muted small pk-count"></span><button type="button" class="btn" data-action="close-dialog">キャンセル</button><button type="button" class="btn primary pk-ok">決定</button></div>';
      document.body.appendChild(d);
      this.dlg = d;
      var self = this;
      d.querySelector('.pk-tree').addEventListener('click', function (e) { var n = e.target.closest('.node'); if (n) { self.node = n.getAttribute('data-node'); self.renderTree(); self.renderUsers(); } });
      d.querySelector('.pk-search input').addEventListener('input', function () { self.renderUsers(); });
      d.querySelector('.pk-users').addEventListener('change', function (e) {
        var cb = e.target; if (!cb.value) return;
        var t = 'u:' + cb.value;
        if (cb.checked) { if (self.picker.single) self.temp = [t]; else if (self.temp.indexOf(t) < 0) self.temp.push(t); }
        else self.temp = self.temp.filter(function (x) { return x !== t; });
        if (self.picker.single) self.renderUsers();
        self.renderSel();
      });
      d.querySelector('.pk-bar').addEventListener('click', function (e) {
        var b = e.target.closest('button'); if (!b) return;
        var a = b.getAttribute('data-a');
        var visible = self.visibleUsers();
        if (a === 'check-all') visible.forEach(function (u) { var t = 'u:' + u.id; if (self.temp.indexOf(t) < 0) self.temp.push(t); });
        if (a === 'uncheck-all') { var ids = {}; visible.forEach(function (u) { ids['u:' + u.id] = 1; }); self.temp = self.temp.filter(function (t) { return !ids[t]; }); }
        if (a === 'add-node') { var tok = self.node; if (tok === 'all') self.temp = ['all']; else if (self.temp.indexOf(tok) < 0) self.temp.push(tok); }
        self.renderUsers(); self.renderSel();
      });
      d.querySelector('.pk-sel').addEventListener('click', function (e) { var b = e.target.closest('[data-rm]'); if (b) { var t = b.getAttribute('data-rm'); self.temp = self.temp.filter(function (x) { return x !== t; }); self.renderUsers(); self.renderSel(); } });
      d.querySelector('.pk-ok').addEventListener('click', function () { self.picker.set(self.temp); d.close(); });
    },
    open: function (picker) {
      this.ensure(); this.picker = picker; this.temp = picker.tokens.slice();
      var me = Dir.byId[A.ME];
      this.node = this.node || (me && me.dept ? 'd:' + me.dept : 'all');
      this.dlg.querySelector('.pk-search input').value = '';
      this.dlg.querySelector('h3').textContent = picker.single ? '職員を選択' : '宛先・メンバーを選択';
      this.renderTree(); this.renderUsers(); this.renderSel();
      this.dlg.showModal();
      this.dlg.querySelector('.pk-search input').focus();
    },
    renderTree: function () {
      var self = this, html = ['<div class="node' + (this.node === 'all' ? ' on' : '') + '" data-node="all">' + icon('users-round', 'sm') + '全職員<small>' + Dir.users.length + '</small></div>'];
      var groups = this.picker.allowGroups || this.picker.usersOnly ? Dir.groups.concat(Dir.myGroups || []) : [];
      if ((Dir.myGroups || []).length) {
        html.push('<div class="sec">マイグループ</div>');
        Dir.myGroups.forEach(function (g) { html.push('<div class="node' + (self.node === 'g:' + g.id ? ' on' : '') + '" data-node="g:' + g.id + '">' + icon('star', 'sm') + esc(g.name) + '<small>' + g.members.length + '</small></div>'); });
      }
      if (Dir.groups.length) {
        html.push('<div class="sec">グループ・委員会</div>');
        Dir.groups.forEach(function (g) { html.push('<div class="node' + (self.node === 'g:' + g.id ? ' on' : '') + '" data-node="g:' + g.id + '">' + icon('users', 'sm') + esc(g.name) + '<small>' + g.members.length + '</small></div>'); });
      }
      html.push('<div class="sec">部署</div>');
      (function walk(pid, depth) {
        (Dir.children[pid] || []).forEach(function (id) {
          var d = Dir.deptById[id];
          html.push('<div class="node' + (self.node === 'd:' + id ? ' on' : '') + '" data-node="d:' + id + '" style="padding-left:' + (8 + depth * 14) + 'px">' + icon(depth ? 'corner-down-right' : 'building-2', 'sm') + esc(d.name) + '<small>' + Dir.deptTotal(id) + '</small></div>');
          walk(id, depth + 1);
        });
      })(0, 0);
      this.dlg.querySelector('.pk-tree').innerHTML = html.join('');
    },
    visibleUsers: function () {
      var q = this.dlg.querySelector('.pk-search input').value.trim();
      var list;
      if (q) list = Dir.search(q, 500);
      else if (this.node === 'all') list = Dir.users;
      else if (this.node.charAt(0) === 'd') list = Dir.usersInDept(+this.node.slice(2));
      else { var g = Dir.groupById[+this.node.slice(2)]; list = g ? g.members.map(function (i) { return Dir.byId[i]; }).filter(Boolean) : []; }
      var ex = this.picker.exclude;
      list = list.filter(function (u) { return ex.indexOf(u.id) < 0; });
      if (!q) list = list.slice().sort(function (a, b) { return (a.dept === b.dept ? 0 : (Dir.deptById[a.dept] || {}).sort - (Dir.deptById[b.dept] || {}).sort) || a.rank - b.rank || (a.kana < b.kana ? -1 : 1); });
      return list;
    },
    renderUsers: function () {
      var self = this, list = this.visibleUsers(), q = this.dlg.querySelector('.pk-search input').value.trim();
      var expanded = {}; Dir.expand(this.temp.filter(function (t) { return t.charAt(0) !== 'u'; })).forEach(function (i) { expanded[i] = 1; });
      var bar = [];
      bar.push('<span class="grow">' + (q ? '検索結果 ' : '') + '<b>' + list.length + '</b>名</span>');
      if (!this.picker.single) {
        bar.push('<button type="button" class="btn sm" data-a="check-all">' + icon('check-check', 'sm') + '表示中を全員選択</button><button type="button" class="btn sm ghost" data-a="uncheck-all">解除</button>');
        if (!q && !this.picker.usersOnly && (this.node !== 'all' || this.picker.allowAll)) {
          var lbl = this.node === 'all' ? '全職員' : (Dir.tokenInfo(this.node) || {}).label;
          bar.push('<button type="button" class="btn sm primary" data-a="add-node" title="異動・入職があっても自動で対象が更新されます">' + icon('plus', 'sm') + '「' + esc(lbl) + '」として追加</button>');
        }
      }
      this.dlg.querySelector('.pk-bar').innerHTML = bar.join('');
      var type = this.picker.single ? 'radio' : 'checkbox';
      this.dlg.querySelector('.pk-users').innerHTML = list.length ? list.map(function (u) {
        var on = self.temp.indexOf('u:' + u.id) >= 0, via = !on && expanded[u.id];
        return '<label class="pk-user"><input type="' + type + '" name="pk" value="' + u.id + '"' + (on || via ? ' checked' : '') + (via ? ' disabled title="部署・グループとして選択済み"' : '') + '>' + A.avatar(u) +
          '<span class="grow"><b>' + A.highlight(u.name, q) + '</b> <small>' + esc(u.kana) + '</small><br><small>' + esc([q ? u.deptName : '', u.posName, u.job].filter(Boolean).join('・')) + '</small></span>' +
          '<small>' + (u.empno ? esc(u.empno) : '') + '</small></label>';
      }).join('') : '<div class="empty sm">該当する職員がいません</div>';
    },
    renderSel: function () {
      var cls = { user: '', dept: 'dept', group: 'group', all: 'all' };
      this.dlg.querySelector('.pk-sel').innerHTML = '<div class="small bold muted">選択中</div>' + (this.temp.length ? this.temp.map(function (t) {
        var inf = Dir.tokenInfo(t); if (!inf) return '';
        return '<span class="chip ' + cls[inf.type] + '"><span>' + esc(inf.label) + (inf.type !== 'user' ? ' <small>' + inf.count + '名</small>' : '') + '</span><button type="button" data-rm="' + t + '">' + icon('x') + '</button></span>';
      }).join('') : '<div class="muted small">未選択</div>');
      this.dlg.querySelector('.pk-count').textContent = '対象 ' + Dir.expand(this.temp).length + '名';
    }
  };

  function initAll(root) {
    Array.prototype.forEach.call((root || document).querySelectorAll('[data-picker]'), function (el) { if (!el._picker) new Picker(el); });
  }
  A.Picker = Picker; A.initPickers = initAll;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { initAll(); }); else initAll();
})();
