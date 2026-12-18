"""Checks for the generated private reference and its decision labels."""
from contextlib import closing
import unittest

from test_project import ed
import reports


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.data = ed.load()

    def render(self, at=None):
        with closing(ed.database(self.data)) as con:
            return reports.render(con, at)

    def test_all_sections_and_decision_references(self):
        with closing(ed.database(self.data)) as con:
            report = reports.render(con)
            selected = reports.snapshot(con, None)
        self.assertNotIn('Fictional date filter', report)
        self.assertEqual(report.count('\n## '), 9)
        self.assertIn('HN-001 | committed | Yes', report)
        for d in selected.values():
            if d['status'] == 'undecided':
                self.assertIn(d['provenance']['source'].split('§8 — ', 1)[-1], report)
            elif d['attribute'] in ('name', 'protagonist', 'service', 'profession', 'year',
                                    'military_assignment', 'military_post', 'rank',
                                    'reserve_cessation_reason', 'financial_negotiation',
                                    'marital_status', 'sexual_relationship'):
                self.assertIn(f"{d['status'][0].upper()}·{d['id']}", report)

    def test_household_participation_is_derived(self):
        def arrangements():
            section = self.render().split('## 5.')[1].split('## 6.')[0]
            return {line.split('|')[1].strip(): line.split('|')[-2].strip()
                    for line in section.splitlines() if line.startswith('| C0')}
        before = arrangements()
        self.assertEqual(before['C03'], 'Both serve')
        self.assertEqual(before['C07'], 'Only the wife serves')
        for d in self.data['decisions']:
            if d['attribute'] == 'service' and d['subject'] in ('M03', 'M07'):
                d['value'] = 'active_reserve' if d['subject'] == 'M07' else 'inactive_reserve'
        self.assertEqual(arrangements(), dict(before, C03=before['C07'], C07=before['C03']))

    def test_temporary_approval_and_markdown_escaping(self):
        proposal = next(d for d in self.data['decisions']
                        if d['subject'] == 'M01' and d['attribute'] == 'name')
        self.data['decisions'].append(dict(
            proposal, id='TEST', supersedes=proposal['id'], value='Fixture | <test>\nname',
            status='committed', provenance={'kind': 'author', 'source': 'test fixture'},
            effective_from='2010-01-01', effective_to='2011-01-01'))
        self.assertNotIn('C·TEST', self.render())
        self.assertIn(r'Fixture \| &lt;test&gt; name `C·TEST`', self.render('2010-01-01'))
        self.assertNotIn('C·TEST', self.render('2011-01-02'))
