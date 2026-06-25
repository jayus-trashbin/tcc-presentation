import torch
from typing import List, Dict, Tuple, Any
from sentence_transformers import SentenceTransformer, util
from src.core.parser import Slide, Topic

from src.core.normalizer import normalize_text

class SemanticMatcher:
    def __init__(self, model_name: str = 'intfloat/multilingual-e5-small', device: str = 'cpu'):
        self.device = device
        print(f"Loading SemanticMatcher model '{model_name}' on {device}...")
        self.model = SentenceTransformer(model_name, device=device)
        print("SemanticMatcher loaded successfully.")
        
        # Cache for topic embeddings
        # Maps slide_index -> { topic_primary_text: List[np.ndarray] }
        self.topic_embeddings_cache: Dict[int, Dict[str, List[Any]]] = {}

    def precompute_slide_embeddings(self, slides: List[Slide]):
        """Precomputes and caches embeddings for all topics and variations in the slides."""
        self.topic_embeddings_cache = {}
        for slide in slides:
            self.topic_embeddings_cache[slide.slide_index] = {}
            for topic in slide.topics:
                # Add E5 passage prefix to each variation after normalization
                prefixed_variations = [f"passage: {normalize_text(v)}" for v in topic.variations]
                if not prefixed_variations:
                    continue
                
                # Compute embeddings
                embeddings = self.model.encode(
                    prefixed_variations,
                    normalize_embeddings=True,
                    convert_to_tensor=True,
                    show_progress_bar=False
                )
                
                # Cache them (as tensors for fast CUDA/CPU cosine computation)
                self.topic_embeddings_cache[slide.slide_index][topic.primary] = embeddings

    def compare_sentence(self, slide_index: int, sentence: str, uncovered_topic_primaries: List[str]) -> Dict[str, float]:
        """
        Compares a spoken sentence against the uncovered topics of a slide.
        Returns a dict mapping topic primary text to max similarity.
        """
        if not uncovered_topic_primaries or slide_index not in self.topic_embeddings_cache:
            return {}

        # Add E5 query prefix to the normalized sentence
        prefixed_sentence = f"query: {normalize_text(sentence)}"
        
        # Embed the query sentence
        query_embedding = self.model.encode(
            [prefixed_sentence],
            normalize_embeddings=True,
            convert_to_tensor=True,
            show_progress_bar=False
        )  # Shape: (1, embedding_dim)

        results = {}
        for topic_primary in uncovered_topic_primaries:
            topic_embeddings = self.topic_embeddings_cache[slide_index].get(topic_primary)
            if topic_embeddings is None:
                continue
            
            # Compute cosine similarity
            # Since embeddings are normalized, cosine similarity is just dot product
            # query_embedding is (1, d), topic_embeddings is (num_variations, d)
            similarities = util.cos_sim(query_embedding, topic_embeddings)[0]
            
            # Get the maximum similarity among all variations
            max_sim = float(torch.max(similarities).item())
            results[topic_primary] = max_sim

        return results
