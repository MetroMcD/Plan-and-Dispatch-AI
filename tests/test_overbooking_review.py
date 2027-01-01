# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""KI-Prüfung der Überbuchungs-Begründung + Freigabe durch den Projekt-Owner."""
import unittest
from unittest import mock

from tests import _helpers
from tests._helpers import admin_client, client_for, db, make_employee, make_task, make_user, uniq
import ai_classifier
import routes


class _SyncThread:
    def __init__(self, target=None, daemon=None, **kw):
        self._t = target

    def start(self):
        self._t()


class OverbookingReview(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.admin = admin_client()
        self.owner_role = make_employee()
        self.worker_role = make_employee()
        self.owner = make_user(employee_role=self.owner_role)
        self.worker = make_user(employee_role=self.worker_role)
        self.cust, self.proj = uniq('Kunde'), uniq('Projekt')
        cid = self.admin.post('/api/customers', json={'name': self.cust}).get_json()['id']
        self.admin.post('/api/project-master', json={
            'customer_id': cid, 'name': self.proj, 'owner_role': self.owner_role})
        self.task = make_task(self.admin, role=self.worker_role, customer=self.cust,
                              project=self.proj, estimated_hours=2)

    def _book(self, client, hours, reason, text='Arbeit', start='14:00', end=None, role=None, verdict=('ok', 'passt')):
        body = {'entry_date': '2026-08-02', 'employee_role': role or self.worker_role,
                'activity_type': 'Abrechenbar', 'over_budget_reason': reason, 'text': text}
        if end:
            body.update(start_time=start, end_time=end)
        else:
            body['hours'] = hours
        with mock.patch.object(routes.threading, 'Thread', _SyncThread), \
             mock.patch.object(ai_classifier, 'improve_time_text', return_value=('', 'aus')), \
             mock.patch.object(ai_classifier, 'review_overbooking', return_value=(verdict[0], verdict[1], '')):
            return client.post(f"/api/tasks/{self.task['id']}/time-entries", json=body)

    def _status(self, r):
        return db.get_time_entry(r.get_json()['id'])['review_status']

    def test_ok_verdict_auto_approved(self):
        r = self._book(client_for(self.worker), 3, 'Kunde wollte mehr')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self._status(r), 'approved')
        self.assertEqual(client_for(self.owner).get('/api/reviews').get_json()['count'], 0)

    def test_review_verdict_goes_to_owner_only(self):
        r = self._book(client_for(self.worker), 3, 'unklar', verdict=('review', 'vage'))
        self.assertEqual(self._status(r), 'open')
        oc = client_for(self.owner)
        j = oc.get('/api/reviews').get_json()
        self.assertEqual(j['count'], 1)
        self.assertEqual(j['reviews'][0]['review_ai_comment'], 'vage')
        self.assertEqual(client_for(self.worker).get('/api/reviews').get_json()['count'], 0)
        self.assertEqual(client_for(self.worker).post(
            f"/api/time-entries/{r.get_json()['id']}/review", json={'action': 'ok'}).status_code, 404)
        self.assertEqual(oc.post(f"/api/time-entries/{r.get_json()['id']}/review",
                                 json={'action': 'ok'}).status_code, 200)
        self.assertEqual(self._status(r), 'approved')

    def test_signal_word_overrides_ok(self):
        r = self._book(client_for(self.worker), 3, 'Fehler in Konfiguration behoben')
        self.assertEqual(self._status(r), 'open')

    def test_ai_failure_is_fail_safe(self):
        with mock.patch.object(routes.threading, 'Thread', _SyncThread), \
             mock.patch.object(ai_classifier, 'improve_time_text', return_value=('', 'aus')), \
             mock.patch.object(ai_classifier, '_lm_post', side_effect=RuntimeError('down')):
            r = client_for(self.worker).post(f"/api/tasks/{self.task['id']}/time-entries", json={
                'entry_date': '2026-08-02', 'employee_role': self.worker_role,
                'activity_type': 'Abrechenbar', 'hours': 3, 'over_budget_reason': 'x', 'text': 't'})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self._status(r), 'open')

    def test_owner_booking_needs_no_review(self):
        r = self._book(client_for(self.owner), 3, 'x', role=self.owner_role, verdict=('review', 'x'))
        self.assertEqual(self._status(r), 'approved')

    def test_warranty_and_split(self):
        wc, oc = client_for(self.worker), client_for(self.owner)
        self._book(wc, 1, 'a')   # füllt das 2-h-Budget nicht ganz, 2. Buchung überschreitet es sicher
        r = self._book(wc, None, 'unklar', start='14:00', end='16:00', verdict=('review', ''))
        eid = r.get_json()['id']
        res = oc.post(f'/api/time-entries/{eid}/review', json={'action': 'split', 'warranty_hours': '0,5'})
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        a = db.get_time_entry(eid)
        self.assertEqual((a['hours'], a['start_time'], a['end_time'], a['activity_type']),
                         (1.5, '14:00', '15:30', 'Abrechenbar'))
        parts = [e for e in db.get_time_entries(self.task['id']) if e.get('split_of') == eid]
        self.assertEqual(len(parts), 1)
        self.assertEqual((parts[0]['hours'], parts[0]['start_time'], parts[0]['end_time'],
                          parts[0]['activity_type']), (0.5, '15:30', '16:00', 'Gewährleistung'))
        # ungültige Stunden
        r2 = self._book(wc, 3, 'unklar', verdict=('review', ''))
        e2 = r2.get_json()['id']
        self.assertEqual(oc.post(f'/api/time-entries/{e2}/review',
                                 json={'action': 'split', 'warranty_hours': '3'}).status_code, 400)
        self.assertEqual(oc.post(f'/api/time-entries/{e2}/review',
                                 json={'action': 'warranty'}).status_code, 200)
        self.assertEqual(db.get_time_entry(e2)['activity_type'], 'Gewährleistung')
        self.assertEqual(db.get_time_entry(e2)['review_status'], 'warranty')


if __name__ == '__main__':
    unittest.main()
