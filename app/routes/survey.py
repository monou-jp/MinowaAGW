# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""院内アンケート: 単一/複数選択・自由記述・5段階評価、匿名回答、集計・CSV"""
import csv
import datetime
import io
import json

from bottle import request, redirect, abort, response
from peewee import fn, JOIN

from ..web import (csv_writer, app, render, current_user, flash, fget, flist, qget, Pager, audit, notify, parse_date)
from ..models import db, Survey, SurveyQuestion, SurveyRecipient, SurveyResponse, User, Department
from ..directory import parse_tokens, expand_targets, target_label

KINDS = {'single': '単一選択', 'multi': '複数選択', 'scale': '5段階評価', 'text': '自由記述'}
SCALE = ['1', '2', '3', '4', '5']


def _can_manage(s, u):
    return u.is_admin or s.author_id == u.id


def _closed(s):
    return s.status == 'closed' or (s.deadline and s.deadline < datetime.date.today())


@app.get('/survey')
def survey_index():
    u = current_user()
    tab = qget('tab') or 'todo'
    if tab == 'mine':
        q = Survey.select().where(Survey.author == u.id).order_by(Survey.created_at.desc())
    elif tab == 'all' and u.is_admin:
        q = Survey.select().order_by(Survey.created_at.desc())
    else:
        q = (Survey.select(Survey, SurveyRecipient).join(SurveyRecipient).where(SurveyRecipient.user == u.id)
             .order_by(Survey.created_at.desc()))
        if tab == 'todo':
            q = q.where(SurveyRecipient.responded_at.is_null() & (Survey.status == 'open'))
        else:
            tab = 'answered'
            q = q.where(SurveyRecipient.responded_at.is_null(False) | (Survey.status == 'closed'))
    pager = Pager(q, 25)
    return render('survey/index.html', title='アンケート', tab=tab, pager=pager, today=datetime.date.today())


@app.get('/survey/new')
def survey_new():
    return render('survey/form.html', title='アンケート作成', s=None, questions=[], tokens=[])


@app.post('/survey/save')
def survey_save():
    u = current_user()
    title = fget('title')[:150]
    tokens = parse_tokens(flist('targets'))
    errors = []
    try:
        qs = json.loads(request.forms.getunicode('questions_json') or '[]')
    except ValueError:
        qs = []
    questions = []
    for q in qs[:50]:
        kind = q.get('kind') if q.get('kind') in KINDS else 'single'
        text = str(q.get('text') or '').strip()[:300]
        opts = [str(o).strip()[:100] for o in (q.get('options') or []) if str(o).strip()][:30]
        if not text:
            continue
        if kind in ('single', 'multi') and len(opts) < 2:
            errors.append('「{}」の選択肢を2つ以上入力してください。'.format(text[:20]))
        questions.append({'kind': kind, 'text': text, 'options': opts if kind in ('single', 'multi') else [],
                          'required': bool(q.get('required'))})
    if not title:
        errors.append('タイトルを入力してください。')
    if not questions:
        errors.append('質問を1つ以上作成してください。')
    ids = expand_targets(tokens, u.id)
    if not ids:
        errors.append('対象者を選択してください。')
    if errors:
        return render('survey/form.html', title='アンケート作成', s=None, questions=questions, tokens=tokens, errors=errors,
                      f={'title': title, 'description': fget('description'), 'deadline': fget('deadline'),
                         'anonymous': request.forms.get('anonymous') == '1', 'results_public': request.forms.get('results_public') == '1'})
    with db.atomic():
        s = Survey.create(title=title, description=fget('description')[:5000], author=u.id,
                          anonymous=request.forms.get('anonymous') == '1',
                          results_public=request.forms.get('results_public') == '1',
                          deadline=parse_date(fget('deadline')), targets=tokens, target_label=target_label(tokens),
                          recipient_count=len(ids))
        for i, q in enumerate(questions):
            SurveyQuestion.create(survey=s.id, sort=i, **q)
        rows = [{'survey': s.id, 'user': i} for i in ids]
        for i in range(0, len(rows), 200):
            SurveyRecipient.insert_many(rows[i:i + 200]).execute()
    notify(ids, 'survey', 'アンケートのお願い：{}{}'.format(s.title, '（{}/{}まで）'.format(s.deadline.month, s.deadline.day) if s.deadline else ''),
           '/survey/{}'.format(s.id))
    audit('survey_create', 'survey:{}'.format(s.id), '{}（{}名）'.format(s.title, len(ids)))
    flash('アンケートを配信しました（対象 {}名）。'.format(len(ids)))
    redirect('/survey/{}'.format(s.id))


