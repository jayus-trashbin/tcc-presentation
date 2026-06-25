import os
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
import sys
import json
import asyncio
import threading
import base64
import time
import gc
import fitz  # PyMuPDF
import websockets
import tkinter as tk
from tkinter import filedialog
import http.server
import socketserver
import webbrowser
import socket
from typing import Optional

try:
    from zeroconf import ServiceInfo, Zeroconf
    import qrcode
except ImportError:
    print("Por favor, instale as dependências executando pip install -r requirements.txt")
    Zeroconf = None
    qrcode = None

from src.core.audio import MicrophoneSource
from src.core.pipeline import PresentationPipeline
from src.core.config import config
from src.core.pptx_converter import convert_to_pdf

# Suppress noisy websockets handshake errors (spurious HTTP probes from browser)
import logging
logging.getLogger("websockets").setLevel(logging.CRITICAL)

# Global reference to connection list and loops
active_connections = set()
loop = None
pipeline = None
pdf_doc = None
slide_cache = {}  # slide_index -> base64 string

def broadcast_sync(message: dict):
    """Safely broadcasts a sync message to all websocket clients from other threads."""
    if loop and active_connections:
        payload = json.dumps(message)
        asyncio.run_coroutine_threadsafe(
            _broadcast_async(payload),
            loop
        )


def free_port(port: int):
    """Kills any process occupying the given port (Windows-compatible)."""
    import subprocess
    try:
        result = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True, text=True
        )
        for line in result.stdout.splitlines():
            if f":{port}" in line and "LISTENING" in line:
                parts = line.split()
                pid = parts[-1]
                if pid.isdigit():
                    subprocess.run(["taskkill", "/PID", pid, "/F"],
                                   capture_output=True)
                    print(f"Freed port {port} (killed PID {pid}).")
    except Exception as e:
        print(f"Warning: could not free port {port}: {e}")

async def _broadcast_async(payload: str):
    if active_connections:
        # Create a list to avoid mutation errors
        for ws in list(active_connections):
            try:
                await ws.send(payload)
            except Exception as e:
                print(f"Failed to send to client: {e}")
                active_connections.remove(ws)

def handle_pipeline_state_update(state_delta: dict):
    """Callback triggered by the PresentationPipeline on state change."""
    broadcast_sync({
        "type": "state",
        "data": state_delta
    })

def render_pdf_slides(pdf_path: str):
    """Renders all PDF pages to base64 images and streams them to the UI cache."""
    global pdf_doc, slide_cache
    try:
        slide_cache.clear()
        pdf_doc = fitz.open(pdf_path)
        num_pages = len(pdf_doc)
        print(f"Successfully loaded PDF with {num_pages} pages.")
        
        # Send slide images one-by-one to UI
        for i in range(num_pages):
            page = pdf_doc.load_page(i)
            # Render to 150 DPI for high quality slide text readability
            pix = page.get_pixmap(dpi=config.pdf_dpi)
            png_bytes = pix.tobytes("png")
            b64_img = base64.b64encode(png_bytes).decode("utf-8")
            
            # Cache it
            slide_index = i + 1
            slide_cache[slide_index] = b64_img
            
            # Send message to UI
            broadcast_sync({
                "type": "slide_image",
                "slide_index": slide_index,
                "image": b64_img
            })
            
        return num_pages
    except Exception as e:
        print(f"Error rendering PDF: {e}")
        return 0

