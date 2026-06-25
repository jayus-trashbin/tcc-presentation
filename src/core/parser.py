import re
from typing import List, Dict, Tuple, Any, Optional

class Topic:
    def __init__(self, primary: str, variations: List[str] = None, weight: float = 1.0, is_high_weight: bool = False):
        self.primary = primary
        self.variations = variations or [primary]
        self.weight = weight
        self.is_high_weight = is_high_weight

    def to_dict(self) -> Dict[str, Any]:
        return {
            "primary": self.primary,
            "variations": self.variations,
            "weight": self.weight,
            "is_high_weight": self.is_high_weight
        }

    def __repr__(self):
        return f"Topic(primary='{self.primary}', variations={self.variations}, weight={self.weight})"

class Slide:
    def __init__(self, title: str, slide_index: int, page_range: List[int] = None, target_seconds: int = 0, clock: Optional[Tuple[str, str]] = None, scripts: Dict[int, str] = None):
        self.title = title
        self.slide_index = slide_index
        self.page_range = page_range or [slide_index, slide_index]
        self.target_seconds = target_seconds
        self.clock = clock
        self.scripts = scripts or {}
        self.topics: List[Topic] = []

    def add_topic(self, topic_text: str):
        # Parses the legacy format string (e.g. "Primary | Var1 | Var2")
        clean_text = re.sub(r'#.*$', '', topic_text).strip()
        is_high_weight = clean_text.startswith('!')
        weight = 1.0
        if is_high_weight:
            clean_text = clean_text[1:].strip()
            weight = 2.0
        variations = [v.strip() for v in clean_text.split('|') if v.strip()]
        primary = variations[0] if variations else ""
        if primary:
            self.topics.append(Topic(primary, variations, weight, is_high_weight))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "slide_index": self.slide_index,
            "page_range": self.page_range,
            "target_seconds": self.target_seconds,
            "clock": self.clock,
            "topics": [t.to_dict() for t in self.topics]
        }

    def __repr__(self):
        return f"Slide(index={self.slide_index}, title='{self.title}', page_range={self.page_range}, target_seconds={self.target_seconds}, topics={self.topics})"

