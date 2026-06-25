import time
import json
from typing import List, Dict, Any, Optional
from src.core.parser import Slide, Topic
from src.core.config import config

class StateStore:
    def __init__(self, slides: List[Slide], mode: str = "guided", version_id: Optional[int] = None):
        self.slides = slides
        self.mode = mode
        self.version_id = version_id
        self.current_slide_index: int = slides[0].slide_index if slides else 1
        
        # Coverage status structure:
        # { slide_index: { topic_primary_text: { 'status': 'open'|'covered'|'shallow', 'max_sim': 0.0, 'sentences': [], 'timestamp': None, 'duration_spoken': 0.0 } } }
        self.coverage: Dict[int, Dict[str, Dict[str, Any]]] = {}
        for slide in slides:
            self.coverage[slide.slide_index] = {}
            for topic in slide.topics:
                self.coverage[slide.slide_index][topic.primary] = {
                    "status": "open",
                    "max_sim": 0.0,
                    "sentences": [],
                    "timestamp": None,
                    "duration_spoken": 0.0
                }

        # Timers state
        # { slide_index: elapsed_seconds }
        self.slide_timers: Dict[int, float] = {slide.slide_index: 0.0 for slide in slides}
        self.total_time: float = 0.0
        self.status: str = "IDLE"  # IDLE, RUNNING, PAUSED, FINISHED
        self.last_tick_time: Optional[float] = None
        
        # Transcripts buffer
        self.transcripts: List[Dict[str, Any]] = []

        # Deviations buffer
        self.deviations: List[Dict[str, Any]] = []
        
        # Timing start times
        self.session_start_time: Optional[float] = None

    def reset(self):
        """Resets the entire state store back to its initial state."""
        self.current_slide_index = self.slides[0].slide_index if self.slides else 1
        self.coverage = {}
        for slide in self.slides:
            self.coverage[slide.slide_index] = {}
            for topic in slide.topics:
                self.coverage[slide.slide_index][topic.primary] = {
                    "status": "open",
                    "max_sim": 0.0,
                    "sentences": [],
                    "timestamp": None,
                    "duration_spoken": 0.0
                }
        self.slide_timers = {slide.slide_index: 0.0 for slide in self.slides}
        self.total_time = 0.0
        self.status = "IDLE"
        self.last_tick_time = None
        self.transcripts = []
        self.deviations = []
        self.session_start_time = None

    def get_slide_block_for_page(self, page_index: int) -> Optional[Slide]:
        """Finds the slide block whose page range contains the given page index (1-indexed)."""
        for slide in self.slides:
            if hasattr(slide, 'page_range') and slide.page_range:
                if slide.page_range[0] <= page_index <= slide.page_range[1]:
                    return slide
        # Fallback to direct slide_index match
        for slide in self.slides:
            if slide.slide_index == page_index:
                return slide
        return None

    def start(self):
        if self.status in ("IDLE", "PAUSED"):
            self.status = "RUNNING"
            self.last_tick_time = time.time()
            if self.session_start_time is None:
                self.session_start_time = time.time()

    def pause(self):
        if self.status == "RUNNING":
            self._update_timers()
            self.status = "PAUSED"
            self.last_tick_time = None

    def stop(self):
        if self.status == "RUNNING":
            self._update_timers()
        self.status = "FINISHED"
        self.last_tick_time = None

    def tick(self):
        """Updates elapsed times based on system clock."""
        if self.status == "RUNNING":
            self._update_timers()

    def _update_timers(self):
        now = time.time()
        if self.last_tick_time is not None:
            dt = now - self.last_tick_time
            block = self.get_slide_block_for_page(self.current_slide_index)
            block_idx = block.slide_index if block else self.current_slide_index
            if block_idx in self.slide_timers:
                self.slide_timers[block_idx] += dt
            else:
                self.slide_timers[block_idx] = dt
            self.total_time += dt
            
        self.last_tick_time = now

    def set_slide(self, slide_index: int):
        self._update_timers()
        block = self.get_slide_block_for_page(slide_index)
        if block:
            self.current_slide_index = slide_index
            if self.status == "RUNNING":
                self.last_tick_time = time.time()

    def add_transcript(self, text: str):
        """Adds a confirmed sentence to transcript log."""
        self._update_timers()
        elapsed = self.total_time
        self.transcripts.append({
            "timestamp": elapsed,
            "slide_index": self.current_slide_index,
            "text": text
        })

    def update_topic_similarity(self, slide_index: int, topic_primary: str, sim: float, sentence: str, sentence_duration_s: float = 0.0):
        """Updates similarity for a topic and transition states based on thresholds."""
        if slide_index not in self.coverage or topic_primary not in self.coverage[slide_index]:
            return

        state = self.coverage[slide_index][topic_primary]
        if sim > state["max_sim"]:
            state["max_sim"] = sim

        if sentence not in state["sentences"]:
            state["sentences"].append(sentence)

        # Accumulate duration_spoken for this topic
        if sentence_duration_s > 0.0:
            state["duration_spoken"] = state.get("duration_spoken", 0.0) + sentence_duration_s

        self._apply_threshold_rules(state)

    def _apply_threshold_rules(self, state: Dict[str, Any]):
        """Applies tau/tau_alta threshold rules to a single topic state dict (in-place)."""
        tau = config.tau
        tau_alta = config.tau_alta

        num_sentences = len(state["sentences"])
        max_sim = state["max_sim"]
        duration_spoken = state.get("duration_spoken", 0.0)

        # covered: sim >= tau_alta in one sentence OR sim >= tau in two+ sentences
        is_covered = (max_sim >= tau_alta) or (max_sim >= tau and num_sentences >= 2)
        # shallow: reached tau threshold but not fully covered, or spoken < min_dwell_s
        is_shallow = not is_covered and (
            (max_sim >= tau and max_sim < tau_alta)
            or (max_sim >= tau and duration_spoken < config.min_dwell_s)
        )

        if is_covered:
            if state["status"] != "covered":
                state["status"] = "covered"
                state["timestamp"] = self.total_time
        elif is_shallow:
            if state["status"] == "open":
                state["status"] = "shallow"
                state["timestamp"] = self.total_time

    def reevaluate_thresholds(self):
        """Re-applies threshold rules to all topic states after a calibration change."""
        block = self.get_slide_block_for_page(self.current_slide_index)
        slide_idx = block.slide_index if block else self.current_slide_index
        if slide_idx not in self.coverage:
            return
        for topic_primary, state in self.coverage[slide_idx].items():
            self._apply_threshold_rules(state)

    def add_deviation(self, text: str, max_sim: float):
        """Logs a deviation segment."""
        self._update_timers()
        self.deviations.append({
            "timestamp": self.total_time,
            "text": text,
            "max_sim": max_sim,
            "slide_index": self.current_slide_index
        })

    def get_slide_adherence(self, slide_index: int) -> float:
        """
        Adherence = sum of weights of covered topics / total weight of topics in the slide.
        Returns a float between 0.0 and 1.0. If slide has no topics, returns 1.0.
        """
        if slide_index not in self.coverage:
            return 1.0
        
        topics_dict = self.coverage[slide_index]
        slide_obj = next((s for s in self.slides if s.slide_index == slide_index), None)
        if not slide_obj or not slide_obj.topics:
            return 1.0

        total_weight = 0.0
        covered_weight = 0.0

        for topic in slide_obj.topics:
            total_weight += topic.weight
            status = topics_dict[topic.primary]["status"]
            if status == "covered":
                covered_weight += topic.weight
            elif status == "shallow":
                covered_weight += topic.weight * 0.5

        return covered_weight / total_weight if total_weight > 0 else 1.0

    def get_adherence_color(self, score: float) -> str:
        """Returns green, yellow, or red based on adherence score."""
        if score >= 0.8:
            return "green"
        elif score >= 0.5:
            return "yellow"
        else:
            return "red"

    def get_state_delta(self) -> Dict[str, Any]:
        """Returns the current state representation to be serialized to UI."""
        self._update_timers()
        block = self.get_slide_block_for_page(self.current_slide_index)
        block_idx = block.slide_index if block else self.current_slide_index
        
        # Calculate adherence for current slide
        current_adherence = self.get_slide_adherence(block_idx)
        color = self.get_adherence_color(current_adherence)

        # Get list of topics for current slide with status
        slide_topics = []
        if block:
            for t in block.topics:
                cov_info = self.coverage[block_idx][t.primary]
                slide_topics.append({
                    "primary": t.primary,
                    "is_high_weight": t.is_high_weight,
                    "status": cov_info["status"],
                    "max_sim": cov_info["max_sim"]
                })

        return {
            "status": self.status,
            "mode": self.mode,
            "current_slide_index": self.current_slide_index,
            "total_time": round(self.total_time, 1),
            "slide_time": round(self.slide_timers.get(block_idx, 0.0), 1),
            "target_seconds": block.target_seconds if block else 0,
            "slide_adherence": round(current_adherence * 100, 0),
            "slide_adherence_color": color,
            "topics": slide_topics,
            "recent_transcript": self.transcripts[-1]["text"] if self.transcripts else "",
            "has_deviation": len(self.deviations) > 0 and (self.total_time - self.deviations[-1]["timestamp"] < 5.0),
            "script_text": block.scripts.get(self.version_id, "") if block and self.mode == "guided" else ""
        }

    def generate_report_markdown(self) -> str:
        """Generates the Markdown report at the end of the session."""
        report = []
        report.append("# Relatório de Ensaio — Treinador de TCC\n")
        report.append(f"**Duração Total:** {round(self.total_time / 60, 1)} min ({round(self.total_time, 1)} s)\n")
        
        # Calculate global coverage
        total_topics = 0
        covered_topics = 0
        shallow_topics = 0
        for slide_index, topics in self.coverage.items():
            for topic_name, data in topics.items():
                total_topics += 1
                if data["status"] == "covered":
                    covered_topics += 1
                elif data["status"] == "shallow":
                    shallow_topics += 1

        coverage_pct = ((covered_topics + 0.5 * shallow_topics) / total_topics * 100) if total_topics > 0 else 100.0
        report.append(f"**Aderência Geral:** {round(coverage_pct, 1)}%\n")
        report.append(f"**Tópicos Totais:** {total_topics} | **Cobertos:** {covered_topics} | **Superficiais:** {shallow_topics}\n")
        report.append("\n---\n")

        struggled_slides = self.get_struggled_slides()
        if struggled_slides:
            report.append("## Slides Recomendados para Revisão e Melhoria\n")
            for s in struggled_slides:
                report.append(f"### Slide {s['index']}: {s['title']}")
                for reason in s["reasons"]:
                    report.append(f"- **Dificuldade:** {reason}")
                for imp in s["improvements"]:
                    report.append(f"  * *Sugestão:* {imp}")
                report.append("")
            report.append("\n---\n")

        report.append("## Detalhamento por Slide\n")
        for slide in self.slides:
            slide_time = self.slide_timers.get(slide.slide_index, 0.0)
            slide_adherence = self.get_slide_adherence(slide.slide_index)
            color = self.get_adherence_color(slide_adherence).upper()
            report.append(f"### Slide {slide.slide_index}: {slide.title}")
            report.append(f"- **Tempo gasto:** {round(slide_time, 1)} s (Alvo: {slide.target_seconds} s)")
            report.append(f"- **Aderência do slide:** {round(slide_adherence * 100, 0)}% ({color})")
            report.append("- **Tópicos:**")
            
            topics_dict = self.coverage[slide.slide_index]
            for topic in slide.topics:
                data = topics_dict[topic.primary]
                status_symbol = "Coberto" if data["status"] == "covered" else ("Superficial" if data["status"] == "shallow" else "Não abordado")
                marker = "!" if topic.is_high_weight else ""
                report.append(f"  - {status_symbol} {marker}{topic.primary} (Sim. Máx: {round(data['max_sim'], 2)})")
                
                if data["status"] == "open":
                    urgency = "IMPORTANTE: " if topic.is_high_weight else ""
                    report.append(f"    * *Recomendação:* {urgency}Você não mencionou este tópico. Tente explicar '{topic.primary}'.")
                elif data["status"] == "shallow":
                    report.append(f"    * *Recomendação:* Você abordou este tópico superficialmente (Sim: {round(data['max_sim'], 2)}). Dedique um pouco mais de explicação.")
            report.append("")

        if self.deviations:
            report.append("\n---\n")
            report.append("## Desvios de Assunto Detectados\n")
            for dev in self.deviations:
                report.append(f"- **[{round(dev['timestamp'], 1)} s]** *\"{dev['text']}\"* (Similaridade máx: {round(dev['max_sim'], 2)})")
                report.append("  * *Recomendação:* Evite divagar sobre assuntos distantes do roteiro planejado para o slide.")
                
        return "\n".join(report)

    def get_struggled_slides(self) -> List[Dict[str, Any]]:
        """
        Identifica os slides onde o usuário mais se enrolou com base em:
        - Tempo estendido (Overtime)
        - Baixo progresso de tópicos apesar de muito tempo (Low Focus)
        - Desvios de assunto detectados
        Retorna a lista ordenada por pontuação de dificuldade decrescente (máximo 3).
        """
        struggled = []
        for slide in self.slides:
            s_idx = slide.slide_index
            time_s = self.slide_timers.get(s_idx, 0.0)
            target_s = slide.target_seconds
            
            # Calculate coverage ratio
            topics_dict = self.coverage.get(s_idx, {})
            total_topics = len(slide.topics)
            covered_topics = 0
            shallow_topics = 0
            open_topics = []
            
            for topic in slide.topics:
                status = topics_dict.get(topic.primary, {}).get("status", "open")
                if status == "covered":
                    covered_topics += 1
                elif status == "shallow":
                    shallow_topics += 1
                    open_topics.append(topic.primary)
                else:
                    open_topics.append(topic.primary)
            
            coverage_score = ((covered_topics + 0.5 * shallow_topics) / total_topics) if total_topics > 0 else 1.0
            
            # Calculate deviations on this slide
            slide_deviations = [d for d in self.deviations if d.get("slide_index") == s_idx]
            deviations_count = len(slide_deviations)
            
            score = 0.0
            reasons = []
            improvements = []
            
            # 1. Overtime criteria
            if target_s > 0:
                if time_s > target_s * 1.20 and (time_s - target_s) >= 5.0:
                    percent_over = ((time_s - target_s) / target_s) * 100
                    reasons.append(f"Tempo gasto ({round(time_s, 1)}s) superou o planejado (~{target_s}s) em {round(percent_over, 0)}%.")
                    score += ((time_s - target_s) / target_s) * 10.0
                    improvements.append("Seja mais direto ao introduzir o slide. Tente focar estritamente nos tópicos do roteiro.")
                    improvements.append("Pratique transições mais dinâmicas para o próximo slide assim que concluir as ideias essenciais.")
            else:
                if time_s > 90.0:
                    reasons.append(f"Tempo de permanência muito longo no slide ({round(time_s, 1)}s) sem tempo limite definido.")
                    score += ((time_s - 90.0) / 90.0) * 10.0
                    improvements.append("Defina um tempo limite aproximado para este slide e tente cumpri-lo.")
                    
            # 2. Low Focus criteria
            if time_s > 25.0 and coverage_score < 0.70 and total_topics > 0:
                reasons.append(f"Permanência longa ({round(time_s, 1)}s) com baixa cobertura de tópicos ({round(coverage_score * 100, 0)}%).")
                score += (1.0 - coverage_score) * 15.0
                
                # Bullet of missing topics to mention
                missing_str = ", ".join(open_topics[:3])
                improvements.append(f"Certifique-se de abordar e aprofundar os tópicos planejados, como: {missing_str}.")
                improvements.append("Articule de forma mais clara os termos-chave do roteiro para facilitar a correspondência semântica.")

            # 3. Deviations criteria
            if deviations_count > 0:
                reasons.append(f"Desvios de assunto detectados ({deviations_count} vez/vezes) fora do escopo planejado.")
                score += deviations_count * 12.0
                improvements.append("Evite improvisações e exemplos paralelos que alongam o discurso desnecessariamente.")
                # Show concrete deviation text if available
                dev_examples = ", ".join([f'"{d["text"][:30]}..."' for d in slide_deviations[:2]])
                improvements.append(f"Mantenha a linha de raciocínio original quando começar a divagar (ex: {dev_examples}).")
                
            if score > 0.0:
                # Deduplicate improvements while keeping order
                unique_improvements = []
                for imp in improvements:
                    if imp not in unique_improvements:
                        unique_improvements.append(imp)
                
                struggled.append({
                    "index": s_idx,
                    "title": slide.title,
                    "time_s": time_s,
                    "target_seconds": target_s,
                    "score": score,
                    "reasons": reasons,
                    "improvements": unique_improvements
                })
                
        # Sort by score descending
        struggled.sort(key=lambda x: x["score"], reverse=True)
        return struggled[:3]

    def save_to_json(self, filepath: str):
        """Saves run log for historical tracking."""
        data = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "total_time": self.total_time,
            "slide_timers": self.slide_timers,
            "deviations": self.deviations,
            "transcripts": self.transcripts,
            "coverage": self.coverage
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
