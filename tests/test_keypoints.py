import unittest
from sentence_transformers import SentenceTransformer
from src.core.parser import Slide
from src.core.keypoints import generate_keypoints

class TestKeypoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Load small E5 model on CPU for testing
        cls.model = SentenceTransformer('intfloat/multilingual-e5-small', device='cpu')

    def test_generate_keypoints_clustering(self):
        # Create a slide with scripts in 3 versions
        slide = Slide("Slide 1", 1, page_range=[1, 1])
        slide.facts = ["70%", "CWE-798"]
        slide.scripts = {
            1: "Cerca de setenta por cento dos desenvolvedores utilizam ferramentas de inteligência artificial.",
            2: "Temos setenta por cento das pessoas programando com auxílio de IA.",
            3: "A adoção atinge setenta por cento dos profissionais."
        }

        # Run generator
        generate_keypoints([slide], self.model)

        # Assert topics populated
        self.assertGreater(len(slide.topics), 0)
        
        # Check if setenta por cento / 70% was grouped as a fact (high weight 2.0)
        found_fact = False
        for topic in slide.topics:
            # Check if any variation contains words about 70% or setenta por cento
            has_seventy = any("setenta" in v.lower() or "70%" in v.lower() for v in topic.variations)
            if has_seventy:
                found_fact = True
                self.assertTrue(topic.is_high_weight)
                self.assertEqual(topic.weight, 2.0)
                
        self.assertTrue(found_fact)

if __name__ == '__main__':
    unittest.main()
