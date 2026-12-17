import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
ed=module('editorial','editorial/tools/editorial.py')
web=module('webbuild','web/build.py')

class EditorialTests(unittest.TestCase):
    def setUp(self): self.data=ed.load()
    def add(self,id='TEST1',**changes):
        row=dict(id=id,subject='M01',attribute='profession',value='Author-supplied test value',status='committed',provenance={'kind':'author','source':'test fixture'},effective_from=None,effective_to=None,supersedes=None,depends_on=[])
        row.update(changes); self.data['decisions'].append(row); return row
    def query(self,name,**params):
        con=ed.database(self.data)
        try: return [dict(r) for r in con.execute((ROOT/f'editorial/queries/{name}.sql').read_text(),params)]
        finally: con.close()
    def test_initial_database(self):
        self.assertEqual(ed.validate(self.data),[])
        rows=self.query('professions',at='2030-01-01')
        self.assertEqual(len(rows),16)
        self.assertTrue(all(r['profession']=='UNDECIDED' for r in rows))
        self.assertEqual(len(self.query('finances',at='2030-01-01')),8)
        # All sixteen protagonist designations are now author-confirmed; names,
        # professions, biographies and actual financial circumstances remain open.
        self.assertEqual(len(self.query('missing',at='2030-01-01')),72)
    def test_time_specific_professions_and_overlap(self):
        self.add(effective_from='2002-10-01',effective_to='2010-12-31')
        self.add('TEST2',value='Another test value',effective_from='2011-01-01')
        self.assertEqual(ed.validate(self.data),[])
        self.assertEqual(next(r for r in self.query('professions',at='2010-12-31') if r['id']=='M01')['decision_id'],'TEST1')
        self.assertEqual(next(r for r in self.query('professions',at='2011-01-01') if r['id']=='M01')['decision_id'],'TEST2')
        self.data['decisions'][-1]['effective_from']='2010-12-31'
        self.assertTrue(any('Contradictory' in e for e in ed.validate(self.data)))
    def test_correction_all_couples(self):
        for i in range(1,9):
            data=copy.deepcopy(self.data)
            row=self.add(f'TEST{i}',subject=f'C{i:02}',attribute='property_refinance_for_husband_startup',value={'currency':'ILS','amount':650000})
            self.assertTrue(any('HN-001' in e for e in ed.validate(self.data)))
            row['status']='proposed'
            self.assertEqual(ed.validate(self.data),[])
            self.data=data
    def test_ai_proposal_is_not_canon(self):
        proposal=next(d for d in self.data['decisions'] if d['subject']=='M01' and d['attribute']=='profession')
        row=self.add(provenance={'kind':'ai','source':'test'},status='proposed',supersedes=proposal['id'])
        self.assertEqual(ed.validate(self.data),[])
        self.assertEqual(self.query('professions',at='2030-01-01')[8]['profession'],'UNDECIDED')
        row['status']='committed'; self.assertTrue(ed.validate(self.data))
    def test_supersession_preserves_record(self):
        self.add(); self.add('TEST2',value='Replacement',supersedes='TEST1')
        self.assertEqual(ed.validate(self.data),[])
        self.assertEqual(len(ed.database(self.data).execute("SELECT * FROM decisions WHERE id LIKE 'TEST%'").fetchall()),2)
        self.assertEqual(next(r for r in self.query('professions',at='2030-01-01') if r['id']=='M01')['decision_id'],'TEST2')
    def profession_at(self, at):
        rows=[r for r in self.query('professions',at=at) if r['id']=='M01']
        self.assertEqual(len(rows),1)
        return rows[0]['decision_id']
    def test_period_supersession_preserves_earlier_canon(self):
        self.add(effective_from='2002-10-01',effective_to='2010-12-31')
        self.add('TEST2',value='Later profession',effective_from='2011-01-01',supersedes='TEST1')
        self.assertEqual(ed.validate(self.data),[])
        self.assertEqual(self.profession_at('2005-01-01'),'TEST1')
        self.assertEqual(self.profession_at('2011-01-01'),'TEST2')
    def test_finite_successor_splits_predecessor_interval(self):
        self.add()
        self.add('TEST2',value='Temporary profession',effective_from='2011-01-01',effective_to='2015-12-31',supersedes='TEST1')
        self.assertEqual(ed.validate(self.data),[])
        for at,expected in [('2010-12-31','TEST1'),('2011-01-01','TEST2'),('2015-12-31','TEST2'),('2016-01-01','TEST1')]:
            self.assertEqual(self.profession_at(at),expected)
        con=ed.database(self.data)
        try:
            fragments=[tuple(r) for r in con.execute("SELECT effective_from,effective_to FROM active_decisions WHERE id='TEST1' ORDER BY effective_to")]
            self.assertEqual(set(fragments),{(None,'2010-12-31'),('2016-01-01',None)})
        finally: con.close()
    def test_transitive_supersession_coverage(self):
        self.add()
        self.add('TEST2',value='Second profession',effective_from='2010-01-01',effective_to='2015-12-31',supersedes='TEST1')
        self.add('TEST3',value='Third profession',effective_from='2014-01-01',effective_to='2020-12-31',supersedes='TEST2')
        self.assertEqual(ed.validate(self.data),[])
        for at,expected in [('2009-12-31','TEST1'),('2010-01-01','TEST2'),('2014-01-01','TEST3'),('2016-01-01','TEST3'),('2021-01-01','TEST1')]:
            self.assertEqual(self.profession_at(at),expected)
    def test_proposed_successor_does_not_suppress_canon(self):
        self.add()
        self.add('TEST2',value='Proposal',status='proposed',effective_from='2010-01-01',supersedes='TEST1')
        self.assertEqual(self.profession_at('2030-01-01'),'TEST1')
        self.add('TEST3',value='Author approval',effective_from='2020-01-01',supersedes='TEST2')
        self.assertEqual(ed.validate(self.data),[])
        self.assertEqual(self.profession_at('2015-01-01'),'TEST1')
        self.assertEqual(self.profession_at('2030-01-01'),'TEST3')
    def test_supersession_at_date_extremes(self):
        self.add()
        self.add('TEST2',value='First day',effective_from='0001-01-01',effective_to='0001-01-01',supersedes='TEST1')
        self.add('TEST3',value='Last day',effective_from='9999-12-31',effective_to='9999-12-31',supersedes='TEST1')
        self.assertEqual(ed.validate(self.data),[])
        self.assertEqual(self.profession_at('0001-01-01'),'TEST2')
        self.assertEqual(self.profession_at('0001-01-02'),'TEST1')
        self.assertEqual(self.profession_at('9999-12-30'),'TEST1')
        self.assertEqual(self.profession_at('9999-12-31'),'TEST3')
    def test_correction_supersession_preserves_other_periods(self):
        first=copy.deepcopy(self.data['corrections'][0])
        second=dict(first,id='HN-TEST2',effective_from='2010-01-01',effective_to='2015-12-31',supersedes=first['id'])
        third=dict(first,id='HN-TEST3',effective_from='2014-01-01',effective_to='2020-12-31',supersedes=second['id'])
        self.data['corrections'] += [second,third]
        con=ed.database(self.data)
        try:
            for at,expected in [('2005-01-01','HN-001'),('2010-01-01','HN-TEST2'),('2014-01-01','HN-TEST3'),('2016-01-01','HN-TEST3'),('2021-01-01','HN-001')]:
                rows=con.execute("SELECT id FROM active_corrections WHERE (effective_from IS NULL OR effective_from<=?) AND (effective_to IS NULL OR effective_to>=?)",(at,at)).fetchall()
                self.assertEqual([r['id'] for r in rows],[expected])
        finally: con.close()
    def test_impact_transitive(self):
        existing={r['id'] for r in self.query('impact',decision='D003')}
        self.add(depends_on=['D003']); self.add('TEST2',depends_on=['TEST1'])
        self.assertEqual({r['id'] for r in self.query('impact',decision='D003')},existing|{'TEST1','TEST2'})
    def test_bad_records(self):
        for update in ({'effective_from':'2030-02-30'},{'subject':'missing'},{'depends_on':['missing']},{'status':'invented'},{'effective_from':'2031-01-01','effective_to':'2030-01-01'}):
            with self.subTest(update=update):
                data=copy.deepcopy(self.data); self.add(**update)
                self.assertTrue(ed.validate(self.data)); self.data=data
    def test_dependency_cycle(self):
        self.add(depends_on=['TEST2']); self.add('TEST2',depends_on=['TEST1'])
        self.assertIn('Dependency cycle',ed.validate(self.data))
    def test_history_guard(self):
        # Isolated Git fixture; never commits to the real repository.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); folder=root/'editorial/data'; folder.mkdir(parents=True)
            for key in ('characters','couples','decisions','corrections'):
                (folder/f'{key}.json').write_text(json.dumps(self.data[key]))
            for args in (['init','-q'],['add','.'],['-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture']):
                subprocess.run(['git',*args],cwd=root,check=True,capture_output=True)
            original=ed.ROOT; ed.ROOT=root
            try:
                self.assertEqual(ed.historical_errors(self.data,'HEAD'),[])
                self.data['decisions'][0]['value']='Changed'
                self.assertTrue(ed.historical_errors(self.data,'HEAD'))
                self.data['corrections']=[]
                self.assertTrue(any('HN-001' in e for e in ed.historical_errors(self.data,'HEAD')))
            finally: ed.ROOT=original

class WebsiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.src=self.root/'src'; self.src.mkdir(); self.out=self.root/'out'
    def tearDown(self): self.tmp.cleanup()
    def test_empty_has_no_chapters_or_private_data(self):
        (self.root/'editorial').mkdir(); (self.root/'editorial/private.md').write_text('PRIVATE SENTINEL')
        self.assertEqual(web.build(self.src,self.out),0)
        self.assertEqual({p.name for p in self.out.iterdir()},{'index.html','style.css','.nojekyll'})
        self.assertNotIn('PRIVATE SENTINEL',(self.out/'index.html').read_text())
    def test_navigation_escaping_and_source_unchanged(self):
        first='# Test fixture\n\n<script>bad()</script>\n\n[Next](02.md)\n'
        (self.src/'01.md').write_text(first); (self.src/'02.md').write_text('# Second fixture\n\n**Test** paragraph.')
        self.assertEqual(web.build(self.src,self.out),2)
        pages=[p.read_text() for p in self.out.glob('chapter*.html')]
        self.assertTrue(any('rel="next"' in s for s in pages)); self.assertTrue(any('rel="prev"' in s for s in pages))
        self.assertTrue(any('&lt;script&gt;' in s for s in pages))
        self.assertFalse(any('<script>' in s for s in pages))
        self.assertEqual((self.src/'01.md').read_text(),first)
    def test_private_or_unsafe_links_fail(self):
        for target in ('../editorial/data/decisions.json','javascript:alert','//example.invalid','missing.md'):
            (self.src/'01.md').write_text(f'# Fixture\n\n[Link]({target})')
            with self.subTest(target=target),self.assertRaises(ValueError): web.build(self.src,self.out)
    def test_symlink_rejected(self):
        private=self.root/'private.md'; private.write_text('private')
        (self.src/'leak.md').symlink_to(private)
        with self.assertRaises(ValueError): web.build(self.src,self.out)

if __name__=='__main__': unittest.main()
