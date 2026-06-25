import unittest
from src.core.normalizer import normalize_text

class TestNormalizer(unittest.TestCase):
    def test_normalize_written_numbers(self):
        self.assertEqual(normalize_text("setenta por cento"), "70%")
        self.assertEqual(normalize_text("noventa e dois por cento"), "92%")
        self.assertEqual(normalize_text("quarenta e três vírgula oitenta e oito por cento"), "43,88%")
        self.assertEqual(normalize_text("trinta e nove a quarenta e um por cento"), "39 a 41%")
        self.assertEqual(normalize_text("quarenta a sessenta por cento"), "40 a 60%")
        self.assertEqual(normalize_text("quatro a nove por cento"), "4 a 9%")
        
    def test_normalize_casing_and_punctuation(self):
        self.assertEqual(normalize_text("CWE-798"), "cwe-798")
        self.assertEqual(normalize_text("  Espaços   Extras  "), "espaços extras")

if __name__ == '__main__':
    unittest.main()
