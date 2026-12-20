"""Contratos dos dois atalhos de projeto e do exemplo do guia."""
from pathlib import Path
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAIN = "skills/diagnostico-receita/SKILL.md"


class Ativacao(unittest.TestCase):
    def test_atalhos_apontam_para_mesmo_roteiro(self):
        entradas = []
        for pasta in [".agents", ".claude"]:
            path = ROOT / pasta / "skills/monetizacao/SKILL.md"
            self.assertFalse(path.is_symlink())
            texto = path.read_text(encoding="utf-8")
            self.assertTrue(texto.startswith("---\nname: monetizacao\ndescription: "))
            self.assertIn(MAIN, texto)
            entradas.append(texto)
        self.assertEqual(*entradas)
        self.assertIn("@AGENTS.md", (ROOT / "CLAUDE.md").read_text(encoding="utf-8"))
        guia = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for trecho in ["$monetizacao", "/monetizacao", MAIN]:
            self.assertIn(trecho, guia)

    def test_recursos_da_entrevista(self):
        skill = ROOT / MAIN
        referencias = re.findall(r"`((?:scripts|references)/[^` ]+)`", skill.read_text(encoding="utf-8"))
        self.assertIn("references/entrevista.md", referencias)
        self.assertIn("scripts/dossie.py", referencias)
        for caminho in referencias:
            self.assertTrue((skill.parent / caminho).is_file(), caminho)
        plugin = json.loads((ROOT / "plugin.json").read_bytes())
        self.assertEqual(plugin["extensions"]["com.openai"]["interface"]["displayName"], "Agente de Monetização")

    def test_guia_de_primeiro_uso(self):
        html = (ROOT / "COMECE-AQUI.html").read_text(encoding="utf-8")
        self.assertIn("O que você vende hoje?", html)
        self.assertIn("exemplos/dossie-simulado.html", html)
        self.assertIn("/monetizacao", html)
        for caminho in re.findall(r'href="([^"]+)"', html):
            if not caminho.startswith(("https://", "#")):
                self.assertTrue((ROOT / caminho).is_file(), caminho)
        self.assertEqual((ROOT / "exemplos/dossie-simulado.html").read_text(
            encoding="utf-8").count("<section id="), 12)

    def test_links_e_exemplo(self):
        guia = "\n".join((ROOT / nome).read_text(encoding="utf-8")
                         for nome in ("README.md", "GUIA-DETALHADO.md"))
        for link in re.findall(r"\]\(([^)]+)\)", guia):
            if not link.startswith(("https://", "#")):
                self.assertTrue((ROOT / link).is_file(), link)
        exemplo = (ROOT / "exemplos/dossie-simulado.md").read_text(encoding="utf-8")
        self.assertIn("SIMULAÇÃO", exemplo)
        self.assertEqual(re.findall(r"^## (\d\d) · ", exemplo, flags=re.M),
                         [f"{num:02d}" for num in range(12)])


if __name__ == "__main__":
    unittest.main()
