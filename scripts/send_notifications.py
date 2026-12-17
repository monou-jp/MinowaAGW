# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
未読通知のメール送信（cron で5〜10分ごとに実行）

  */10 * * * * cd /path/to/MinowaAGW && python3 scripts/send_notifications.py

個人設定で「メールでも受け取る」をオンにした職員へ、まだメールしていない未読通知を
1通にまとめて送信します。data/settings.ini の [mail] を設定してください。
Webリクエストの中でSMTP送信を行わないため、画面の応答速度に影響しません。
"""
import datetime
import os
import smtplib
import sys
from email.mime.text import MIMEText
from email.header import Header

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from app import config  # noqa: E402
from app.models import init_db, db, User, Notification  # noqa: E402


def main():
    if not config.MAIL_ENABLED:
        print('メール送信が無効です（settings.ini の [mail] を設定してください）')
        return
    init_db()
    db.connect()
    since = datetime.datetime.now() - datetime.timedelta(days=2)
    pending = {}
    for n in (Notification.select().where(Notification.read_at.is_null() & (Notification.emailed == False)
                                          & (Notification.created_at >= since)).order_by(Notification.id)):
        pending.setdefault(n.user_id, []).append(n)
    if not pending:
        return
    users = {u.id: u for u in User.select().where(User.id.in_(list(pending)) & (User.is_active == True))}
    smtp = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=30)
    if config.SMTP_STARTTLS:
        smtp.starttls()
    if config.SMTP_USER:
        smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
    sent = 0
    for uid, items in pending.items():
        u = users.get(uid)
        ids = [n.id for n in items]
        if u and u.email and (u.prefs or {}).get('mail_notify'):
            lines = ['{} さん'.format(u.name), '', '{} に新しい通知があります。'.format(config.APP_NAME), '']
            for n in items:
                lines.append('・{}'.format(n.title))
                if config.BASE_URL:
                    lines.append('  {}/n/{}'.format(config.BASE_URL.rstrip('/'), n.id))
            lines += ['', '※ このメールは自動送信です。通知設定は「個人設定」から変更できます。']
            msg = MIMEText('\n'.join(lines), 'plain', 'utf-8')
            msg['Subject'] = Header('[{}] 新しい通知 {}件'.format(config.APP_NAME, len(items)), 'utf-8')
            msg['From'] = config.SMTP_FROM
            msg['To'] = u.email
            try:
                smtp.sendmail(config.SMTP_FROM, [u.email], msg.as_string())
                sent += 1
            except Exception as e:
                print('送信失敗', u.email, e)
                continue
        Notification.update(emailed=True).where(Notification.id.in_(ids)).execute()
    smtp.quit()
    db.close()
    print('sent:', sent)


if __name__ == '__main__':
    main()