def parse_roteiro(filepath: str) -> List[Slide]:
    """
    Parses a markdown script file (roteiro.md). Supports both legacy simple format
    and the real multi-version script format with en-dash slide ranges and versions.
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.splitlines()
    
    # Detect if new format
    is_new_format = any(re.match(r'^#\s+VERS[ÃA]O\s+\d+', line, re.IGNORECASE) for line in lines)
    
    if not is_new_format:
        # Legacy parsing logic
        slides: List[Slide] = []
        current_slide: Slide = None
        slide_counter = 0

        for line in lines:
            line_str = line.strip()
            if not line_str:
                continue

            header_match = re.match(r'^##\s+(.*)', line_str)
            if header_match:
                title = header_match.group(1).strip()
                slide_num_match = re.search(r'(?:[Ss]lide)\s+(\d+)', title)
                if slide_num_match:
                    slide_index = int(slide_num_match.group(1))
                else:
                    slide_index = slide_counter + 1
                
                current_slide = Slide(title, slide_index)
                slides.append(current_slide)
                slide_counter = max(slide_counter, slide_index)
                continue

            topic_match = re.match(r'^[-*]\s+(.*)', line_str)
            if topic_match and current_slide is not None:
                current_slide.add_topic(topic_match.group(1).strip())

        return slides

    # New format parsing logic
    slides_map: Dict[str, Slide] = {}  # Map slide_range_str -> Slide
    ordered_ranges: List[str] = []
    
    # Parse facts from front-matter (anything before the first '# VERSÃO')
    facts = []
    front_matter = []
    first_version_line = len(lines)
    for i, line in enumerate(lines):
        if re.match(r'^#\s+VERS[ÃA]O\s+\d+', line, re.IGNORECASE):
            first_version_line = i
            break
        front_matter.append(line)
        
    # Extract facts from markdown tables in the front matter
    for line in front_matter:
        line_str = line.strip()
        if line_str.startswith('|') and line_str.endswith('|'):
            cells = [c.strip() for c in line_str.split('|')[1:-1]]
            if cells and not all(c.startswith('-') for c in cells):
                # Check if it is a header row (skip typical table headers)
                if not cells[0] or "número" in cells[0].lower() or "código" in cells[0].lower() or "contexto" in cells[0].lower():
                    continue
                # Extract first column as fact
                fact_val = cells[0]
                if fact_val:
                    facts.append(fact_val)

    # Now parse version sections
    current_version_id = None
    current_line_idx = first_version_line
    
    version_pattern = re.compile(r'^#\s+VERS[ÃA]O\s+(\d+)\s*[—-]\s*(.+)$', re.IGNORECASE)
    slide_pattern = re.compile(r'^\*\*▶\s*Slides?\s*([\d\s–\-aA]+)\s*·\s*(.+?)\*\*\s*·\s*\*?\s*(.+?)\*?\s*$', re.IGNORECASE)
    
    while current_line_idx < len(lines):
        line = lines[current_line_idx]
        line_str = line.strip()
        
        # Check for version header
        v_match = version_pattern.match(line_str)
        if v_match:
            current_version_id = int(v_match.group(1))
            current_line_idx += 1
            continue
            
        # Ignore apêndice / other top-level headers in versions
        if line_str.startswith('#') and not version_pattern.match(line_str):
            current_version_id = None
            current_line_idx += 1
            continue
            
        if current_version_id is None:
            current_line_idx += 1
            continue
            
        # Check for slide header
        s_match = slide_pattern.match(line_str)
        if s_match:
            range_str = s_match.group(1).strip()
            title = s_match.group(2).strip()
            timing_str = s_match.group(3).strip()
            
            # Parse page range
            page_range = [1, 1]
            range_match = re.match(r'(\d+)\s*(?:[–-]|\ba\b)\s*(\d+)', range_str, re.IGNORECASE)
            if range_match:
                page_range = [int(range_match.group(1)), int(range_match.group(2))]
            else:
                single_match = re.search(r'(\d+)', range_str)
                if single_match:
                    val = int(single_match.group(1))
                    page_range = [val, val]
            
            # Parse timing: target seconds and clock range
            clock = None
            clock_match = re.search(r'\(([^)]+)\)', timing_str)
            if clock_match:
                clock_str = clock_match.group(1).strip()
                parts = [p.strip() for p in re.split(r'→|->', clock_str) if p.strip()]
                if len(parts) == 2:
                    clock = (parts[0], parts[1])
                timing_str = timing_str.replace(clock_match.group(0), '').strip()
                
            # Parse target seconds
            minutes = 0
            seconds = 0
            min_match = re.search(r'(\d+)\s*min', timing_str, re.IGNORECASE)
            if min_match:
                minutes = int(min_match.group(1))
                sec_after_min_match = re.search(r'min\s*(\d+)', timing_str, re.IGNORECASE)
                if sec_after_min_match:
                    seconds = int(sec_after_min_match.group(1))
            else:
                sec_match = re.search(r'(\d+)\s*s', timing_str, re.IGNORECASE)
                if sec_match:
                    seconds = int(sec_match.group(1))
            target_seconds = minutes * 60 + seconds
            
            # Find prose following the slide header
            prose_lines = []
            current_line_idx += 1
            while current_line_idx < len(lines):
                next_line = lines[current_line_idx].strip()
                # Stop on next slide, version, or top-level header
                if next_line.startswith('**▶') or next_line.startswith('#'):
                    break
                if next_line:
                    prose_lines.append(next_line)
                current_line_idx += 1
                
            prose_text = " ".join(prose_lines).strip()
            
            # Slide block identification key
            key = range_str
            if key not in slides_map:
                slides_map[key] = Slide(
                    title=title,
                    slide_index=page_range[0],
                    page_range=page_range,
                    target_seconds=target_seconds,
                    clock=clock,
                    scripts={}
                )
                ordered_ranges.append(key)
                
            slides_map[key].scripts[current_version_id] = prose_text
            # Keep slide index updated
            slides_map[key].slide_index = page_range[0]
            continue
            
        current_line_idx += 1
        
    # Build returned slides list and attach parsed facts
    result_slides = [slides_map[k] for k in ordered_ranges]
    for s in result_slides:
        s.facts = facts
        
    return result_slides
