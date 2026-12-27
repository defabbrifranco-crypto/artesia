"""Avvia ARTESIA: controlla cosa serve, accende il programma e apre il browser.

Di solito si usa con un doppio clic su «Avvia ARTESIA.bat» oppure su
«Avvia ARTESIA per il telefono.bat». Da riga di comando:

    python avvia.py              solo su questo computer
    python avvia.py --telefono   anche dal telefono, sulla stessa rete Wi-Fi
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
# ambiente creato da questo avvio, se sul computer non ce n'è già uno completo
OWN_ENV = ROOT / ".venv-avvio"
# UTF-8 anche quando le risposte passano da un canale invece che dalla finestra
CHILD_ENV = {**os.environ, "PYTHONUTF8": "1"}

CHECK_ENVIRONMENT = """
import sys
from importlib.metadata import version
import alembic, fastapi, httpx, PIL, pydantic, python_multipart, sqlalchemy, uvicorn
for pin in sys.argv[1:]:
    name, wanted = pin.split("==")
    if version(name) != wanted:
        raise SystemExit(1)
"""


def read_toml(path: Path) -> dict:
    import tomllib  # importato qui: con un Python troppo vecchio deve comparire il messaggio di main()

    with path.open("rb") as fh:
        return tomllib.load(fh)


def dependencies() -> list[str]:
    return read_toml(BACKEND / "pyproject.toml")["project"]["dependencies"]


def preferred_port() -> int:
    """La porta di config.toml o di ARTESIA_PORT, come fa il programma stesso."""
    value = os.environ.get("ARTESIA_PORT")
    if not value and (ROOT / "config.toml").is_file():
        value = read_toml(ROOT / "config.toml").get("artesia", {}).get("port")
    return int(value or 8000)


# --- rete -------------------------------------------------------------------


def listening(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def is_artesia(port: int, host: str = "127.0.0.1") -> bool:
    # senza proxy: l'indirizzo è di questo computer
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{host}:{port}/api/health", timeout=3) as response:
            return json.load(response).get("app") == "ARTESIA"
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False


def port_free(port: int, host: str) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if os.name != "nt":  # su Windows questa opzione farebbe sembrare libera una porta occupata
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def network_address() -> str | None:
    """L'indirizzo di questo computer nella rete di casa, da scrivere sul telefono."""
    found = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # non parte nessun dato: serve a scegliere la scheda di rete
            found.append(probe.getsockname()[0])
        except OSError:
            pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    usable = [address for address in found if not address.startswith(("0.", "127.", "169.254."))]
    return usable[0] if usable else None


def explain_phone(port: int) -> None:
    address = network_address()
    if address:
        print(f"\nDal telefono, collegato allo stesso Wi-Fi, apri:   http://{address}:{port}")
    else:
        print("\nNon trovo una rete: collega il computer al Wi-Fi e riavvia ARTESIA per il telefono.")
    print("Se Windows chiede di consentire l'accesso, scegli «Consenti» per le reti private.")


# --- componenti -------------------------------------------------------------


def env_python(folder: Path) -> Path:
    return folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def ready(python: Path) -> bool:
    """Vero se quel Python ha tutti i componenti, nelle versioni provate."""
    if not python.is_file():
        return False
    command = [str(python), "-c", CHECK_ENVIRONMENT, *dependencies()]
    try:
        return subprocess.run(command, capture_output=True, env=CHILD_ENV).returncode == 0
    except OSError:
        return False


def find_python() -> Path | None:
    """Un Python già pronto; se non c'è, ne prepara uno dentro la cartella di ARTESIA."""
    candidates = (
        env_python(OWN_ENV),
        env_python(ROOT / ".venv"),
        env_python(BACKEND / ".venv"),
        Path(sys.executable),
    )
    for python in candidates:
        if ready(python):
            return python

    print("\nPrimo avvio: scarico i componenti di ARTESIA.")
    print("Serve internet e può volerci qualche minuto.\n")
    python = env_python(OWN_ENV)
    try:
        venv.create(OWN_ENV, clear=True, with_pip=True, symlinks=os.name != "nt")
        (OWN_ENV / ".gitignore").write_text("*\n", encoding="utf-8")
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Non riesco a creare la cartella {OWN_ENV.name}: {exc}")
        return None
    command = [str(python), "-m", "pip", "install", "--disable-pip-version-check", *dependencies()]
    if subprocess.run(command, env=CHILD_ENV).returncode != 0 or not ready(python):
        return None
    return python


