import os
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import sensebank


class Senses(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, BHAKTI_SENSES=str(self.home))
        env.start()
        self.addCleanup(env.stop)

    def test_language_and_marks(self):
        for code, word, expected, absent in [
            ('ta','நாம்','we','name'), ('hi','bhav','birth','feeling'),
            ('hi','bhāv','feeling','birth'), ('sa','śaktiṃ','lance','wealth'),
            ('pa','ਪਤਿ','honour','creator'), ('or','ଶକ୍ତି','strength','lance')]:
            with self.subTest(word=word):
                view = ' '.join(sensebank.lookup(code,[word])).lower()
                self.assertIn(expected,view)
                self.assertNotIn(absent,view)
        self.assertFalse(sensebank.lookup('fa',['saṃsāra']))
        self.assertFalse(sensebank.lookup('hi',['samsara']))

    def test_competing_words_and_order(self):
        for code, form, pair in [('hi','काम',('work','desire')),('bra','joga',('fit','yoga'))]:
            view = ' '.join(sensebank.lookup(code,[form])).lower()
            for sense in pair:
                self.assertIn(sense,view)
        forms=['saṃsār','meṃ','ānā','jānā']
        view=sensebank.lookup('hi',forms,full=True)
        self.assertIn('hi.samsar.return',view[0])
        self.assertIn('household',' '.join(view))
        self.assertNotIn('hi.samsar.return',' '.join(sensebank.lookup('hi',forms[::-1])))
        self.assertEqual(1,len(sensebank.lookup('hi',[' '.join(forms)],phrases_only=True)))

    def test_reuse_does_not_decide_between_homonyms(self):
        for code, form, expected in [
            ("pa", "ਸੰਸਾਰੁ", {"pa.samsar.world", "pa.samsar.release"}),
            ("pa", "ਭਵ", {"pa.bhav.births", "pa.bhav.ocean"}),
            ("awa", "जुग", {"awa.juga.age", "awa.juga.many"}),
            ("awa", "निदाना", {"awa.nidana.cause", "awa.nidana.result"}),
            ("raj", "jāya", {"raj.jaya.loss", "raj.jaya.completion"}),
            ("mr", "माया", {"mr.maya.affection", "mr.maya.wealth"}),
        ]:
            with self.subTest(form=form):
                found = {row.id for row in sensebank.matches(code, [form])}
                self.assertLessEqual(expected, found)
        self.assertFalse(sensebank.matches("sa", ["augha"]))
        self.assertIn("sa.ogha.flood", {row.id for row in sensebank.matches("sa", ["durit", "augha"])})
        self.assertFalse(sensebank.matches("pa", ["jāhu", "āvahu"], phrases_only=True))

    def test_revision_and_corruption(self):
        p = self.home / 'new.tsv'
        line = 'hi.test\thi\tपरीक्षा\tparīkṣā\ttest\tcontrast with examination\tlexicon §1\n'
        p.write_text(sensebank.HEADER+'\n'+line)
        first=sensebank.digest('hi.test')
        p.write_text(p.read_text().replace('§1','§2'))
        self.assertNotEqual(first,sensebank.digest('hi.test'))
        with self.assertRaises(ValueError):
            sensebank.digest('hi.absent')
        for broken in (line+line,line.replace('hi.test','sa.test'),line.replace('test\tcontrast','\tcontrast')):
            p.write_text(sensebank.HEADER+'\n'+broken)
            with self.assertRaises(ValueError):
                sensebank.lookup('hi',['parīkṣā'])

    def test_guides_cannot_be_approved_as_senses(self):
        (self.home/'leads.tsv').write_text(sensebank.HEADER+'\nlead.test\tsa\tयोग\tyoga\tpractice\tcheck whether practice\tguide 1\n')
        self.assertIn('lead',' '.join(sensebank.lookup('sa',['yoga'],full=True)))
        with self.assertRaises(ValueError):
            sensebank.digest('lead.test')


if __name__=='__main__':
    unittest.main()
