"""Tests for panel identity, restart checks and matched inputs."""
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
from campaign import sweep,engine,config

class SweepTests(TestCase):
    def test_distinct_worksets(self):
        names=tuple('abcdefghij')
        work=list(sweep.jobs(names))
        self.assertEqual(len(work),24768)
        self.assertEqual(len({(p,i) for p,i,a in work}),len(work))
        self.assertEqual(len({(p,tuple(a.items())) for p,i,a in work}),len(work))
        self.assertEqual(sum(p=='policy' for p,i,a in work),23328)
        for (_,i,a),(_,j,b) in zip(work[:23328:2],work[1:23328:2]):
            self.assertEqual(i+1,j)
            self.assertEqual(dict(a,rule='gradual'),b)

    def test_transaction_and_version_guard(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'test.sqlite'
            db=sweep.start_db(path,dict(model="a"))
            with self.assertRaises(sqlite3.IntegrityError):
                with db:db.executemany("insert into blocks values(?,?)",[(3,5),(3,2)])
            self.assertEqual(db.execute('select count(*) from blocks').fetchone()[0],0)
            with db:db.execute("insert into blocks values(1,10)")
            db.close()
            db=sweep.start_db(path,dict(model="a"))
            self.assertEqual(db.execute("select * from blocks").fetchall(),[(1,10)])
            db.close()
            with self.assertRaisesRegex(ValueError,'Different inputs'):
                sweep.start_db(path,dict(model='b'))

    @skipUnless(os.getenv('ADMIRAL_GAME'),'Requires installed tables')
    def test_reference_consistency(self):
        sweep.setup(Path(os.environ['ADMIRAL_GAME']))
        work=list(sweep.jobs(sweep.NAMES))
        for p,i,a in [work[0],work[1],work[23328],work[23329]]:
            rows,years,sig=sweep.evaluate((p,i,a))
            raw,b=sweep.raw_for(a)
            alt=dict(version=1,overload='gradual') if a.get("rule")=="gradual" else None
            result=engine.run(config.resolve(raw,sweep.PARAM,alt,sweep.TABLES))
            self.assertEqual(sig,engine.digest(result["rows"]))
            sums=engine.outcomes(result["rows"])
            for j,line in enumerate(rows):
                self.assertEqual(len(line),len(sweep.HEAD))
                rec=dict(zip(sweep.HEAD,line))
                check=sums[rec["nation"]]
                self.assertEqual(rec["negative"],check["negative_months"])
                self.assertEqual(rec["cash"],check["cash"])
                self.assertEqual(rec["deliveries"],check["ships_delivered"])
                self.assertAlmostEqual(rec["research_paid"],check["research_spend"],delta=.01)
                self.assertEqual(years[j*5+4][4],rec["cash"])
