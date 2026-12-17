# Changelog do plugin `cerebro`

## 3.1.0 — 2026-12-16
Cofre só do dono (frente J). Nada muda no destrave, no MFA, na assinatura do aparelho nem nas entregas (`run`, `inject`, `copy`, `ssh_run`); a cripto é a mesma.

### Mudou
- **Catálogo do MCP `cofre` de 10.755 para 5.972 bytes** (20 → 15 ferramentas), medido no `ferramentas_cofre.json` que o lançador leva: saem `approvals`, `pair` e `setup`; `archive`, `restore` e `move` viram `organize(acao=archive|restore|move)`; descrições enxutas. `ssh_run` e `ssh_run_script` ficam.
- **Vincular e configurar** saem do catálogo e vão para a skill `/cerebro:cofre`, que chama o executável: `cerebro-plugin cofre pair` e `cerebro-plugin cofre setup` (novo). Os popups são os mesmos.
- **Multiusuário desligado** (`COFRE_MULTIUSUARIO=1` religa; o código continua): o destrave não procura mais pendências de compartilhamento e de time, e `approvals` só aparece com ele ligado.
- **O cliente do cofre antigo veio para dentro do plugin:** o módulo `cofre_broker.cofre_client` (mesma API `valor`/`grupo`, mesmo socket e protocolo, só biblioteca padrão, roda no Python 3.9), o subcomando `cerebro-plugin cofre-run --group G --consumer C [--strict] -- comando` (o `cofre_run.py`; garante o broker de fundo) e `cerebro-plugin cofre cliente`, que copia o cliente para a pasta estável `<dados do plugin>/cofre_client/cofre_client.py` (os MCPs importam dali; `python3 cofre_client.py run …` faz o papel do `cofre_run.py`). Passo a passo da migração: `docs/cofre-migracao.md`.
- A guarda do terminal barra também `cofre-run` e o `cofre_client.py run` com `--consumer`, como já barrava o `cofre_run.py`.

### Para conferir no Windows (o Mac já foi testado; vale também a lista da 3.0.0 abaixo)
1. Atualizar para 3.1.0 e abrir o Claude: `/mcp` mostra o `cofre` conectado com 15 ferramentas (sem `pair`, `setup`, `approvals`, `archive`, `restore`, `move`; com `organize`).
2. `status`, depois `unlock` (senha e código nos popups) e: `run` de um comando com uma credencial, `inject` num campo, `copy`, `ssh_run` num servidor do cofre. Tudo como na 3.0.0.
3. Destravar não mostra o popup de aprovações (antes aparecia se houvesse pendências).
4. `organize` com `acao=archive` e depois `acao=restore` numa credencial de teste.
5. No terminal (Git Bash ou PowerShell): `cerebro-plugin cofre status`, `cerebro-plugin cofre cliente` (mostra o caminho do `cofre_client.py`) e, com uma credencial de teste no grupo `teste/x` com destino `mcp:teste`, `cerebro-plugin cofre-run --group teste/x --consumer teste -- cmd /c exit 0` (deve pedir a aprovação do programa uma vez e sair 0). Pelo named pipe: é o caminho que o cliente usa no Windows.
6. A guarda barra `cerebro-plugin cofre-run --group x --consumer y -- set` digitado pelo Claude.
7. Se algo falhar, anote o erro. O caminho de volta é publicar de novo o conteúdo da 3.0.0 como 3.1.1.

## 3.0.0 — 2026-12-16
Contrato 2.4. Mudança de comportamento nos roteiros, por isso a versão maior.

### Mudou
- **Roteiros:** saem as 11 skills `roteiro-*`, geradas do cérebro do dono. Entra **uma** skill `roteiro`, igual para todos, que manda chamar `start_task(atividade, assunto)`: o roteiro vem do cérebro de quem usa. O plugin público fica sem conteúdo de ninguém.
- **Contexto por sessão** de ~7,6 KB para ~1,9 KB: início de sessão com três linhas, bloco do CLAUDE.md com a premissa em uma linha e os comandos, e descrições das skills enxutas. O resto vem do `load_context`.
- **Gravar sem recusa:** o início de sessão e as skills ensinam o portão duro do servidor: `search` antes de criar, `area`, link para nota que existe, Resumo de 60 a 600 caracteres e `base_version` ao substituir.
- **Lançador por sistema:** o Windows leva o lançador completo no pacote (`bin/cerebro-plugin.exe`, como antes: nada baixado que AppLocker/WDAC ou antivírus barrem). O macOS e o Linux baixam só o do seu sistema, dos Releases do repositório público, conferido pelo SHA-256 do `nativo.txt`, pela entrada `bin/cerebro-plugin` (sh). O pacote foi de 35 MB para uns 8 MB, e o código Go (`launcher/`) não é mais publicado.

### Corrigido
- Abrir o Claude depois de atualizar o plugin não pede rede: o "pronto" do cofre vale por ambiente (venv), não pela versão do uv, e o lançador da versão anterior serve sem internet.
- Os ambientes Python do cofre de versões que o Claude Code já tirou são apagados no 1º uso do cofre; dos lançadores baixados, ficam o atual e o anterior.
- README: tamanho real, "sem shell" só no Windows, `/cerebro:help` e a guarda cobrindo PowerShell, Read, Grep, Glob, Edit, Write e NotebookEdit.

### Para conferir no Windows (o Mac já foi testado)
1. Atualizar de 2.13.0 para 3.0.0: o início de sessão mostra as três linhas e o bloco do CLAUDE.md passa para v2.4 (com backup). Nada é baixado para o lançador.
2. Abrir de novo sem internet: tudo funciona, a guarda inclusive.
3. `/cerebro:cofre` → `status`, `run`, `ssh_run` e `inject` como antes; o 1º uso monta o venv novo e apaga o da 2.13.0 se a pasta dela já saiu do cache do Claude Code.
4. A guarda barra `Get-Content` num arquivo do broker no PowerShell.
5. Se algo falhar, anote o erro. O caminho de volta é publicar de novo o conteúdo da 2.13.0 como 3.0.1 (o Claude Code só anda para a frente).

## 2.13.0
Última versão com o lançador de todos os sistemas dentro do pacote (35 MB) e as skills `roteiro-*`.