@app.get('/survey/<sid:int>')
def survey_view(sid):
    u = current_user()
    s = Survey.get_or_none(Survey.id == sid)
    if not s:
        abort(404)
    rec = SurveyRecipient.get_or_none((SurveyRecipient.survey == sid) & (SurveyRecipient.user == u.id))
    manage = _can_manage(s, u)
    if not rec and not manage:
        abort(403, 'このアンケートの対象ではありません。')
    questions = list(SurveyQuestion.select().where(SurveyQuestion.survey == sid).order_by(SurveyQuestion.sort))
    mine = None
    if rec and rec.responded_at and not s.anonymous:
        mine = SurveyResponse.get_or_none((SurveyResponse.survey == sid) & (SurveyResponse.user == u.id))
    return render('survey/view.html', title=s.title, s=s, rec=rec, manage=manage, questions=questions,
                  closed=_closed(s), mine=mine, KINDS=KINDS, SCALE=SCALE)


@app.post('/survey/<sid:int>/answer')
def survey_answer(sid):
    u = current_user()
    s = Survey.get_or_none(Survey.id == sid)
    rec = SurveyRecipient.get_or_none((SurveyRecipient.survey == sid) & (SurveyRecipient.user == u.id))
    if not s or not rec:
        abort(404)
    if _closed(s):
        flash('このアンケートは締め切られました。', 'warning')
        redirect('/survey/{}'.format(sid))
    questions = list(SurveyQuestion.select().where(SurveyQuestion.survey == sid).order_by(SurveyQuestion.sort))
    answers, errors = {}, []
    for q in questions:
        key = 'q{}'.format(q.id)
        if q.kind == 'multi':
            v = [x for x in flist(key) if x in q.options]
        elif q.kind == 'single':
            v = fget(key) if fget(key) in q.options else ''
        elif q.kind == 'scale':
            v = fget(key) if fget(key) in SCALE else ''
        else:
            v = fget(key)[:3000]
        if q.required and not v:
            errors.append('「{}」に回答してください。'.format(q.text[:30]))
        answers[str(q.id)] = v
    if errors:
        flash(' '.join(errors), 'danger')
        redirect('/survey/{}'.format(sid))
    now = datetime.datetime.now()
    with db.atomic():
        if s.anonymous:
            if rec.responded_at:
                flash('匿名アンケートは回答の修正ができません。', 'warning')
                redirect('/survey/{}'.format(sid))
            SurveyResponse.create(survey=sid, user=None, answers=answers, created_at=now)
        else:
            r = SurveyResponse.get_or_none((SurveyResponse.survey == sid) & (SurveyResponse.user == u.id))
            if r:
                r.answers = answers
                r.created_at = now
                r.save()
            else:
                SurveyResponse.create(survey=sid, user=u.id, answers=answers, created_at=now)
        first = rec.responded_at is None
        rec.responded_at = now
        rec.save()
        if first:
            Survey.update(response_count=Survey.response_count + 1).where(Survey.id == sid).execute()
    flash('回答を送信しました。ご協力ありがとうございました。')
    redirect('/survey/{}'.format(sid))


def _results(s):
    questions = list(SurveyQuestion.select().where(SurveyQuestion.survey == s.id).order_by(SurveyQuestion.sort))
    responses = list(SurveyResponse.select(SurveyResponse, User).join(User, join_type=JOIN.LEFT_OUTER, on=(SurveyResponse.user == User.id))
                     .where(SurveyResponse.survey == s.id).order_by(SurveyResponse.id))
    res = []
    for q in questions:
        key = str(q.id)
        vals = [r.answers.get(key) for r in responses if r.answers and r.answers.get(key) not in (None, '', [])]
        item = {'q': q, 'n': len(vals)}
        if q.kind in ('single', 'multi', 'scale'):
            opts = q.options if q.kind != 'scale' else SCALE
            counts = {o: 0 for o in opts}
            for v in vals:
                for x in (v if isinstance(v, list) else [v]):
                    if x in counts:
                        counts[x] += 1
            item['counts'] = [(o, counts[o]) for o in opts]
            item['max'] = max(counts.values()) if counts else 0
            if q.kind == 'scale' and vals:
                item['avg'] = sum(int(v) for v in vals) / float(len(vals))
        else:
            item['texts'] = [(None if s.anonymous else (r.user.name if r.user_id else ''), r.answers.get(key))
                             for r in responses if r.answers and r.answers.get(key)]
        res.append(item)
    return res, responses


