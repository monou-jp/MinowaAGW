# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""ホーム（ダッシュボード）"""
import datetime

from ..web import app, render, current_user
from ..models import (Event, EventAttendee, Notice, NoticeRecipient, Message, MessageRecipient, User,
                      WfRequest, WfStep, Survey, SurveyRecipient)
from ..holidays import holiday_name


def events_for(uid, start, end):
    q = (Event.select(Event, User).join(EventAttendee).switch(Event).join(User, on=(Event.owner == User.id))
         .where((EventAttendee.user == uid) & (Event.start < end) & (Event.end > start))
         .order_by(Event.all_day.desc(), Event.start))
    return list(q)


@app.route('/')
def home():
    u = current_user()
    today = datetime.date.today()
    t0 = datetime.datetime.combine(today, datetime.time())
    t1 = t0 + datetime.timedelta(days=1)
    t2 = t0 + datetime.timedelta(days=2)
    today_events = events_for(u.id, t0, t1)
    tomorrow_events = events_for(u.id, t1, t2)

    notices = list(Notice.select(Notice, NoticeRecipient).join(NoticeRecipient)
                   .where(NoticeRecipient.user == u.id)
                   .order_by(Notice.pinned.desc(), Notice.created_at.desc()).limit(8))
    must_confirm = list(Notice.select(Notice, NoticeRecipient).join(NoticeRecipient)
                        .where((NoticeRecipient.user == u.id) & (Notice.require_confirm == True)
                               & NoticeRecipient.confirmed_at.is_null())
                        .order_by(Notice.due_date.asc(nulls='LAST'), Notice.created_at.desc()).limit(5))
    messages = list(Message.select(Message, MessageRecipient, User).join(MessageRecipient)
                    .switch(Message).join(User, on=(Message.sender == User.id))
                    .where((MessageRecipient.user == u.id) & MessageRecipient.read_at.is_null()
                           & (MessageRecipient.deleted == False))
                    .order_by(Message.created_at.desc()).limit(6))
    approvals = list(WfStep.select(WfStep, WfRequest, User).join(WfRequest)
                     .join(User, on=(WfRequest.applicant == User.id))
                     .where((WfStep.approver == u.id) & (WfStep.status == 'pending'))
                     .order_by(WfRequest.created_at).limit(5))
    my_requests = list(WfRequest.select().where(WfRequest.applicant == u.id)
                       .order_by(WfRequest.updated_at.desc()).limit(5))
    surveys = list(Survey.select().join(SurveyRecipient)
                   .where((SurveyRecipient.user == u.id) & SurveyRecipient.responded_at.is_null()
                          & (Survey.status == 'open'))
                   .order_by(Survey.deadline.asc(nulls='LAST')).limit(5))
    hour = datetime.datetime.now().hour
    greet = 'おはようございます' if hour < 11 else ('こんにちは' if hour < 18 else 'お疲れさまです')
    return render('home.html', title='ホーム', today=today, holiday=holiday_name(today), greet=greet,
                  today_events=today_events, tomorrow_events=tomorrow_events, notices=notices,
                  must_confirm=must_confirm, messages=messages, approvals=approvals,
                  my_requests=my_requests, surveys=surveys, now=datetime.datetime.now())
