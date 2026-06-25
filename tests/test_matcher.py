import unittest
from src.core.parser import Slide
from src.core.matcher import SemanticMatcher

class TestSemanticMatcher(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # We will use CPU for testing
        cls.matcher = SemanticMatcher(device='cpu')

    def setUp(self):
        # Using the class-level matcher to avoid re-loading model in each test
        self.matcher = self.__class__.matcher
        self.slide = Slide("Slide 1", 1)
        self.slide.add_topic("Problema principal | Dificuldade central do TCC")
        self.slide.add_topic("Metodologia aplicada | Método de pesquisa")

    def test_precompute_and_match(self):
        self.matcher.precompute_slide_embeddings([self.slide])
        
        # Test matching sentence related to topic 1
        res1 = self.matcher.compare_sentence(
            slide_index=1,
            sentence="A nossa pesquisa foca no problema principal do trabalho.",
            uncovered_topic_primaries=["Problema principal", "Metodologia aplicada"]
        )
        
        self.assertIn("Problema principal", res1)
        self.assertIn("Metodologia aplicada", res1)
        
        # Sim to Problema principal should be high (usually > 0.65 with E5)
        self.assertGreater(res1["Problema principal"], res1["Metodologia aplicada"])
        self.assertGreater(res1["Problema principal"], 0.60)
        
        # Test matching sentence related to topic 2
        res2 = self.matcher.compare_sentence(
            slide_index=1,
            sentence="Usamos um método qualitativo para a coleta de dados.",
            uncovered_topic_primaries=["Problema principal", "Metodologia aplicada"]
        )
        self.assertGreater(res2["Metodologia aplicada"], res2["Problema principal"])
        self.assertGreater(res2["Metodologia aplicada"], 0.60)

if __name__ == '__main__':
    # Setup class matcher
    TestSemanticMatcher.matcher = SemanticMatcher(device='cpu')
    unittest.main()
