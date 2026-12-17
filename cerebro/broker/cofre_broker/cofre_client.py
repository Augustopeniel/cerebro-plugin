"""Cliente do canal local do cofre para outros programas: o `cofre_client` e o `cofre_run`.

Traz para dentro do plugin o que o cofre antigo (`~/Projetos/MCP/global/cofre-mcp`) oferecia aos
MCPs locais e ao túnel SSH, com o mesmo endereço e o mesmo protocolo do canal
(`channel.py`): uma linha JSON `{"op": "env", "group": ..., "consumer": ...}` e a resposta
`{"ok": true, "env": {...}}`. O broker confere quem pediu pelo kernel (a impressão do programa) e o
servidor só entrega a um programa aprovado com o código do autenticador.

Dois usos, a mesma API do antigo (troca só o caminho do import):

    import cofre_client
    cofre_client.valor("mcp/zabbix", "zabbix-mcp", "ZABBIX_PASS")   # ou .grupo(...)

    python3 cofre_client.py run --group mcp/zabbix --consumer zabbix-mcp [--strict] -- cmd args

Só biblioteca padrão e sintaxe do Python 3.9 (o `/usr/bin/python3` do macOS), sem importar o resto
do broker: o arquivo é copiado sozinho para uma pasta estável
(`cerebro-plugin cofre cliente`), que não muda a cada versão do plugin.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import socket
import sys
import time

BACKOFF_S = 300  # sem insistir depois de uma falha (evita popup em laço)
ANSWER_TIMEOUT_S = 180  # inclui o destrave (senha e código) se o cofre estiver trancado
MAX_ANSWER = 1024 * 1024
_cache = {}  # (grupo, consumidor) -> {NOME: valor}
_failed_at = {}  # (grupo, consumidor) -> hora da última falha


class CofreError(RuntimeError):
    """O broker respondeu e recusou (a mensagem diz o motivo)."""


def _old_dir() -> str:
    return os.path.join(os.path.expanduser("~"), ".claude", "cofre")


def _env_path(name: str, default: str) -> str:
    found = (os.environ.get(name) or "").strip()
    return os.path.expandvars(os.path.expanduser(found)) if found else default


def socket_path() -> str:
    """O mesmo de `config.socket_path` (e do antigo): `COFRE_SOCKET` ou ~/.claude/cofre."""
    return _env_path("COFRE_SOCKET", os.path.join(_old_dir(), "broker.sock"))


def use_pipe() -> bool:
    """Como `channel.use_pipe`: named pipe no Windows (ou `COFRE_CANAL=mp` nos testes)."""
    return not hasattr(socket, "AF_UNIX") or (os.environ.get("COFRE_CANAL") or "").strip() == "mp"


def _pipe_request(request: bytes, wait: float) -> dict:
    """Windows: o mesmo pedido pelo named pipe, com o handshake da chave do canal."""
    from multiprocessing import AuthenticationError
    from multiprocessing.connection import Client

    if os.name == "nt":
        user = re.sub(r"[^A-Za-z0-9_.-]", "_", getpass.getuser() or "usuario")
        address, family = r"\\.\pipe\cofre-broker-" + user, "AF_PIPE"
    else:
        address, family = socket_path() + ".mp", "AF_UNIX"
    key_path = _env_path("COFRE_BROKER_KEY", os.path.join(_old_dir(), "broker.key"))
    try:
        with open(key_path, "rb") as fh:
            key = fh.read()
    except OSError as exc:
        raise ConnectionError("sem a chave do canal (o broker nunca rodou aqui)") from exc
    deadline = time.monotonic() + wait
    while True:
        try:
            conn = Client(address, family=family, authkey=key)
            break
        except AuthenticationError as exc:
            raise ConnectionError("a chave do canal não confere") from exc
        except (OSError, EOFError) as exc:
            if time.monotonic() >= deadline:
                raise ConnectionError(f"broker indisponível: {type(exc).__name__}") from exc
            time.sleep(1)
    try:
        conn.send_bytes(request)
        if not conn.poll(ANSWER_TIMEOUT_S):
            raise ConnectionError("o broker não respondeu a tempo")
        return json.loads(conn.recv_bytes(MAX_ANSWER).decode("utf-8"))
    except (EOFError, OSError) as exc:
        raise ConnectionError(f"o canal do broker caiu: {type(exc).__name__}") from exc
    finally:
        conn.close()


def _socket_request(request: bytes, wait: float) -> dict:
    deadline = time.monotonic() + wait
    while True:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.connect(socket_path())
            break
        except OSError as exc:
            sock.close()
            if time.monotonic() >= deadline:
                raise ConnectionError(f"broker não respondeu em {wait:.0f} s") from exc
            time.sleep(1)
    try:
        sock.settimeout(ANSWER_TIMEOUT_S)
        sock.sendall(request)
        data = b""
        while b"\n" not in data and len(data) < MAX_ANSWER:
            part = sock.recv(65536)
            if not part:
                break
            data += part
    except OSError as exc:
        raise ConnectionError(f"o canal do broker caiu: {type(exc).__name__}") from exc
    finally:
        sock.close()
    if not data.strip():
        raise ConnectionError("o broker fechou sem responder")
    return json.loads(data.decode("utf-8"))


def request_env(group: str, consumer: str, wait: float = 10) -> dict:
    """NOME→valor do grupo pelo broker. ConnectionError: ninguém atende; CofreError: recusou."""
    payload = json.dumps({"op": "env", "group": group, "consumer": consumer}) + "\n"
    raw = payload.encode("utf-8")
    answer = _pipe_request(raw, wait) if use_pipe() else _socket_request(raw, wait)
    if not isinstance(answer, dict) or not answer.get("ok"):
        error = answer.get("error") if isinstance(answer, dict) else None
        raise CofreError(str(error or "o broker recusou"))
    env = answer.get("env") or {}
    if not isinstance(env, dict):
        raise CofreError("resposta do broker sem o ambiente")
    return {str(k): str(v) for k, v in env.items()}


def _warn(prefix: str, text: str) -> None:
    sys.stderr.write(f"[{prefix}] {text}\n")
    sys.stderr.flush()


# ---------- API do `cofre_client` antigo (sob demanda, com cache e espera entre falhas) ----------


def grupo(nome: str, consumidor: str) -> dict:
    """{VAR: valor} do grupo, ou {} se indisponível (quem chama cai para o .env)."""
    key = (nome, consumidor)
    if key in _cache:
        return _cache[key]
    if time.time() - _failed_at.get(key, 0) < BACKOFF_S:
        return {}
    try:
        env = request_env(nome, consumidor)
    except (ConnectionError, CofreError, ValueError) as exc:
        _warn("cofre-client", f"{nome}: {exc}")
        _failed_at[key] = time.time()
        return {}
    _cache[key] = env
    return env


def valor(nome_grupo: str, consumidor: str, var: str) -> str | None:
    return grupo(nome_grupo, consumidor).get(var)


# ---------- `cofre_run`: sobe um processo com o grupo no ambiente ----------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cofre-run", description="sobe um comando com as credenciais de um grupo no ambiente"
    )
    parser.add_argument("--group", required=True, help="grupo do cofre, ex.: mcp/zabbix")
    parser.add_argument("--consumer", required=True, help="nome do processo (destino mcp:)")
    parser.add_argument("--wait", type=int, default=20, help="segundos esperando o broker")
    parser.add_argument("--strict", action="store_true", help="falhar se o cofre não entregar")
    parser.add_argument("cmd", nargs=argparse.REMAINDER, help="-- comando e argumentos")
    return parser


def run_main(argv: list | None = None) -> int:
    """Busca o grupo e faz `exec` do comando com ele no ambiente (nada em arquivo, argv ou log).
    Sem `--strict`, se o cofre não entregar, sobe mesmo assim (vale o .env) e avisa no stderr."""
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else args.cmd
    if not cmd:
        parser.error("faltou o comando depois de '--'")
    env: dict = {}
    try:
        env = request_env(args.group, args.consumer, args.wait)
    except (ConnectionError, CofreError, ValueError) as exc:
        _warn("cofre-run", f"o cofre não entregou '{args.group}': {exc}")
        if args.strict:
            return 1
        _warn("cofre-run", "subindo sem as credenciais do cofre (vale o .env, se houver).")
    merged = dict(os.environ)
    merged.update(env)
    count = len(env)
    env.clear()
    _warn("cofre-run", f"{args.consumer}: {count} variável(is) do cofre no ambiente.")
    sys.stdout.flush()
    try:
        os.execvpe(cmd[0], cmd, merged)  # noqa: S606 (o comando é o do dono, como no antigo)
    except OSError as exc:
        _warn("cofre-run", f"não consegui executar {cmd[0]!r}: {exc}")
        return 127
    return 0  # não chega aqui (exec)


def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["run"]:
        argv = argv[1:]
    return run_main(argv)


if __name__ == "__main__":
    sys.exit(main())
