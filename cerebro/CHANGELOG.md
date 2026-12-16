# Changelog do plugin `cerebro`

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
