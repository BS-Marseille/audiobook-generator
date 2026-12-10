"""Contrat HTTP local et préparation du moteur, sans installation pendant les tests."""

import json
import os
import tempfile
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.lib.api.llm import (
    DEFAULT_BASE_URL,
    OLLAMA_BASE_URL,
    adresse_api,
    charger_configuration,
    completion,
    installer_ollama,
    modele_api,
    preparer_ollama,
    reponse_finale,
)
from src.lib.text.annotator import DEFAULT_MODEL, annotate_segments, annotate_text, parse
from src.lib.text.annotator.annotator import construire_scenes, prompt

API = "src.lib.api.llm"


@contextmanager
def serveur_local(reponses):
    """Sert de vraies réponses HTTP et conserve les messages envoyés par le client."""
    appels = []

    class Requete(BaseHTTPRequestHandler):
        def do_POST(self):
            appels.append(
                {
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                    "body": json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
                }
            )
            statut, contenu = reponses.pop(0)
            corps = json.dumps(contenu).encode()
            self.send_response(statut)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *_):
            pass

    serveur = ThreadingHTTPServer(("127.0.0.1", 0), Requete)
    thread = threading.Thread(target=serveur.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{serveur.server_port}/v1", appels
    finally:
        serveur.shutdown()
        serveur.server_close()
        thread.join(timeout=2)


def enveloppe(texte):
    return 200, {"choices": [{"message": {"content": texte}}]}


class APITests(unittest.TestCase):
    def setUp(self):
        # Les tests HTTP n'utilisent jamais la configuration ou les secrets du poste.
        configuration = patch(f"{API}.charger_configuration")
        configuration.start()
        self.addCleanup(configuration.stop)
        environnement = patch.dict(os.environ, {}, clear=True)
        environnement.start()
        self.addCleanup(environnement.stop)

    def test_reflexion_autorisee_sans_changer_le_prompt(self):
        messages = [{"role": "user", "content": "Texte inchangé"}]
        for url, cle, valeur in [
            (DEFAULT_BASE_URL, "chat_template_kwargs", {"enable_thinking": True}),
            (OLLAMA_BASE_URL, "reasoning_effort", "medium"),
        ]:
            with self.subTest(url=url):
                with patch(f"{API}.requete_json", return_value=enveloppe("{}")[1]) as api:
                    completion(messages, model="mon-4b", base_url=url)
                self.assertEqual(api.call_args.args[1][cle], valeur)
                self.assertEqual(api.call_args.args[1]["messages"], messages)

    def test_reflexion_inline_separee_du_json_final(self):
        texte = '<think>{"annotations":[{"id":999}]} sert seulement de réflexion.</think>\n'
        texte += '{"annotations":[]}'
        with serveur_local([enveloppe(texte)]) as (url, _):
            self.assertEqual(completion([], model="mon-4b", base_url=url), '{"annotations":[]}')

    def test_reflexion_dans_un_champ_separe_ne_modifie_pas_le_contenu(self):
        statut, corps = enveloppe('{"annotations":[]}')
        corps["choices"][0]["message"]["reasoning_content"] = "Réflexion du modèle"
        with serveur_local([(statut, corps)]) as (url, _):
            self.assertEqual(completion([], model="mon-4b", base_url=url), '{"annotations":[]}')

    def test_reflexion_incomplete_ou_sans_reponse_finale_refusee(self):
        for texte in [
            "<think>Réflexion coupée",
            "<think>Réflexion</think>",
            "<think>Premier bloc</think><think>Deuxième bloc</think>{}",
        ]:
            with self.subTest(texte=texte), self.assertRaises(RuntimeError):
                reponse_finale(texte)

    def test_arret_par_limite_de_tokens_refuse_meme_un_json_apparemment_valide(self):
        statut, corps = enveloppe('{"annotations":[]}')
        corps["choices"][0]["finish_reason"] = "length"
        with serveur_local([(statut, corps)]) as (url, _):
            with self.assertRaisesRegex(RuntimeError, "tronquée"):
                annotate_text("« Bonjour. »", base_url=url)

    def test_texte_final_malforme_non_repare_et_budget_configurable(self):
        with patch.dict(os.environ, {"OPENAI_MAX_TOKENS": "4096"}):
            texte = "<think>Réflexion</think>texte qui n'est pas du JSON"
            with serveur_local([enveloppe(texte)]) as (url, appels):
                self.assertEqual(
                    completion([], model="mon-4b", base_url=url), "texte qui n'est pas du JSON"
                )
        self.assertEqual(appels[0]["body"]["max_tokens"], 4096)
        # Le client ne cherche pas un objet JSON à l'intérieur d'une réponse arbitraire.
        self.assertEqual(
            reponse_finale('Préambule {"annotations":[]}'), 'Préambule {"annotations":[]}'
        )

    def test_budget_invalide_refuse_avant_tout_appel(self):
        for valeur in ["beaucoup", "0", "-1"]:
            with self.subTest(valeur=valeur), patch.dict(os.environ, {"OPENAI_MAX_TOKENS": valeur}):
                with patch(f"{API}.requete_json") as api, self.assertRaises(ValueError):
                    completion([], model="mon-4b", base_url=DEFAULT_BASE_URL)
                api.assert_not_called()

    def test_format_openai_messages_et_authentification(self):
        messages = [{"role": "user", "content": "Émotion française ?"}]
        with serveur_local([enveloppe('{"annotations":[]}')]) as (url, appels):
            texte = completion(messages, model="mon-4b", base_url=url, api_key="cle-test")
        self.assertEqual(texte, '{"annotations":[]}')
        self.assertEqual(appels[0]["path"], "/v1/chat/completions")
        self.assertEqual(appels[0]["authorization"], "Bearer cle-test")
        self.assertEqual(appels[0]["body"]["messages"], messages)
        self.assertEqual(appels[0]["body"]["model"], "mon-4b")
        self.assertEqual(appels[0]["body"]["temperature"], 0.0)
        self.assertFalse(appels[0]["body"]["stream"])

    def test_annotation_complete_avec_reprise_et_prompts_inchanges(self):
        valide = json.dumps(
            {
                "annotations": [
                    {"id": 1, "locuteur": "Paul", "indice": "menace", "emotion": "tension"}
                ]
            }
        )
        reponses = [
            enveloppe("<think>Réflexion terminée</think>invalide"),
            enveloppe("<think>Réflexion terminée</think>" + valide),
        ]
        with serveur_local(reponses) as (url, appels):
            resultat = annotate_text("« Bonjour. »", base_url=url)
        self.assertEqual(resultat[0]["emotion"], "tension")
        self.assertEqual(
            appels[0]["body"]["messages"], prompt(construire_scenes(parse("« Bonjour. »"))[0])
        )
        self.assertEqual(len(appels), 2)
        self.assertEqual(
            appels[1]["body"]["messages"][2], {"role": "assistant", "content": "invalide"}
        )

    def test_json_modele_refuse_apres_reprise_reste_journalise(self):
        with serveur_local([enveloppe("invalide"), enveloppe("invalide")]) as (url, _):
            segments, _, rapport = annotate_segments(parse("« Bonjour. »"), base_url=url)
        self.assertEqual(segments[0]["emotion"], "neutre")
        self.assertEqual(rapport["ids_repli_neutre"], [1])
        self.assertEqual(len(rapport["rejets"]), 1)

    def test_erreur_http_ne_devient_pas_une_annotation_neutre(self):
        with serveur_local([(503, {"error": "indisponible"})]) as (url, _):
            with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
                annotate_text("« Bonjour. »", base_url=url)

    def test_enveloppe_api_invalide_remonte(self):
        with serveur_local([(200, {"choices": []})]) as (url, _):
            with self.assertRaisesRegex(RuntimeError, "choices"):
                annotate_text("« Bonjour. »", base_url=url)

    def test_pas_de_reseau_ni_installation_pour_les_regles_cpu(self):
        with patch("src.lib.text.annotator.annotator.preparer_ollama") as preparation:
            with patch("src.lib.text.annotator.annotator.completion") as appel:
                annotate_text("« Reviens ! hurla-t-il. »")
        preparation.assert_not_called()
        appel.assert_not_called()


class InstallationTests(unittest.TestCase):
    def test_modele_4b_traduit_pour_chaque_serveur_local(self):
        self.assertEqual(modele_api(DEFAULT_MODEL, OLLAMA_BASE_URL), "qwen3:4b")
        self.assertEqual(modele_api("Qwen3-4B-4bit", OLLAMA_BASE_URL), "qwen3:4b")
        self.assertEqual(modele_api(DEFAULT_MODEL, DEFAULT_BASE_URL), "Qwen3-4B-4bit")
        self.assertEqual(modele_api(DEFAULT_MODEL, "http://127.0.0.1:9000/v1"), DEFAULT_MODEL)

    def test_serveur_et_modele_existants_ne_sont_pas_reinstalles(self):
        with (
            patch(f"{API}.requete_json", return_value={"data": [{"id": "qwen3:4b"}]}),
            patch(f"{API}.installer_ollama") as installation,
            patch(f"{API}.subprocess.Popen") as lancement,
        ):
            preparer_ollama("qwen3:4b", OLLAMA_BASE_URL)
        installation.assert_not_called()
        lancement.assert_not_called()

    def test_modele_absent_est_telecharge_localement(self):
        with patch(f"{API}.requete_json", side_effect=[{"data": []}, {"status": "success"}]) as api:
            preparer_ollama("qwen3:4b", OLLAMA_BASE_URL)
        self.assertEqual(api.call_args.args[0], "http://127.0.0.1:11434/api/pull")
        self.assertEqual(api.call_args.args[1], {"name": "qwen3:4b", "stream": False})

    def test_jan_ou_serveur_choisi_jamais_modifie(self):
        with patch(f"{API}.requete_json") as api, patch(f"{API}.installer_ollama") as installation:
            self.assertEqual(DEFAULT_BASE_URL, "http://127.0.0.1:1337/v1")
            preparer_ollama("mon-modele", DEFAULT_BASE_URL)
        api.assert_not_called()
        installation.assert_not_called()

    def test_installation_et_demarrage_si_ollama_absent(self):
        with (
            patch(
                f"{API}.requete_json",
                side_effect=[ConnectionError(), {"data": [{"id": "qwen3:4b"}]}],
            ),
            patch(f"{API}.executable_ollama", return_value=None),
            patch(f"{API}.installer_ollama", return_value="/outil/ollama") as installation,
            patch(f"{API}.subprocess.Popen") as lancement,
        ):
            preparer_ollama("qwen3:4b", OLLAMA_BASE_URL)
        installation.assert_called_once()
        self.assertEqual(lancement.call_args.args[0], ["/outil/ollama", "serve"])
        self.assertEqual(lancement.call_args.kwargs["env"]["OLLAMA_HOST"], "127.0.0.1:11434")

    def test_installateurs_officiels_selectionnes_selon_os(self):
        for systeme, suffixe, interpreteur in [
            ("Windows", "install.ps1", "powershell"),
            ("Darwin", "install.sh", "sh"),
            ("Linux", "install.sh", "sh"),
        ]:
            with self.subTest(systeme=systeme):
                reponse = MagicMock()
                reponse.__enter__.return_value.read.return_value = b"# installateur simule"
                with (
                    patch(f"{API}.platform.system", return_value=systeme),
                    patch(f"{API}.urlopen", return_value=reponse) as telechargement,
                    patch(f"{API}.subprocess.run") as execution,
                    patch(f"{API}.executable_ollama", return_value="/outil/ollama"),
                ):
                    installer_ollama()
                self.assertEqual(telechargement.call_args.args[0], "https://ollama.com/" + suffixe)
                self.assertEqual(execution.call_args.args[0][0], interpreteur)
                self.assertTrue(execution.call_args.kwargs["check"])


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        self.env = Path(temporaire.name) / ".env"
        self.env.write_text(
            'OPENAI_BASE_URL="http://127.0.0.1:1337/v1"\n'
            "OPENAI_API_KEY='cle-fictive'\n"
            "OPENAI_MODEL=mon-4b\n"
            "DJANGO_DEBUG=true\n"
        )
        configuration = patch(f"{API}.ENV_FILE", self.env)
        configuration.start()
        self.addCleanup(configuration.stop)
        environnement = patch.dict(os.environ, {}, clear=True)
        environnement.start()
        self.addCleanup(environnement.stop)

    def test_charge_la_configuration_commune(self):
        charger_configuration()
        self.assertEqual(os.environ["OPENAI_API_KEY"], "cle-fictive")
        self.assertEqual(os.environ["OPENAI_MODEL"], "mon-4b")
        self.assertEqual(os.environ["DJANGO_DEBUG"], "true")
        self.assertEqual(adresse_api(), DEFAULT_BASE_URL)

    def test_terminal_et_arguments_prioritaires_sur_le_fichier(self):
        os.environ["OPENAI_API_KEY"] = "depuis-terminal"
        os.environ["OPENAI_BASE_URL"] = "http://localhost:9000/v1"
        charger_configuration()
        self.assertEqual(os.environ["OPENAI_API_KEY"], "depuis-terminal")
        self.assertEqual(adresse_api(), "http://localhost:9000/v1")
        self.assertEqual(adresse_api("http://localhost:9001/v1"), "http://localhost:9001/v1")

    def test_absence_du_fichier_ne_cree_pas_de_configuration(self):
        self.env.unlink()
        charger_configuration()
        self.assertNotIn("OPENAI_API_KEY", os.environ)
        self.assertEqual(adresse_api(), DEFAULT_BASE_URL)

    def test_script_utilise_le_modele_du_env_et_accepte_une_surcharge(self):
        from src.main import main

        source = self.env.parent / "source.txt"
        sortie = self.env.parent / "segments.json"
        source.write_text("Texte de vérification.")
        for options, attendu in [([], "mon-4b"), (["--model", "autre-4b"], "autre-4b")]:
            with self.subTest(options=options):
                arguments = ["main.py", str(source), "--output", str(sortie), *options]
                with (
                    patch("sys.argv", arguments),
                    patch("src.main.annotate_text", return_value=[]) as appel,
                ):
                    main()
                self.assertEqual(appel.call_args.kwargs["model"], attendu)
                self.assertEqual(json.loads(sortie.read_text()), [])


if __name__ == "__main__":
    unittest.main()
