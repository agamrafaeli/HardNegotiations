"""Working roster constraints, provenance, and temporal proposal semantics."""
import copy
from contextlib import closing
import unittest

from test_project import ed
import roster


class RosterTests(unittest.TestCase):
    def setUp(self):
        self.data = ed.load()

    def decision(self, subject, attribute):
        return next(d for d in self.data['decisions']
                    if d['subject'] == subject and d['attribute'] == attribute)

    def append(self, previous, **changes):
        row = dict(copy.deepcopy(previous), id='TEST', supersedes=previous['id'])
        row.update(changes)
        self.data['decisions'].append(row)
        return row

    def errors(self):
        with closing(ed.database(self.data)) as con:
            return roster.validate(con)

    def snapshot(self, at=None):
        with closing(ed.database(self.data)) as con:
            return roster.snapshot(con, at)

    def report(self, name, at=None):
        with closing(ed.database(self.data)) as con:
            return roster.report(con, name, at)

    def test_current_roster_satisfies_all_constraints(self):
        self.assertEqual(self.errors(), [])
        self.assertEqual(len(self.report('roster')['rows']), 16)
        self.assertEqual(len(self.report('couples')['rows']), 8)
        self.assertEqual(len(self.report('military')['rows']), 16)
        assignments = self.report('households')['rows']
        self.assertEqual({r['couple_id']: r['participation'] for r in assignments}, {
            'C01': 'Neither serves', 'C02': 'Neither serves', 'C03': 'Both serve',
            'C04': 'Only the husband serves', 'C05': 'Only the husband serves',
            'C06': 'Only the husband serves', 'C07': 'Only the wife serves',
            'C08': 'Only the husband serves'})
        self.assertTrue(all(r['status'] == 'proposed' for r in assignments))

    def test_service_and_field_counts_detect_drift(self):
        for subject, attr, change, expected in [
            ('M03', 'service', 'inactive_reserve', 'active_reserve_count'),
            ('F03', 'service', 'civilian', 'career_officer_count'),
            ('M04', 'military_assignment',
             {'unit': 'Test', 'category': 'senior_office', 'tenure': 'current'},
             'field_intelligence_count'),
            ('M01', 'military_background', 'Other', 'military background'),
            ('M01', 'protagonist', False, 'central_character_count')]:
            with self.subTest(subject=subject, attr=attr):
                original = self.data
                self.data = copy.deepcopy(original)
                self.decision(subject, attr)['value'] = change
                self.assertTrue(any(expected in error for error in self.errors()), self.errors())
                self.data = original

    def test_current_post_for_inactive_reservist_fails(self):
        self.decision('M01', 'military_assignment')['value']['tenure'] = 'current'
        self.assertTrue(any('historical military assignment' in error for error in self.errors()))

    def test_proposed_values_are_type_checked(self):
        self.decision('M01', 'military_assignment')['value']['tenure'] = []
        self.assertTrue(any('invalid military assignment' in error for error in self.errors()))

    def test_unit_category_cannot_hide_another_unit(self):
        self.decision('F03', 'military_assignment')['value']['unit'] = 'Another unit'
        self.assertTrue(any('Unit 8200' in error for error in self.errors()))

    def test_correction_id_must_remain_committed(self):
        self.data['corrections'][0]['status'] = 'rejected'
        self.assertTrue(any('HN-001' in error for error in self.errors()))

    def test_approval_is_temporal_and_preserves_proposal_history(self):
        proposal = self.decision('M01', 'name')
        self.append(proposal, status='committed', value='Approved name',
                    effective_from='2010-01-01', effective_to='2011-01-01')
        self.assertEqual(self.snapshot()[('M01', 'name')]['id'], proposal['id'])
        self.assertEqual(self.snapshot('2009-12-31')[('M01', 'name')]['id'], proposal['id'])
        self.assertEqual(self.snapshot('2010-01-01')[('M01', 'name')]['id'], 'TEST')
        self.assertEqual(self.snapshot('2011-01-02')[('M01', 'name')]['id'], proposal['id'])
        self.assertEqual(proposal['status'], 'proposed')

    def test_proposal_cannot_replace_canon_and_alternative_stays_visible(self):
        canon = self.decision('M01', 'protagonist')
        self.append(canon, status='proposed', value=False)
        selected = self.snapshot()[('M01', 'protagonist')]
        self.assertEqual(selected['id'], canon['id'])
        self.assertEqual(selected['alternatives'][0]['id'], 'TEST')
        self.assertEqual(selected['alternatives'][0]['status'], 'proposed')

    def test_rejected_successor_retires_proposal_but_not_canon(self):
        proposal = self.decision('M01', 'name')
        self.append(proposal, status='rejected')
        self.assertNotIn(('M01', 'name'), self.snapshot())
        rejected = [r for r in self.report('unresolved')['rows'] if r['id'] == 'TEST']
        self.assertEqual(rejected[0]['status'], 'rejected')
        self.assertFalse(rejected[0]['selected_in_working_snapshot'])
        canon = self.decision('M01', 'protagonist')
        self.append(canon, id='TEST2', status='rejected')
        self.assertEqual(self.snapshot()[('M01', 'protagonist')]['id'], canon['id'])

    def test_transitive_committed_replacement_matches_canon_sql(self):
        old = self.decision('M01', 'protagonist')
        second = self.append(old, effective_from='2010-01-01', effective_to='2015-12-31')
        self.append(second, id='TEST2', effective_from='2014-01-01', effective_to='2020-12-31')
        for at in ('2009-12-31', '2010-01-01', '2014-01-01', '2016-01-01', '2021-01-01'):
            with self.subTest(at=at), closing(ed.database(self.data)) as con:
                active = con.execute('''SELECT id FROM active_decisions
                    WHERE subject='M01' AND attribute='protagonist'
                    AND (effective_from IS NULL OR effective_from<=?)
                    AND (effective_to IS NULL OR effective_to>=?)''', (at, at)).fetchone()[0]
                self.assertEqual(roster.snapshot(con, at)[('M01', 'protagonist')]['id'], active)

    def test_conflicting_independent_proposals_require_a_choice(self):
        proposal = self.decision('M01', 'name')
        self.append(proposal, value='Alternative', supersedes=None)
        with self.assertRaisesRegex(ValueError, 'Ambiguous working roster'):
            self.snapshot()

    def test_equal_duplicate_commitments_keep_traceability(self):
        canon = self.decision('M01', 'protagonist')
        self.append(canon, supersedes=None)
        selected = self.snapshot()[('M01', 'protagonist')]
        self.assertEqual(selected['value'], True)
        self.assertEqual({selected['id'], *[r['id'] for r in selected['alternatives']]},
                         {canon['id'], 'TEST'})

    def test_dated_reports_label_unplaced_proposals(self):
        result = self.report('roster', '2002-10-01')
        self.assertIn('do not establish facts on this date', result['scope'])
        name = result['rows'][0]['name']
        self.assertEqual(name['status'], 'proposed')
        self.assertEqual(name['temporal_scope'], 'unplaced working proposal')
        self.assertIsNone(name['effective_from'])
        self.assertIn('2026-12-17', name['provenance']['source'])

    def test_career_officers_do_not_get_civilian_professions(self):
        rows = {r['id']: r for r in self.report('civilian')['rows']}
        self.assertIsNone(rows['F03']['civilian_profession'])
        self.assertIsNone(rows['F07']['civilian_profession'])
        self.assertIsNotNone(rows['F01']['civilian_profession'])


if __name__ == '__main__':
    unittest.main()
