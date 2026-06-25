import threading
import time
import numpy as np
from typing import List, Dict, Any, Optional, Callable
from silero_vad import load_silero_vad, VADIterator

from src.core.parser import parse_roteiro, Slide
from src.core.state import StateStore
from src.core.matcher import SemanticMatcher
from src.core.asr import ASRProcessor
from src.core.audio import AudioSource
from src.core.config import config

# Bug 7 constants: flush sentence after this many words or this many seconds without punctuation
_SENTENCE_MAX_WORDS = 18
_SENTENCE_MAX_S = 9.0


class SentenceBuffer:
    def __init__(self):
        self.words: List[str] = []
        self._last_flush_time: float = time.time()

    def add_words(self, new_words: List[str]) -> List[str]:
        completed_sentences = []
        for word in new_words:
            self.words.append(word)
            # Flush on sentence-terminating punctuation
            if word and word[-1] in ('.', '?', '!'):
                completed_sentences.append(" ".join(self.words))
                self.words = []
                self._last_flush_time = time.time()
            # Bug 7: fallback flush on word count threshold
            elif len(self.words) >= _SENTENCE_MAX_WORDS:
                completed_sentences.append(" ".join(self.words))
                self.words = []
                self._last_flush_time = time.time()
        return completed_sentences

    def flush_if_stale(self) -> Optional[str]:
        """Bug 7: flush if enough time has passed without punctuation."""
        if self.words and (time.time() - self._last_flush_time) >= _SENTENCE_MAX_S:
            sentence = " ".join(self.words)
            self.words = []
            self._last_flush_time = time.time()
            return sentence
        return None

    def flush(self) -> Optional[str]:
        if self.words:
            sentence = " ".join(self.words)
            self.words = []
            self._last_flush_time = time.time()
            return sentence
        return None

