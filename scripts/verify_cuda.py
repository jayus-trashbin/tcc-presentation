import sys

try:
    from faster_whisper import WhisperModel
    print("faster-whisper is installed.")
    
    # Try initializing a tiny model on GPU
    try:
        model = WhisperModel("tiny", device="cuda", compute_type="float16")
        print("WhisperModel initialized successfully on GPU (CUDA).")
    except Exception as e:
        print(f"WhisperModel GPU initialization failed: {e}")
        print("Attempting CPU initialization...")
        model = WhisperModel("tiny", device="cpu", compute_type="int8")
        print("WhisperModel initialized successfully on CPU.")
except ImportError as e:
    print(f"ImportError: {e}")
