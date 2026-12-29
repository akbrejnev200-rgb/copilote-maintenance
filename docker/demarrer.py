"""Lance l'API puis l'écran dans le conteneur. Seul l'écran est visible de l'extérieur.

Si l'un des deux s'arrête, le conteneur s'arrête aussi : Cloud Run en relance alors un neuf.
"""

import os
import signal
import subprocess
import sys
import time
import urllib.request

API = "http://127.0.0.1:8000"
# L'écran, exposé au public, ne reçoit pas la clé : il n'en a pas besoin.
sans_cle = {nom: valeur for nom, valeur in os.environ.items() if nom != "OPENROUTER_API_KEY"}


def api_prete():
    try:
        return urllib.request.urlopen(f"{API}/sante", timeout=2).status == 200
    except OSError:
        return False


def arreter(*_):
    for programme in programmes:
        programme.terminate()
    sys.exit(0)


programmes = [subprocess.Popen([sys.executable, "-m", "uvicorn", "src.api.main:app",
                                "--host", "127.0.0.1", "--port", "8000"])]
signal.signal(signal.SIGTERM, arreter)
signal.signal(signal.SIGINT, arreter)

# L'écran ne s'ouvre qu'une fois l'API prête : le premier visiteur ne voit pas de message d'erreur.
while not api_prete():
    if programmes[0].poll() is not None:
        sys.exit("L'API n'a pas démarré.")
    time.sleep(0.2)
programmes.append(subprocess.Popen(
    [sys.executable, "-m", "streamlit", "run", "app/interface.py", "--server.address=0.0.0.0",
     f"--server.port={os.environ.get('PORT', '8080')}", "--server.headless=true", "--server.fileWatcherType=none"],
    env={**sans_cle, "API_URL": API}))

while all(programme.poll() is None for programme in programmes):
    time.sleep(1)
for programme in programmes:
    programme.terminate()
sys.exit("Un des deux programmes s'est arrêté.")