def get_evolution_data() -> Optional[dict]:
    """Reads historical runs from runs/*.json and computes progress/deltas."""
    runs_dir = "runs"
    if not os.path.exists(runs_dir):
        return None
        
    run_files = [f for f in os.listdir(runs_dir) if f.startswith("run_") and f.endswith(".json")]
    if not run_files:
        return None
        
    run_files.sort()
    
    historical_stats = []
    for f in run_files:
        try:
            with open(os.path.join(runs_dir, f), "r", encoding="utf-8") as file:
                run_data = json.load(file)
                
                # Compute coverage percentage
                cov = run_data.get("coverage", {})
                total_topics = 0
                covered_topics = 0
                shallow_topics = 0
                for slide_idx, topics in cov.items():
                    for topic_name, t_data in topics.items():
                        total_topics += 1
                        if t_data.get("status") == "covered":
                            covered_topics += 1
                        elif t_data.get("status") == "shallow":
                            shallow_topics += 1
                            
                coverage_pct = ((covered_topics + 0.5 * shallow_topics) / total_topics * 100) if total_topics > 0 else 100.0
                
                historical_stats.append({
                    "date": run_data.get("timestamp", f),
                    "total_time": run_data.get("total_time", 0.0),
                    "coverage_pct": coverage_pct,
                    "deviations": len(run_data.get("deviations", []))
                })
        except Exception as e:
            print(f"Error parsing historical run {f}: {e}")
            
    if len(historical_stats) <= 1:
        return None
        
    current_run = historical_stats[-1]
    past_runs = historical_stats[:-1]
    
    avg_past_coverage = sum(r["coverage_pct"] for r in past_runs) / len(past_runs)
    avg_past_time = sum(r["total_time"] for r in past_runs) / len(past_runs)
    avg_past_deviations = sum(r["deviations"] for r in past_runs) / len(past_runs)
    
    return {
        "coverage_delta": round(current_run["coverage_pct"] - avg_past_coverage, 1),
        "time_delta": round(current_run["total_time"] - avg_past_time, 1),
        "deviations_delta": round(current_run["deviations"] - avg_past_deviations, 1),
        "history_count": len(historical_stats)
    }

