"""Non-régression des deux formats et du retrait strictement après annotation."""

import copy
import inspect
import unittest
from unittest.mock import patch

from src.lib.text.annotator import annotate_text
from src.lib.text.annotator.annotator import construire_scenes, formater_scene
from src.lib.text.annotator.pipeline import finaliser

SCENE = """La porte grinça.
Paul répondit à voix basse :
« Approche. »
« Non, souffla-t-elle, pas ce soir. »
« Reviens ! hurla-t-il. »
« D'accord, ajouta-t-il joyeusement. »
« Tu as pris ta décision, dit-il sans joie. »
Elle quitta la pièce.
"""


class PipelineTests(unittest.TestCase):
    def test_modele_4b_par_defaut_et_surcharge(self):
        self.assertEqual(
            inspect.signature(annotate_text).parameters["model"].default,
            "mlx-community/Qwen3-4B-4bit",
        )
        self.assertIs(inspect.signature(annotate_text).parameters["strip_incises"].default, False)
        for modele in [None, "mlx-community/Qwen3.5-9B-4bit"]:

            def repondre(segments, **kwargs):
                for s in segments:
                    if s["emotion"] == "NEED_LLM":
                        s["emotion"] = "neutre"
                return segments, {}, {}

            with patch(
                "src.lib.text.annotator.pipeline.annotate_segments", side_effect=repondre
            ) as appel:
                annotate_text("« Bonjour. »", **({"model": modele} if modele else {}))
                self.assertEqual(
                    appel.call_args.kwargs["model"], modele or "mlx-community/Qwen3-4B-4bit"
                )

    def test_action_narrative_conservee_en_dramatisation(self):
        for incise in [
            "dit-il en verrouillant la porte,",
            "dit-il puis verrouilla la porte,",
            "dit-il après avoir verrouillé la porte,",
            "dit-il avec la clé dans la main,",
        ]:
            with self.subTest(incise=incise):
                r = annotate_text(f"« Non, {incise} pas ce soir. »", True, resolver=self.resolver)
                self.assertEqual([s["type"] for s in r], ["dialogue", "narration", "dialogue"])
                self.assertEqual(r[1]["text"], incise)
                self.assertEqual(r[1]["emotion"], "neutre")
                self.assertEqual([s["id"] for s in r], [1, 2, 3])
        for incise in ["hurla-t-il.", "ajouta-t-il joyeusement."]:
            r = annotate_text(f"« Reviens ! {incise} »", True)
            self.assertEqual(len(r), 1)

    def resolver(self, segments):
        self.vus = copy.deepcopy(segments)
        for segment in segments:
            if segment["emotion"] == "NEED_LLM":
                segment["emotion"] = "tension"
        return segments

    def test_mode_roman_par_defaut(self):
        r = annotate_text(SCENE, resolver=self.resolver)
        incises = [s for s in r if s["type"] == "incise"]
        self.assertEqual(len(incises), 5)
        self.assertTrue(all(s["emotion"] == "neutre" for s in incises))
        self.assertEqual([s["id"] for s in r], list(range(1, len(r) + 1)))
        dialogues = [s for s in r if s["type"] == "dialogue"]
        self.assertEqual(
            [s["emotion"] for s in dialogues],
            ["chuchotement", "chuchotement", "chuchotement", "hurle", "joie", "tension"],
        )

    def test_dramatisation_retrait_apres_resolver_et_fusion(self):
        r = annotate_text(SCENE, strip_incises=True, resolver=self.resolver)
        self.assertEqual(sum(s["type"] == "incise" for s in self.vus), 5)
        self.assertTrue(any("sans joie" in s["text"] for s in self.vus))
        self.assertFalse(any(s["type"] == "incise" for s in r))
        self.assertEqual([s["id"] for s in r], list(range(1, len(r) + 1)))
        self.assertIn(
            {"id": 3, "type": "dialogue", "text": "Non, pas ce soir.", "emotion": "chuchotement"}, r
        )
        self.assertTrue(any(s["text"] == "D'accord." and s["emotion"] == "joie" for s in r))
        self.assertEqual(r[-1]["text"], "Elle quitta la pièce.")

    def test_incises_dans_prompt_comme_contexte_jamais_cibles(self):
        annotate_text(SCENE, resolver=self.resolver)
        scenes = construire_scenes(self.vus, mots=1000)
        lignes = formater_scene(scenes[0])
        for s in self.vus:
            if s["type"] == "incise":
                self.assertIn(f"[ID:{s['id']} | incise | contexte]", lignes)
                self.assertNotIn(s["id"], scenes[0]["ids"])

    def test_pas_de_llm_si_tout_est_explicite(self):
        def interdit(segments):
            self.fail("Aucun appel LLM attendu")

        r = annotate_text("« Reviens ! hurla-t-il. »", resolver=interdit)
        self.assertEqual(r[0]["emotion"], "hurle")

    def test_incise_separe_deux_personnages_ne_fusionne_pas(self):
        r = annotate_text("« Viens, murmura-t-il. »\n« Non, cria-t-elle. »", True)
        self.assertEqual([s["text"] for s in r], ["Viens.", "Non."])
        self.assertEqual([s["emotion"] for s in r], ["chuchotement", "hurle"])

    def test_option_strictement_booleenne_et_pas_de_detection_genre(self):
        for valeur in ["False", "theatre", 1, None]:
            with self.assertRaises(TypeError):
                annotate_text("", strip_incises=valeur)
        self.assertEqual(annotate_text(""), [])

    def test_refus_reecriture_ou_suppression_par_resolver(self):
        def reecrire(segments):
            segments[0]["text"] = "Réécriture interdite"
            return segments

        with self.assertRaises(ValueError):
            annotate_text("« Bonjour. »", resolver=reecrire)
        with self.assertRaises(ValueError):
            annotate_text("« Bonjour. »", resolver=lambda segments: [])

    def test_pas_de_finalisation_avant_resolution(self):
        with self.assertRaises(ValueError):
            annotate_text("« Bonjour. »", True, resolver=lambda segments: segments)

    def test_refus_fusion_silencieuse_des_emotions_incompatibles(self):
        segments = [
            {"id": 1, "type": "dialogue", "text": "Non,", "emotion": "colere"},
            {"id": 2, "type": "incise", "text": "dit-il,", "emotion": "neutre"},
            {"id": 3, "type": "dialogue", "text": "pas ce soir.", "emotion": "tristesse"},
        ]
        with self.assertRaises(ValueError):
            finaliser(segments, True)
        self.assertEqual(finaliser(segments), segments)


if __name__ == "__main__":
    unittest.main()
