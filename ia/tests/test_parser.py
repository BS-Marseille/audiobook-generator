"""Contrat CPU : séparation des incises, portée locale et abstention bornée."""

import re
import unittest

from src.lib.text.annotator import PRESETS, parse
from src.lib.text.annotator.lexicon import LEXIQUE


class ParserTests(unittest.TestCase):
    def test_tous_les_mots_conserves_dans_ordre(self):
        texte = "Paul murmura : « Non, souffla-t-elle, pas ce soir. » Puis elle partit."
        mots = r"\w+(?:['’-]\w+)*"
        self.assertEqual(
            re.findall(mots, texte),
            re.findall(mots, " ".join(s["text"] for s in parse(texte))),
        )

    def dialogues(self, texte):
        return [s for s in parse(texte) if s["type"] == "dialogue"]

    def test_schema_determinisme_et_ids(self):
        texte = "Un soir.\r\n\r\n— Viens, murmura-t-il.\r\n\r\nElle partit.\r\n« Où vas-tu ? »"
        resultat = parse(texte)
        self.assertEqual(resultat, parse(texte))
        self.assertEqual([s["id"] for s in resultat], list(range(1, len(resultat) + 1)))
        for s in resultat:
            self.assertEqual(set(s), {"id", "type", "text", "emotion"})
            self.assertIn(s["emotion"], PRESETS | {"NEED_LLM"})
            self.assertTrue(s["text"].strip())

    def test_incise_interne_separee_exactement(self):
        self.assertEqual(
            parse("« Reviens ! hurla-t-il. »"),
            [
                {"id": 1, "type": "dialogue", "text": "Reviens !", "emotion": "hurle"},
                {"id": 2, "type": "incise", "text": "hurla-t-il.", "emotion": "neutre"},
            ],
        )

    def test_incise_apres_guillemets_et_narration_conservee(self):
        r = parse("Elle attend. « Viens ! » chuchota-t-il. Elle entra.")
        self.assertEqual([s["type"] for s in r], ["narration", "dialogue", "incise", "narration"])
        self.assertEqual(r[1]["emotion"], "chuchotement")
        self.assertEqual(r[2]["text"], "chuchota-t-il.")
        self.assertEqual(r[3]["text"], "Elle entra.")

    def test_incise_centrale_separee_et_portee_des_deux_cotes(self):
        r = parse("« Non, souffla-t-elle, pas ce soir. »")
        self.assertEqual([s["type"] for s in r], ["dialogue", "incise", "dialogue"])
        self.assertEqual([s["emotion"] for s in r], ["chuchotement", "neutre", "chuchotement"])
        self.assertEqual([s["text"] for s in r], ["Non,", "souffla-t-elle,", "pas ce soir."])

    def test_incise_pre_dialogue_et_portee_immediate(self):
        r = parse("Elle hésita, murmurant :\n« Approche. »\n« Pourquoi ? »")
        self.assertEqual([s["type"] for s in r], ["narration", "incise", "dialogue", "dialogue"])
        self.assertEqual(r[0]["text"], "Elle hésita,")
        self.assertEqual(r[2]["emotion"], "chuchotement")
        self.assertEqual(r[3]["emotion"], "NEED_LLM")
        self.assertEqual(
            self.dialogues("Paul répondit à voix basse : « Viens. »")[0]["emotion"], "chuchotement"
        )

    def test_narration_sans_dialogue_reste_narration(self):
        for texte in ["Il murmura :", "Je dis avec mauvaise humeur que je ne savais pas dessiner."]:
            self.assertEqual(
                parse(texte), [{"id": 1, "type": "narration", "text": texte, "emotion": "neutre"}]
            )

    def test_familles_verbes_forts(self):
        for verbe, emotion in [
            ("hurla", "hurle"),
            ("cria", "hurle"),
            ("rugit", "hurle"),
            ("brailla", "hurle"),
            ("glapit", "hurle"),
            ("s’égosilla", "hurle"),
            ("grommela", "chuchotement"),
            ("bredouilla", "chuchotement"),
            ("tonna", "colere"),
            ("s’emporta", "colere"),
            ("s’irrita", "colere"),
            ("se lamenta", "tristesse"),
            ("supplia", "tristesse"),
            ("rit", "joie"),
            ("s’enthousiasma", "joie"),
            ("balbutia", "peur"),
            ("trembla", "peur"),
            ("ricana", "ironie"),
            ("se moqua", "ironie"),
        ]:
            with self.subTest(verbe=verbe):
                suffixe = "-il" if verbe.endswith(("t", "d")) else "-t-il"
                self.assertEqual(
                    self.dialogues(f"« Viens, {verbe}{suffixe}. »")[0]["emotion"], emotion
                )

    def test_modificateurs_locaux(self):
        for mod, emotion in [
            ("furieuse", "colere"),
            ("hors de lui", "colere"),
            ("d’un ton cassant", "colere"),
            ("d’un filet de voix", "chuchotement"),
            ("à mi-voix", "chuchotement"),
            ("la voix brisée", "tristesse"),
            ("les larmes aux yeux", "tristesse"),
            ("presque joyeusement", "joie"),
            ("avec entrain", "joie"),
            ("inquiète", "peur"),
            ("d’une voix blanche", "peur"),
            ("glaciale", "tension"),
            ("avec insistance", "tension"),
            ("moqueuse", "ironie"),
            ("d’un ton désinvolte", "ironie"),
        ]:
            with self.subTest(mod=mod):
                self.assertEqual(self.dialogues(f"« Viens, dit-il {mod}. »")[0]["emotion"], emotion)
        self.assertEqual(self.dialogues("« Parle joyeusement. »")[0]["emotion"], "NEED_LLM")

    def test_negation_incise_uniquement(self):
        for neg in ["ne", "pas", "sans", "guère", "nullement", "jamais"]:
            with self.subTest(neg=neg):
                r = parse(f"« Viens, dit-il {neg} joyeusement. »")
                self.assertEqual(r[0]["emotion"], "NEED_LLM")
                self.assertEqual(r[1]["type"], "incise")
        self.assertEqual(self.dialogues("« Ne viens pas, hurla-t-il. »")[0]["emotion"], "hurle")
        self.assertEqual(self.dialogues("« Viens, ne cria-t-il pas. »")[0]["emotion"], "NEED_LLM")

    def test_limite_douze_mots_sans_tronquer(self):
        incise = "dit-il joyeusement " + "vraiment " * 10
        self.assertEqual(len(incise.split()), 12)
        self.assertEqual(self.dialogues(f"« Viens, {incise}. »")[0]["emotion"], "joie")
        r = parse(f"« Viens, {incise} encore. »")
        self.assertEqual(r[0]["emotion"], "NEED_LLM")
        self.assertIn("encore", r[1]["text"])

    def test_indices_contradictoires_abstention(self):
        self.assertEqual(
            self.dialogues("« Viens, dit-il joyeusement et tristement. »")[0]["emotion"], "NEED_LLM"
        )

    def test_absence_incise_et_entrees_vides(self):
        self.assertEqual(parse(""), [])
        self.assertEqual(parse(" \n\n"), [])
        for texte in ["— Viens !", "« Viens, dit-il. »", "« Reviens ? »"]:
            self.assertEqual(self.dialogues(texte)[0]["emotion"], "NEED_LLM")
        with self.assertRaises(TypeError):
            parse(None)

    def test_lexique_presets_et_formes_composees(self):
        self.assertTrue(set(LEXIQUE["verbes_forts"]) <= PRESETS)
        self.assertTrue(set(LEXIQUE["modificateurs"]) <= PRESETS)
        self.assertIn("s'exclama joyeusement", LEXIQUE["verbes_forts"]["joie"])
        self.assertEqual(
            self.dialogues("« Viens, s’exclama-t-il joyeusement. »")[0]["emotion"], "joie"
        )


if __name__ == "__main__":
    unittest.main()
