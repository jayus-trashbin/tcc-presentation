import queue
import time
from typing import Optional
import numpy as np
import sounddevice as sd

class AudioSource:
    def __init__(self, sample_rate: int = 16000, frame_duration_ms: int = 32):
        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.chunk_size = int(sample_rate * frame_duration_ms / 1000)  # e.g., 16000 * 32 / 1000 = 512
        self.running = False

    def start(self):
        raise NotImplementedError

    def stop(self):
        raise NotImplementedError

    def get_frame(self) -> Optional[np.ndarray]:
        raise NotImplementedError

class MicrophoneSource(AudioSource):
    def __init__(self, sample_rate: int = 16000, frame_duration_ms: int = 32, device_index: Optional[int] = None):
        super().__init__(sample_rate, frame_duration_ms)
        self.device_index = device_index
        self.q = queue.Queue()
        self.stream = None

    def start(self):
        if self.running:
            return
        self.running = True
        
        def callback(indata, frames, time_info, status):
            if status:
                print(f"Audio stream status warning: {status}", flush=True)
            # Flatten to 1D and put in queue
            self.q.put(indata.flatten().copy())

        self.stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype='float32',
            blocksize=self.chunk_size,
            device=self.device_index,
            callback=callback
        )
        self.stream.start()
        print("MicrophoneSource started.")

    def get_frame(self) -> Optional[np.ndarray]:
        if not self.running:
            return None
        try:
            # Non-blocking get or brief wait
            return self.q.get(timeout=0.1)
        except queue.Empty:
            return None

    def stop(self):
        if not self.running:
            return
        self.running = False
        if self.stream:
            self.stream.stop()
            self.stream.close()
        print("MicrophoneSource stopped.")

class FileSource(AudioSource):
    def __init__(self, filepath: str, sample_rate: int = 16000, frame_duration_ms: int = 32):
        super().__init__(sample_rate, frame_duration_ms)
        self.filepath = filepath
        self.audio_data = None
        self.current_idx = 0

    def start(self):
        import soundfile as sf
        data, sr = sf.read(self.filepath, dtype='float32')
        # If stereo, convert to mono
        if len(data.shape) > 1:
            data = data.mean(axis=1)
        
        # Resample if needed (simplistic fallback, assuming input is 16kHz for tests)
        if sr != self.sample_rate:
            raise ValueError(f"File Source requires {self.sample_rate} Hz audio, got {sr} Hz")
        
        self.audio_data = data
        self.current_idx = 0
        self.running = True
        print(f"FileSource loaded '{self.filepath}' with {len(data)} samples.")

    def get_frame(self) -> Optional[np.ndarray]:
        if not self.running or self.audio_data is None:
            return None
        
        if self.current_idx >= len(self.audio_data):
            self.running = False
            return None
        
        end_idx = self.current_idx + self.chunk_size
        frame = self.audio_data[self.current_idx:end_idx]
        
        # Pad with zeros if it's the last frame and smaller than chunk_size
        if len(frame) < self.chunk_size:
            padded = np.zeros(self.chunk_size, dtype=np.float32)
            padded[:len(frame)] = frame
            frame = padded
            self.running = False
            
        self.current_idx = end_idx
        # Simulate real-time playback speed for tests if needed (can be handled by caller)
        return frame

    def stop(self):
        self.running = False
        print("FileSource stopped.")