# --- password ---------------------------------------------------------------


def password_configured(python: Path) -> bool | None:
    result = subprocess.run(
        [str(python), "-m", "artesia", "status"],
        cwd=BACKEND,
        env=CHILD_ENV,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        return None
    return bool(json.loads(result.stdout)["password_configured"])


def ensure_password(python: Path) -> bool:
    configured = password_configured(python)
    if configured is None:
        return False
    if configured:
        return True
    print("\nPer aprire ARTESIA dal telefono serve una password, di almeno 8 caratteri.")
    print("Da ora verrà chiesta anche su questo computer.")
    print("Mentre la scrivi non vedrai comparire nulla: è normale. Premi Invio alla fine.\n")
    for _ in range(3):
        command = [str(python), "-m", "artesia", "password"]
        if subprocess.run(command, cwd=BACKEND, env=CHILD_ENV).returncode == 0:
            return True
        print("Riproviamo.")
    return False


# --- avvio ------------------------------------------------------------------


def open_running(port: int, phone: bool) -> int:
    """ARTESIA è già accesa in un'altra finestra: non se ne avvia una seconda."""
    url = f"http://127.0.0.1:{port}"
    if not phone:
        print("ARTESIA è già aperta: apro la pagina nel browser.")
        webbrowser.open(url)
        return 0
    address = network_address()
    if not (address and is_artesia(port, address)):
        print("\nARTESIA è già aperta, ma solo per questo computer.")
        print("Chiudi l'altra finestra di ARTESIA e avvia di nuovo «Avvia ARTESIA per il telefono».")
        return 1
    explain_phone(port)
    webbrowser.open(url)
    try:
        input("\nPremi Invio per chiudere questa finestra.")
    except EOFError:
        pass
    return 0


def serve(python: Path, port: int, phone: bool) -> int:
    host = "0.0.0.0" if phone else "127.0.0.1"
    command = [str(python), "-m", "artesia", "serve", "--host", host, "--port", str(port)]
    server = subprocess.Popen(command, cwd=BACKEND, env=CHILD_ENV)
    deadline = time.monotonic() + 90
    while not (listening(port) and is_artesia(port)):
        if server.poll() is not None:
            print("\nARTESIA non è riuscita a partire.")
            return 1
        if time.monotonic() > deadline:
            server.terminate()
            print("\nARTESIA non risponde.")
            return 1
        time.sleep(0.3)

    url = f"http://127.0.0.1:{port}"
    print(f"\nARTESIA è aperta su questo computer: {url}")
    if phone:
        explain_phone(port)
    print("\nLascia aperta questa finestra mentre la usi: chiudendola, ARTESIA si spegne.\n")
    webbrowser.open(url)
    try:
        return server.wait()
    except KeyboardInterrupt:  # Ctrl+C arriva anche al programma, che si chiude da solo
        server.wait()
        return 0


def main() -> int:
    if sys.version_info < (3, 12):  # noqa: UP036 (l'avvio può essere lanciato anche da un Python vecchio)
        print(f"Per ARTESIA serve Python 3.12 o più recente: questo è {sys.version.split()[0]}.")
        return 1
    sys.stdout.reconfigure(line_buffering=True)
    phone = "--telefono" in sys.argv[1:]
    if not (BACKEND / "artesia" / "app.py").is_file():
        print("Non trovo la cartella «backend»: estrai tutto lo ZIP e avvia dalla cartella ARTESIA.")
        return 1
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        print("Manca la cartella «frontend/dist»: estrai di nuovo tutto lo ZIP.")
        return 1

    print("Avvio ARTESIA...")
    first = preferred_port()
    for port in range(first, first + 10):
        if listening(port):
            if is_artesia(port):
                return open_running(port, phone)
        elif port_free(port, "0.0.0.0" if phone else "127.0.0.1"):
            break
    else:
        print(f"Le porte da {first} a {first + 9} sono occupate: riavvia il computer e riprova.")
        return 1

    python = find_python()
    if python is None:
        print("\nNon sono riuscito a preparare i componenti. Controlla la connessione a internet e riprova.")
        return 1
    if phone and not ensure_password(python):
        return 1
    return serve(python, port, phone)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