@app.get('/survey/<sid:int>/results')
def survey_results(sid):
    u = current_user()
    s = Survey.get_or_none(Survey.id == sid)
    if not s:
        abort(404)
    manage = _can_manage(s, u)
    rec = SurveyRecipient.get_or_none((SurveyRecipient.survey == sid) & (SurveyRecipient.user == u.id))
    if not manage and not (s.results_public and rec and rec.responded_at):
        abort(403, '集計結果は作成者のみ閲覧できます。')
    res, responses = _results(s)
    pending = []
    by_dept = []
    if manage:
        rows = list(SurveyRecipient.select(SurveyRecipient, User).join(User).where(SurveyRecipient.survey == sid).order_by(User.kana))
        pending = [r.user for r in rows if not r.responded_at]
        agg = {}
        dnames = {d.id: d.name for d in Department.select(Department.id, Department.name)}
        for r in rows:
            k = dnames.get(r.user.department_id, '（所属なし）')
            a = agg.setdefault(k, [0, 0])
            a[0] += 1
            a[1] += 1 if r.responded_at else 0
        by_dept = sorted(agg.items(), key=lambda x: x[1][1] / float(x[1][0]))
    return render('survey/results.html', title='集計：' + s.title, s=s, res=res, total=len(responses), manage=manage,
                  pending=pending, by_dept=by_dept, closed=_closed(s), KINDS=KINDS)


@app.get('/survey/<sid:int>/results.csv')
def survey_csv(sid):
    u = current_user()
    s = Survey.get_or_none(Survey.id == sid)
    if not s or not _can_manage(s, u):
        abort(404)
    res, responses = _results(s)
    buf = io.StringIO()
    w = csv_writer(buf)
    head = ['回答日時'] + ([] if s.anonymous else ['職員番号', '氏名']) + [r['q'].text for r in res]
    w.writerow(head)
    for r in responses:
        row = [r.created_at.strftime('%Y-%m-%d %H:%M')]
        if not s.anonymous:
            row += [r.user.employee_no if r.user_id else '', r.user.name if r.user_id else '']
        for it in res:
            v = (r.answers or {}).get(str(it['q'].id), '')
            row.append(' / '.join(v) if isinstance(v, list) else v)
        w.writerow(row)
    response.content_type = 'text/csv; charset=utf-8'
    from urllib.parse import quote
    response.set_header('Content-Disposition', "attachment; filename*=UTF-8''{}".format(quote('アンケート_{}.csv'.format(s.title[:30]))))
    return '﻿' + buf.getvalue()


@app.post('/survey/<sid:int>/<action:re:close|reopen|remind|delete>')
def survey_action(sid, action):
    u = current_user()
    s = Survey.get_or_none(Survey.id == sid)
    if not s or not _can_manage(s, u):
        abort(404)
    if action == 'close':
        s.status = 'closed'
        s.save()
        flash('アンケートを締め切りました。')
    elif action == 'reopen':
        s.status = 'open'
        if s.deadline and s.deadline < datetime.date.today():
            s.deadline = None
        s.save()
        flash('アンケートを再開しました。')
    elif action == 'remind':
        ids = [r.user_id for r in SurveyRecipient.select(SurveyRecipient.user).where((SurveyRecipient.survey == sid) & SurveyRecipient.responded_at.is_null())]
        notify(ids, 'survey', '【再通知】アンケートへのご回答をお願いします：{}'.format(s.title), '/survey/{}'.format(sid))
        flash('未回答の{}名に再通知しました。'.format(len(ids)))
    elif action == 'delete':
        s.delete_instance(recursive=True)
        audit('survey_delete', 'survey:{}'.format(sid), s.title)
        flash('アンケートを削除しました。')
        redirect('/survey?tab=mine')
    redirect('/survey/{}/results'.format(sid))
