package main

// Ganchos de antes-de-compactar e de fim de sessão (rodada 14).
//
// - PreCompact (`compactar`): o Claude Code usa o stdout como instrução do resumo da
//   compactação. Pedimos que o resumo guarde o que já foi gravado no cérebro e o que falta,
//   para nada se perder na troca. Nunca bloqueia a compactação.
// - SessionEnd (`fim`): o Claude Code dá 1,5 s e descarta a saída. Só gravamos um marcador
//   local (quando, por quê, em que pasta). O `sessao` seguinte (startup) avisa, uma vez, que a
//   sessão anterior terminou, para o Claude conferir com `session_status` se ficou algo sem fechar.
//
// Nenhum dos dois fala com o servidor: o login é do Claude (OAuth), não deste binário.

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"time"
)

const (
	marcadorFim = "fim-de-sessao.json"
	avisoFimMax = 72 * time.Hour // marcador mais velho que isso não vale aviso
	entradaMax  = 64 << 10       // o JSON do gancho é pequeno; nada além disso é lido
)

// o que chega no stdin dos ganchos (campos comuns e os de cada evento)
type entradaGancho struct {
	SessionID string `json:"session_id"`
	Cwd       string `json:"cwd"`
	Source    string `json:"source"`  // SessionStart: startup, resume, clear, compact, fork
	Trigger   string `json:"trigger"` // PreCompact: manual, auto
	Reason    string `json:"reason"`  // SessionEnd: clear, resume, logout, prompt_input_exit, other
}

// lê o JSON do gancho; vazio se não vier nada (rodado à mão no terminal)
func lerEntrada(r io.Reader) entradaGancho {
	var e entradaGancho
	if f, ok := r.(*os.File); ok {
		if st, err := f.Stat(); err != nil || st.Mode()&os.ModeCharDevice != 0 {
			return e
		}
	}
	dados, _ := io.ReadAll(io.LimitReader(r, entradaMax))
	_ = json.Unmarshal(dados, &e)
	return e
}

const instrucaoCompactar = `Instruções do cérebro (plugin cerebro) para este resumo:
- Guarde, numa seção "Cérebro", o que esta conversa já gravou no cérebro (caminho da nota e o que foi: decisão, aprendizado, andamento, seção), com a versão quando houver.
- Liste à parte o que ainda NÃO foi gravado e valia gravar (decisões, aprendizados, andamento, ideias e preferências do usuário), com detalhe bastante para gravar depois sem reler a conversa.
- Guarde a tarefa em curso, o próximo passo e as regras que o usuário deu nesta conversa.
- Nunca copie senha, token ou chave para o resumo.
- Depois da compactação, a primeira coisa é gravar o que ficou na lista de não gravados e conferir com session_status.
`

// gancho PreCompact: o stdout vira instrução do resumo; nunca bloqueia
func (p *perfil) compactar(entrada io.Reader, saida io.Writer) int {
	_ = lerEntrada(entrada)
	fmt.Fprint(saida, instrucaoCompactar)
	return 0
}

type marcador struct {
	Quando string `json:"quando"`
	Motivo string `json:"motivo"`
	Pasta  string `json:"pasta"`
	Sessao string `json:"sessao"`
}

// gancho SessionEnd: grava o marcador e sai; rápido (o orçamento é 1,5 s)
func (p *perfil) fim(entrada io.Reader) int {
	e := lerEntrada(entrada)
	switch e.Reason {
	case "clear", "resume": // a conversa segue noutra forma; o SessionStart dela já cuida
		return 0
	}
	if err := os.MkdirAll(p.dados, 0o700); err != nil {
		return 0
	}
	m := marcador{
		Quando: time.Now().UTC().Format(time.RFC3339),
		Motivo: e.Reason,
		Pasta:  e.Cwd,
		Sessao: e.SessionID,
	}
	dados, _ := json.Marshal(m)
	tmp := filepath.Join(p.dados, marcadorFim+".tmp")
	if os.WriteFile(tmp, dados, 0o600) == nil {
		_ = os.Rename(tmp, filepath.Join(p.dados, marcadorFim))
	}
	return 0
}

// aviso do `sessao` sobre a sessão anterior; consome o marcador (avisa uma vez só)
func (p *perfil) avisoSessaoAnterior(agora time.Time, origem string) string {
	if origem != "" && origem != "startup" {
		return ""
	}
	caminho := filepath.Join(p.dados, marcadorFim)
	dados, err := os.ReadFile(caminho)
	if err != nil {
		return ""
	}
	_ = os.Remove(caminho)
	var m marcador
	if json.Unmarshal(dados, &m) != nil {
		return ""
	}
	quando, err := time.Parse(time.RFC3339, m.Quando)
	if err != nil || agora.Sub(quando) > avisoFimMax || quando.After(agora) {
		return ""
	}
	onde := ""
	if m.Pasta != "" {
		onde = " em " + m.Pasta
	}
	return fmt.Sprintf("> A sessão anterior deste Claude%s terminou em %s. "+
		"Se ela não fechou a etapa, chame `session_status` depois do `load_context` e, "+
		"se houver gravação sem fechamento, diga ao usuário em uma linha.\n\n",
		onde, quando.Local().Format("02/01 15:04"))
}
