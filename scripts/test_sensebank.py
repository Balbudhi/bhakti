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
            ("bra", "मान", {"bra.man.strength", "bra.man.honour"}),
            ("bra", "आखर", {"bra.akhar.syllable", "bra.akhar.word"}),
            ("bra", "माया", {"bra.maya.creation", "bra.maya.magic"}),
            ("bra", "जनम", {"bra.janam.birth", "bra.janam.life"}),
            ("hi", "माया", {"hi.maya.wealth", "hi.maya.illusion"}),
            ("hi", "संसार", {"hi.samsar.worldly", "hi.samsar.house", "hi.samsar.cycle"}),
            ("hi", "करम", {"hi.karam.deeds", "hi.karam.fate"}),
            ("hi", "आवागमन", {"hi.avagaman.travel", "hi.avagaman.cycle"}),
            ("hi", "जाये", {"hi.jana.motion", "hi.jana.completion"}),
            ("hi", "मंदिर", {"hi.mandir.dwelling", "hi.mandir.temple"}),
            ("hi", "माया", {"hi.maya.power", "hi.maya.illusion"}),
            ("hi", "भजन", {"hi.bhajan.song", "hi.bhajan.worship"}),
            ("hi", "झोला", {"hi.jhola.tunic", "hi.jhola.bag"}),
            ("hi", "हो", {"hi.ho.call", "hi.ho.verb"}),
            ("hi", "मोह", {"hi.moh.delusion", "hi.moh.affection"}),
            ("hi", "नाम", {"hi.nam.credit", "hi.nam.devotion"}),
            ("hi", "को", {"hi.ko.object", "hi.ko.recipient"}),
            ("awa", "बंदन", {"awa.bandan.revered", "awa.bandan.homage"}),
            ("kn", "ಭವ", {"kn.bhava.rebirth", "kn.bhava.origin", "kn.bhava.world"}),
            ("mr", "ठसा", {"mr.thasa.imprint", "mr.thasa.mould"}),
            ("mr", "ध्यान", {"mr.dhyana.form", "mr.dhyana.practice"}),
            ("mr", "समाधी", {"mr.samadhi.absorption", "mr.samadhi.shrine"}),
            ("or", "ସଂସାର", {"or.samsar.world", "or.samsar.household", "or.samsar.concerns",
                            "or.samsar.illusion", "or.samsar.rebirth"}),
            ("pa", "ਪਾਈ", {"pa.pai.petition", "pa.pai.attainment"}),
            ("sa", "इडा", {"sa.ida.channel", "sa.ida.offering"}),
            ("sa", "dharma", {"sa.dharma.order", "sa.dharma.conduct"}),
            ("sa", "kāma", {"sa.kama.wish", "sa.kama.object", "sa.kama.pleasure"}),
            ("sa", "rakta", {"sa.rakta.red", "sa.rakta.blood", "sa.rakta.attached"}),
            ("sa", "bhava", {"sa.bhava.cycle", "sa.bhava.name", "sa.bhava.existence"}),
            ("sa", "dalitaṃ", {"sa.dalita.crush", "sa.dalita.bloom"}),
            ("sa", "ari", {"sa.ari.enemy", "sa.ari.discus"}),
            ("sa", "asi", {"sa.asi.sword", "sa.asi.verb"}),
            ("sa", "धर्म", {"sa.dharma.order", "sa.dharma.rite", "sa.dharma.religion"}),
            ("sa", "śūla", {"sa.shula.pain", "sa.shula.weapon"}),
            ("sa", "prasāda", {"sa.prasada.favour", "sa.prasada.food"}),
            ("sa", "viśva", {"sa.vishva.everyone", "sa.vishva.goodwill"}),
            ("sa", "vīrya", {"sa.virya.study", "sa.virya.valour"}),
            ("sa", "pratyakṣa", {"sa.pratyaksha.direct", "sa.pratyaksha.sight"}),
            ("sa", "कामदं", {"sa.kamada.grant", "sa.kama.object"}),
            ("ta", "uyir", {"ta.uyir.life", "ta.uyir.breath"}),
            ("te", "saṃsāra", {"te.samsara.house", "te.samsara.birth"}),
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

    def test_script_length_compounds_and_vernacular_meanings(self):
        for lang, form, expected, wrong in [
            ("hi", "जनम-जनम", "hi.janam.successive", "hi.janam.duration"),
            ("hi", "जनम भर", "hi.janam.duration", "hi.janam.successive"),
            ("hi", "भव भय", "hi.bhav.fear", "hi.bhav.crossing"),
            ("hi", "भवतारिणि", "hi.bhav.crossing", "hi.bhav.fear"),
            ("hi", "सगुण रूप", "hi.sagun.form", "sa.guna.mode"),
            ("hi", "योग", "hi.yog.practice", "mr.yoga.occasion"),
            ("sa", "asato mā sadgamaya", "sa.asat.pavamana", "sa.tamas.pavamana"),
            ("sa", "tamaso mā jyotirgamaya", "sa.tamas.pavamana", "sa.asat.pavamana"),
            ("sa", "भवार्णव", "sa.bhava.ocean", "sa.bhava.name"),
            ("sa", "भवभयं", "sa.bhava.fear", "sa.bhava.name"),
            ("mr", "भवसागर", "mr.bhavasagara.ocean", "hi.bhav.ocean"),
            ("or", "ଭବ", "or.bhaba.existence", "or.bhaba.feeling"),
            ("or", "ଭାବ", "or.bhaba.feeling", "or.bhaba.existence"),
            ("sa", "śūla kare", "sa.shula.weapon", "hi.bhav.ocean"),
            ("sa", "kallolaṃ", "sa.kallola.wave", "sa.kama.object"),
            ("sa", "अक्षयाशुग", "sa.akshaya.arrows", "sa.asi.sword"),
            ("sa", "निर्गुणं", "sa.nirguna.limits", "sa.guna.virtue"),
            ("sa", "जपं", "sa.japa.repetition", "hi.bhajan.song"),
            ("sa", "धर्मवर्गः", "sa.dharmavarga.aims", "sa.dharma.rite"),
            ("sa", "भवसागर", "sa.bhavasagara.ocean", "hi.bhav.ocean"),
            ("sa", "परहंसवृत्तिं", "sa.parahamsa.renouncer", "sa.bhava.name"),
            ("sa", "अभवः", "sa.abhava.unborn", "sa.bhava.name"),
            ("sa", "त्रिदशाधिपः", "sa.tridasha.gods", "sa.bhava.name"),
            ("sa", "भवामय", "sa.bhava.ill", "sa.bhava.name"),
            ("sa", "करीषिणीम्", "sa.karishin.dung", "sa.bhava.name"),
            ("sa", "दानवः", "sa.danava.demon", "sa.bhava.name"),
            ("sa", "गेयम्", "sa.geya.song", "sa.ari.enemy"),
            ("sa", "yogakṣema", "sa.yogaksema.provision", "mr.yoga.occasion"),
            ("sa", "मृगतृष्णाम्", "sa.mrgatrsna.mirage", "sa.kama.wish"),
            ("ta", "முப்பதம்", "ta.muppatam.saying", "te.muppiri.cord"),
            ("te", "ముప్పిరిదారము", "te.muppiri.cord", "te.muppirigonu.swell"),
            ("te", "ముప్పిరిగొన్న", "te.muppirigonu.swell", "te.muppiri.cord"),
            ("te", "భవ", "te.bhava.mortal", "te.bhaava.nature"),
            ("te", "భావంబు", "te.bhaava.nature", "te.bhava.mortal"),
            ("te", "భవబంధములు", "te.bhava.ties", "te.bhaava.nature"),
            ("te", "puṇyamu", "te.punya.merit", "te.samsara.birth"),
            ("bn", "ভব", "bn.bhaba.crossing", "bn.bhab.feeling"),
            ("bn", "ভাব", "bn.bhab.feeling", "bn.bhaba.existence"),
            ("bn", "ভবের খেলা", "bn.bhaber.play", "bn.bhab.feeling"),
            ("bn", "ভবার্ণব", "bn.bhaba.ocean", "bn.bhab.feeling"),
            ("bn", "ঘন ঘন", "bn.ghana.often", "bn.bhaba.ocean"),
            ("bn", "ঘন", "bn.ghana.dense", "bn.ghana.often"),
            ("bra", "भवसागर", "bra.bhav.ocean", "hi.bhav.ocean"),
            ("hi", "दान धर्म", "hi.dandharm.giving", "hi.bhav.affliction"),
            ("hi", "भव तापों", "hi.bhav.affliction", "hi.bhav.ocean"),
            ("hi", "निष्काम", "hi.niskama.unselfish", "hi.kam.desire"),
            ("hi", "संसारी", "hi.samsari.entangled", "hi.samsar.worldly"),
            ("hi", "कर्म", "hi.karam.deeds", "hi.karam.fate"),
            ("pa", "dī", "pa.di.of", "hi.di.gave"),
            ("hi", "dī", "hi.di.gave", "pa.di.of"),
        ]:
            with self.subTest(lang=lang, form=form):
                ids = [s.id for s in sensebank.matches(lang, form.split())]
                self.assertEqual(ids[0], expected)
                self.assertNotIn(wrong, ids)
        self.assertFalse(sensebank.matches("hi", ["धर्म", "दान"], phrases_only=True))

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


    def test_acclamation_context(self):
        for lang, word, key in [('hi', 'जय', 'hi.jay.praise'), ('hi', 'जय', 'hi.jay.win'),
                                ('hi', 'हाज़री', 'hi.haziri'), ('hi', 'hāzrī', 'hi.haziri'),
                                ('pa', 'ਜੈ', 'pa.jai.praise'), ('bn', 'জয়', 'bn.jay.praise'),
                                ('sa', 'jayati', 'sa.jayati'), ('kn', 'ಪರಾಕು', 'kn.paraku.listen'),
                                ('mr', 'उदो', 'mr.udo'), ('ta', 'வாழி', 'ta.vali.bless')]:
            self.assertIn(key, {r.id for r in sensebank.matches(lang, [word])})
        for form in ('जया', 'जैसा', 'जयति', 'jāy', 'vijaya'):
            self.assertNotIn('hi.jay.praise', {r.id for r in sensebank.matches('hi', [form])})


if __name__=='__main__':
    unittest.main()