async def handler(websocket):
    active_connections.add(websocket)
    print("New WebSocket client connected.")
    
    global pipeline, pdf_doc, slide_cache
    
    # Tier S: Session Synchronization (Multi-device)
    # If a project is already loaded, catch this client up immediately.
    if pipeline is not None and pdf_doc is not None:
        try:
            # 1. Notify that project is loaded
            await websocket.send(json.dumps({
                "type": "project_loaded",
                "num_slides": len(pdf_doc)
            }))
            
            # 2. Send all cached slide images
            for slide_index, b64_img in slide_cache.items():
                await websocket.send(json.dumps({
                    "type": "slide_image",
                    "slide_index": slide_index,
                    "image": b64_img
                }))
            
            # 3. Force a state update to sync timers, HUD, and current slide
            pipeline._notify_state()
            print("Session synchronized for new client.")
        except Exception as e:
            print(f"Failed to synchronize new client: {e}")
    else:
        # Send last project config for pre-filling setup view
        last_project_file = "runs/last_project.json"
        if os.path.exists(last_project_file):
            try:
                with open(last_project_file, "r", encoding="utf-8") as f:
                    proj_config = json.load(f)
                await websocket.send(json.dumps({
                    "type": "last_project_config",
                    "pdf_path": proj_config.get("pdf_path"),
                    "roteiro_path": proj_config.get("roteiro_path"),
                    "mode": proj_config.get("mode", "guided"),
                    "version": proj_config.get("version")
                }))
                print("Sent last project config for setup pre-fill.")
            except Exception as e:
                print(f"Error sending last project config: {e}")
            
    try:
        async for message in websocket:
            data = json.loads(message)
            msg_type = data.get("type")
            
            if msg_type == "load_project":
                pdf_path = data.get("pdf_path")
                roteiro_path = data.get("roteiro_path")
                mode = data.get("mode", "guided")
                
                # version can be a string or int, safely parse
                version_raw = data.get("version")
                try:
                    version_id = int(version_raw) if version_raw else None
                except ValueError:
                    version_id = None
                
                print(f"Loading project... PDF/PPTX: {pdf_path}, Roteiro: {roteiro_path}, Mode: {mode}, Version: {version_id}")
                
                # Verifica e converte PPTX/PPT para PDF se necessário
                try:
                    if pdf_path.lower().endswith(('.ppt', '.pptx')):
                        print(f"Convertendo arquivo de apresentação: {pdf_path}")
                        pdf_path = convert_to_pdf(pdf_path)
                except Exception as e:
                    broadcast_sync({
                        "type": "error",
                        "message": f"Falha ao converter PPTX para PDF: {e}"
                    })
                    continue

                # Check file existence
                if not os.path.exists(pdf_path) or not os.path.exists(roteiro_path):
                    broadcast_sync({
                        "type": "error",
                        "message": "Arquivos PDF ou Roteiro não encontrados no caminho especificado."
                    })
                    continue
                
                # Load PDF and send slide images
                num_slides = render_pdf_slides(pdf_path)
                
                # Setup microphone source and pipeline
                audio_source = MicrophoneSource(sample_rate=16000, frame_duration_ms=32)
                
                # Release previous pipeline to avoid VRAM leak (Bug 3)
                if pipeline is not None:
                    try:
                        pipeline.stop()
                        if hasattr(pipeline, 'asr'):
                            if hasattr(pipeline.asr, 'model'):
                                del pipeline.asr.model
                            del pipeline.asr
                        if hasattr(pipeline, 'matcher'):
                            if hasattr(pipeline.matcher, 'model'):
                                del pipeline.matcher.model
                            del pipeline.matcher
                        del pipeline
                        pipeline = None
                        gc.collect()
                        try:
                            import torch
                            torch.cuda.empty_cache()
                        except Exception:
                            pass
                    except Exception as e:
                        print(f"Warning: error releasing previous pipeline: {e}")

                # Load pipeline
                try:
                    pipeline = PresentationPipeline(
                        roteiro_path=roteiro_path,
                        audio_source=audio_source,
                        asr_model_name=config.asr_model,
                        embed_model_name="intfloat/multilingual-e5-small",
                        state_callback=handle_pipeline_state_update,
                        device=config.device,
                        mode=mode,
                        version_id=version_id
                    )
                    
                    # Save configuration for pre-filling (local sync)
                    try:
                        os.makedirs("runs", exist_ok=True)
                        with open("runs/last_project.json", "w", encoding="utf-8") as f:
                            json.dump({
                                "pdf_path": pdf_path,
                                "roteiro_path": roteiro_path,
                                "mode": mode,
                                "version": version_raw
                            }, f, indent=4, ensure_ascii=False)
                        print("Saved project config to runs/last_project.json.")
                    except Exception as e:
                        print(f"Error saving last_project config: {e}")

                    # Notify UI of successful load
                    await websocket.send(json.dumps({
                        "type": "project_loaded",
                        "num_slides": num_slides
                    }))
                    
                    # Send initial state update
                    pipeline._notify_state()
                    
                except Exception as e:
                    print(f"Error loading pipeline: {e}")
                    await websocket.send(json.dumps({
                        "type": "error",
                        "message": f"Erro ao inicializar IA local: {e}"
                    }))
            
            elif msg_type == "get_roteiro_versions":
                roteiro_path = data.get("roteiro_path")
                if roteiro_path and os.path.exists(roteiro_path):
                    try:
                        from src.core.parser import parse_roteiro
                        slides = parse_roteiro(roteiro_path)
                        # Extract unique version ids from scripts dicts
                        versions = set()
                        for s in slides:
                            versions.update(s.scripts.keys())
                        # Remove None if present and sort
                        versions.discard(None)
                        version_list = sorted(list(versions))
                        await websocket.send(json.dumps({
                            "type": "roteiro_versions",
                            "versions": version_list
                        }))
                    except Exception as e:
                        print(f"Error parsing roteiro versions: {e}")
            elif msg_type == "toggle_play":
                if pipeline:
                    if pipeline.state_store.status == "RUNNING":
                        print("Pausing session...")
                        pipeline.pause()
                    else:
                        print("Starting/resuming session...")
                        pipeline.start()
                    pipeline._notify_state()
                    
            elif msg_type == "next_slide":
                if pipeline and pdf_doc:
                    next_idx = pipeline.state_store.current_slide_index + 1
                    if next_idx <= len(pdf_doc):
                        print(f"Changing to slide {next_idx}")
                        pipeline.set_slide(next_idx)
                        
            elif msg_type == "prev_slide":
                if pipeline:
                    prev_idx = pipeline.state_store.current_slide_index - 1
                    if prev_idx >= 1:
                        print(f"Changing to slide {prev_idx}")
                        pipeline.set_slide(prev_idx)
                        
            elif msg_type == "calibrate":
                threshold = data.get("threshold", config.tau)
                if pipeline:
                    print(f"Calibrating global threshold to: {threshold}")
                    # Update centralized config so all modules pick up the new value
                    config.tau = float(threshold)
                    config.tau_alta = config.tau + 0.10
                    # Re-evaluate all topic states for the current slide with new thresholds
                    pipeline.state_store.reevaluate_thresholds()
            elif msg_type == "reset_session":
                if pipeline:
                    print("Resetting active rehearsal session...")
                    pipeline.reset()
                    
            elif msg_type == "request_file_picker":
                target = data.get("target")
                is_pdf = "pdf" in target.lower()
                threading.Thread(target=_open_file_dialog_thread, args=(target, is_pdf), daemon=True).start()
                
            elif msg_type == "get_report":
                if pipeline:
                    print("Concluding session and generating report...")
                    pipeline.stop()
                    
                    # Generate report data
                    state_store = pipeline.state_store
                    
                    # Calculate overall coverage
                    total_topics = 0
                    covered_topics = 0
                    shallow_topics = 0
                    report_slides = []
                    
                    for slide in state_store.slides:
                        s_idx = slide.slide_index
                        slide_topics = []
                        topics_dict = state_store.coverage.get(s_idx, {})
                        
                        for topic in slide.topics:
                            total_topics += 1
                            t_data = topics_dict.get(topic.primary, {"status": "open", "max_sim": 0.0})
                            status = t_data["status"]
                            if status == "covered":
                                covered_topics += 1
                            elif status == "shallow":
                                shallow_topics += 1
                                
                            recommendation = ""
                            if status == "open":
                                recommendation = f"Tente explicar '{topic.primary}'."
                                if topic.is_high_weight:
                                    recommendation = "[IMPORTANTE] " + recommendation
                            elif status == "shallow":
                                recommendation = "Tópico mencionado de forma superficial. Explique-o com mais detalhes."
                                
                            slide_topics.append({
                                "primary": topic.primary,
                                "status": status,
                                "max_sim": t_data["max_sim"],
                                "recommendation": recommendation
                            })
                            
                        report_slides.append({
                            "index": s_idx,
                            "title": slide.title,
                            "time_s": state_store.slide_timers.get(s_idx, 0.0),
                            "adherence": state_store.get_slide_adherence(s_idx) * 100,
                            "topics": slide_topics
                        })
                        
                    coverage_pct = ((covered_topics + 0.5 * shallow_topics) / total_topics * 100) if total_topics > 0 else 100.0
                    
                    # Save run log JSON
                    os.makedirs("runs", exist_ok=True)
                    run_filename = f"runs/run_{time.strftime('%Y%m%d_%H%M%S')}.json"
                    state_store.save_to_json(run_filename)
                    
                    # Export Markdown report
                    md_report = state_store.generate_report_markdown()
                    md_filename = f"runs/report_{time.strftime('%Y%m%d_%H%M%S')}.md"
                    with open(md_filename, "w", encoding="utf-8") as f:
                        f.write(md_report)
                        
                    print(f"Saved JSON run to '{run_filename}' and Markdown report to '{md_filename}'")
                    
                    # Compute evolution trends
                    evolution = get_evolution_data()
                    
                    struggled_slides = state_store.get_struggled_slides()
                    
                    report_data = {
                        "date": time.strftime("%d/%m/%Y às %H:%M"),
                        "total_time": state_store.total_time,
                        "coverage_pct": coverage_pct,
                        "deviations_count": len(state_store.deviations),
                        "slides": report_slides,
                        "evolution": evolution,
                        "struggled_slides": struggled_slides
                    }
                    
                    # Send report to client
                    await websocket.send(json.dumps({
                        "type": "report",
                        "data": report_data
                    }))

    except websockets.exceptions.ConnectionClosedOK:
        print("WebSocket client connection closed normally.")
    except Exception as e:
        print(f"WebSocket handler error: {e}")
    finally:
        active_connections.remove(websocket)
        print("WebSocket client removed.")

