"""Ferramentas do MCP local `cofre`: nenhuma devolve nem recebe o valor de uma credencial.

O valor entra pelo popup mascarado ou é gerado (`generate`); sai só para o destino
(digitar, copiar, o ambiente de um comando, outro MCP pelo canal). As respostas são texto com
metadados, e mesmo assim passam pela máscara com tudo o que foi entregue na chamada.

Destinos não se cadastram aqui: a credencial do dono vai para qualquer destino e ele decide na
hora (o código, ou a caixa com "Liberar destino"); a de quem recebe segue a lista do dono. O
que só o dono decide (no portal) e as ferramentas recusam: a política `livre` e o escopo. O
código do pareamento também não volta ao modelo: só aparece na tela da pessoa.
"""

from __future__ import annotations

import datetime as dt
import time
from collections.abc import Callable
from typing import Any

from . import config as C
from . import platform_io as P
from .broker import KINDS, Broker, BrokerError
from .keystore import KeystoreError
from .mask import mask_text
from .protocol import VaultClientError

Handler = Callable[[Broker, dict[str, Any], str | None], str]
LOCAL_ONLY = frozenset({"setup"})  # popups na máquina de quem recebeu a chamada
AGENT_POLICIES = ("sempre", "sessao")  # 'livre' só o dono define (no portal)
OWNER_ONLY = "só o dono define, no portal"


def _ref(args: dict[str, Any], key: str = "ref") -> str:
    found = str(args.get(key) or "").strip().strip("/")
    if not found:
        raise BrokerError(f"faltou '{key}' (caminho da credencial, ex.: 'mcp/zabbix/ZABBIX_PASS')")
    return found


def _when(ts: Any) -> str:
    try:
        return dt.datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return "-"


def _destinations_text(entry: dict[str, Any]) -> str:
    found = ", ".join(f"{d.get('via')}:{d.get('alvo')}" for d in entry.get("destinos") or [])
    if entry.get("papel") == "dono":
        return f"qualquer um, você decide na hora (liberados sem perguntar: {found or 'nenhum'})"
    return found or "nenhum (o dono define no portal)"


def _entry_line(entry: dict[str, Any]) -> str:
    extra = [str(entry.get("tipo", ""))]
    for key in ("usuario", "url", "host"):
        if entry.get(key):
            extra.append(f"{key}: {entry[key]}")
    extra.append(f"v{entry.get('versao', '?')}")
    extra.append(f"destinos: {_destinations_text(entry)}")
    extra.append(f"confirmação: {entry.get('confirmacao', '?')}")
    if entry.get("arquivada"):
        extra.append("ARQUIVADA")
    return f"- {entry.get('caminho')} ({'; '.join(extra)})"


def _saved(verb: str, entry: dict[str, Any]) -> str:
    return (
        f"'{entry.get('caminho')}' {verb} (versão {entry.get('versao', '?')}, destinos: "
        f"{_destinations_text(entry)}). O valor não passou por mim."
    )


# ---------------------------------------------------------- handlers -----


