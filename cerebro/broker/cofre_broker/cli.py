"""`cerebro-cofre`: o broker local do cofre do cérebro.

cerebro-cofre mcp      servidor MCP stdio (o que o plugin registra como `cofre`)
cerebro-cofre fundo    broker de fundo: segura o cofre aberto o dia todo (o MCP sobe sozinho)
cerebro-cofre pair     vincula este aparelho (código e impressões num aviso na tela; espera)
cerebro-cofre status   situação do cofre neste aparelho, sem segredo
cerebro-cofre setup    configura o cofre na 1ª vez (senha, kit e código só por popups)
cerebro-cofre cofre-run --group G --consumer C [--strict] -- cmd…   sobe cmd com o grupo no
                       ambiente (o `cofre_run.py` do cofre antigo; garante o broker de fundo)
cerebro-cofre cliente  copia o `cofre_client.py` para a pasta estável dos MCPs e do túnel
cerebro-cofre migrate-kdbx [--apply]   migra o cofre KeePass antigo (ensaio por padrão)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from . import config as C
from . import tools as T
from .broker import Broker, BrokerError
from .channel import find_remote
from .keystore import KeystoreError
from .protocol import VaultClientError


def _pair(args: argparse.Namespace) -> int:
    from . import platform_io as P

    broker: Any = find_remote() or Broker()
    started = broker.pair_start(name=args.name, force=args.force)
    if started.get("already"):
        print(f"já vinculado: {started.get('name')} ({started.get('device')}); use --force")
        return 0
    # o código e as impressões só na tela (o terminal pode estar ao alcance do Claude); pelo
    # canal, o broker que atende já mostrou (o código não volta para cá)
    if not started.get("shown"):
        P.open_url(started["link"])
        P.show_info("Cofre do cérebro — vincular aparelho", Broker.pairing_message(started))
    print(
        "Código e impressões das chaves mostrados num aviso na tela: confira as impressões com "
        "as do portal antes de aprovar.\nEsperando a aprovação…",
        flush=True,
    )
    import time

    deadline = time.monotonic() + args.wait
    state = "pendente"
    while state == "pendente" and time.monotonic() < deadline:
        time.sleep(3)
        state = broker.pair_poll()
    print(
        {"aprovado": "aparelho vinculado.", "pendente": "ainda pendente: rode de novo."}.get(
            state, "código vencido: rode de novo."
        )
    )
    return 0 if state == "aprovado" else 1


def _remote_or_background() -> Any:
    """O broker que atende o canal; sem ninguém, sobe o de fundo (a sessão do dia fica nele)."""
    remote = find_remote()
    if remote is None:
        from . import fundo

        if fundo.ensure():
            remote = find_remote()
    return remote


def _setup(args: argparse.Namespace) -> int:
    """`setup` saiu do catálogo do MCP (frente J): a skill /cerebro:cofre chama este comando. Os
    popups abrem nesta máquina; o terminal só recebe o resultado, sem segredo."""
    remote = _remote_or_background()
    if remote is not None:
        done = remote.tool(name="setup", arguments={}, cwd=None)
    else:
        done = T.call_tool(Broker(), "setup", {}, None)
    print(done["text"])
    return 1 if done.get("is_error") else 0


def _cofre_run(argv: list[str]) -> int:
    """O `cofre_run.py` antigo, dentro do plugin: garante o broker de fundo e pede o grupo pelo
    canal (o mesmo protocolo); depois faz `exec` do comando."""
    from . import cofre_client

    try:
        _remote_or_background()
    except Exception as exc:  # sem fundo, ainda tenta quem atende o canal
        C.log(f"cofre-run: broker de fundo indisponível ({type(exc).__name__})")
    return cofre_client.run_main(argv)


def client_dir() -> Path:
    """Pasta estável do cliente: a de dados do plugin, que não muda a cada versão."""
    return C.data_dir() / "cofre_client"


def install_client(folder: Path | None = None) -> Path:
    """Copia `cofre_client.py` (só biblioteca padrão) para a pasta estável. Só reescreve se mudou:
    o arquivo entra na impressão do programa, e reescrever igual não pede nova aprovação."""
    from . import cofre_client

    source = Path(cofre_client.__file__).read_bytes()
    folder = folder or client_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "cofre_client.py"
    try:
        if target.read_bytes() == source:
            return target
    except OSError:
        pass
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(source)
    os.chmod(tmp, 0o644)
    os.replace(tmp, target)
    return target


def _client(args: argparse.Namespace) -> int:
    print(install_client())
    return 0


def _status(args: argparse.Namespace) -> int:
    remote = find_remote()
    if remote is not None:
        print(remote.tool(name="status", arguments={}, cwd=None)["text"])
        return 0
    print(T.call_tool(Broker(), "status", {}, None)["text"])
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cerebro-cofre", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("mcp", help="servidor MCP stdio")
    sub.add_parser("fundo", help="broker de fundo (o MCP sobe sozinho)")
    pair = sub.add_parser("pair", help="vincular este aparelho")
    pair.add_argument("--name", default=None, help="nome do aparelho")
    pair.add_argument("--wait", type=int, default=600, help="segundos esperando (padrão 600)")
    pair.add_argument("--force", action="store_true", help="vincular de novo")
    sub.add_parser("status", help="situação do cofre")
    sub.add_parser("setup", help="configura o cofre na 1ª vez (só popups)")
    sub.add_parser("cliente", help="instala o cofre_client.py na pasta estável")
    sub.add_parser("cofre-run", help="sobe um comando com um grupo do cofre no ambiente")
    from . import migrate_kdbx as M

    mig = sub.add_parser("migrate-kdbx", help="migra o cofre KeePass antigo (ensaio por padrão)")
    mig.add_argument("--apply", action="store_true", help="grava de verdade e confere")
    mig.add_argument("--kdbx", default=M.DEFAULT_KDBX)
    mig.add_argument("--keyfile", default=M.DEFAULT_KEYFILE)
    mig.add_argument("--allowlist", default=M.DEFAULT_ALLOWLIST)
    mig.add_argument("--old-broker", default=M.DEFAULT_OLD_BROKER)
    mig.add_argument("--scope", default="*", help="cérebros, separados por vírgula ('*' = todos)")
    mig.add_argument("--confirm", default="sempre", choices=("sempre", "sessao", "livre"))
    mig.add_argument(
        "--confirm-mcp",
        default="sessao",
        choices=("sempre", "sessao", "livre"),
        help="confirmação das credenciais que os MCPs buscam (destino mcp:)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] == ["cofre-run"]:  # os argumentos depois de '--' são do comando, não daqui
        return _cofre_run(raw[1:])
    args = build_parser().parse_args(raw)
    try:
        if args.command == "mcp":
            from .mcp_server import main as serve

            serve()
            return 0
        if args.command == "fundo":
            from .fundo import run

            return run()
        if args.command == "pair":
            return _pair(args)
        if args.command == "setup":
            return _setup(args)
        if args.command == "cliente":
            return _client(args)
        if args.command == "migrate-kdbx":
            from . import migrate_kdbx as M

            return M.main_cli(args)
        return _status(args)
    except (BrokerError, VaultClientError, KeystoreError, ConnectionError, RuntimeError) as exc:
        C.log(str(exc))
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
