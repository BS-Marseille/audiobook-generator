"""Contrat JSON diff : le texte et les annotations CPU sont protégés."""

import copy
import unittest

from src.lib.text.annotator.annotator import (
    appliquer,
    construire_scenes,
    formater_scene,
    lire_json,
    prompt,
    schema_diff,
    valider_diff,
    verifier_segments,
)


def exemple():
    return [
        {"id": 8, "type": "narration", "text": "Elle attend.", "emotion": "neutre"},
        {"id": 12, "type": "dialogue", "text": "— Viens !", "emotion": "NEED_LLM"},
        {"id": 19, "type": "dialogue", "text": "— Non.", "emotion": "NEED_LLM"},
        {"id": 24, "type": "dialogue", "text": "— Chut.", "emotion": "chuchotement"},
    ]


class AnnotatorTests(unittest.TestCase):
    def test_application_diff_et_neutre_implicite(self):
        original = exemple()
        copie = copy.deepcopy(original)
        sortie, diff = appliquer(
            original,
            construire_scenes(original),
            ['{"annotations":[{"id":12,"locuteur":"Luc","indice":"cri","emotion":"tension"}]}'],
        )
        self.assertEqual(original, copie)
        self.assertEqual(
            [s["emotion"] for s in sortie], ["neutre", "tension", "neutre", "chuchotement"]
        )
        self.assertEqual(
            [{k: v for k, v in s.items() if k != "emotion"} for s in sortie],
            [{k: v for k, v in s.items() if k != "emotion"} for s in original],
        )
        self.assertEqual(
            diff,
            {
                "annotations": [
                    {
                        "id": 12,
                        "locuteur": "Luc",
                        "indice": "cri",
                        "emotion": "tension",
                    }
                ]
            },
        )
        self.assertTrue(all(set(s) == {"id", "type", "text", "emotion"} for s in sortie))
        self.assertTrue(all("indice" not in s for s in sortie))

    def test_refus_texte_id_protege_ou_preset_invalide(self):
        for reponse in [
            '[{"id":12,"locuteur":"Luc","indice":"cri","emotion":"joie","text":"Autre texte"}]',
            '[{"id":8,"locuteur":"Luc","indice":"cri","emotion":"joie"}]',
            '[{"id":24,"locuteur":"Luc","indice":"cri","emotion":"colere"}]',
            '[{"id":999,"locuteur":"Luc","indice":"cri","emotion":"joie"}]',
            '[{"id":true,"locuteur":"Luc","indice":"cri","emotion":"joie"}]',
            '[{"id":12,"locuteur":"Luc","indice":"cri","emotion":"colère"}]',
            '[{"id":12,"locuteur":"Luc","indice":"cri","emotion":"joie"},'
            '{"id":12,"locuteur":"Luc","indice":"cri","emotion":"peur"}]',
            "```json\n[]\n```",
            '{"id":12,"locuteur":"Luc","indice":"cri","emotion":"joie"}',
            '[{"id":12,"id":19,"locuteur":"Luc","indice":"cri","emotion":"joie"}]',
        ]:
            with self.subTest(reponse=reponse), self.assertRaises(ValueError):
                valider_diff('{"annotations":' + reponse + "}", {12, 19})

    def test_entree_ids_dupliques_refusee(self):
        segments = exemple()
        segments[1]["id"] = segments[0]["id"]
        with self.assertRaises(ValueError):
            verifier_segments(segments)

    def test_scenes_ownership_et_contexte(self):
        segments = exemple()
        scenes = construire_scenes(segments, mots=3)
        self.assertEqual([i for scene in scenes for i in scene["ids"]], [12, 19])
        self.assertTrue(scenes[0]["context"])
        self.assertTrue(
            all(sum(len(s["text"].split()) for s in scene["segments"]) <= 3 for scene in scenes)
        )

    def test_reponse_sans_annotation(self):
        sortie, diff = appliquer(exemple(), construire_scenes(exemple()), ['{"annotations":[]}'])
        self.assertFalse(any(s["emotion"] == "NEED_LLM" for s in sortie))
        self.assertEqual(diff, {"annotations": []})

    def test_aucun_dialogue_a_annoter(self):
        segments = [exemple()[0], exemple()[3]]
        self.assertEqual(construire_scenes(segments), [])
        self.assertEqual(appliquer(segments, [], []), (segments, {"annotations": []}))

    def test_pas_de_resolution_silencieuse_si_scene_manquante(self):
        with self.assertRaises(ValueError):
            appliquer(exemple(), [], [])

    def test_segment_trop_long_refuse(self):
        with self.assertRaises(ValueError):
            construire_scenes(exemple(), mots=1)

    def test_json_duplicate_keys(self):
        with self.assertRaises(ValueError):
            lire_json('{"id":1,"id":2}')

    def test_overlap_trois_segments_et_ids_proteges(self):
        segments = [
            {"id": i, "type": "dialogue", "text": "un mot", "emotion": "NEED_LLM"}
            for i in range(1, 9)
        ]
        scenes = construire_scenes(segments, mots=8)
        self.assertEqual(len(scenes), 2)
        self.assertEqual([s["id"] for s in scenes[1]["context"]], [2, 3, 4])
        self.assertEqual(scenes[1]["ids"], [5, 6, 7, 8])
        lignes = formater_scene(scenes[1]).splitlines()
        self.assertTrue(all("| contexte]" in ligne for ligne in lignes[:3]))
        self.assertTrue(all("| A_ANNOTER]" in ligne for ligne in lignes[3:]))
        with self.assertRaises(ValueError):
            valider_diff(
                '{"annotations":[{"id":4,"locuteur":"Luc","indice":"cri","emotion":"joie"}]}',
                set(scenes[1]["ids"]),
            )

    def test_overlap_depuis_bloc_ignore(self):
        segments = [
            {"id": i, "type": "narration", "text": "mot", "emotion": "neutre"} for i in range(1, 13)
        ]
        segments[0].update(type="dialogue", emotion="NEED_LLM")
        segments[8].update(type="dialogue", emotion="NEED_LLM")
        scenes = construire_scenes(segments, mots=4)
        self.assertEqual(len(scenes), 2)
        self.assertEqual([s["id"] for s in scenes[1]["context"]], [6, 7, 8])

    def test_balises_et_contexte_complet(self):
        scene = construire_scenes(exemple())[0]
        lignes = formater_scene(scene)
        self.assertIn("[ID:8 | narration | contexte] Elle attend.", lignes)
        self.assertIn("[ID:12 | dialogue | A_ANNOTER] — Viens !", lignes)
        self.assertIn("[ID:24 | dialogue | deja_tague:chuchotement] — Chut.", lignes)
        self.assertIn("ingénieur voix", prompt(scene)[0]["content"])

    def test_v1_refuse_intensity(self):
        segments = exemple()
        segments[-1]["intensity"] = "leger"
        with self.assertRaises(ValueError):
            verifier_segments(segments)

    def test_schema_v1_et_champs_inconnus(self):
        schema = schema_diff([12])
        self.assertEqual(schema["required"], ["annotations"])
        item = schema["properties"]["annotations"]["items"]
        self.assertEqual(set(item["properties"]), {"id", "locuteur", "indice", "emotion"})
        self.assertEqual(
            set(item["properties"]["emotion"]["enum"]),
            {"colere", "chuchotement", "tristesse", "joie", "peur", "tension", "ironie", "hurle"},
        )
        for intensite in ['"normal"', '"léger"', "2", "null"]:
            with self.assertRaises(ValueError):
                valider_diff(
                    '{"annotations":[{"id":12,"locuteur":"Luc","indice":"cri",'
                    '"emotion":"joie","intensity":' + intensite + "}]}",
                    {12},
                )

    def test_ancien_format_refuse(self):
        for reponse in ("[]", "{}", '{"annotations":[],"text":"réécrit"}'):
            with self.assertRaises(ValueError):
                valider_diff(reponse, {12})

    def test_locuteur_obligatoire_pour_annotation_non_neutre(self):
        import json

        for locuteur in (None, "", "   ", 2):
            reponse = json.dumps(
                {
                    "annotations": [
                        {"id": 12, "locuteur": locuteur, "indice": "cri", "emotion": "tension"}
                    ]
                }
            )
            with self.assertRaises(ValueError):
                valider_diff(reponse, {12})

    def test_indice_sans_contrainte_de_longueur_ou_ordre(self):
        for reponse in (
            '{"annotations":[{"id":12,"emotion":"tension"}]}',
            '{"annotations":[{"id":12,"locuteur":"Luc","indice":null,"emotion":"tension"}]}',
            '{"annotations":[{"id":12,"locuteur":"Luc","indice":"","emotion":"tension"}]}',
        ):
            with self.subTest(reponse=reponse), self.assertRaises(ValueError):
                valider_diff(reponse, {12})
        valide = '{"annotations":[{"id":12,"locuteur":"Luc","indice":"cri","emotion":"tension"}]}'
        self.assertEqual(valider_diff(valide, {12})[0]["indice"], "cri")
        for indice in ("presque joyeusement", "un deux trois quatre cinq six sept"):
            import json

            reponse = json.dumps(
                {
                    "annotations": [
                        {"id": 12, "locuteur": "Luc", "emotion": "joie", "indice": indice}
                    ]
                }
            )
            self.assertEqual(valider_diff(reponse, {12})[0]["indice"], indice)

    def test_neutre_explicitement_retourne_ou_null(self):
        self.assertEqual(valider_diff('{"annotations":[{"id":12,"emotion":"neutre"}]}', {12}), [])
        self.assertEqual(valider_diff('{"annotations":[{"id":12,"emotion":null}]}', {12}), [])

    def test_sortie_refusee_lue_neutre_et_journalisee(self):
        segments = exemple()
        rejets = []
        resultat, diff = appliquer(segments, construire_scenes(segments), ["JSON invalide"], rejets)
        self.assertEqual(
            [s["emotion"] for s in resultat], ["neutre", "neutre", "neutre", "chuchotement"]
        )
        self.assertEqual(diff, {"annotations": []})
        self.assertEqual(rejets[0]["ids"], [12, 19])

    def test_temperature_zero_et_exemple_generique(self):
        from src.lib.text.annotator.annotator import SYSTEM_PROMPT, TEMPERATURE

        self.assertEqual(TEMPERATURE, 0.0)
        exemple_prompt = lire_json(SYSTEM_PROMPT.strip().splitlines()[-1])
        self.assertEqual(exemple_prompt["annotations"][0]["emotion"], "preset_valide")
        utilisateur = prompt(construire_scenes(exemple())[0])[1]["content"]
        self.assertNotIn("simple information pratique", utilisateur)
        self.assertNotIn("intensity", utilisateur)
        self.assertNotIn("Règles", utilisateur)

    def test_une_reprise_du_modele_sans_correction_python(self):
        from src.lib.text.annotator.annotator import verifier_avec_reprise

        scene = construire_scenes(exemple())[0]
        appels = []
        valide = '{"annotations":[{"id":12,"locuteur":"Luc","indice":"cri","emotion":"tension"}]}'

        def repondre(messages):
            appels.append(messages)
            return valide

        self.assertEqual(
            verifier_avec_reprise(scene, '{"annotations":[]}', repondre), '{"annotations":[]}'
        )
        self.assertEqual(appels, [])
        self.assertEqual(verifier_avec_reprise(scene, "invalide", repondre), valide)
        self.assertEqual(len(appels), 1)
        with self.assertRaises(ValueError):
            verifier_avec_reprise(scene, "invalide", lambda messages: "encore invalide")


if __name__ == "__main__":
    unittest.main()