def t_status(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    s = broker.state()
    lines = [f"{s['name']} {s['version']} | {s['platform']} | servidor {s['server']}"]
    if not s["paired"]:
        lines.append("aparelho: NÃO vinculado — rode /cerebro:cofre (vincular)")
    else:
        lines.append(f"aparelho: {s.get('device_name') or '-'} ({s.get('device')})")
    lines.append(f"chaves do aparelho: {s['keystore']}")
    if s.get("keystore_warning"):
        lines.append(f"[ALERTA] {s['keystore_warning']}")
    if s.get("account"):
        lines.append(f"conta no portal: {s['account']}")
    if s.get("pairing"):
        lines.append(
            "pareamento pendente: o código e as impressões estão na tela do usuário (popup e "
            "navegador)"
        )
    if s.get("error"):
        lines.append(f"[ERRO] servidor: {s['error']}")
    elif s["paired"]:
        if not s.get("configured"):
            lines.append("cofre: ainda não configurado — rode /cerebro:cofre (configurar, popups)")
        else:
            state = "DESTRAVADO" if s.get("unlocked") else "TRANCADO"
            lines.append(f"cofre: {state}, {s.get('total', 0)} credencial(is) visíveis")
            if s.get("pending_shares") and C.multi_user():
                lines.append(
                    f"esperando a aprovação do dono: {s['pending_shares']} (veja `approvals`)"
                )
    lines.append(f"canal dos MCPs locais: {s['channel']}")
    return "\n".join(lines)


def t_unlock(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    done = broker.unlock()
    if not done.get("asked"):
        how = "de confiança" if done.get("trusted") else "sem o código ainda (pede na 1ª entrega)"
        return f"o cofre já estava aberto neste aparelho ({how}); nada foi pedido."
    return (
        "cofre destravado neste aparelho (senha e código entraram pelos popups; eu não os vi). "
        "Vale 24 h, mesmo fechando o Claude; 'lock' tranca antes."
    )


def t_lock(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    broker.lock()
    return "cofre trancado: a sessão foi encerrada no servidor e esquecida aqui."


def t_list(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    group = str(args.get("group") or "").strip().strip("/")
    entries = broker.list_entries(group=group, archived=bool(args.get("archived")))
    if not entries:
        return "nenhuma credencial" + (f" no grupo '{group}'." if group else ".")
    lines = [f"{len(entries)} credencial(is) (só metadados, nunca o valor):"]
    lines += [_entry_line(e) for e in sorted(entries, key=lambda e: str(e["caminho"]).lower())]
    return "\n".join(lines)


def t_events(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    found = broker.events(int(args.get("limit") or 20))
    if not found:
        return "nenhum evento do cofre registrado."
    lines = [f"últimos {len(found)} evento(s) (sem valores):"]
    for e in found:
        lines.append(
            f"{_when(e.get('quando'))} {e.get('acao')} [{e.get('resultado')}] "
            f"{e.get('motivo') or ''}".rstrip()
        )
    return "\n".join(lines)


def t_approvals(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    found = broker.pending()
    shares, teams = found["compartilhamentos"], found["times"]
    if not shares and not teams:
        return "nada esperando a aprovação do dono."
    lines = [f"{len(shares) + len(teams)} pendência(s) esperando o dono (sem valores):"]
    lines += [
        f"- compartilhar {s.get('caminho')} com {s.get('usuario')} (papel {s.get('papel')})"
        for s in shares
    ]
    lines += [f"- chave do time {t.get('nome_time')} para {t.get('usuario')}" for t in teams]
    lines.append(
        "Aprovar é na caixa que aparece logo depois de cada destrave (tranque e destrave para "
        "ver de novo). Cancelar deixa pendente."
    )
    return "\n".join(lines)


def t_store(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    path = _ref(args, "path")
    confirm = str(args.get("confirmation") or "sempre")
    if confirm not in AGENT_POLICIES:
        raise BrokerError(f"confirmação '{confirm}' {OWNER_ONLY}; aqui: sempre ou sessao")
    if args.get("scope"):
        raise BrokerError(f"o escopo {OWNER_ONLY}; aqui vale o cérebro do aparelho")
    fields = {
        k: args.get(src)
        for k, src in (("usuario", "username"), ("url", "url"), ("descricao", "description"))
    }
    entry = broker.store(
        path,
        generate=bool(args.get("generate")),
        length=int(args.get("length") or 24),
        kind=str(args.get("kind") or "senha"),
        fields={k: str(v) for k, v in fields.items() if v},
        confirm=confirm,
    )
    how = "com senha forte gerada (ninguém a viu)" if args.get("generate") else "pelo popup"
    return _saved(f"gravada {how}", entry)


def t_update(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    entry = broker.replace(
        _ref(args), generate=bool(args.get("generate")), length=int(args.get("length") or 24)
    )
    return _saved("com valor novo", entry)


def t_archive(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    entry = broker.archive(_ref(args))
    return f"'{entry.get('caminho')}' arquivada (nada foi apagado; acao=restore desfaz)."


def t_restore(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    entry = broker.restore(_ref(args))
    return f"'{entry.get('caminho')}' restaurada."


def t_move(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    entry = broker.move(_ref(args), _ref(args, "new_path"))
    return (
        f"agora é '{entry.get('caminho')}'. Se é variável de um MCP, o grupo e o nome precisam "
        "continuar batendo com o que ele espera."
    )


def t_import_env(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    path = str(args.get("path") or "").strip()
    if not path:
        raise BrokerError("faltou 'path' (caminho do arquivo .env)")
    result = broker.import_env(
        path,
        str(args.get("group") or ""),
        names=args.get("names") or None,
        cwd=cwd,
    )
    lines = [
        f"grupo '{result['group']}': {len(result['imported'])} importada(s): "
        f"{', '.join(result['imported']) or '-'}"
    ]
    if result["skipped"]:
        lines.append(f"já existiam (não sobrescrevi): {', '.join(result['skipped'])}")
    for fail in result["failed"]:
        lines.append(f"falhou {fail['name']}: {fail['reason']}")
    lines.append(
        "O .env NÃO foi alterado: esvazie-o depois de conferir que o MCP funciona. Eu não vi "
        "os valores."
    )
    return "\n".join(lines)


def t_inject(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    done = broker.inject(_ref(args))
    return f"valor de '{done['path']}' digitado no campo em foco. Eu não vi o valor."


def t_copy(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    done = broker.copy(_ref(args))
    return (
        f"valor de '{done['path']}' copiado: cole com {P.paste_shortcut()}. Sai da área de "
        f"transferência em {done['ttl']} s. Eu não vi o valor."
    )


def t_run(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    result = broker.run(
        args.get("command") or [],
        group=str(args.get("group") or ""),
        paths=args.get("paths") or [],
        timeout=int(args.get("timeout") or 120),
        cwd=args.get("cwd") or cwd,
    )
    code = "tempo esgotado" if result["timed_out"] else f"código de saída {result['exit_code']}"
    lines = [f"{code} | variáveis do cofre no ambiente: {', '.join(result['variables'])}"]
    lines.append("--- saída (valores do cofre mascarados como ••••) ---")
    lines.append(result["stdout"].rstrip() or "(vazia)")
    if result["stderr"].strip():
        lines.append("--- erros ---")
        lines.append(result["stderr"].rstrip())
    return "\n".join(lines)


def t_ssh_list(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    servers = broker.ssh_servers()
    if not servers:
        return (
            "Nenhum servidor no cofre deste cérebro. Servidor é uma credencial do tipo 'ssh' "
            "(host, porta, usuário e, se precisar, jump) ou uma 'senha' com a url "
            "ssh://usuario@host:porta; cadastre pelo portal ou pelo store."
        )
    from .ssh_connector import from_url

    lines = []
    for e in servers:
        url_user, url_host, url_port = from_url(str(e.get("url") or ""))
        extra = [
            f"salta por {e['jump']}" if e.get("jump") else "",
            "chave do host fixada" if e.get("impressao") else "1ª conexão pede para confiar",
            f"regra {e['regra']}" if e.get("regra") and e["regra"] != "livre" else "",
        ]
        user = e.get("usuario") or url_user or "?"
        host = e.get("host") or url_host or "?"
        port = e.get("porta") or url_port or 22
        detail = " · ".join(x for x in extra if x)
        lines.append(f"- {e['caminho']}: {user}@{host}:{port} · {detail}")
    return "\n".join(lines)


def _ssh_text(result: dict[str, Any]) -> str:
    lines = [f"código de saída {result['exit_code']} (chaves dos hosts conferidas)"]
    lines.append("--- saída (valores do cofre mascarados como ••••) ---")
    lines.append(result["stdout"].rstrip() or "(vazia)")
    if result["stderr"].strip():
        lines += ["--- erros ---", result["stderr"].rstrip()]
    return "\n".join(lines)


def t_ssh_run(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    return _ssh_text(
        broker.ssh(
            _ref(args, "server"),
            str(args.get("command") or ""),
            stdin=str(args.get("stdin") or ""),
            timeout=int(args.get("timeout") or 60),
            sudo=bool(args.get("sudo")),
        )
    )


def t_ssh_run_script(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    from .ssh_connector import script_command

    script = str(args.get("script") or "")
    if not script.strip():
        raise BrokerError("diga o script")
    return _ssh_text(
        broker.ssh(
            _ref(args, "server"),
            script_command(str(args.get("shell") or "sh")),
            stdin=script,
            timeout=int(args.get("timeout") or 120),
            script=True,
        )
    )


def t_pair(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    started = broker.pair_start(name=args.get("name") or None, force=bool(args.get("force")))
    if started.get("already"):
        return (
            f"este aparelho já está vinculado ({started.get('name') or '-'}, "
            f"{started.get('device')}). Para vincular de novo, chame com force=true."
        )
    # o código, o link (que leva o código) e as impressões vão só para a tela da pessoa
    # o aviso primeiro e o navegador depois: aberto antes, o navegador cobria o aviso
    broker.ui.show_info("Cofre do cérebro — vincular aparelho", broker.pairing_message(started))
    if started.get("new"):
        time.sleep(1.5)
        broker.ui.open_url(started["link"])
    wait = args.get("wait")
    state = broker.pair_wait(max(0, min(int(300 if wait is None else wait), 600)))
    if state == "aprovado":
        return (
            "aparelho vinculado. Próximo passo: configurar (1ª vez: `cerebro-plugin cofre setup`, "
            "senha do cofre e kit por popup) ou `unlock`."
        )
    if state == "pendente":
        return (
            "aguardando aprovação: código mostrado na tela do usuário, com as impressões das "
            f"chaves para ele comparar com as do portal ({broker.url}/cofre, logado, com MFA). "
            "Rode o vincular de novo para continuar esperando."
        )
    return "o código venceu ou foi recusado: rode o vincular de novo para pedir outro."


def t_setup(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    broker.configure()
    return (
        "cofre configurado e destravado: a senha, o kit de recuperação e o código foram só por "
        "popup (eu não vi nenhum). Para cadastrar, use `store` com os dados do chat; o popup pede "
        "só o valor."
    )


def t_organize(broker: Broker, args: dict[str, Any], cwd: str | None) -> str:
    """`archive`, `restore` e `move` numa ferramenta só (frente J: catálogo menor)."""
    action = str(args.get("acao") or "").strip()
    found = ORGANIZE.get(action)
    if found is None:
        raise BrokerError(f"acao: uma de {', '.join(ORGANIZE)}")
    return found(broker, args, cwd)


ORGANIZE: dict[str, Handler] = {"archive": t_archive, "restore": t_restore, "move": t_move}

# o que o Claude vê no catálogo (a ordem é a do catálogo)
HANDLERS: dict[str, Handler] = {
    "status": t_status,
    "unlock": t_unlock,
    "lock": t_lock,
    "list_entries": t_list,
    "events": t_events,
    "store": t_store,
    "update": t_update,
    "organize": t_organize,
    "import_env": t_import_env,
    "inject": t_inject,
    "copy": t_copy,
    "run": t_run,
    "ssh_list": t_ssh_list,
    "ssh_run": t_ssh_run,
    "ssh_run_script": t_ssh_run_script,
}
# fora do catálogo: a skill /cerebro:cofre chama pelo executável (`cerebro-plugin cofre pair`,
# `... setup`), que fala com o broker pelo canal autenticado; `approvals` só no multiusuário
HIDDEN: dict[str, Handler] = {"pair": t_pair, "setup": t_setup, "approvals": t_approvals}
ALL: dict[str, Handler] = HANDLERS | HIDDEN


def listed() -> frozenset[str]:
    """Os nomes que o MCP aceita de um `tools/call`: só o que está no catálogo."""
    return frozenset(s["name"] for s in catalog())


def call_tool(broker: Broker, name: str, args: dict[str, Any], cwd: str | None) -> dict[str, Any]:
    """Roda a ferramenta e devolve {text, is_error}; a resposta passa pela máscara."""
    handler = ALL.get(name)
    if handler is None:
        return {"text": f"ferramenta desconhecida: {name}", "is_error": True}
    with broker.capture() as delivered:
        try:
            text, is_error = handler(broker, args, cwd), False
        except (BrokerError, VaultClientError, KeystoreError, P.PlatformError) as exc:
            text, is_error = str(exc), True
        except (ValueError, TypeError) as exc:
            text, is_error = f"argumento inválido: {exc}", True
        except Exception as exc:
            C.log("erro inesperado em", name, ":", type(exc).__name__)
            text, is_error = f"erro interno: {type(exc).__name__}", True
        return {"text": mask_text(text, delivered), "is_error": is_error}


# ----------------------------------------------------------- schemas -----
# Frente J: o catálogo vai em toda sessão do Claude, então cada palavra paga contexto. As regras
# que protegem o valor (nunca pedir na conversa, não ler a área de transferência) ficam; o resto
# do "como usar" mora na skill /cerebro:cofre.

_REF = {"type": "string"}  # o caminho que o list_entries mostra
_NO_ARGS = {"type": "object", "properties": {}}
_INT = {"type": "integer"}
_STR = {"type": "string"}


def _ref_only() -> dict[str, Any]:
    return {"type": "object", "properties": {"ref": _REF}, "required": ["ref"]}


SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "status",
        "inputSchema": _NO_ARGS,
        "description": "Situação do cofre neste aparelho (vinculado, destravado, quantas "
        "credenciais). Não pede senha. Comece aqui.",
    },
    {
        "name": "unlock",
        "inputSchema": _NO_ARGS,
        "description": "Destrava: senha e código num popup nativo, que eu não vejo. As entregas "
        "destravam sozinhas.",
    },
    {"name": "lock", "inputSchema": _NO_ARGS, "description": "Tranca o cofre agora."},
    {
        "name": "list_entries",
        "description": "Credenciais visíveis: tipo, usuário, url, versão e destinos, NUNCA o "
        "valor. O caminho (ex.: mcp/zabbix/ZABBIX_PASS) é o 'ref' das outras.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "group": {"type": "string", "description": "ex.: mcp/zabbix"},
                "archived": {"type": "boolean"},
            },
        },
    },
    {
        "name": "events",
        "description": "Últimos eventos do cofre, sem valores.",
        "inputSchema": {"type": "object", "properties": {"limit": _INT}},
    },
    {
        "name": "store",
        "description": "Grava credencial nova: o valor entra por popup mascarado, ou "
        "generate=true gera uma senha forte. NUNCA peça o valor na conversa.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "grupo/NOME, ex.: api/GITHUB_PAT"},
                "kind": {"type": "string", "enum": list(KINDS)},
                "username": _STR,
                "url": _STR,
                "description": _STR,
                "confirmation": {
                    "type": "string",
                    "enum": list(AGENT_POLICIES),
                    "description": "sempre (padrão): OK a cada uso",
                },
                "generate": {"type": "boolean"},
                "length": _INT,
            },
            "required": ["path"],
        },
    },
    {
        "name": "update",
        "description": "Troca o valor (versão nova) por popup ou generate=true.",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": _REF, "generate": {"type": "boolean"}, "length": _INT},
            "required": ["ref"],
        },
    },
    {
        "name": "organize",
        "description": "archive (deixa de entregar; nada se apaga), restore ou move "
        "(novo caminho em new_path).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "acao": {"type": "string", "enum": list(ORGANIZE)},
                "ref": _REF,
                "new_path": _STR,
            },
            "required": ["acao", "ref"],
        },
    },
    {
        "name": "import_env",
        "description": "Grava as variáveis secretas de um .env como 'grupo/NOME'. O broker lê o "
        "arquivo; eu só vejo os nomes. Não altera o .env.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": _STR,
                "group": _STR,
                "names": {"type": "array", "items": _STR},
            },
            "required": ["path", "group"],
        },
    },
    {
        "name": "inject",
        "description": "Digita o valor no campo em foco (o usuário confirma com o código). "
        "Terminal e Claude são recusados.",
        "inputSchema": _ref_only(),
    },
    {
        "name": "copy",
        "description": "Copia o valor por alguns segundos (o usuário autoriza). Nunca leia a área "
        "de transferência.",
        "inputSchema": _ref_only(),
    },
    {
        "name": "run",
        "description": "Roda um programa (do PATH, sem shell) com credenciais no ambiente (a "
        "variável é o NOME). Devolve a saída com os valores mascarados.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {"type": "array", "items": _STR},
                "group": _STR,
                "paths": {"type": "array", "items": _STR},
                "timeout": _INT,
                "cwd": _STR,
            },
            "required": ["command"],
        },
    },
    {
        "name": "ssh_list",
        "inputSchema": _NO_ARGS,
        "description": "Servidores SSH do cofre (usuário@host:porta, salto, chave fixada).",
    },
    {
        "name": "ssh_run",
        "description": "Roda um comando num servidor do cofre; a senha ou chave vai direto ao "
        "ssh, sem passar por mim. sudo=true roda como root.",
        "inputSchema": {
            "type": "object",
            "required": ["server", "command"],
            "properties": {
                "server": _STR,
                "command": _STR,
                "stdin": _STR,
                "timeout": _INT,
                "sudo": {"type": "boolean"},
            },
        },
    },
    {
        "name": "ssh_run_script",
        "description": "Roda um script de várias linhas num servidor do cofre (pelo stdin do "
        "shell remoto).",
        "inputSchema": {
            "type": "object",
            "required": ["server", "script"],
            "properties": {"server": _STR, "script": _STR, "shell": _STR, "timeout": _INT},
        },
    },
]
assert [s["name"] for s in SCHEMAS] == list(HANDLERS)  # noqa: S101 (as duas listas andam juntas)

APPROVALS_SCHEMA: dict[str, Any] = {
    "name": "approvals",
    "inputSchema": _NO_ARGS,
    "description": "O que espera a aprovação do dono (compartilhamentos, chaves de time).",
}


def catalog() -> list[dict[str, Any]]:
    """O catálogo do MCP; `approvals` só com o multiusuário religado (`COFRE_MULTIUSUARIO=1`)."""
    return [*SCHEMAS, APPROVALS_SCHEMA] if C.multi_user() else list(SCHEMAS)