class PresentationPipeline:
    def __init__(
        self,
        roteiro_path: str,
        audio_source: AudioSource,
        asr_model_name: str = "large-v3-turbo",
        embed_model_name: str = "intfloat/multilingual-e5-small",
        state_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        device: str = "cuda",
        mode: str = "guided",
        version_id: Optional[int] = None
    ):
        self.roteiro_path = roteiro_path
        self.audio_source = audio_source
        self.state_callback = state_callback
        self.mode = mode
        self.version_id = version_id
        
        # Load roteiro and init StateStore
        self.slides = parse_roteiro(roteiro_path)
        if not self.slides:
            raise ValueError(f"No slides found in script '{roteiro_path}'")

        # Initialize Semantic Matcher (keep on CPU or GPU based on config)
        self.matcher = SemanticMatcher(model_name=embed_model_name, device="cpu") # Keep E5 on CPU for low VRAM usage

        # Run offline keypoint extraction using the matcher's model
        from src.core.keypoints import generate_keypoints
        generate_keypoints(self.slides, self.matcher.model)

        self.state_store = StateStore(self.slides, mode=self.mode, version_id=self.version_id)
        self.matcher.precompute_slide_embeddings(self.slides)

        # Initialize ASR on GPU (or auto device fallback)
        self.asr = ASRProcessor(model_name=asr_model_name, device=device, compute_type="float16")

        # Load Silero VAD (ONNX is safe for unicode paths on Windows)
        print("Loading Silero VAD (ONNX)...", flush=True)
        vad_model = load_silero_vad(onnx=True)
        self.vad_iterator = VADIterator(
            vad_model,
            threshold=0.5,
            sampling_rate=16000,
            min_silence_duration_ms=250, # Wait 250ms silence before segmenting
            speech_pad_ms=30
        )
        print("VAD loaded successfully.", flush=True)

        self.sentence_buffer = SentenceBuffer()

        # Threading state
        self.thread: Optional[threading.Thread] = None
        self.running = False

        # Audio accumulator
        self.active_audio: List[np.ndarray] = []
        self.is_speaking = False
        self.last_asr_time = 0.0
        self.asr_interval_s = 0.8  # Run ASR every 0.8s during speech

        # Bug 10: track how many samples have been confirmed so we can trim the buffer
        self._confirmed_sample_offset: int = 0

        # Bug 8: throttle _notify_state to config.notify_hz
        self._last_notify_time: float = 0.0

    def start(self):
        if self.running:
            return
        self.running = True
        self.state_store.start()
        # Bug 9: catch mic errors and surface them via state callback
        try:
            self.audio_source.start()
        except Exception as e:
            self.running = False
            self.state_store.stop()
            print(f"Microphone error: {e}", flush=True)
            if self.state_callback:
                self.state_callback({
                    "type": "error",
                    "message": "Microfone não encontrado. Verifique as permissões e tente novamente."
                })
            return
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        print("PresentationPipeline pipeline thread started.", flush=True)

    def stop(self):
        if not self.running:
            return
        self.running = False
        self.state_store.stop()
        self.audio_source.stop()
        if self.thread:
            self.thread.join(timeout=2.0)
        print("PresentationPipeline pipeline thread stopped.", flush=True)

    def reset(self):
        """Resets the entire pipeline, state store, and ASR buffer to original state."""
        self.stop()
        self.state_store.reset()
        
        # Reset sentence buffer and ASR stream state
        self.sentence_buffer = SentenceBuffer()
        self.active_audio = []
        self.is_speaking = False
        self.last_asr_time = 0.0
        self._confirmed_sample_offset = 0
        self.asr.reset_stream_state()
        
        # Notify UI immediately
        self._notify_state(force=True)
        print("PresentationPipeline reset successfully.", flush=True)

    def set_slide(self, slide_index: int):
        self.state_store.set_slide(slide_index)
        self._notify_state()

    def _notify_state(self, force: bool = False):
        """Bug 8: throttle WebSocket notifications to config.notify_hz."""
        now = time.time()
        if force or (now - self._last_notify_time) >= (1.0 / config.notify_hz):
            self._last_notify_time = now
            if self.state_callback:
                self.state_callback(self.state_store.get_state_delta())

    def _process_confirmed_words(self, new_words: List[str]):
        """Helper to process newly confirmed ASR words, form sentences and match them."""
        completed_sentences = self.sentence_buffer.add_words(new_words)
        for sentence in completed_sentences:
            words = sentence.split()
            duration_s = len(words) / 2.5
            self._match_sentence(sentence, sentence_duration_s=duration_s)

    def _match_sentence(self, sentence: str, sentence_duration_s: float = 0.0):
        """Matches a completed sentence against slide topics and checks for deviation."""
        # Log transcript
        self.state_store.add_transcript(sentence)
        print(f"ASR CONFIRMED: {sentence}", flush=True)

        block = self.state_store.get_slide_block_for_page(self.state_store.current_slide_index)
        slide_idx = block.slide_index if block else self.state_store.current_slide_index
        topics_status = self.state_store.coverage.get(slide_idx, {})

        # Bug 4+5: separate coverage matching from deviation detection.
        # Coverage: only update uncovered topics.
        uncovered_primaries = [
            topic_name for topic_name, info in topics_status.items()
            if info["status"] != "covered"
        ]
        if uncovered_primaries:
            coverage_sims = self.matcher.compare_sentence(
                slide_index=slide_idx,
                sentence=sentence,
                uncovered_topic_primaries=uncovered_primaries
            )
            for topic_name, sim in coverage_sims.items():
                self.state_store.update_topic_similarity(
                    slide_index=slide_idx,
                    topic_primary=topic_name,
                    sim=sim,
                    sentence=sentence,
                    sentence_duration_s=sentence_duration_s
                )

        # Check deviation against current slide AND adjacent slides (slide_idx - 1, slide_idx + 1)
        max_sim_all = 0.0
        best_topic = None
        
        target_slide_indices = [slide_idx]
        all_slide_indices = [s.slide_index for s in self.slides]
        current_pos = all_slide_indices.index(slide_idx) if slide_idx in all_slide_indices else -1
        if current_pos != -1:
            if current_pos > 0:
                target_slide_indices.append(all_slide_indices[current_pos - 1])
            if current_pos < len(all_slide_indices) - 1:
                target_slide_indices.append(all_slide_indices[current_pos + 1])
                
        for target_idx in target_slide_indices:
            if target_idx in self.state_store.coverage:
                topics_on_target = list(self.state_store.coverage[target_idx].keys())
                if topics_on_target:
                    sims_target = self.matcher.compare_sentence(
                        slide_index=target_idx,
                        sentence=sentence,
                        uncovered_topic_primaries=topics_on_target
                    )
                    if sims_target:
                        max_sim_target = max(sims_target.values())
                        if max_sim_target > max_sim_all:
                            max_sim_all = max_sim_target
                            best_topic = max(sims_target, key=sims_target.get)
                            
        print(f"  Similarity Match -> Best: '{best_topic}' = {max_sim_all:.2f}", flush=True)

        # Bug 4+5: flag deviation only when speech matches NO topic at all
        if max_sim_all < config.tau_low:
            print(f"  [WARNING] DEVIATION DETECTED ({max_sim_all:.2f})", flush=True)
            self.state_store.add_deviation(sentence, max_sim_all)

    def _run_loop(self):
        self.last_asr_time = time.time()
        
        # We run at approximately 32ms intervals, matching the frame duration
        while self.running:
            frame = self.audio_source.get_frame()
            if frame is None:
                # If using FileSource, it will stop when file is fully read
                if not self.audio_source.running:
                    print("Audio source finished feeding frames. Stopping pipeline...", flush=True)
                    # Flush remaining unconfirmed text from ASR
                    self._flush_asr()
                    self.running = False
                    self.state_store.stop()
                    self._notify_state()
                    break
                time.sleep(0.005)
                continue

            # Check voice activity using Silero VAD Iterator
            # Input needs to be a 1D float32 numpy array or PyTorch tensor of length 512
            # VADIterator accepts numpy array directly
            try:
                speech_dict = self.vad_iterator(frame)
            except Exception as e:
                print(f"VAD processing error: {e}", flush=True)
                speech_dict = None

            if speech_dict:
                if 'start' in speech_dict:
                    print("\n[VAD] Speech started.", flush=True)
                    self.is_speaking = True
                    self.active_audio = []
                    self._confirmed_sample_offset = 0  # Bug 10: reset on new speech segment
                    self.asr.reset_stream_state()
                
                if 'end' in speech_dict:
                    print("\n[VAD] Speech ended. Flushing remaining ASR...", flush=True)
                    self.is_speaking = False
                    self._flush_asr()

            # If speaking, accumulate audio frame
            if self.is_speaking:
                self.active_audio.append(frame)
                
                # Periodically run ASR on the accumulated buffer
                now = time.time()
                if now - self.last_asr_time >= self.asr_interval_s:
                    self.last_asr_time = now
                    self._run_asr_step()

            # Bug 7: flush sentence buffer if it's been stale too long
            stale = self.sentence_buffer.flush_if_stale()
            if stale:
                duration_s = len(stale.split()) / 2.5
                self._match_sentence(stale, sentence_duration_s=duration_s)

            # Periodically tick StateStore to update elapsed times
            self.state_store.tick()
            # Bug 8: throttled notify — no flood at 1000 Hz
            self._notify_state()

            # Brief sleep to avoid high CPU spin
            time.sleep(0.001)

    def _run_asr_step(self):
        if not self.active_audio:
            return

        # Bug 10: build sliding window — keep only unconfirmed tail, max config.max_audio_buffer_s seconds
        full_buffer = np.concatenate(self.active_audio)
        max_samples = config.max_audio_buffer_s * self.audio_source.sample_rate
        # Trim from the confirmed offset, then cap at max window
        tail = full_buffer[self._confirmed_sample_offset:]
        if len(tail) > max_samples:
            tail = tail[-max_samples:]

        try:
            new_confirmed, unconfirmed = self.asr.transcribe_chunk(tail)
            if new_confirmed:
                # Advance confirmed offset by the number of newly confirmed samples.
                # Approximate: confirmed words are proportional to buffer length.
                confirmed_ratio = len(self.asr.confirmed_words) / max(len(self.asr.last_words), 1)
                self._confirmed_sample_offset = min(
                    int(len(full_buffer) * confirmed_ratio),
                    len(full_buffer)
                )
                self._process_confirmed_words(new_confirmed)
        except Exception as e:
            print(f"ASR transcription error: {e}", flush=True)

    def _flush_asr(self):
        if not self.active_audio:
            return
        
        audio_buffer = np.concatenate(self.active_audio)
        try:
            # Transcribe one last time to capture latest speech
            new_confirmed, unconfirmed = self.asr.transcribe_chunk(audio_buffer)
            if new_confirmed:
                self._process_confirmed_words(new_confirmed)
            # Force confirm all remaining unconfirmed text from the segment
            remaining_words = self.asr.force_confirm_all()
            if remaining_words:
                self._process_confirmed_words(remaining_words)
            
            # Flush final sentence from buffer
            final_sentence = self.sentence_buffer.flush()
            if final_sentence:
                duration_s = len(final_sentence.split()) / 2.5
                self._match_sentence(final_sentence, sentence_duration_s=duration_s)
        except Exception as e:
            print(f"ASR flush error: {e}", flush=True)

        self.active_audio = []
        self.asr.reset_stream_state()
