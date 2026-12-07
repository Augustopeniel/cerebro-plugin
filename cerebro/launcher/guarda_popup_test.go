package main

import "testing"

// C11: o agente não abre um popup que peça texto escondido (imitaria o do cofre)
func TestGuardaBarraPopupQueImitaOCofre(t *testing.T) {
	barrados := []string{
		`osascript -e 'display dialog "Senha do cofre" default answer "" with hidden answer'`,
		"osascript <<'X'\ndisplay dialog \"Código\" default answer \"\" \\\nwith hidden answer\nX",
		`zenity --entry --hide-text --text="Código do autenticador"`,
		`zenity --password --title="Cofre do cérebro"`,
		`kdialog --password "Senha do cofre"`,
		`powershell -Command "$c = Get-Credential -Message cofre"`,
		`pwsh -c "Read-Host -Prompt codigo -AsSecureString"`,
	}
	for _, c := range barrados {
		if conferir(c) == "" {
			t.Errorf("deveria barrar: %q", c)
		}
	}
	livres := []string{
		`osascript -e 'display dialog "Build terminou"'`,
		`zenity --info --text="pronto"`,
		`grep -rn "hidden answer" plugin/`,
		`Read-Host -Prompt "nome"`,
	}
	for _, c := range livres {
		if m := conferir(c); m != "" {
			t.Errorf("não deveria barrar %q: %s", c, m)
		}
	}
}