async def _process_request(connection, request):
    """Silently reject non-WebSocket HTTP requests (e.g. browser health checks)."""
    # If the request is missing the Upgrade header, it's a plain HTTP probe.
    if "Upgrade" not in request.headers:
        await connection.respond(http.HTTPStatus.METHOD_NOT_ALLOWED, "WebSocket only")
        return None

async def main_ws():
    global loop
    loop = asyncio.get_running_loop()
    async with websockets.serve(handler, "0.0.0.0", 8765,
                                process_request=_process_request,
                                logger=logging.getLogger("websockets.server")):
        print(f"WebSocket server running on ws://0.0.0.0:8765")
        await asyncio.Event().wait()

def run_ws_server():
    asyncio.run(main_ws())

def _open_file_dialog_thread(target_input_id, is_pdf):
    try:
        root = tk.Tk()
        root.attributes("-topmost", True)
        root.withdraw()
        # Permitir tanto PDF quanto PPTX
        file_types = [('Apresentações', '*.pdf *.pptx *.ppt'), ('Todos os arquivos', '*.*')] if is_pdf else [('Markdown Files', '*.md')]
        file_path = filedialog.askopenfilename(filetypes=file_types)
        root.destroy()
        if file_path:
            broadcast_sync({
                "type": "file_picked",
                "target": target_input_id,
                "path": file_path
            })
    except Exception as e:
        print(f"File dialog error: {e}")

