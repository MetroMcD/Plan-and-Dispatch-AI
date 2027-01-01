# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Kunden nach Standort (v2.223): jeder Weg zu Kunden, Adressen, Ansprechpartnern, Projekten und
Meilensteinen folgt `customers.location_ids` und dem Benutzerrecht „Kunden sehen“."""
import json
import unittest

from tests import _helpers  # noqa: F401  (setzt DATA_DIR vor allen App-Importen)
from tests._helpers import admin_client, client_for, make_employee, make_task, make_user, uniq

import auth
import customer_match
import db


class Base(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.a, self.b = db.create_location(uniq('Ort'))['id'], db.create_location(uniq('Ort'))['id']
        self.free, self.ca, self.cb = self._cust(), self._cust([self.a]), self._cust([self.b])

    def _cust(self, locs=(), **kw):
        r = self.admin.post('/api/customers', json={'name': uniq('Kundin '), 'location_ids': list(locs), **kw})
        assert r.status_code == 201, r.get_json()
        return r.get_json()

    def _client(self, locs=None, **kw):
        kw.setdefault('may_edit_master_data', 1)
        return client_for(make_user(customer_scope='selected', customer_locations=','.join(locs or [self.a]), **kw))

    def _project(self, cust):
        r = self.admin.post('/api/project-master', json={'customer_id': cust['id'], 'name': uniq('Projekt ')})
        return r.get_json()


class Rule(Base):
    def test_default_sees_everything(self):
        ids = {c['id'] for c in client_for(make_user()).get('/api/customers').get_json()}
        self.assertLessEqual({self.free['id'], self.ca['id'], self.cb['id']}, ids)

    def test_scopes(self):
        emp = make_employee(location_id=self.a)
        own = client_for(make_user(employee_role=emp, customer_scope='own'))
        for c in (own, self._client()):
            ids = {x['id'] for x in c.get('/api/customers').get_json()}
            self.assertLessEqual({self.free['id'], self.ca['id']}, ids)
            self.assertNotIn(self.cb['id'], ids)
        lost = client_for(make_user(customer_scope='own'))   # kein Standort: nur „alle Standorte“
        ids = {x['id'] for x in lost.get('/api/customers').get_json()}
        self.assertIn(self.free['id'], ids)
        self.assertNotIn(self.ca['id'], ids)
        self.assertIsNone(auth.customer_locations({'is_admin': 1, 'customer_scope': 'selected'}))

    def test_planner_and_master_data_do_not_lift_the_limit(self):
        c = self._client(may_plan=1)
        self.assertNotIn(self.cb['id'], {x['id'] for x in c.get('/api/customers').get_json()})

    def test_admin_sets_right_and_me_reports_it(self):
        u = make_user()
        url = '/api/admin/users/' + u['id']
        self.assertEqual(self.admin.put(url, json={'customer_scope': 'xx'}).status_code, 400)
        r = self.admin.put(url, json={'customer_scope': 'selected', 'customer_locations': [self.a, 'weg']})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(client_for(u).get('/api/me').get_json()['customer_locations'], [self.a])


class Directory(Base):
    def test_by_id_is_404(self):
        p = self._project(self.cb)
        ms = self.admin.post('/api/milestones', json={'project_id': p['id'], 'name': 'M'}).get_json()
        addr = self.admin.post(f"/api/customers/{self.cb['id']}/addresses", json={'label': 'x'}).get_json()
        con = self.admin.post(f"/api/customers/{self.cb['id']}/contacts", json={'last_name': 'x'}).get_json()
        c, cid, pid = self._client(may_plan=1), self.cb['id'], p['id']
        for method, url, body in (
                ('get', f'/api/customers/{cid}/directory', None), ('get', f'/api/customers/{cid}/domain-events', None),
                ('put', f'/api/customers/{cid}', {'name': 'y'}), ('delete', f'/api/customers/{cid}', None),
                ('post', f'/api/customers/{cid}/addresses', {'label': 'y'}),
                ('post', f'/api/customers/{cid}/contacts', {'last_name': 'y'}),
                ('put', f"/api/customer-addresses/{addr['id']}", {'label': 'y'}),
                ('delete', f"/api/customer-addresses/{addr['id']}", None),
                ('put', f"/api/contacts/{con['id']}", {'last_name': 'y'}), ('delete', f"/api/contacts/{con['id']}", None),
                ('get', f'/api/project-master/{pid}/budget', None), ('put', f'/api/project-master/{pid}', {'name': 'y'}),
                ('get', f'/api/project-master/{pid}/files', None),
                ('post', f'/api/project-master/{pid}/status', {'status': 'paused'}),
                ('post', f'/api/project-master/{pid}/golive/preview', {}),
                ('post', f'/api/project-master/{pid}/golive/apply', {}),
                ('post', f'/api/project-master/{pid}/baseline', {}), ('delete', f'/api/project-master/{pid}', None),
                ('post', '/api/milestones', {'project_id': pid, 'name': 'y'}),
                ('put', f"/api/milestones/{ms['id']}", {'name': 'y'}), ('delete', f"/api/milestones/{ms['id']}", None)):
            r = getattr(c, method)(url, json=body)
            self.assertEqual(r.status_code, 404, (method, url, r.get_data(as_text=True)[:200]))
        self.assertEqual(c.post('/api/project-master', json={'customer_id': cid, 'name': 'y'}).status_code, 400)
        self.assertEqual(db.get_customer(cid)['name'], self.cb['name'])
        self.assertIsNotNone(db.get_project(pid))

    def test_lists_and_name_lookups(self):
        p, own = self._project(self.cb), self._project(self.ca)
        self.admin.post('/api/milestones', json={'project_id': p['id'], 'name': 'Geheim'})
        c, name = self._client(), self.cb['name']
        ids = {x['id'] for x in c.get('/api/project-master').get_json()}
        self.assertIn(own['id'], ids)
        self.assertNotIn(p['id'], ids)
        self.assertNotIn(p['id'], c.get('/api/project-progress').get_json())
        q = {'customer': name, 'project': p['name']}
        self.assertEqual(c.get('/api/milestones', query_string={'project_id': p['id']}).get_json(), [])
        self.assertEqual(c.get('/api/milestones', query_string=q).get_json(), [])
        self.assertEqual(c.get('/api/projects', query_string=q).get_json(), [])
        self.assertIsNone(c.get('/api/budget-release/preview', query_string=q).get_json()['budget'])
        for url in ('/api/project-health', '/api/soll-ist'):
            self.assertNotIn('Geheim', c.get(url, query_string=q).get_data(as_text=True), url)
        self.assertEqual(c.get('/api/project-health', query_string=q).get_json()['project_id'], '')

    def test_address_can_be_narrower_and_contacts_follow(self):
        cust = self._cust([self.a, self.b])
        base = f"/api/customers/{cust['id']}"
        other = db.create_location(uniq('Ort'))['id']
        self.assertEqual(self.admin.post(base + '/addresses', json={'label': 'x', 'location_ids': [other]}).status_code, 400)
        ab = self.admin.post(base + '/addresses', json={'label': 'nur b', 'location_ids': [self.b]}).get_json()
        both = self.admin.post(base + '/addresses', json={'label': 'alle'}).get_json()
        for name, aid in (('b', ab['id']), ('frei', ''), ('alle', both['id'])):
            self.admin.post(base + '/contacts', json={'last_name': name, 'address_id': aid})
        d = self._client().get(base + '/directory').get_json()
        self.assertEqual([x['id'] for x in d['addresses']], [both['id']])
        self.assertEqual({x['last_name'] for x in d['contacts']}, {'frei', 'alle'})
        self.assertEqual(len(self._client([self.b]).get(base + '/directory').get_json()['contacts']), 3)


class Editing(Base):
    def test_restricted_editor_gives_only_own_locations(self):
        c = self._client()
        new = c.post('/api/customers', json={'name': uniq('Neu ')})
        self.assertEqual((new.status_code, new.get_json()['location_ids']), (201, self.a))
        for locs in ([self.b], [self.a, self.b], []):
            r = c.post('/api/customers', json={'name': uniq('Neu '), 'location_ids': locs})
            self.assertEqual(r.status_code, 403, locs)
        url = '/api/customers/' + self.ca['id']
        self.assertEqual(c.put(url, json={'city': 'X', 'location_ids': [self.a]}).status_code, 200)
        self.assertEqual(c.put(url, json={'location_ids': []}).status_code, 403)
        self.assertEqual(c.put('/api/customers/' + self.free['id'], json={'location_ids': [self.a]}).status_code, 403)
        self.assertEqual(c.put('/api/customers/' + self.free['id'], json={'city': 'X', 'location_ids': []}).status_code, 200)

    def test_unknown_location_never_means_all(self):
        r = self.admin.put('/api/customers/' + self.ca['id'], json={'location_ids': ['gibtsnicht']})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(db.get_customer(self.ca['id'])['location_ids'], self.a)

    def test_many_locations_are_not_cut_off(self):
        ids = sorted(db.create_location(uniq('Ort'))['id'] for _ in range(8))
        cust = self._cust(ids)
        a = self.admin.post(f"/api/customers/{cust['id']}/addresses", json={'label': 'x', 'location_ids': ids}).get_json()
        self.assertEqual((cust['location_ids'], a['location_ids']), (','.join(ids), ','.join(ids)))

    def test_no_duplicate_and_no_domain_theft(self):
        self.admin.put('/api/customers/' + self.cb['id'], json={'email_domains': 'geheim-b.example'})
        c = self._client()
        for body in ({'name': self.cb['name'].upper()}, {'name': uniq('Neu '), 'email_domains': 'geheim-b.example'}):
            r = c.post('/api/customers', json=body)
            self.assertEqual((r.status_code, r.get_json()['code']), (409, 'customer_hidden'))
        self.assertEqual(db.get_customer(self.cb['id'])['email_domains'], 'geheim-b.example')

    def test_used_location_cannot_be_deleted(self):
        r = self.admin.delete('/api/admin/locations/' + self.a)
        self.assertEqual((r.status_code, r.get_json()['usage']['customers']), (409, 1))
        lone = db.create_location(uniq('Ort'))['id']
        u = make_user(customer_scope='selected', customer_locations=lone)
        self.assertEqual(self.admin.delete('/api/admin/locations/' + lone).status_code, 409)
        db.update_user(u['id'], {'customer_scope': '', 'customer_locations': ''})
        self.assertEqual(self.admin.delete('/api/admin/locations/' + lone).status_code, 200)


class Tasks(Base):
    def test_hidden_customer_cannot_be_assigned(self):
        c = self._client()
        self.assertEqual(c.post('/api/tasks', json={'title': 'x', 'customer': self.cb['name']}).status_code, 409)
        t = c.post('/api/tasks', json={'title': 'x', 'customer': self.ca['name']}).get_json()
        url = '/api/tasks/' + t['id']
        self.assertEqual(c.put(url, json={'customer': self.cb['name']}).status_code, 409)
        self.assertEqual(c.put(url, json={'customer': 'Freitext'}).status_code, 200)

    def test_existing_assignment_survives_saving(self):
        p = self._project(self.cb)
        con = self.admin.post(f"/api/customers/{self.cb['id']}/contacts",
                              json={'last_name': 'Muster', 'notes': 'intern'}).get_json()
        t = make_task(self.admin, title='x', customer=self.cb['name'], project=p['name'], contact_id=con['id'])
        c, url = self._client(), '/api/tasks/' + t['id']
        r = c.put(url, json={'title': 'neu', 'customer': self.cb['name'], 'project': '', 'contact_id': '', 'milestone_id': ''})
        self.assertEqual(r.status_code, 200, r.get_json())
        got = db.get_task(t['id'])
        self.assertEqual((got['title'], got['project'], got['contact_id']), ('neu', p['name'], con['id']))
        contact = c.get(url + '/contact').get_json()['contact']
        self.assertEqual(contact['last_name'], 'Muster')
        self.assertNotIn('notes', contact)
        sub = c.post('/api/tasks', json={'title': 's', 'customer': self.cb['name'], 'parent_task_id': t['id']})
        self.assertEqual(sub.status_code, 201, sub.get_json())

    def test_import_skips_hidden_and_creates_for_own_location(self):
        neu = uniq('Import ')
        r = self._client().post('/api/import', json={'tasks': [
            {'title': 'a', 'customer': self.cb['name']}, {'title': 'b', 'customer': neu}]}).get_json()
        self.assertEqual([s['title'] for s in r['skipped']], ['a'])
        self.assertEqual(next(c for c in db.get_customers() if c['name'] == neu)['location_ids'], self.a)


    def test_contact_outside_the_list_is_still_reported(self):
        """Verborgene Adresse oder inaktiv: Der Dialog braucht den eingetragenen, sonst löscht Speichern ihn."""
        cust = self._cust([self.a, self.b])
        base = f"/api/customers/{cust['id']}"
        addr = self.admin.post(base + '/addresses', json={'label': 'b', 'location_ids': [self.b]}).get_json()
        self.admin.post(base + '/contacts', json={'last_name': 'Haupt', 'is_primary': 1})
        hidden = self.admin.post(base + '/contacts', json={'last_name': 'Fern', 'address_id': addr['id']}).get_json()
        gone = self.admin.post(base + '/contacts', json={'last_name': 'Weg', 'active': 0}).get_json()
        other = self.admin.post(f"/api/customers/{self.cb['id']}/contacts", json={'last_name': 'Fremd'}).get_json()
        c = self._client()
        for con, want in ((hidden, 'Fern'), (gone, 'Weg'), (other, 'Haupt')):
            t = make_task(self.admin, title='x', customer=cust['name'], contact_id=con['id'])
            got = c.get(f"/api/tasks/{t['id']}/contact").get_json()['contact']
            self.assertEqual(got['last_name'], want)

    def test_learning_never_takes_a_domain_from_a_hidden_customer(self):
        db.set_settings({'outlook_learn_domains': '1'})
        self.addCleanup(db.set_settings, {'outlook_learn_domains': '0'})
        domain = uniq('dom').lower() + '.example'
        self.admin.put('/api/customers/' + self.cb['id'], json={'email_domains': domain})
        for client, left in ((self._client(), domain), (self.admin, '')):
            for _ in range(2):
                t = make_task(self.admin, title='x', customer=self.cb['name'])
                db.create_email_source(t['id'], uniq('m'), from_addr='p@' + domain, domain=domain)
                r = client.put('/api/tasks/' + t['id'], json={'customer': self.ca['name']})
                self.assertEqual(r.status_code, 200)
            self.assertEqual(db.get_customer(self.cb['id'])['email_domains'], left)


class Cleanup(Base):
    def test_customer_with_hidden_addresses_is_not_deleted(self):
        cust = self._cust([self.a, self.b])
        url = '/api/customers/' + cust['id']
        a = self.admin.post(url + '/addresses', json={'label': 'b', 'location_ids': [self.b]}).get_json()
        r = self._client().delete(url)
        self.assertEqual((r.status_code, r.get_json()['code']), (409, 'hidden_addresses'))
        self.assertIsNotNone(db.get_customer_address(a['id']))
        self.assertEqual(self._client([self.a, self.b]).delete(url).status_code, 200)

    def test_narrowing_a_customer_keeps_addresses_valid(self):
        cust = self._cust([self.a, self.b])
        url = '/api/customers/' + cust['id']
        both = self.admin.post(url + '/addresses', json={'label': 'beide', 'location_ids': [self.a, self.b]}).get_json()
        only = self.admin.post(url + '/addresses', json={'label': 'nur b', 'location_ids': [self.b]}).get_json()
        r = self.admin.put(url, json={'location_ids': [self.a]})
        self.assertEqual((r.status_code, r.get_json()['names']), (409, 'nur b'))
        self.assertEqual(len(db.get_customer(cust['id'])['location_ids'].split(',')), 2)
        self.admin.delete('/api/customer-addresses/' + only['id'])
        self.assertEqual(self.admin.put(url, json={'location_ids': [self.a]}).status_code, 200)
        self.assertEqual(db.get_customer_address(both['id'])['location_ids'], self.a)

    def test_old_ticks_do_not_block_deleting_a_location(self):
        lone = db.create_location(uniq('Ort'))['id']
        u = make_user(customer_scope='', customer_locations=','.join([self.a, lone]))
        self.assertEqual(self.admin.delete('/api/admin/locations/' + lone).status_code, 200)
        self.assertEqual(db.get_user(u['id'])['customer_locations'], self.a)


class Matching(Base):
    def test_mail_of_hidden_customer_is_not_guessed(self):
        self.admin.put('/api/customers/' + self.cb['id'], json={'email_domains': 'versteckt.example'})
        mail = {'from_addr': 'x@versteckt.example', 'subject': self.ca['name'], 'body_text': ''}
        res = customer_match.resolve_customer(mail, use_ai=False)
        self.assertEqual(res['customer'], self.cb['name'])
        res = customer_match.resolve_customer(
            mail, use_ai=False, visible=lambda c: auth.customer_visible({self.a}, c))
        self.assertEqual((res['customer'], res['hidden']), ('', True))

    def test_config_export_and_import_use_names(self):
        u = make_user(customer_scope='selected', customer_locations=self.a)
        doc = json.loads(self.admin.get('/api/admin/config-export').get_data(as_text=True))
        row = next(b for b in doc['benutzer'] if b['username'] == u['username'])
        name = next(l['name'] for l in db.get_locations() if l['id'] == self.a)
        self.assertEqual((row['kunden_sehen'], row['kunden_standorte']), ('selected', [name]))
        db.update_user(u['id'], {'customer_scope': '', 'customer_locations': ''})
        r = self.admin.post('/api/admin/config-import', json={'daten': {**doc, 'benutzer': [row], 'einstellungen': {}}})
        self.assertEqual(r.status_code, 200, r.get_json())
        got = db.get_user(u['id'])
        self.assertEqual((got['customer_scope'], got['customer_locations']), ('selected', self.a))

    def test_erp_push_keeps_the_mark(self):
        import ingest
        cust = self._cust([self.a], customer_number=uniq('K-'))
        ingest.import_customers([{'customer_number': cust['customer_number'], 'name': cust['name'], 'city': 'Neu'}])
        got = db.get_customer(cust['id'])
        self.assertEqual((got['city'], got['location_ids']), ('Neu', self.a))


if __name__ == '__main__':
    unittest.main()
