import unittest
import time
from src.core.parser import Slide, Topic
from src.core.state import StateStore

class TestStateStore(unittest.TestCase):
    def setUp(self):
        # Create mock slides
        self.slide1 = Slide("Slide 1: Introdução", 1)
        self.slide1.add_topic("Problema principal | Qual o problema")
        self.slide1.add_topic("!Objetivo geral | O que queremos") # High weight
        
        self.slide2 = Slide("Slide 2: Metodologia", 2)
        self.slide2.add_topic("Abordagem qualitativa")
        self.slide2.add_topic("Coleta de dados")

        self.slides = [self.slide1, self.slide2]
        self.store = StateStore(self.slides)

    def test_initial_state(self):
        self.assertEqual(self.store.current_slide_index, 1)
        self.assertEqual(self.store.status, "IDLE")
        self.assertEqual(self.store.total_time, 0.0)
        self.assertEqual(self.store.slide_timers[1], 0.0)
        self.assertEqual(self.store.slide_timers[2], 0.0)

        # Check coverage initialized
        self.assertIn("Problema principal", self.store.coverage[1])
        self.assertEqual(self.store.coverage[1]["Problema principal"]["status"], "open")
        self.assertEqual(self.store.coverage[1]["Problema principal"]["max_sim"], 0.0)

    def test_timer_ticks(self):
        self.store.start()
        self.assertEqual(self.store.status, "RUNNING")
        
        # Simulate elapsed time by patching or sleeping briefly
        time.sleep(0.1)
        self.store.tick()
        
        self.assertGreater(self.store.total_time, 0.0)
        self.assertGreater(self.store.slide_timers[1], 0.0)
        self.assertEqual(self.store.slide_timers[2], 0.0)
        
        self.store.pause()
        self.assertEqual(self.store.status, "PAUSED")
        
        t1 = self.store.total_time
        time.sleep(0.1)
        self.store.tick()
        # Should not progress when paused
        self.assertEqual(self.store.total_time, t1)

    def test_slide_change(self):
        self.store.start()
        time.sleep(0.1)
        self.store.set_slide(2)
        
        self.assertEqual(self.store.current_slide_index, 2)
        time.sleep(0.1)
        self.store.tick()
        
        self.assertGreater(self.store.slide_timers[1], 0.0)
        self.assertGreater(self.store.slide_timers[2], 0.0)

    def test_coverage_logic(self):
        # τ = 0.62, τ_alta = 0.72
        # Test τ_alta coverage with a single sentence
        self.store.update_topic_similarity(1, "Problema principal", 0.75, "Este é o problema principal do TCC.")
        self.assertEqual(self.store.coverage[1]["Problema principal"]["status"], "covered")
        self.assertEqual(self.store.coverage[1]["Problema principal"]["max_sim"], 0.75)

        # Test τ coverage with two sentences (requires two unique sentences >= 0.62)
        self.store.update_topic_similarity(1, "Objetivo geral", 0.65, "Nosso objetivo é resolver o problema.")
        # Status should still be shallow or open? Wait:
        # max_sim = 0.65. With 1 sentence, status is "shallow" (between 0.62 and 0.67)
        self.assertEqual(self.store.coverage[1]["Objetivo geral"]["status"], "shallow")
        
        # Add another sentence with high sim
        self.store.update_topic_similarity(1, "Objetivo geral", 0.66, "Temos como foco o objetivo geral.")
        self.assertEqual(self.store.coverage[1]["Objetivo geral"]["status"], "covered")

    def test_adherence(self):
        # Initially 0% adherence (no covered topics)
        self.assertEqual(self.store.get_slide_adherence(1), 0.0)

        # Cover "Problema principal" (weight 1.0)
        self.store.update_topic_similarity(1, "Problema principal", 0.8, "sentence 1")
        # Total weight of Slide 1 is 1.0 (Problema) + 2.0 (Objetivo geral) = 3.0.
        # Covered: 1.0. Adherence: 1.0 / 3.0 = ~0.33
        self.assertAlmostEqual(self.store.get_slide_adherence(1), 1.0 / 3.0)

        # Cover "Objetivo geral" (weight 2.0)
        self.store.update_topic_similarity(1, "Objetivo geral", 0.8, "sentence 2")
        self.assertEqual(self.store.get_slide_adherence(1), 1.0)

    def test_report_generation(self):
        self.store.start()
        self.store.add_transcript("Olá, vamos começar falando sobre o problema principal.")
        self.store.update_topic_similarity(1, "Problema principal", 0.75, "vamos começar falando sobre o problema principal")
        self.store.add_deviation("E ontem eu assisti a um jogo de futebol muito bom.", 0.3)
        self.store.add_deviation("A pizza estava ótima.", 0.2)
        
        report = self.store.generate_report_markdown()
        self.assertIn("Relatório de Ensaio", report)
        self.assertIn("Problema principal", report)
        self.assertIn("Desvios de Assunto Detectados", report)

    def test_reset_session(self):
        self.store.start()
        time.sleep(0.1)
        self.store.tick()
        self.store.set_slide(2)
        self.store.update_topic_similarity(1, "Problema principal", 0.8, "sentence 1")
        self.store.add_transcript("Test transcript")
        self.store.add_deviation("Deviation sentence", 0.15)
        
        # Verify values changed
        self.assertGreater(self.store.total_time, 0.0)
        self.assertEqual(self.store.current_slide_index, 2)
        self.assertEqual(self.store.coverage[1]["Problema principal"]["status"], "covered")
        self.assertGreater(len(self.store.transcripts), 0)
        self.assertGreater(len(self.store.deviations), 0)
        
        # Call reset
        self.store.reset()
        
        # Verify all reset back to initial state
        self.assertEqual(self.store.current_slide_index, 1)
        self.assertEqual(self.store.status, "IDLE")
        self.assertEqual(self.store.total_time, 0.0)
        self.assertEqual(self.store.slide_timers[1], 0.0)
        self.assertEqual(self.store.slide_timers[2], 0.0)
        self.assertEqual(self.store.coverage[1]["Problema principal"]["status"], "open")
        self.assertEqual(len(self.store.transcripts), 0)
        self.assertEqual(len(self.store.deviations), 0)

    def test_get_struggled_slides(self):
        # Setup Slide 1 with target 30s
        self.slide1.target_seconds = 30
        
        # Simulate overtime: set slide 1 time to 50s (>30s * 1.20 and diff >= 5)
        self.store.slide_timers[1] = 50.0
        
        # Simulate deviation on slide 1
        self.store.current_slide_index = 1
        self.store.add_deviation("Desvio aleatório", 0.15)
        
        # Get struggled slides
        struggled = self.store.get_struggled_slides()
        self.assertEqual(len(struggled), 1)
        self.assertEqual(struggled[0]["index"], 1)
        self.assertTrue(struggled[0]["score"] > 0)
        self.assertTrue(any("Tempo gasto" in r for r in struggled[0]["reasons"]))
        self.assertTrue(any("Desvios de assunto" in r for r in struggled[0]["reasons"]))
        
        # Simulate low focus: slide 2 (no target), time 100s, topics not covered
        self.store.slide_timers[2] = 100.0
        # Since slide 2 has topics and they remain open, coverage is 0.0% (< 70%) and time > 25s
        struggled_both = self.store.get_struggled_slides()
        self.assertEqual(len(struggled_both), 2)
        # Checked that reasons for low focus are present in slide 2
        slide2_struggle = next(s for s in struggled_both if s["index"] == 2)
        self.assertTrue(any("Permanência longa" in r for r in slide2_struggle["reasons"]))
        self.assertTrue(any("tópicos planejados" in imp for imp in slide2_struggle["improvements"]))

if __name__ == '__main__':
    unittest.main()