def serve_http():
    current_dir = os.path.dirname(os.path.abspath(__file__))
    ui_dir = os.path.join(current_dir, "ui")
    os.chdir(ui_dir)
    
    Handler = http.server.SimpleHTTPRequestHandler
    try:
        with socketserver.TCPServer(("", 8000), Handler) as httpd:
            print("HTTP Server running at http://localhost:8000")
            httpd.serve_forever()
    except Exception as e:
        print(f"HTTP Server error: {e}")

def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def main():
    # Release ports from any stale previous instance
    free_port(8765)
    free_port(8000)
    time.sleep(0.5)  # brief wait for OS to actually release sockets

    # Start WebSocket server in background thread
    ws_thread = threading.Thread(target=run_ws_server, daemon=True)
    ws_thread.start()
    
    # Start HTTP server in background thread
    http_thread = threading.Thread(target=serve_http, daemon=True)
    http_thread.start()
    
    time.sleep(1)
    lan_ip = get_lan_ip()
    zeroconf_instance = None
    
    if Zeroconf:
        try:
            info = ServiceInfo(
                "_http._tcp.local.",
                "Treinador TCC._http._tcp.local.",
                addresses=[socket.inet_aton(lan_ip)],
                port=8000,
                properties={},
                server="tcc.local."
            )
            zeroconf_instance = Zeroconf()
            zeroconf_instance.register_service(info)
        except Exception as e:
            print(f"Aviso: Falha ao iniciar mDNS (zeroconf): {e}")

    print(f"\n========================================================")
    print(f"REDE LOCAL ATIVA - ACESSO SIMPLIFICADO")
    print(f"========================================================")
    print(f"No celular, tablet ou outro computador, acesse:")
    print(f" -> http://tcc.local:8000")
    print(f" -> http://{lan_ip}:8000 (Alternativo)")
    print(f"\nOu apenas escaneie o QR Code abaixo com a camera do celular:\n")
    
    if qrcode:
        try:
            import sys
            sys.stdout.reconfigure(encoding='utf-8')
        except Exception:
            pass
        
        qr = qrcode.QRCode()
        qr.add_data(f"http://{lan_ip}:8000")
        qr.print_ascii()
    else:
        print("[QRCode não disponível - Instale a biblioteca qrcode]")
        
    print(f"========================================================\n")

    print("Abrindo navegador local...")
    webbrowser.open("http://localhost:8000")
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Desligando servidor...")
        if zeroconf_instance:
            zeroconf_instance.unregister_all_services()
            zeroconf_instance.close()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Interrompido pelo usuário.")
    except Exception as e:
        print(f"Erro fatal: {e}")
        sys.exit(1)
