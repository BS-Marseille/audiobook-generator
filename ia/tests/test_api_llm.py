"""Contrat HTTP local et préparation du moteur, sans installation pendant les tests."""

import json
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import MagicMock, patch

from src.lib.api.llm import (
    DEFAULT_BASE_URL,
    OLLAMA_BASE_URL,
    completion,
    installer_ollama,
    modele_api,
    preparer_ollama,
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
    def test_demande_de_reflexion_desactivee_sans_changer_le_prompt(self):
        messages = [{"role": "user", "content": "Texte inchangé"}]
        for url, cle, valeur in [
            (DEFAULT_BASE_URL, "chat_template_kwargs", {"enable_thinking": False}),
            (OLLAMA_BASE_URL, "reasoning_effort", "none"),
        ]:
            with self.subTest(url=url):
                with patch(f"{API}.requete_json", return_value=enveloppe("{}")[1]) as api:
                    completion(messages, model="mon-4b", base_url=url)
                self.assertEqual(api.call_args.args[1][cle], valeur)
                self.assertEqual(api.call_args.args[1]["messages"], messages)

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
        with serveur_local([enveloppe("invalide"), enveloppe(valide)]) as (url, appels):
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
    def test_modele_4b_traduit_uniquement_pour_ollama(self):
        self.assertEqual(modele_api(DEFAULT_MODEL, OLLAMA_BASE_URL), "qwen3:4b")
        self.assertEqual(modele_api(DEFAULT_MODEL, "http://127.0.0.1:1337/v1"), DEFAULT_MODEL)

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


if __name__ == "__main__":
    unittest.main()
