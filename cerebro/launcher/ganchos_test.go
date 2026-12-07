package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestCompactarPedeOQueFoiEOQueFaltaGravarSemBloquear(t *testing.T) {
	p := &perfil{dados: t.TempDir()}
	var saida bytes.Buffer
	codigo := p.compactar(strings.NewReader(`{"hook_event_name":"PreCompact","trigger":"auto"}`), &saida)
	if codigo != 0 {
		t.Fatalf("compactar devolveu %d: nunca pode bloquear", codigo)
	}
	texto := saida.String()
	for _, trecho := range []string{"já gravou no cérebro", "NÃO foi gravado", "session_status", "Nunca copie senha"} {
		if !strings.Contains(texto, trecho) {
			t.Errorf("instrução sem %q", trecho)
		}
	}
	if len(texto) > 10000 {
		t.Errorf("instrução com %d caracteres; o Claude Code corta em 10.000", len(texto))
	}
}

func TestFimGravaMarcadorEOProximoInicioAvisaUmaVez(t *testing.T) {
	p := &perfil{dados: filepath.Join(t.TempDir(), "dados")}
	p.fim(strings.NewReader(`{"session_id":"s1","cwd":"/projetos/x","reason":"prompt_input_exit"}`))
	if _, err := os.Stat(filepath.Join(p.dados, marcadorFim)); err != nil {
		t.Fatalf("marcador não gravado: %v", err)
	}
	if aviso := p.avisoSessaoAnterior(time.Now(), "compact"); aviso != "" {
		t.Fatalf("depois de compactar não é sessão nova: %q", aviso)
	}
	aviso := p.avisoSessaoAnterior(time.Now(), "startup")
	if !strings.Contains(aviso, "/projetos/x") || !strings.Contains(aviso, "session_status") {
		t.Fatalf("aviso inesperado: %q", aviso)
	}
	if deNovo := p.avisoSessaoAnterior(time.Now(), "startup"); deNovo != "" {
		t.Fatalf("avisou duas vezes: %q", deNovo)
	}
}

func TestFimIgnoraClearEResumeEMarcadorVelho(t *testing.T) {
	p := &perfil{dados: t.TempDir()}
	for _, motivo := range []string{"clear", "resume"} {
		p.fim(strings.NewReader(`{"reason":"` + motivo + `"}`))
		if _, err := os.Stat(filepath.Join(p.dados, marcadorFim)); err == nil {
			t.Fatalf("%s não encerra a conversa e não deixa marcador", motivo)
		}
	}
	p.fim(strings.NewReader(`{"reason":"logout"}`))
	if aviso := p.avisoSessaoAnterior(time.Now().Add(avisoFimMax+time.Hour), ""); aviso != "" {
		t.Fatalf("marcador velho não avisa: %q", aviso)
	}
	if _, err := os.Stat(filepath.Join(p.dados, marcadorFim)); err == nil {
		t.Fatal("marcador velho fica no disco")
	}
}

func TestEntradaVaziaOuInvalidaNaoQuebra(t *testing.T) {
	if e := lerEntrada(strings.NewReader("não é json")); e.Reason != "" {
		t.Fatalf("entrada inválida virou %+v", e)
	}
	p := &perfil{dados: t.TempDir()}
	if p.fim(strings.NewReader("")) != 0 {
		t.Fatal("fim sem entrada falhou")
	}
}
