import re
import torch
from typing import List
from src.core.parser import Slide, Topic
from src.core.normalizer import normalize_text

# Common citation and code regexes for fact detection
FACT_KEYWORDS_RE = re.compile(
    r'\b(cwe-\d+|owasp|cwe|pearce|dora|charoenwet|kudriavtseva|\d+%|\d+)\b',
    re.IGNORECASE
)

def generate_keypoints(slides: List[Slide], embedding_model) -> None:
    """
    Offline keypoints ingestion pipeline.
    Segments, normalizes, embeds, clusters, identifies facts, and labels keypoints
    for each slide in slides that contains multi-version scripts.
    """
    for slide in slides:
        # Only process if multi-version prose is available
        if not slide.scripts:
            continue
        
        # 1. Segment prose into sentences and pool them
        pool = []  # List of tuples: (original_sentence, normalized_sentence)
        for version_id, prose in slide.scripts.items():
            if not prose:
                continue
            # Split into sentences using a robust regex
            sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', prose) if s.strip()]
            for sentence in sentences:
                pool.append((sentence, normalize_text(sentence)))

        if not pool:
            continue

        # Extract sentences lists
        original_sentences = [p[0] for p in pool]
        norm_sentences = [p[1] for p in pool]

        # 2. Embed sentences (adding E5 passage prefix)
        prefixed_sentences = [f"passage: {s}" for s in norm_sentences]
        
        # Compute embeddings as torch tensor on the model's device
        with torch.no_grad():
            embeddings = embedding_model.encode(
                prefixed_sentences,
                normalize_embeddings=True,
                convert_to_tensor=True,
                show_progress_bar=False
            )

        # 3. Complete-Linkage Agglomerative Clustering
        num_sentences = len(pool)
        sims = torch.matmul(embeddings, embeddings.t()).cpu().numpy()
        
        clusters = [[i] for i in range(num_sentences)]
        
        while len(clusters) > 1:
            max_val = -1.0
            merge_indices = (-1, -1)
            
            for i in range(len(clusters)):
                for j in range(i + 1, len(clusters)):
                    c1 = clusters[i]
                    c2 = clusters[j]
                    # Complete linkage: minimum similarity between all pairs
                    min_sim = min(sims[u, v] for u in c1 for v in c2)
                    if min_sim > max_val:
                        max_val = min_sim
                        merge_indices = (i, j)
            
            # Group clusters if they are close enough (threshold > 0.80)
            if max_val >= 0.80:
                i, j = merge_indices
                clusters[i].extend(clusters[j])
                clusters.pop(j)
            else:
                break

        # 4. Process each cluster into a Topic
        slide.topics = []
        global_facts = getattr(slide, 'facts', [])
        normalized_global_facts = [normalize_text(f) for f in global_facts]

        for cluster in clusters:
            cluster_orig_s = [original_sentences[idx] for idx in cluster]
            cluster_norm_s = [norm_sentences[idx] for idx in cluster]
            
            # Deduplicate variations preserving order
            variations = list(dict.fromkeys(cluster_orig_s))
            
            # 5. Detect facts (codes, percentages, citations, numbers)
            is_fact = False
            for norm_s in cluster_norm_s:
                # Check for keywords, percentages or digits
                if FACT_KEYWORDS_RE.search(norm_s):
                    is_fact = True
                    break
                # Check against global facts parsed from front-matter table
                for gf in normalized_global_facts:
                    if gf in norm_s:
                        is_fact = True
                        break
                if is_fact:
                    break

            weight = 2.0 if is_fact else 1.0

            # 6. Labeling heuristic: take the shortest original sentence
            shortest_s = min(cluster_orig_s, key=len)
            # Strip trailing punctuation
            label = re.sub(r'[.!?]$', '', shortest_s).strip()
            # Truncate to first 6-8 words if too long
            words = label.split()
            if len(words) > 8:
                label = " ".join(words[:7]) + "..."

            # Append the derived keypoint as a Topic
            slide.topics.append(Topic(
                primary=label,
                variations=variations,
                weight=weight,
                is_high_weight=is_fact
            ))
