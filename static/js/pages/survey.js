/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Copyright (C) 2026 門王 (monou.jp) */
/* アンケート作成画面の質問ビルダー */
(function () {
  'use strict';
  var A = window.AGW, $ = A.$, esc = A.esc;
  var box = $('#questions'), form = $('#sv-form'); if (!box) return;
  var KIND = { single: '単一選択', multi: '複数選択', scale: '5段階評価', text: '自由記述' };
  var qs = (A.pageData().questions || []);
  if (!qs.length) qs = [{ kind: 'scale', text: '総合的な満足度を教えてください', options: [], required: true }];
  function render() {
    box.innerHTML = qs.map(function (q, i) {
      return '<div class="builder-q" data-i="' + i + '"><div class="row">' +
        '<input class="input sm" data-f="text" value="' + esc(q.text) + '" placeholder="Q' + (i + 1) + ' 質問文">' +
        '<select class="select sm" data-f="kind">' + Object.keys(KIND).map(function (k) { return '<option value="' + k + '"' + (k === q.kind ? ' selected' : '') + '>' + KIND[k] + '</option>'; }).join('') + '</select>' +
        '<label class="check small" style="margin:0"><input type="checkbox" data-f="required"' + (q.required ? ' checked' : '') + '>必須</label>' +
        '<span class="nowrap"><button type="button" class="icon-btn sm" data-mv="-1" title="上へ">' + A.icon('arrow-up', 'sm') + '</button><button type="button" class="icon-btn sm" data-mv="1" title="下へ">' + A.icon('arrow-down', 'sm') + '</button><button type="button" class="icon-btn sm" data-rm title="削除">' + A.icon('trash-2', 'sm') + '</button></span></div>' +
        (q.kind === 'single' || q.kind === 'multi' ? '<textarea class="textarea mt-8" data-f="options" style="min-height:70px" placeholder="選択肢を1行に1つずつ入力">' + esc((q.options || []).join('\n')) + '</textarea>' : '') +
        '</div>';
    }).join('') || '<div class="empty sm">右上のボタンから質問を追加してください</div>';
  }
  box.addEventListener('input', function (e) {
    var el = e.target, i = +el.closest('[data-i]').getAttribute('data-i'), f = el.getAttribute('data-f');
    if (f === 'text') qs[i].text = el.value;
    if (f === 'options') qs[i].options = el.value.split('\n');
  });
  box.addEventListener('change', function (e) {
    var el = e.target, i = +el.closest('[data-i]').getAttribute('data-i'), f = el.getAttribute('data-f');
    if (f === 'kind') { qs[i].kind = el.value; if ((el.value === 'single' || el.value === 'multi') && !(qs[i].options || []).filter(Boolean).length) qs[i].options = ['はい', 'いいえ']; render(); }
    if (f === 'required') qs[i].required = el.checked;
  });
  box.addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    var i = +b.closest('[data-i]').getAttribute('data-i');
    if (b.hasAttribute('data-rm')) qs.splice(i, 1);
    if (b.hasAttribute('data-mv')) { var j = i + +b.getAttribute('data-mv'); if (j >= 0 && j < qs.length) { var t = qs[i]; qs[i] = qs[j]; qs[j] = t; } }
    render();
  });
  A.$$('[data-add]').forEach(function (b) {
    b.addEventListener('click', function () {
      var k = b.getAttribute('data-add');
      qs.push({ kind: k, text: '', options: k === 'single' || k === 'multi' ? ['', ''] : [], required: true });
      render(); var last = box.querySelector('.builder-q:last-child [data-f=text]'); if (last) last.focus();
    });
  });
  form.addEventListener('submit', function () { $('#questions_json').value = JSON.stringify(qs); });
  render();
})();
