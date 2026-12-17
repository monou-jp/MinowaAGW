/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
/* 申請書テンプレートの項目・承認経路ビルダー */
(function () {
  'use strict';
  var A = window.AGW, $ = A.$, esc = A.esc;
  var form = $('#wf-form'); if (!form) return;
  var D = A.pageData(), fields = D.fields || [], route = D.route || [];
  var TYPES = { text: '1行テキスト', textarea: '複数行テキスト', number: '数値', date: '日付', time: '時刻', select: 'プルダウン', radio: 'ラジオボタン' };
  var STEPS = { dept_manager: '申請者の所属長', parent_manager: '上位部署の長（部門長）', user: '指定した職員', choose: '申請者が選択' };
  function renderFields() {
    $('#fields').innerHTML = fields.map(function (f, i) {
      return '<div class="builder-q" data-i="' + i + '"><div class="row" style="grid-template-columns:1fr 150px auto auto">' +
        '<input class="input sm" data-f="label" value="' + esc(f.label) + '" placeholder="項目名">' +
        '<select class="select sm" data-f="type">' + Object.keys(TYPES).map(function (k) { return '<option value="' + k + '"' + (k === f.type ? ' selected' : '') + '>' + TYPES[k] + '</option>'; }).join('') + '</select>' +
        '<span class="nowrap"><label class="check small" style="margin:0 6px 0 0"><input type="checkbox" data-f="required"' + (f.required ? ' checked' : '') + '>必須</label>' +
        '<label class="check small" style="margin:0" title="申請一覧の件名に表示します"><input type="checkbox" data-f="in_title"' + (f.in_title ? ' checked' : '') + '>件名</label></span>' +
        '<span class="nowrap"><button type="button" class="icon-btn sm" data-mv="-1">' + A.icon('arrow-up', 'sm') + '</button><button type="button" class="icon-btn sm" data-mv="1">' + A.icon('arrow-down', 'sm') + '</button><button type="button" class="icon-btn sm" data-rm>' + A.icon('trash-2', 'sm') + '</button></span></div>' +
        (f.type === 'select' || f.type === 'radio' ? '<textarea class="textarea mt-8" data-f="options" style="min-height:60px" placeholder="選択肢（1行に1つ）">' + esc((f.options || []).join('\n')) + '</textarea>' : '') +
        '<input type="hidden" data-f="key" value="' + esc(f.key || '') + '"></div>';
    }).join('') || '<div class="empty sm">項目がありません</div>';
  }
  function renderRoute() {
    $('#route').innerHTML = route.map(function (s, i) {
      return '<div class="builder-q" data-r="' + i + '"><div class="flex gap-8 mb-8"><b class="nowrap">' + (i + 1) + '段目</b>' +
        '<select class="select sm" data-s="type">' + Object.keys(STEPS).map(function (k) { return '<option value="' + k + '"' + (k === s.type ? ' selected' : '') + '>' + STEPS[k] + '</option>'; }).join('') + '</select>' +
        '<button type="button" class="icon-btn sm" data-rrm>' + A.icon('trash-2', 'sm') + '</button></div>' +
        '<input class="input sm" data-s="label" value="' + esc(s.label || '') + '" placeholder="表示名（例：所属長・医療安全管理者）">' +
        (s.type === 'user' ? '<div class="mt-8" data-picker data-name="step_user_' + i + '" data-mode="single" data-value="' + (s.user_id ? 'u:' + s.user_id : '') + '" data-placeholder="承認者を検索"><div class="picker"></div></div>' : '') +
        (s.type === 'choose' ? '<label class="check small mt-8"><input type="checkbox" data-s="optional"' + (s.optional ? ' checked' : '') + '>任意（選ばなくても申請可）</label>' : '') + '</div>';
    }).join('') || '<div class="empty sm">承認経路がありません</div>';
    A.initPickers($('#route'));
  }
  $('#fields').addEventListener('input', function (e) {
    var i = +e.target.closest('[data-i]').getAttribute('data-i'), f = e.target.getAttribute('data-f');
    if (f === 'label') fields[i].label = e.target.value;
    if (f === 'options') fields[i].options = e.target.value.split('\n');
  });
  $('#fields').addEventListener('change', function (e) {
    var i = +e.target.closest('[data-i]').getAttribute('data-i'), f = e.target.getAttribute('data-f');
    if (f === 'type') { fields[i].type = e.target.value; renderFields(); }
    if (f === 'required') fields[i].required = e.target.checked;
    if (f === 'in_title') fields[i].in_title = e.target.checked;
  });
  $('#fields').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return; var i = +b.closest('[data-i]').getAttribute('data-i');
    if (b.hasAttribute('data-rm')) fields.splice(i, 1);
    if (b.hasAttribute('data-mv')) { var j = i + +b.getAttribute('data-mv'); if (j >= 0 && j < fields.length) { var t = fields[i]; fields[i] = fields[j]; fields[j] = t; } }
    renderFields();
  });
  $('#add-field').addEventListener('click', function () { fields.push({ label: '', type: 'text', required: false, options: [] }); renderFields(); });
  $('#route').addEventListener('input', function (e) { var r = e.target.closest('[data-r]'); if (r && e.target.getAttribute('data-s') === 'label') route[+r.getAttribute('data-r')].label = e.target.value; });
  $('#route').addEventListener('change', function (e) {
    var r = e.target.closest('[data-r]'); if (!r) return; var i = +r.getAttribute('data-r'), s = e.target.getAttribute('data-s');
    if (s === 'type') { route[i].type = e.target.value; renderRoute(); }
    if (s === 'optional') route[i].optional = e.target.checked;
  });
  $('#route').addEventListener('picker:change', function (e) { var r = e.target.closest('[data-r]'); var t = e.detail.tokens[0]; route[+r.getAttribute('data-r')].user_id = t ? +t.slice(2) : null; });
  $('#route').addEventListener('click', function (e) { var b = e.target.closest('[data-rrm]'); if (b) { route.splice(+b.closest('[data-r]').getAttribute('data-r'), 1); renderRoute(); } });
  $('#add-step').addEventListener('click', function () { route.push({ type: 'dept_manager', label: '' }); renderRoute(); });
  form.addEventListener('submit', function () { $('#fields_json').value = JSON.stringify(fields); $('#route_json').value = JSON.stringify(route); });
  renderFields(); renderRoute();
})();
