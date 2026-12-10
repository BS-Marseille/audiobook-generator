"""Configuration commune, client OpenAI local et préparation optionnelle d'Ollama."""

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parents[4] / ".env"
DEFAULT_BASE_URL = "http://127.0.0.1:1337/v1"
OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
OLLAMA_URLS = {OLLAMA_BASE_URL, "http://localhost:11434/v1"}
JAN_URLS = {DEFAULT_BASE_URL, "http://localhost:1337/v1"}
MODELES_OLLAMA = {
    "mlx-community/Qwen3-4B-4bit": "qwen3:4b",
    "Qwen3-4B-4bit": "qwen3:4b",
}


def charger_configuration() -> None:
    """Charge le .env commun sans remplacer les variables déjà définies dans le terminal."""
    load_dotenv(ENV_FILE, override=False)


def adresse_api(base_url: str | None = None) -> str:
    """Renvoie l'URL choisie, OPENAI_BASE_URL ou le serveur Jan local par défaut."""
    charger_configuration()
    return (base_url or os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")


def modele_api(model: str, base_url: str) -> str:
    """Traduit le nom logique du 4B pour les serveurs locaux ; garde les autres identifiants."""
    if base_url in JAN_URLS and model in MODELES_OLLAMA:
        return "Qwen3-4B-4bit"
    return MODELES_OLLAMA.get(model, model) if base_url in OLLAMA_URLS else model


def requete_json(
    url: str,
    donnees: dict[str, Any] | None = None,
    *,
    api_key: str | None = None,
    timeout: float = 1200,
) -> dict[str, Any]:
    """Échange du JSON ; une erreur réseau ou HTTP remonte sans repli neutre."""
    charger_configuration()
    headers = {"Content-Type": "application/json"}
    cle = os.environ.get("OPENAI_API_KEY", "") if api_key is None else api_key
    if cle:
        headers["Authorization"] = f"Bearer {cle}"
    corps = None if donnees is None else json.dumps(donnees, ensure_ascii=False).encode("utf-8")
    requete = Request(url, data=corps, headers=headers)
    try:
        with urlopen(requete, timeout=timeout) as reponse:
            resultat = json.load(reponse)
    except HTTPError as erreur:
        raise RuntimeError(
            f"API LLM : HTTP {erreur.code} sur {url}. Vérifiez le modèle et la clé API."
        ) from erreur
    except URLError as erreur:
        raise ConnectionError(
            f"API LLM inaccessible : {url}. Vérifiez le serveur local."
        ) from erreur
    except (ValueError, UnicodeError) as erreur:
        raise RuntimeError("L'API LLM n'a pas renvoyé un objet JSON valide") from erreur
    if not isinstance(resultat, dict):
        raise RuntimeError("L'API LLM doit renvoyer un objet JSON")
    if "error" in resultat:
        raise RuntimeError("Le serveur LLM signale une erreur dans sa réponse")
    return resultat


def completion(
    messages: list[dict[str, str]],
    *,
    model: str,
    base_url: str,
    api_key: str | None = None,
    max_tokens: int = 2048,
    timeout: float = 1200,
) -> str:
    """Renvoie la réponse finale après la réflexion éventuelle, sans changer les messages."""
    charger_configuration()
    try:
        budget = int(os.environ.get("OPENAI_MAX_TOKENS") or max_tokens)
    except ValueError:
        raise ValueError("OPENAI_MAX_TOKENS doit être un entier positif") from None
    if budget < 1:
        raise ValueError("OPENAI_MAX_TOKENS doit être un entier positif")
    donnees = {
        "model": model,
        "messages": messages,
        "stream": False,
        "temperature": 0.0,
        "seed": 42,
        "max_tokens": budget,
    }
    if base_url in OLLAMA_URLS:
        donnees["reasoning_effort"] = "medium"
    elif base_url in JAN_URLS:
        donnees["chat_template_kwargs"] = {"enable_thinking": True}
    resultat = requete_json(
        base_url + "/chat/completions", donnees, api_key=api_key, timeout=timeout
    )
    try:
        choix = resultat["choices"][0]
        contenu = choix["message"]["content"]
    except (KeyError, IndexError, TypeError) as erreur:
        raise RuntimeError("Réponse API invalide : choices[0].message.content attendu") from erreur
    if choix.get("finish_reason") == "length":
        raise RuntimeError("Réponse LLM tronquée ; augmentez OPENAI_MAX_TOKENS")
    if not isinstance(contenu, str) or not contenu.strip():
        raise RuntimeError("Réponse API invalide : contenu textuel vide ou absent")
    return reponse_finale(contenu)


def reponse_finale(contenu: str) -> str:
    """Sépare uniquement un bloc <think> initial et complet ; le JSON reste à valider."""
    texte = contenu.strip()
    if texte.startswith("<think>"):
        _, fermeture, texte = texte[len("<think>") :].partition("</think>")
        if not fermeture:
            raise RuntimeError("Réflexion LLM incomplète ; augmentez OPENAI_MAX_TOKENS")
        texte = texte.strip()
        if not texte or texte.startswith("<think>"):
            raise RuntimeError("Le LLM n'a pas fourni de réponse finale après sa réflexion")
    return texte


def executable_ollama() -> str | None:
    """Trouve Ollama, y compris juste après l'installation sans relancer le terminal."""
    trouve = shutil.which("ollama")
    if trouve:
        return trouve
    candidats = [
        Path("/Applications/Ollama.app/Contents/Resources/ollama"),
        Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local")))
        / "Programs/Ollama/ollama.exe",
    ]
    return next((str(p) for p in candidats if p.is_file()), None)


def installer_ollama() -> str:
    """Exécute l'installateur officiel de l'OS ; le système peut demander des droits."""
    systeme = platform.system()
    if systeme not in {"Darwin", "Linux", "Windows"}:
        raise RuntimeError(f"Installation Ollama non prise en charge : {systeme}")
    windows = systeme == "Windows"
    nom = "install.ps1" if windows else "install.sh"
    print("Installation d'Ollama depuis ollama.com…", file=sys.stderr, flush=True)
    with tempfile.TemporaryDirectory(prefix="installation-ollama-") as temporaire:
        script = Path(temporaire) / nom
        with urlopen("https://ollama.com/" + nom, timeout=60) as reponse:
            script.write_bytes(reponse.read())
        commande = (
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
            if windows
            else ["sh", str(script)]
        )
        subprocess.run(commande, check=True)
    executable = executable_ollama()
    if executable is None:
        raise RuntimeError("Ollama installé mais introuvable ; relancez le terminal puis réessayez")
    return executable


def preparer_ollama(model: str, base_url: str, api_key: str | None = None) -> None:
    """Prépare Ollama sur choix explicite de son URL locale ; ne modifie jamais Jan."""
    if base_url not in OLLAMA_URLS:
        return
    try:
        modeles = requete_json(base_url + "/models", api_key=api_key, timeout=2)
    except ConnectionError:
        executable = executable_ollama() or installer_ollama()
        # Le serveur reste disponible pour les appels suivants, lié uniquement au poste local.
        environnement = dict(os.environ, OLLAMA_HOST="127.0.0.1:11434")
        processus = subprocess.Popen(
            [executable, "serve"],
            env=environnement,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        limite = time.monotonic() + 30
        while True:
            try:
                modeles = requete_json(base_url + "/models", api_key=api_key, timeout=2)
                break
            except ConnectionError:
                if processus.poll() is not None or time.monotonic() >= limite:
                    raise RuntimeError(
                        "Ollama ne démarre pas ; lancez 'ollama serve' pour le diagnostic"
                    ) from None
                time.sleep(0.25)
    if model not in {m["id"] for m in modeles.get("data", [])}:
        print(f"Téléchargement initial du modèle local {model}…", file=sys.stderr, flush=True)
        requete_json(
            base_url.removesuffix("/v1") + "/api/pull",
            {"name": model, "stream": False},
            api_key=api_key,
            timeout=3600,
        )
