import unittest
from unittest.mock import MagicMock
import numpy as np
import tempfile
import os

from src.core.parser import Slide
from src.core.audio import AudioSource
from src.core.pipeline import PresentationPipeline, SentenceBuffer

class TestSentenceBuffer(unittest.TestCase):
    def test_sentence_buffer(self):
        buf = SentenceBuffer()
        # Words without punctuation are buffered
        completed = buf.add_words(["Olá", "esta", "é"])
        self.assertEqual(completed, [])
        
        # Word with punctuation flushes sentence
        completed = buf.add_words(["uma", "frase."])
        self.assertEqual(completed, ["Olá esta é uma frase."])
        
        # Remaining words
        completed = buf.add_words(["Mais", "algumas", "palavras"])
        self.assertEqual(completed, [])
        
        # Flush returns remaining
        final = buf.flush()
        self.assertEqual(final, "Mais algumas palavras")

class DummyAudioSource(AudioSource):
    def __init__(self):
        super().__init__(16000, 32)
        self.frames = [np.zeros(512, dtype=np.float32) for _ in range(20)]
        self.idx = 0

    def start(self):
        self.running = True

    def get_frame(self):
        if self.idx < len(self.frames):
            frame = self.frames[self.idx]
            self.idx += 1
            return frame
        self.running = False
        return None

    def stop(self):
        self.running = False

class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.roteiro_content = """
## Slide 1
- Definição do problema | Gap principal
- !Objetivo geral
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False, encoding='utf-8') as f:
            f.write(self.roteiro_content)
            self.roteiro_path = f.name

    def tearDown(self):
        os.remove(self.roteiro_path)

    def test_pipeline_flow(self):
        audio_source = DummyAudioSource()
        
        # Initialize pipeline but mock the heavy models so tests run fast and offline
        # Mock SemanticMatcher and ASRProcessor
        pipeline = PresentationPipeline(
            roteiro_path=self.roteiro_path,
            audio_source=audio_source,
            asr_model_name="tiny", # use tiny model config but we will mock it anyway
            embed_model_name="intfloat/multilingual-e5-small",
            device="cpu"
        )
        
        # Mock ASR
        pipeline.asr = MagicMock()
        # transcribe_chunk returns: (new_confirmed, unconfirmed)
        pipeline.asr.transcribe_chunk = MagicMock(return_value=(["Definição", "do", "problema."], ""))
        pipeline.asr.force_confirm_all = MagicMock(return_value=[])

        # Mock Matcher
        pipeline.matcher = MagicMock()
        pipeline.matcher.compare_sentence = MagicMock(return_value={
            "Definição do problema": 0.95,
            "Objetivo geral": 0.35
        })

        # Mock VAD iterator to trigger start on frame 2 and end on frame 18
        pipeline.vad_iterator = MagicMock(side_effect=[
            None,
            {"start": 0},  # Frame 2: speech start
        ] + [None]*15 + [
            {"end": 0},    # Frame 18: speech end
            None,
            None
        ])

        # Set up a callback to track states
        states = []
        def callback(state):
            states.append(state)
        pipeline.state_callback = callback

        # Run pipeline loop synchronously for testing
        pipeline.running = True
        pipeline.state_store.start()
        pipeline.audio_source.start()
        
        # Run loop manually (calling the inner run loop steps)
        pipeline._run_loop()

        # Verify ASR was called
        pipeline.asr.transcribe_chunk.assert_called()
        
        # Check that slide 1 topic 'Definição do problema' is covered
        self.assertEqual(pipeline.state_store.coverage[1]["Definição do problema"]["status"], "covered")
        
        # Get final state delta
        delta = pipeline.state_store.get_state_delta()
        self.assertEqual(delta["slide_adherence"], 33.0)  # Covered weight 1.0 out of total weight 3.0 (1.0 + 2.0)

if __name__ == '__main__':
    unittest.main()
