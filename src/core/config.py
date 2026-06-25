from dataclasses import dataclass


@dataclass
class AppConfig:
    tau: float = 0.62
    tau_alta: float = 0.72
    tau_low: float = 0.40
    min_dwell_s: float = 8.0
    notify_hz: int = 12
    max_audio_buffer_s: int = 20
    device: str = "cuda"
    asr_model: str = "large-v3-turbo"
    pdf_dpi: int = 300
    ws_port: int = 8765


config = AppConfig()
