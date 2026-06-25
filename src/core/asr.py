import numpy as np
from faster_whisper import WhisperModel
from typing import List, Tuple, Optional, Callable

class ASRProcessor:
    def __init__(self, model_name: str = "large-v3-turbo", device: str = "cuda", compute_type: str = "float16"):
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        print(f"Loading Whisper model '{model_name}' on {device} ({compute_type})...", flush=True)
        # Check if cuda is available, fallback to cpu if requested cuda fails
        try:
            self.model = WhisperModel(model_name, device=device, compute_type=compute_type)
        except Exception as e:
            print(f"Failed to load Whisper on {device}: {e}. Falling back to CPU.", flush=True)
            self.model = WhisperModel(model_name, device="cpu", compute_type="int8")
        print("Whisper model loaded successfully.", flush=True)
        
        # LocalAgreement-2 state
        self.last_words: List[str] = []
        self.confirmed_words: List[str] = []
        self.unconfirmed_text: str = ""

    def reset_stream_state(self):
        """Resets the streaming state for a new speech segment."""
        self.last_words = []
        self.confirmed_words = []
        self.unconfirmed_text = ""

    def transcribe_chunk(self, audio_data: np.ndarray) -> Tuple[List[str], str]:
        """
        Transcribes the current accumulated audio buffer.
        Applies LocalAgreement-2 to confirm stable prefix.
        Returns:
            Tuple[List[str], str]: (new_confirmed_words, current_unconfirmed_preview)
        """
        # Run inference
        # We specify language="pt" since this is for pt-BR TCC presentations!
        segments, info = self.model.transcribe(
            audio_data,
            beam_size=3,
            language="pt",
            condition_on_previous_text=False
        )
        
        # Gather all text from segments
        current_text = " ".join([segment.text for segment in segments]).strip()
        current_words = current_text.split()

        # Compare with last run's words to find stable prefix (LocalAgreement-2)
        # If this is the first run in the segment, nothing is confirmed yet.
        new_confirmed = []
        
        if self.last_words:
            # Find common prefix of words
            common_prefix = []
            for w1, w2 in zip(self.last_words, current_words):
                # Clean punctuation for matching, but keep original for text
                clean_w1 = "".join(c for c in w1 if c.isalnum()).lower()
                clean_w2 = "".join(c for c in w2 if c.isalnum()).lower()
                if clean_w1 == clean_w2 and clean_w1 != "":
                    common_prefix.append(w2)
                else:
                    break
            
            # LocalAgreement-2 rule: prefix must contain at least 2 words (or be the end of speech)
            # Let's say we require at least 2 words to confirm.
            if len(common_prefix) >= 2:
                # How many of these common prefix words are new (not already confirmed)?
                already_confirmed_len = len(self.confirmed_words)
                if len(common_prefix) > already_confirmed_len:
                    new_confirmed = common_prefix[already_confirmed_len:]
                    self.confirmed_words.extend(new_confirmed)
        
        # Update last run's words for next comparison
        self.last_words = current_words
        
        # The remaining words in current_words that are not confirmed form the unconfirmed preview
        confirmed_len = len(self.confirmed_words)
        self.unconfirmed_text = " ".join(current_words[confirmed_len:])
        
        return new_confirmed, self.unconfirmed_text

    def force_confirm_all(self) -> List[str]:
        """
        Forces all remaining unconfirmed text from the last run to be confirmed.
        Typically called when voice activity detection signals the end of speech.
        """
        confirmed_len = len(self.confirmed_words)
        remaining_words = self.last_words[confirmed_len:]
        if remaining_words:
            self.confirmed_words.extend(remaining_words)
            self.unconfirmed_text = ""
            return remaining_words
        return []
