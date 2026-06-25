import unittest
import tempfile
import os
from src.core.parser import parse_roteiro, Slide, Topic

class TestParser(unittest.TestCase):
    def test_parse_roteiro_basic(self):
        script_content = """
## Slide 3
- Definição do problema | Qual gap motivou o trabalho | O problema que ninguém resolveu ainda
- Justificativa da relevância
- !Objetivo geral        # "!" marca tópico de peso alto (não pode faltar)

## Slide 4
- Método escolhido | Abordagem metodológica
- Limitações do método
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False, encoding='utf-8') as f:
            f.write(script_content)
            temp_path = f.name

        try:
            slides = parse_roteiro(temp_path)
            self.assertEqual(len(slides), 2)
            
            # Slide 3
            self.assertEqual(slides[0].title, "Slide 3")
            self.assertEqual(slides[0].slide_index, 3)
            self.assertEqual(len(slides[0].topics), 3)
            
            t0 = slides[0].topics[0]
            self.assertEqual(t0.primary, "Definição do problema")
            self.assertEqual(len(t0.variations), 3)
            self.assertEqual(t0.variations[1], "Qual gap motivou o trabalho")
            self.assertEqual(t0.weight, 1.0)
            self.assertFalse(t0.is_high_weight)

            t2 = slides[0].topics[2]
            self.assertEqual(t2.primary, "Objetivo geral")
            self.assertEqual(t2.weight, 2.0)
            self.assertTrue(t2.is_high_weight)

            # Slide 4
            self.assertEqual(slides[1].title, "Slide 4")
            self.assertEqual(slides[1].slide_index, 4)
            self.assertEqual(len(slides[1].topics), 2)
            
            self.assertEqual(slides[1].topics[0].primary, "Método escolhido")
            self.assertEqual(slides[1].topics[1].primary, "Limitações do método")

        finally:
            os.remove(temp_path)

if __name__ == '__main__':
    unittest.main()
