"""End-to-end checks of working reports versus committed canon."""
import json
import subprocess
import sys
import unittest

from test_project import ed, ROOT
import roster
import roster_markdown


class RosterCliTests(unittest.TestCase):
    def query(self, report, *args):
        result = subprocess.run([sys.executable, str(ROOT/'editorial/tools/editorial.py'),
                                 'query', report, *args], cwd=ROOT,
                                text=True, capture_output=True, check=True)
        return json.loads(result.stdout)

    def test_working_roster_does_not_promote_civilian_professions_to_canon(self):
        working = self.query('roster')
        self.assertIsNone(working['fictional_date'])
        self.assertEqual(len(working['rows']), 16)
        self.assertTrue(all(row['profession'] == 'UNDECIDED' for row in self.query('professions')))
        dated = self.query('roster', '--at', '2010-01-01')
        self.assertEqual(dated['fictional_date'], '2010-01-01')

    def test_markdown_bundle_has_nine_sections_and_escaped_proposals(self):
        con = ed.database(ed.load())
        try:
            reports = [roster.report(con, name) for name in roster.REPORTS]
        finally:
            con.close()
        text = roster_markdown.render(reports)
        self.assertEqual(text.count('\n## '), 9)
        self.assertIn('HN-001', text)
        self.assertIn('[proposed, D', text)
        self.assertIn('[committed, D', text)
        malicious = dict(reports[0], rows=[{'value': '<script> | injected\nrow'}])
        rendered = roster_markdown.render([malicious])
        self.assertNotIn('<script>', rendered)
        self.assertIn(r'&lt;script&gt; \| injected row', rendered)
