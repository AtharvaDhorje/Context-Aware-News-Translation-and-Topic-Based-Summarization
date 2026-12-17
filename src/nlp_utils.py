import asyncio
import hashlib
import html
import math
import os
import re
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor

# Supported languages: code -> (display_name, google_translator_code, opus_mt_model)
SUPPORTED_LANGUAGES = {
    "en": ("English", "en", None),
    "fr": ("French", "fr", "Helsinki-NLP/opus-mt-en-fr"),
    "es": ("Spanish", "es", "Helsinki-NLP/opus-mt-en-es"),
    "de": ("German", "de", "Helsinki-NLP/opus-mt-en-de"),
    "it": ("Italian", "it", "Helsinki-NLP/opus-mt-en-it"),
    "hi": ("Hindi", "hi", "Helsinki-NLP/opus-mt-en-hi"),
    "zh": ("Chinese", "zh-CN", "Helsinki-NLP/opus-mt-en-zh"),
    "pt": ("Portuguese", "pt", "Helsinki-NLP/opus-mt-en-pt"),
    "ja": ("Japanese", "ja", "Helsinki-NLP/opus-mt-en-jap"),
    "ar": ("Arabic", "ar", "Helsinki-NLP/opus-mt-en-ar"),
    "ru": ("Russian", "ru", "Helsinki-NLP/opus-mt-en-ru"),
}

SUPPORTED_TRANSLATION_MODELS = {
    code: info[2] for code, info in SUPPORTED_LANGUAGES.items() if info[2]
}

TOPIC_KEYWORDS = {
    "politics": {
        "election": 3.0, "government": 2.5, "parliament": 3.0, "president": 2.5,
        "prime minister": 3.5, "minister": 2.5, "policy": 2.0, "vote": 2.5,
        "voting": 2.5, "ballot": 3.0, "senate": 3.0, "congress": 3.0,
        "legislation": 3.0, "diplomacy": 3.0, "diplomatic": 2.5, "treaty": 2.5,
        "sanctions": 3.0, "political": 2.5, "politician": 3.0, "campaign": 2.0,
        "democrat": 2.5, "republican": 2.5, "coalition": 2.5, "lawmakers": 3.0,
        "cabinet": 2.5, "governor": 2.5, "mayor": 2.0, "constitution": 3.0,
        "geopolitical": 3.0, "referendum": 3.0, "bill": 1.5, "summit": 2.0,
        "foreign affairs": 3.0, "white house": 3.0, "united nations": 2.5,
    },
    "sports": {
        "tournament": 3.0, "championship": 3.0, "match": 2.0, "game": 1.5,
        "player": 2.0, "players": 2.0, "score": 2.0, "scored": 2.5, "goal": 2.5,
        "goals": 2.5, "team": 2.0, "coach": 3.0, "league": 3.0, "stadium": 3.0,
        "football": 3.0, "soccer": 3.0, "cricket": 3.0, "basketball": 3.0,
        "tennis": 3.0, "olympics": 3.5, "olympic": 3.0, "athlete": 3.0,
        "athletics": 3.0, "playoffs": 3.0, "finals": 2.5, "trophy": 3.0,
        "referee": 3.0, "inning": 3.0, "wicket": 3.0, "striker": 3.0,
        "goalkeeper": 3.0, "marathon": 2.5, "world cup": 3.5, "nba": 3.5,
        "fifa": 3.5, "nfl": 3.5, "ipl": 3.5, "defeated": 2.0, "victory": 1.8,
    },
    "finance": {
        "market": 2.5, "stock": 3.0, "stocks": 3.0, "stock market": 3.5,
        "finance": 3.0, "financial": 2.5, "economy": 3.0, "economic": 2.5,
        "investment": 2.5, "investor": 3.0, "investors": 3.0, "bank": 2.5,
        "banking": 3.0, "central bank": 3.5, "federal reserve": 3.5,
        "inflation": 3.5, "interest rate": 3.5, "interest rates": 3.5,
        "gdp": 3.5, "revenue": 2.5, "profit": 2.5, "profits": 2.5,
        "earnings": 3.0, "quarterly": 2.5, "shares": 2.5, "shareholders": 3.0,
        "dividend": 3.0, "trade": 2.0, "tariff": 3.0, "tariffs": 3.0,
        "currency": 3.0, "bond": 2.5, "bonds": 2.5, "nasdaq": 3.5,
        "wall street": 3.5, "cryptocurrency": 3.0, "bitcoin": 3.0,
        "recession": 3.5, "fiscal": 3.0, "monetary": 3.0, "valuation": 3.0,
        "ipo": 3.0, "merger": 2.5, "acquisition": 2.5, "billion": 1.5,
    },
    "technology": {
        "technology": 2.5, "tech": 2.5, "software": 3.0, "hardware": 3.0,
        "artificial intelligence": 3.5, "machine learning": 3.5, "ai": 3.0,
        "algorithm": 3.0, "algorithms": 3.0, "computer": 2.5, "computing": 3.0,
        "internet": 2.5, "startup": 2.5, "startups": 2.5, "app": 2.0,
        "smartphone": 3.0, "device": 2.0, "devices": 2.0, "cloud": 2.5,
        "cybersecurity": 3.5, "semiconductor": 3.5, "chip": 2.5, "chips": 2.5,
        "processor": 3.0, "robotics": 3.0, "robot": 2.5, "quantum": 3.0,
        "data center": 3.5, "open source": 3.0, "developer": 2.5,
        "developers": 2.5, "neural network": 3.5, "llm": 3.5, "blockchain": 3.0,
        "autonomous": 2.5, "silicon valley": 3.0, "digital": 1.8, "server": 2.5,
    },
    "science": {
        "science": 3.0, "scientific": 3.0, "research": 2.5, "researchers": 3.0,
        "scientists": 3.0, "study": 2.0, "experiment": 3.0, "laboratory": 3.0,
        "discovery": 2.5, "species": 3.0, "biology": 3.0, "physics": 3.0,
        "chemistry": 3.0, "astronomy": 3.5, "space": 2.5, "nasa": 3.5,
        "telescope": 3.5, "planet": 3.0, "orbit": 3.0, "satellite": 2.5,
        "genome": 3.5, "genetics": 3.0, "dna": 3.0, "climate": 2.5,
        "ecosystem": 3.0, "fossil": 3.0, "taxonomy": 3.5, "molecule": 3.0,
        "quantum physics": 3.5, "peer-reviewed": 3.0, "journal": 2.0,
    },
    "health": {
        "health": 2.5, "healthcare": 3.0, "medical": 3.0, "medicine": 3.0,
        "hospital": 3.0, "doctor": 2.5, "doctors": 2.5, "patient": 2.5,
        "patients": 2.5, "vaccine": 3.5, "vaccines": 3.5, "clinical trial": 3.5,
        "disease": 3.0, "virus": 3.0, "treatment": 2.5, "therapy": 2.5,
        "diagnosis": 3.0, "surgery": 3.0, "pharmaceutical": 3.0, "drug": 2.0,
        "fda": 3.0, "who": 1.0, "public health": 3.5, "nutrition": 2.5,
        "mental health": 3.5, "cancer": 3.0, "epidemic": 3.5, "pandemic": 3.5,
    },
    "entertainment": {
        "movie": 3.0, "movies": 3.0, "film": 3.0, "films": 3.0, "cinema": 3.0,
        "box office": 3.5, "actor": 3.0, "actress": 3.0, "director": 2.5,
        "music": 3.0, "album": 3.0, "concert": 3.0, "singer": 3.0, "band": 2.5,
        "streaming": 2.5, "netflix": 3.0, "television": 3.0, "series": 2.0,
        "celebrity": 3.0, "oscars": 3.5, "grammy": 3.5, "festival": 2.0,
        "theater": 2.5, "theatre": 2.5, "entertainment": 3.0, "hollywood": 3.5,
        "bollywood": 3.5, "trailer": 2.5, "soundtrack": 3.0,
    },
}

TOPICS = list(TOPIC_KEYWORDS.keys()) + ["general"]

# Built-in English stopwords (no external NLTK corpus download required)
STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "also", "am",
    "among", "an", "and", "another", "any", "are", "around", "as", "at", "be",
    "because", "been", "before", "being", "below", "between", "both", "but",
    "by", "can", "cannot", "could", "did", "do", "does", "doing", "done",
    "down", "during", "each", "either", "even", "ever", "every", "few", "first",
    "for", "from", "further", "get", "gets", "getting", "got", "had", "has",
    "have", "having", "he", "her", "here", "hers", "herself", "him", "himself",
    "his", "how", "however", "i", "if", "in", "including", "into", "is", "it",
    "its", "itself", "just", "keep", "last", "least", "less", "like", "likely",
    "made", "make", "makes", "many", "may", "me", "might", "more", "most",
    "much", "must", "my", "myself", "near", "need", "neither", "never", "new",
    "next", "no", "nor", "not", "now", "of", "off", "often", "on", "once",
    "one", "only", "or", "other", "others", "our", "ours", "ourselves", "out",
    "over", "own", "part", "per", "put", "rather", "really", "said", "same",
    "say", "says", "see", "seem", "seemed", "seems", "several", "she", "should",
    "show", "showed", "shown", "since", "so", "some", "someone", "something",
    "still", "such", "take", "taken", "than", "that", "the", "their", "theirs",
    "them", "themselves", "then", "there", "therefore", "these", "they", "this",
    "those", "though", "three", "through", "thus", "time", "to", "today",
    "together", "too", "toward", "towards", "two", "under", "until", "up",
    "upon", "us", "use", "used", "using", "very", "via", "want", "was", "way",
    "we", "well", "were", "what", "when", "where", "whether", "which", "while",
    "who", "whom", "whose", "why", "will", "with", "within", "without", "work",
    "would", "year", "years", "yet", "you", "your", "yours", "yourself",
    "according", "report", "reported", "reports", "told", "added", "noted",
    "stated", "announced", "statement", "people", "percent", "million",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
}

ABBREVIATIONS = {
    "mr.", "mrs.", "ms.", "dr.", "prof.", "sr.", "jr.", "st.", "vs.", "etc.",
    "e.g.", "i.e.", "u.s.", "u.k.", "u.n.", "e.u.", "inc.", "ltd.", "corp.",
    "co.", "jan.", "feb.", "mar.", "apr.", "jun.", "jul.", "aug.", "sep.",
    "sept.", "oct.", "nov.", "dec.", "fig.", "no.", "vol.", "gen.", "sen.",
    "rep.", "gov.", "pres.", "dept.", "est.",
}

# Bounded in-memory caches so repeated operations are instant and memory stays flat
_TRANSLATION_CACHE_MAX = 256
_translation_cache = OrderedDict()

_MARIAN_MODELS = {}
_ARTICLE_HISTORY_MAX = 200
_article_history = OrderedDict()  # hash -> {"shingles": set, "label": str}


def _cache_get(cache, key):
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    return None


def _cache_set(cache, key, value, max_size):
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > max_size:
        cache.popitem(last=False)


def clean_text(text):
    """Clean and normalize input text while preserving Unicode letters & punctuation."""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    text = html.unescape(text)
    # Remove zero-width & non-printable control characters (except newlines/tabs)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200d\ufeff]", "", text)
    # Normalize CRLF / CR to LF, then collapse excess spaces while keeping paragraph breaks
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = []
    for line in text.split("\n"):
        cleaned_line = re.sub(r"[ \t]+", " ", line).strip()
        if cleaned_line:
            paragraphs.append(cleaned_line)
    return "\n".join(paragraphs).strip()


def normalize_language_code(lang):
    """Normalize language code to a supported short code."""
    if not lang:
        return "en"
    code = str(lang).strip().lower()
    aliases = {
        "zh-cn": "zh",
        "zh-tw": "zh",
        "zh-hans": "zh",
        "zh-hant": "zh",
        "chinese": "zh",
        "french": "fr",
        "spanish": "es",
        "german": "de",
        "italian": "it",
        "hindi": "hi",
        "english": "en",
        "portuguese": "pt",
        "japanese": "ja",
        "arabic": "ar",
        "russian": "ru",
    }
    if code in aliases:
        return aliases[code]
    if "-" in code:
        prefix = code.split("-", 1)[0]
        if prefix in SUPPORTED_LANGUAGES:
            return prefix
    return code if code in SUPPORTED_LANGUAGES else "en"


def detect_language(text):
    """Safely detect language using Unicode script heuristics + langdetect fallback."""
    cleaned = clean_text(text)
    if not cleaned:
        return "en"

    # Script-based instant detection (works even on 1-2 words and completely offline)
    devanagari = len(re.findall(r"[\u0900-\u097F]", cleaned))
    cjk = len(re.findall(r"[\u4E00-\u9FFF]", cleaned))
    kana = len(re.findall(r"[\u3040-\u30FF]", cleaned))
    arabic = len(re.findall(r"[\u0600-\u06FF]", cleaned))
    cyrillic = len(re.findall(r"[\u0400-\u04FF]", cleaned))

    alpha_chars = len(re.findall(r"[^\W\d_]", cleaned, re.UNICODE))
    if alpha_chars > 0:
        if kana >= 2 or (kana > 0 and (kana + cjk) / alpha_chars > 0.25):
            return "ja"
        if cjk / alpha_chars > 0.25:
            return "zh"
        if devanagari / alpha_chars > 0.25:
            return "hi"
        if arabic / alpha_chars > 0.25:
            return "ar"
        if cyrillic / alpha_chars > 0.25:
            return "ru"

    # Very short Latin text is noisy for statistical detectors
    if len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]+", cleaned)) < 3:
        return "en"

    try:
        from langdetect import DetectorFactory, detect

        DetectorFactory.seed = 0
        detected = detect(cleaned[:2000])
        return normalize_language_code(detected)
    except Exception:
        return "en"


def tokenize_sentences(text):
    """Unicode-aware sentence splitter with zero external corpus dependencies."""
    cleaned = clean_text(text)
    if not cleaned:
        return []

    sentences = []
    for para in cleaned.split("\n"):
        para = para.strip()
        if not para:
            continue
        # Split after ., !, ?, ।, 。, ！, ？ followed by whitespace or CJK boundary
        raw_parts = re.split(r"(?<=[.!?।。！？])(?:\s+|(?<=[\u0964\u3002\uff01\uff1f]))", para)
        buffer = ""
        for part in raw_parts:
            part = part.strip()
            if not part:
                continue
            if buffer:
                last_word = buffer.split()[-1].lower() if buffer.split() else ""
                # Rejoin if previous segment ended with a common abbreviation or single initial
                if last_word in ABBREVIATIONS or re.fullmatch(r"[a-z]\.", last_word):
                    buffer = f"{buffer} {part}"
                    continue
                sentences.append(buffer)
                buffer = part
            else:
                buffer = part
        if buffer:
            sentences.append(buffer)

    return [s for s in sentences if s.strip()]


def chunk_text(text, max_tokens=450):
    """Split text cleanly into chunks bounded by approximate word count."""
    cleaned = clean_text(text)
    if not cleaned:
        return []
    sentences = tokenize_sentences(cleaned)
    if not sentences:
        return [cleaned]

    chunks = []
    current = []
    current_len = 0

    for sent in sentences:
        words = sent.split()
        sent_len = max(1, len(words))
        # Handle single gigantic sentence without punctuation
        if sent_len > max_tokens:
            if current:
                chunks.append(" ".join(current))
                current = []
                current_len = 0
            for i in range(0, len(words), max_tokens):
                chunks.append(" ".join(words[i : i + max_tokens]))
            continue

        if current_len + sent_len > max_tokens and current:
            chunks.append(" ".join(current))
            current = [sent]
            current_len = sent_len
        else:
            current.append(sent)
            current_len += sent_len

    if current:
        chunks.append(" ".join(current))
    return chunks


def _chunk_by_chars(text, max_chars=1500):
    """Split text into character-bounded chunks on sentence boundaries for translation APIs."""
    cleaned = clean_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    sentences = tokenize_sentences(cleaned)
    chunks = []
    current = ""

    for sent in sentences:
        if len(sent) > max_chars:
            if current:
                chunks.append(current.strip())
                current = ""
            # Hard-split oversized sentence on spaces if possible
            start = 0
            while start < len(sent):
                end = min(start + max_chars, len(sent))
                if end < len(sent):
                    space_idx = sent.rfind(" ", start, end)
                    if space_idx > start + max_chars // 2:
                        end = space_idx
                piece = sent[start:end].strip()
                if piece:
                    chunks.append(piece)
                start = end
            continue

        candidate = f"{current} {sent}".strip() if current else sent
        if len(candidate) > max_chars and current:
            chunks.append(current.strip())
            current = sent
        else:
            current = candidate

    if current:
        chunks.append(current.strip())
    return chunks


_CJK_CHAR_RE = re.compile(r"[\u3040-\u30FF\u4E00-\u9FFF]")


def _count_units(text):
    """
    Count word-equivalent units across BOTH spaced scripts (Latin/Devanagari/Arabic/Cyrillic)
    and unspaced CJK scripts (Chinese/Japanese) so summarization & stats work in all languages.
    """
    if not text:
        return 0
    cjk_chars = len(_CJK_CHAR_RE.findall(text))
    non_cjk = _CJK_CHAR_RE.sub(" ", text)
    spaced_words = len(non_cjk.split())
    # Roughly ~2 CJK characters equal 1 English word
    cjk_word_equiv = math.ceil(cjk_chars / 2.0) if cjk_chars > 0 else 0
    return spaced_words + cjk_word_equiv


def _truncate_to_units(text, max_units):
    """Safely truncate text to max_units for both spaced and CJK scripts."""
    if _count_units(text) <= max_units:
        return text
    cjk_chars = len(_CJK_CHAR_RE.findall(text))
    if cjk_chars > len(text) * 0.35:
        # CJK-dominant text: truncate by character budget (~2 chars per unit)
        char_budget = max(12, int(max_units * 2))
        return text[:char_budget].rstrip("，、；：,;:") + "..."
    words = text.split()
    return " ".join(words[:max_units]).rstrip(",;:") + "..."


def _extract_content_tokens(text):
    """Extract lowercase content tokens (Unicode-aware, CJK bigrams supported, stopwords removed)."""
    tokens = []
    # 1. CJK character bigrams so Chinese/Japanese TF-IDF & similarity work accurately
    for run in re.findall(r"[\u3040-\u30FF\u4E00-\u9FFF]{2,}", text):
        for i in range(len(run) - 1):
            tokens.append(run[i : i + 2])
    # 2. Spaced-script words (strip CJK first so clauses don't merge into mega-tokens)
    non_cjk = _CJK_CHAR_RE.sub(" ", text.lower())
    raw_tokens = re.findall(r"[^\W\d_]{2,}", non_cjk, re.UNICODE)
    tokens.extend(tok for tok in raw_tokens if tok not in STOPWORDS)
    return tokens


def detect_topic(text):
    """Detect the dominant news topic using weighted phrase/keyword scoring."""
    cleaned = clean_text(text)
    if not cleaned:
        return "general"

    text_lower = cleaned.lower()
    scores = {}
    for topic, kw_weights in TOPIC_KEYWORDS.items():
        score = 0.0
        for kw, weight in kw_weights.items():
            pattern = r"\b" + re.escape(kw) + r"\b"
            matches = re.findall(pattern, text_lower)
            if matches:
                # Diminishing returns for repeated occurrences of the same keyword
                score += weight * (1.0 + math.log(len(matches)))
        if score > 0:
            scores[topic] = score

    if not scores:
        return "general"

    best_topic = max(scores.items(), key=lambda kv: kv[1])[0]
    return best_topic


def filter_sentences_by_topic(sentences, topic):
    """Return sentences relevant to the given topic, falling back to all sentences."""
    if not sentences:
        return []
    if not topic or topic.lower() in ("auto", "general"):
        return sentences

    kw_weights = TOPIC_KEYWORDS.get(topic.lower(), {})
    if not kw_weights:
        return sentences

    scored = []
    for sent in sentences:
        sent_lower = sent.lower()
        rel = sum(
            weight
            for kw, weight in kw_weights.items()
            if re.search(r"\b" + re.escape(kw) + r"\b", sent_lower)
        )
        if rel > 0:
            scored.append((rel, sent))

    if not scored:
        return sentences
    return [s for _, s in scored]


def _sentence_similarity(tokens_a, tokens_b):
    if not tokens_a or not tokens_b:
        return 0.0
    set_a = set(tokens_a)
    set_b = set(tokens_b)
    inter = len(set_a & set_b)
    if inter == 0:
        return 0.0
    return inter / math.sqrt(len(set_a) * len(set_b))


def _compute_topic_boosts(sentences, topic=None):
    """Compute per-sentence topic-focus multipliers."""
    kw_weights = TOPIC_KEYWORDS.get((topic or "").lower(), {})
    boosts = []
    for sent in sentences:
        topic_boost = 1.0
        if kw_weights:
            sent_lower = sent.lower()
            topic_hits = sum(
                w
                for kw, w in kw_weights.items()
                if re.search(r"\b" + re.escape(kw) + r"\b", sent_lower)
            )
            if topic_hits > 0:
                topic_boost = 1.0 + min(1.5, 0.35 * math.log(1.0 + topic_hits))
        elif topic and topic.lower() not in ("auto", "general"):
            if re.search(r"\b" + re.escape(topic.lower()) + r"\b", sent.lower()):
                topic_boost = 1.8
        boosts.append(topic_boost)
    return boosts


def _score_sentences(sentences, topic=None, external_topic_boosts=None):
    """Score sentences via TF-IDF frequency + centrality + topic relevance + news lead bias."""
    n = len(sentences)
    if n == 0:
        return []

    sent_tokens = [_extract_content_tokens(s) for s in sentences]

    # Document word frequency & inverse sentence frequency
    tf = Counter()
    df = Counter()
    for toks in sent_tokens:
        tf.update(toks)
        df.update(set(toks))

    max_tf = max(tf.values()) if tf else 1
    word_weights = {
        w: (0.4 + 0.6 * (count / max_tf)) * (1.0 + math.log((n + 1) / (df[w] + 1)))
        for w, count in tf.items()
    }

    # Centrality (TextRank-style pairwise cosine similarity, bounded for huge docs)
    centrality = [0.0] * n
    max_compare = min(n, 80)
    for i in range(max_compare):
        for j in range(i + 1, max_compare):
            sim = _sentence_similarity(sent_tokens[i], sent_tokens[j])
            if sim > 0.05:
                centrality[i] += sim
                centrality[j] += sim

    topic_boosts = (
        external_topic_boosts
        if (external_topic_boosts and len(external_topic_boosts) == n)
        else _compute_topic_boosts(sentences, topic=topic)
    )

    scores = []
    for idx, (sent, toks) in enumerate(zip(sentences, sent_tokens)):
        word_count = _count_units(sent)
        if word_count == 0:
            scores.append(0.0)
            continue

        # Base lexical importance normalized to prevent excessively long sentences dominating
        tfidf_score = sum(word_weights.get(w, 0.0) for w in set(toks)) / (math.sqrt(len(toks) + 1) + 1.0)

        # Length sanity penalty for tiny fragments or huge run-ons
        if word_count < 5:
            length_factor = 0.45
        elif word_count > 65:
            length_factor = 0.8
        else:
            length_factor = 1.0

        # News articles place core facts near the beginning
        if idx == 0:
            pos_boost = 1.35
        elif idx == 1:
            pos_boost = 1.18
        elif idx < max(3, int(n * 0.2)):
            pos_boost = 1.08
        else:
            pos_boost = 1.0

        # Salience signals (numbers, percentages, quotes, proper nouns)
        salience_boost = 1.0
        if re.search(r"\b\d+(?:[.,]\d+)?%?\b", sent):
            salience_boost += 0.12
        if '"' in sent or "“" in sent or "「" in sent:
            salience_boost += 0.08

        total = (tfidf_score + 0.35 * centrality[idx]) * length_factor * pos_boost * salience_boost * topic_boosts[idx]
        scores.append(total)

    return scores


def _select_diverse_sentences(sentences, scores, max_sentences, max_words):
    """Select top-scoring sentences using MMR-style diversity, preserving original order."""
    n = len(sentences)
    if n == 0:
        return ""
    if n <= max_sentences:
        joined = " ".join(sentences)
        if _count_units(joined) <= max_words:
            return joined

    sent_tokens = [_extract_content_tokens(s) for s in sentences]
    ranked_indices = sorted(range(n), key=lambda i: scores[i], reverse=True)

    selected = []
    selected_words = 0

    for idx in ranked_indices:
        if len(selected) >= max_sentences:
            break
        candidate = sentences[idx]
        cand_words = _count_units(candidate)

        # Skip near-duplicate sentences
        is_redundant = any(
            _sentence_similarity(sent_tokens[idx], sent_tokens[prev]) > 0.72
            for prev in selected
        )
        if is_redundant:
            continue

        if selected and selected_words + cand_words > max_words:
            continue

        selected.append(idx)
        selected_words += cand_words

    if not selected:
        selected = [ranked_indices[0]]

    # Restore original narrative order
    selected.sort()
    summary = " ".join(sentences[i] for i in selected).strip()

    return _truncate_to_units(summary, max_words)


def summarize_text(text, topic=None, min_length=30, max_length=180, external_topic_boosts=None):
    """Generate a coherent, topic-focused summary that works under any condition."""
    cleaned = clean_text(text)
    if not cleaned:
        return ""

    sentences = tokenize_sentences(cleaned)
    if len(sentences) <= 2:
        return _truncate_to_units(cleaned, max_length)

    target_count = max(3, min(6, int(round(len(sentences) * 0.35))))
    scores = _score_sentences(sentences, topic=topic, external_topic_boosts=external_topic_boosts)
    return _select_diverse_sentences(sentences, scores, max_sentences=target_count, max_words=max_length)


def short_summary(text, topic=None, max_words=55):
    """Generate a concise 1-2 sentence executive brief (shorter than full summary)."""
    cleaned = clean_text(text)
    if not cleaned:
        return ""

    sentences = tokenize_sentences(cleaned)
    if len(sentences) == 1:
        return _truncate_to_units(cleaned, max_words)
    if len(sentences) == 2:
        scores = _score_sentences(sentences, topic=topic)
        best_idx = 0 if scores[0] >= scores[1] else 1
        return _truncate_to_units(sentences[best_idx], max_words)

    scores = _score_sentences(sentences, topic=topic)
    return _select_diverse_sentences(sentences, scores, max_sentences=2, max_words=max_words)


def extract_keywords(summary, top_n=8):
    """Extract meaningful, stopword-filtered keywords & proper nouns (Unicode + CJK safe)."""
    cleaned = clean_text(summary)
    if not cleaned:
        return []

    word_scores = Counter()
    display_forms = {}

    # Handle spaced-script tokens (strip CJK runs so unspaced clauses don't become mega-keywords)
    non_cjk = _CJK_CHAR_RE.sub(" ", cleaned)
    for match in re.finditer(r"[^\W\d_]+", non_cjk, re.UNICODE):
        raw = match.group(0)
        low = raw.lower()
        if low in STOPWORDS or len(raw) > 30:
            continue
        is_acronym = raw.isupper() and 2 <= len(raw) <= 6
        is_proper = raw[0].isupper() and len(raw) >= 3
        if len(raw) < 3 and not is_acronym:
            continue

        weight = 1.0
        if is_acronym:
            weight = 2.0
        elif is_proper:
            weight = 1.35
        elif len(raw) >= 6:
            weight = 1.15

        word_scores[low] += weight
        if low not in display_forms or is_acronym:
            display_forms[low] = raw if is_acronym else low

    # Fallback / supplement with CJK 2-char key terms when text is primarily Chinese/Japanese
    if len(word_scores) < top_n:
        for run in re.findall(r"[\u3040-\u30FF\u4E00-\u9FFF]{2,}", cleaned):
            for i in range(0, len(run) - 1, 2):
                gram = run[i : i + 2]
                if len(gram) == 2:
                    word_scores[gram] += 1.0
                    display_forms[gram] = gram

    ranked = sorted(word_scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [display_forms[w] for w, _ in ranked[:top_n]]


def _has_local_hf_model(model_name):
    """Fast filesystem check for a cached HuggingFace model without importing torch/transformers."""
    try:
        hf_home = os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
        hub_dir = os.environ.get("HUGGINGFACE_HUB_CACHE") or os.path.join(hf_home, "hub")
        model_dir = os.path.join(hub_dir, "models--" + model_name.replace("/", "--"))
        return os.path.isdir(model_dir)
    except Exception:
        return False


def _translate_via_cached_marian(text, src_lang, tgt_lang):
    """Use locally cached MarianMT model ONLY if already present on disk (never downloads)."""
    if src_lang != "en":
        return None
    model_name = SUPPORTED_TRANSLATION_MODELS.get(tgt_lang)
    if not model_name:
        return None

    if model_name in _MARIAN_MODELS and _MARIAN_MODELS[model_name] is None:
        return None

    try:
        if model_name not in _MARIAN_MODELS:
            if not _has_local_hf_model(model_name):
                _MARIAN_MODELS[model_name] = None
                return None

            import torch
            from transformers import MarianMTModel, MarianTokenizer

            tokenizer = MarianTokenizer.from_pretrained(model_name, local_files_only=True)
            model = MarianMTModel.from_pretrained(model_name, local_files_only=True)
            if torch.cuda.is_available():
                model = model.to("cuda")
            _MARIAN_MODELS[model_name] = (model, tokenizer)

        import torch
        model, tokenizer = _MARIAN_MODELS[model_name]
        chunks = chunk_text(text, max_tokens=180)
        outputs = []
        for chunk in chunks:
            inputs = tokenizer(chunk, return_tensors="pt", truncation=True, padding=True, max_length=512)
            if torch.cuda.is_available():
                inputs = {k: v.to("cuda") for k, v in inputs.items()}
            translated = model.generate(**inputs, max_length=512)
            decoded = tokenizer.decode(translated[0], skip_special_tokens=True).strip()
            if decoded:
                outputs.append(decoded)
        return " ".join(outputs).strip() if outputs else None
    except Exception:
        _MARIAN_MODELS[model_name] = None
        return None


def _translate_via_google_deep(text, tgt_lang):
    """Translate text using deep_translator's GoogleTranslator with safe chunking."""
    from deep_translator import GoogleTranslator

    google_tgt = SUPPORTED_LANGUAGES.get(tgt_lang, (tgt_lang, tgt_lang, None))[1]
    chunks = _chunk_by_chars(text, max_chars=1800)
    translator = GoogleTranslator(source="auto", target=google_tgt)

    translated_chunks = []
    for chunk in chunks:
        result = translator.translate(chunk)
        if result:
            translated_chunks.append(result.strip())
    return " ".join(translated_chunks).strip() if translated_chunks else None


def _translate_via_mymemory(text, src_lang, tgt_lang):
    """Secondary online translator fallback using MyMemoryTranslator."""
    from deep_translator import MyMemoryTranslator

    mm_map = {
        "en": "en-GB", "fr": "fr-FR", "es": "es-ES", "de": "de-DE",
        "it": "it-IT", "hi": "hi-IN", "zh": "zh-CN", "pt": "pt-PT",
        "ja": "ja-JP", "ar": "ar-SA", "ru": "ru-RU",
    }
    mm_src = mm_map.get(src_lang, "en-GB")
    mm_tgt = mm_map.get(tgt_lang, "fr-FR")
    if mm_src == mm_tgt:
        return text

    chunks = _chunk_by_chars(text, max_chars=450)
    translator = MyMemoryTranslator(source=mm_src, target=mm_tgt)
    translated_chunks = []
    for chunk in chunks:
        result = translator.translate(chunk)
        if result and not result.upper().startswith("MYMEMORY WARNING"):
            translated_chunks.append(result.strip())
    return " ".join(translated_chunks).strip() if translated_chunks else None


def _translate_via_googletrans(text, tgt_lang):
    """Tertiary online translator fallback using googletrans (handles both sync & async v4)."""
    import googletrans

    google_tgt = SUPPORTED_LANGUAGES.get(tgt_lang, (tgt_lang, tgt_lang, None))[1].lower()
    if google_tgt == "zh-cn":
        google_tgt = "zh-cn"

    async def _run_async(chunks):
        async with googletrans.Translator() as translator:
            out = []
            for ch in chunks:
                res = await translator.translate(ch, dest=google_tgt)
                if res and getattr(res, "text", None):
                    out.append(res.text.strip())
            return " ".join(out).strip()

    chunks = _chunk_by_chars(text, max_chars=1800)
    if asyncio.iscoroutinefunction(googletrans.Translator.translate):
        # Run in an isolated thread so an existing event loop never breaks asyncio.run
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, _run_async(chunks)).result(timeout=15)
    else:
        translator = googletrans.Translator()
        out = []
        for ch in chunks:
            res = translator.translate(ch, dest=google_tgt)
            if res and getattr(res, "text", None):
                out.append(res.text.strip())
        return " ".join(out).strip()


def translate_text_with_status(text, target_language="fr", source_language=None):
    """
    Translate text with multi-tier resilience:
      1. Same-language short-circuit
      2. Cached local MarianMT (offline-capable if previously downloaded)
      3. deep_translator GoogleTranslator
      4. deep_translator MyMemoryTranslator
      5. googletrans fallback
      6. Graceful non-crashing offline fallback
    Returns (translated_text, status_code).
    """
    cleaned = clean_text(text)
    if not cleaned:
        return "", "empty"

    tgt = normalize_language_code(target_language)
    src = normalize_language_code(source_language) if source_language else detect_language(cleaned)

    if src == tgt:
        return cleaned, "same_language"

    cache_key = (hashlib.sha256(cleaned.encode("utf-8")).hexdigest(), src, tgt)
    cached = _cache_get(_translation_cache, cache_key)
    if cached is not None:
        return cached

    # Tier 1: Locally cached MarianMT (zero downloads, works offline)
    marian_out = _translate_via_cached_marian(cleaned, src, tgt)
    if marian_out:
        result = (marian_out, "ok_local_model")
        _cache_set(_translation_cache, cache_key, result, _TRANSLATION_CACHE_MAX)
        return result

    # Skip network calls if explicitly forced into offline mode (useful for tests/airgapped envs)
    if os.environ.get("NLP_OFFLINE_MODE", "").lower() not in ("1", "true", "yes"):
        # Tier 2: googletrans (primary online — verified fast & reliable across all 11 languages)
        try:
            gt_out = _translate_via_googletrans(cleaned, tgt)
            if gt_out:
                result = (gt_out, "ok")
                _cache_set(_translation_cache, cache_key, result, _TRANSLATION_CACHE_MAX)
                return result
        except Exception:
            pass

        # Tier 3: GoogleTranslator (deep-translator fallback)
        try:
            g_out = _translate_via_google_deep(cleaned, tgt)
            if g_out:
                result = (g_out, "ok_fallback")
                _cache_set(_translation_cache, cache_key, result, _TRANSLATION_CACHE_MAX)
                return result
        except Exception:
            pass

        # Tier 4: MyMemoryTranslator (secondary fallback)
        try:
            mm_out = _translate_via_mymemory(cleaned, src, tgt)
            if mm_out:
                result = (mm_out, "ok_fallback")
                _cache_set(_translation_cache, cache_key, result, _TRANSLATION_CACHE_MAX)
                return result
        except Exception:
            pass

    # Tier 5: Graceful offline fallback (never crashes!)
    lang_label = SUPPORTED_LANGUAGES.get(tgt, (tgt.upper(), tgt, None))[0]
    fallback_msg = (
        f"[Offline mode: translation service to {lang_label} is currently unreachable. "
        f"Showing original text]\n{cleaned}"
    )
    return fallback_msg, "offline_fallback"


def translate_text(text, target_language="hi", source_language=None):
    """Translate text into target_language, guaranteed not to crash."""
    translated, _ = translate_text_with_status(
        text, target_language=target_language, source_language=source_language
    )
    return translated


def _word_shingles(text, k=5):
    words = re.findall(r"[^\W\d_]+", text.lower(), re.UNICODE)
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


# High-signal AI/LLM linguistic fingerprints (phrase -> weight)
AI_ASSISTANT_OPENINGS = [
    r"^\s*(?:certainly|sure|of course|absolutely)[!,.\s]",
    r"\bhere\s+(?:is|are)\s+(?:a|an|some|the)\b",
    r"\bbelow\s+(?:is|are)\s+(?:a|an|some|the)\b",
    r"\bas\s+an\s+ai\b",
    r"\bas\s+a\s+(?:large\s+)?language\s+model\b",
]

AI_ASSISTANT_CLOSINGS = [
    r"\bif\s+you\s+(?:tell\s+me|let\s+me\s+know|share|specify|provide)\b",
    r"\bif\s+you(?:'d|\s+would)\s+like\b",
    r"\bif\s+you\s+want,?\s+i\s+can\b",
    r"\bi\s+can\s+(?:provide|give\s+you|help\s+you|tailor|create|summarize|generate|offer)\b",
    r"\bwould\s+you\s+like\s+me\s+to\b",
    r"\blet\s+me\s+know\s+if\s+you\b",
    r"\bfeel\s+free\s+to\s+ask\b",
    r"\bhope\s+this\s+helps\b",
    r"\bhappy\s+to\s+help\b",
    r"\bpreferred\s+angle\b",
    r"\breading\s+level\b",
]

AI_PHRASE_WEIGHTS = {
    "delve into": 8.0,
    "delving into": 8.0,
    "in today's rapidly evolving": 10.0,
    "rapidly evolving": 6.0,
    "ever-evolving": 6.5,
    "plays a pivotal role": 7.5,
    "pivotal role": 6.0,
    "crucial role": 5.0,
    "it is important to note": 7.5,
    "it's important to note": 7.5,
    "it is worth noting": 7.0,
    "it's worth noting": 7.0,
    "a testament to": 7.0,
    "tapestry of": 8.0,
    "transformative impact": 6.5,
    "transformative potential": 6.5,
    "comprehensive overview": 6.5,
    "comprehensive guide": 6.5,
    "key takeaways": 6.5,
    "underscores the": 5.5,
    "highlights the importance": 6.0,
    "sheds light on": 5.0,
    "paves the way": 5.5,
    "at the forefront of": 5.5,
    "double-edged sword": 6.0,
    "holistic approach": 6.5,
    "harnessing the power": 7.0,
    "paradigm shift": 6.0,
    "ethical implications": 5.5,
    "societal impact": 5.5,
    "myriad of": 6.0,
    "plethora of": 6.0,
    "landscape of": 5.0,
    "realm of": 5.5,
    "serves as a": 4.5,
    "stands as a": 4.5,
    "game-changer": 5.5,
    "game-changing": 5.5,
    "cutting-edge": 4.5,
    "multifaceted": 6.0,
    "nuanced": 4.5,
    "seamlessly": 5.0,
    "fostering": 4.5,
    "leveraging": 4.5,
    "navigating the": 5.5,
    "revolutionizing": 5.0,
    "empowering": 4.0,
    "streamlining": 4.5,
    "in conclusion": 6.0,
    "to summarize": 5.5,
    "in summary": 5.5,
    "overall,": 4.0,
    "ultimately,": 4.0,
    "furthermore,": 4.5,
    "moreover,": 5.0,
    "additionally,": 4.5,
    "consequently,": 4.5,
    "notably,": 4.0,
    "importantly,": 4.5,
    "nonetheless,": 4.0,
    "in addition,": 3.5,
    "as a result,": 3.0,
    "on the other hand,": 3.5,
    "not only": 3.0,
    "but also": 3.0,
    "shaping the future": 5.5,
    "shaping our": 4.5,
    "wide range of": 3.5,
    "significant impact": 3.5,
    "growing importance": 4.0,
    "raises important questions": 5.5,
    "poses significant challenges": 5.5,
    "critical challenges": 5.0,
    "key challenges": 4.5,
    "ethical considerations": 5.5,
    "governance frameworks": 5.5,
    "real-world applications": 4.5,
    "looking ahead,": 6.0,
    "rapidly reshaping": 6.5,
    "reshaping how": 5.0,
    "transforming how": 5.0,
    "transforming the way": 5.5,
    "redefining how": 5.5,
    "responsible adoption": 5.5,
    "indispensable part": 5.5,
    "continues to evolve": 5.5,
    "remains to be seen": 5.0,
    "broader implications": 5.0,
    "long-term implications": 5.0,
    "meaningful progress": 4.5,
    "tangible benefits": 5.0,
    "drive innovation": 4.5,
    "balance innovation": 5.5,
    "cannot replace human": 5.5,
    "human judgment": 4.5,
    "unlock new": 4.5,
    "new era of": 5.0,
    "while reducing": 4.0,
    "while ensuring": 4.5,
    "before scaling": 4.0,
    "ensure patient safety": 4.5,
}

AI_CONTRACTION_RE = re.compile(
    r"\b(?:don't|can't|won't|isn't|aren't|wasn't|weren't|haven't|hasn't|hadn't|"
    r"didn't|doesn't|wouldn't|couldn't|shouldn't|i'm|you're|we're|they're|it's|that's|there's)\b",
    re.IGNORECASE,
)


def detect_ai_content(raw_text, english_text=None):
    """
    Multi-signal AI-generated content detector combining:
      1. Direct LLM / ChatGPT artifacts (assistant closings/openings, inline citations, markdown bullets, em-dashes)
      2. Curated LLM lexical & discourse phrase fingerprints
      3. Stylometric burstiness (sentence-length variance, triad cadence, contraction scarcity)
    Works completely offline and returns a calibrated 0-100 AI likelihood score with transparent reasons.
    """
    raw = raw_text if isinstance(raw_text, str) else ""
    prose = clean_text(english_text if english_text else raw)
    if not prose:
        return {
            "ai_score": 0.0,
            "is_ai_likely": False,
            "verdict": "Insufficient Text",
            "signals": [],
        }

    # Strip URLs for word/sentence stats so link tokens don't distort sentence-length burstiness
    prose_no_urls = re.sub(r"https?://\S+", " ", prose)
    prose_no_urls = re.sub(r"\[(\d+)\]", " ", prose_no_urls)
    prose_lower = prose_no_urls.lower()
    words = re.findall(r"[a-zA-Z0-9']+", prose_no_urls)
    word_count = len(words)

    score = 0.0
    signals = []

    # --- 1. Direct LLM / ChatGPT Formatting & Conversational Artifacts ---
    artifact_score = 0.0

    # ChatGPT / Perplexity inline markdown citations like [1](https://...) or utm_source=chatgpt
    md_citations = re.findall(r"\[[^\]]{1,50}\]\(https?://[^)]+\)", raw)
    if md_citations:
        artifact_score += min(32.0, 18.0 + 4.0 * len(md_citations))
        signals.append(f"LLM-style inline markdown citation links detected ({len(md_citations)} found)")

    if re.search(r"utm_source=(?:chatgpt|openai|perplexity|copilot)", raw, re.IGNORECASE):
        artifact_score += 40.0
        signals.append("Direct ChatGPT/AI referral URL tag (utm_source) detected")

    # Assistant closing / interactive follow-up offer
    closing_hits = []
    tail_window = prose_lower[-600:]
    for pat in AI_ASSISTANT_CLOSINGS:
        m = re.search(pat, tail_window, re.IGNORECASE)
        if m:
            closing_hits.append(m.group(0).strip())
    if closing_hits:
        artifact_score += min(38.0, 24.0 + 7.0 * (len(closing_hits) - 1))
        signals.append(f"Conversational AI closing/offer phrase detected ('{closing_hits[0]}')")

    # Assistant opening phrase
    head_window = prose_lower[:250]
    opening_hits = []
    for pat in AI_ASSISTANT_OPENINGS:
        m = re.search(pat, head_window, re.IGNORECASE)
        if m:
            opening_hits.append(m.group(0).strip())
    if opening_hits:
        artifact_score += 18.0
        signals.append(f"Conversational AI opening phrase detected ('{opening_hits[0]}')")

    # Markdown bold lead-ins (**Heading:**) or structured bullet + em-dash summaries (• Title — desc)
    bold_headers = re.findall(r"\*\*[^*\n]{2,60}\*\*", raw)
    bullet_lines = re.findall(r"(?:^|\n)\s*(?:[•\-\*]|\d+\.)\s+[^\n]+", raw)
    em_dashes = raw.count("—") + raw.count(" — ")

    if len(bold_headers) >= 2:
        artifact_score += min(20.0, 8.0 + 3.0 * len(bold_headers))
        signals.append(f"Markdown bold section formatting detected ({len(bold_headers)} bold labels)")

    if len(bullet_lines) >= 3 and (em_dashes >= 2 or len(bold_headers) >= 2 or len(md_citations) >= 1):
        artifact_score += 18.0
        signals.append(f"AI-style structured bulleted digest ({len(bullet_lines)} bullet items with descriptors)")

    if word_count >= 40 and em_dashes >= 3:
        em_per_100 = (em_dashes / max(1, word_count)) * 100.0
        if em_per_100 >= 1.2:
            artifact_score += min(16.0, em_per_100 * 5.0)
            signals.append(f"Elevated em-dash ('—') frequency ({em_dashes} occurrences)")

    score += min(82.0, artifact_score)

    # --- 2. Lexical & Phrasal LLM Fingerprints ---
    matched_phrases = []
    phrase_weight_sum = 0.0
    for phrase, weight in AI_PHRASE_WEIGHTS.items():
        pat = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
        if re.search(pat, prose_lower):
            matched_phrases.append((weight, phrase))
            phrase_weight_sum += weight

    # "not only ... but also" pair bonus
    if "not only" in prose_lower and "but also" in prose_lower:
        phrase_weight_sum += 5.0

    if matched_phrases:
        matched_phrases.sort(reverse=True)
        # Scale by density so a huge article with 1 common transition isn't over-penalized
        length_norm = max(1.0, word_count / 180.0)
        phrase_score = min(44.0, (phrase_weight_sum / math.sqrt(length_norm)) * 1.5)
        if len(matched_phrases) >= 2 or phrase_weight_sum >= 7.0:
            score += phrase_score
            top_examples = ", ".join(f"'{p}'" for _, p in matched_phrases[:4])
            signals.append(f"Characteristic AI phrasing ({len(matched_phrases)} matches: {top_examples})")

    # --- 3. Stylometric Burstiness & Structural Cadence ---
    sentences = [s for s in tokenize_sentences(prose_no_urls) if len(s.split()) >= 4]
    sent_lengths = [len(s.split()) for s in sentences]

    if len(sent_lengths) >= 4:
        mean_len = sum(sent_lengths) / len(sent_lengths)
        variance = sum((l - mean_len) ** 2 for l in sent_lengths) / len(sent_lengths)
        std_len = math.sqrt(variance)
        cv = std_len / mean_len if mean_len > 0 else 1.0

        # Uniform AI-like pacing in the classic 13-28 word LLM range
        if 13.0 <= mean_len <= 28.0:
            if cv < 0.25:
                score += 18.0
                signals.append(f"Very low sentence-length burstiness (CV={cv:.2f}, highly uniform pacing)")
            elif cv < 0.36:
                score += 10.0
                signals.append(f"Low sentence-length burstiness (CV={cv:.2f}, uniform cadence)")

        # Paragraph / sentence discourse-starter repetition
        formal_starters = (
            "furthermore", "moreover", "additionally", "however", "overall",
            "ultimately", "notably", "importantly", "consequently", "in addition",
            "in conclusion", "in summary", "meanwhile", "looking ahead",
        )
        starter_hits = sum(
            1 for s in sentences if s.lower().startswith(formal_starters)
        )
        if starter_hits >= 2 and (starter_hits / len(sentences)) >= 0.18:
            score += min(15.0, starter_hits * 5.0)
            signals.append(f"Frequent formal transition openers ({starter_hits}/{len(sentences)} sentences)")

    # "Rule of three" parallel triad cadence (e.g. "X, Y, and Z" with 1-4 word items)
    triads = re.findall(
        r"\b[A-Za-z-]+(?:\s+[A-Za-z-]+){0,3},\s+[A-Za-z-]+(?:\s+[A-Za-z-]+){0,3},\s+and\s+[A-Za-z-]+(?:\s+[A-Za-z-]+){0,3}\b",
        prose_no_urls,
    )
    if len(triads) >= 2 and (len(triads) / max(1.0, word_count / 160.0)) >= 1.5:
        score += min(15.0, len(triads) * 4.5)
        signals.append(f"Repetitive 'rule-of-three' parallel phrasing ({len(triads)} triads)")

    # Generic unattributed authority phrasing without any direct quotes (common in AI-generated news essays)
    generic_authorities = re.findall(
        r"\b(?:experts|analysts|researchers|administrators|leaders|associations|policymakers|stakeholders|critics|advocates)\s+"
        r"(?:expect|emphasize|warn|argue|suggest|note|believe|say|point|have\s+called)\b",
        prose_lower,
    )
    has_direct_quote = bool(re.search(r'["“][^"”]{12,}["”]', raw))
    if word_count >= 100 and len(generic_authorities) >= 2 and not has_direct_quote:
        score += min(12.0, 5.0 + 3.0 * len(generic_authorities))
        signals.append(
            f"Generic unattributed authority phrasing without direct quotes ({len(generic_authorities)} instances)"
        )

    # Contraction scarcity in longer prose (combined with other AI signals)
    if word_count >= 110 and score >= 12.0 and not AI_CONTRACTION_RE.search(prose_no_urls):
        score += 7.0
        signals.append("Zero contractions across long-form prose (formal AI tone)")

    # Calibrate final probability 0 - 98%
    ai_score = round(max(0.0, min(98.0, score)), 1)

    if ai_score >= 60.0:
        verdict = "Likely AI-Generated"
        is_ai_likely = True
    elif ai_score >= 30.0:
        verdict = "Mixed / Possibly AI-Assisted"
        is_ai_likely = True
    else:
        verdict = "Likely Human-Written"
        is_ai_likely = False

    return {
        "ai_score": ai_score,
        "is_ai_likely": is_ai_likely,
        "verdict": verdict,
        "signals": signals,
    }


def _extract_web_check_phrases(text, max_phrases=4):
    """Pick distinctive 5-6 word phrases from different parts of the text for web overlap checks."""
    no_urls = re.sub(r"https?://\S+", " ", text)
    sentences = tokenize_sentences(no_urls)
    candidates = []
    for sent in sentences:
        words = re.findall(r"[A-Za-z0-9'-]+", sent)
        if len(words) < 6:
            continue
        # Slide 6-word windows and pick the one richest in non-stopword content words
        best_phrase = None
        best_content = 0
        for start in range(0, len(words) - 5):
            window = words[start : start + 6]
            content = sum(1 for w in window if w.lower() not in STOPWORDS and len(w) >= 4)
            if content > best_content:
                best_content = content
                best_phrase = " ".join(window)
        if best_phrase and best_content >= 3:
            candidates.append(best_phrase)

    if not candidates:
        return []
    if len(candidates) <= max_phrases:
        return candidates

    # Spread samples evenly across the document
    step = (len(candidates) - 1) / float(max_phrases - 1)
    selected = []
    seen = set()
    for i in range(max_phrases):
        p = candidates[int(round(i * step))]
        if p not in seen:
            seen.add(p)
            selected.append(p)
    return selected


def _check_wikipedia_web_overlap(text):
    """
    Query the public Wikipedia Search API for exact-phrase overlap.
    Fast (<1.5s parallel), no CAPTCHA, skips cleanly when offline.
    Returns (web_match_percent, matched_urls, checked_online_bool).
    """
    if os.environ.get("NLP_OFFLINE_MODE", "").lower() in ("1", "true", "yes"):
        return 0.0, [], False

    phrases = _extract_web_check_phrases(text, max_phrases=3)
    if not phrases:
        return 0.0, [], False

    import requests

    headers = {"User-Agent": "NLPNewsApp/1.0 (Context-Aware News Summarization)"}

    def _query_one(phrase):
        try:
            resp = requests.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": f'"{phrase}"',
                    "format": "json",
                    "srlimit": 2,
                },
                headers=headers,
                timeout=3.5,
            )
            if resp.status_code != 200:
                return False, []
            data = resp.json()
            hits = data.get("query", {}).get("search", [])
            urls = []
            for item in hits:
                title = item.get("title")
                if title:
                    urls.append("https://en.wikipedia.org/wiki/" + title.replace(" ", "_"))
            return True, urls
        except Exception:
            return False, []

    checked_any = False
    matched_count = 0
    matched_urls = []

    try:
        with ThreadPoolExecutor(max_workers=len(phrases)) as pool:
            results = list(pool.map(_query_one, phrases))
        for ok, urls in results:
            if ok:
                checked_any = True
            if urls:
                matched_count += 1
                for u in urls:
                    if u not in matched_urls:
                        matched_urls.append(u)
    except Exception:
        return 0.0, [], False

    if not checked_any:
        return 0.0, [], False

    web_pct = round((matched_count / len(phrases)) * 100.0, 1)
    return web_pct, matched_urls[:5], True


def check_plagiarism(text, source_label=None, ai_detection=None):
    """
    Comprehensive Originality, AI-Detection & Plagiarism check:
      1. Live exact-phrase web match via Wikipedia API (when online)
      2. Embedded external URL / citation detection inside pasted text
      3. Internal sentence / n-gram repetition
      4. Session-history n-gram overlap
      5. Combined originality score incorporating AI-generation likelihood so AI-generated
         articles are never falsely reported as 100% original.
    """
    raw = text if isinstance(text, str) else ""
    cleaned = clean_text(raw)
    if not cleaned:
        return {
            "plagiarized": False,
            "plagiarism_score": 0.0,
            "ai_score": 0.0,
            "ai_verdict": "Insufficient Text",
            "ai_signals": [],
            "sources": [],
            "originality_score": 100.0,
            "web_checked": False,
            "details": "No content to analyze.",
        }

    ai_info = ai_detection if isinstance(ai_detection, dict) else detect_ai_content(raw, cleaned)
    ai_score = float(ai_info.get("ai_score", 0.0))

    # 1. Detect embedded external URLs pasted inside the text (e.g., ChatGPT web-search citations)
    embedded_urls = []
    for u in re.findall(r"https?://[^\s\)\]>\"']+", raw):
        u_clean = u.rstrip(".,;:!?")
        if u_clean not in embedded_urls:
            embedded_urls.append(u_clean)

    # 2. Internal sentence repetition
    prose_no_urls = re.sub(r"https?://\S+", " ", cleaned)
    words = re.findall(r"[^\W\d_]+", prose_no_urls.lower(), re.UNICODE)
    sentences = tokenize_sentences(prose_no_urls)

    norm_sents = [re.sub(r"\W+", " ", s.lower()).strip() for s in sentences if len(s.split()) >= 4]
    unique_sents = set(norm_sents)
    internal_dup_pct = 0.0
    if norm_sents:
        internal_dup_pct = round(((len(norm_sents) - len(unique_sents)) / len(norm_sents)) * 100.0, 1)

    # 3. Session history n-gram overlap
    shingles = _word_shingles(prose_no_urls, k=5)
    text_hash = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:12]

    session_overlap_pct = 0.0
    matched_sources = []
    if shingles and len(words) >= 15:
        for prev_hash, entry in _article_history.items():
            # Do not flag identical re-submission of the exact same article as self-plagiarism
            # (e.g., when a user tests the same article in French, then Hindi, then Chinese)
            if prev_hash == text_hash:
                continue
            prev_shingles = entry["shingles"]
            if not prev_shingles:
                continue
            overlap = (len(shingles & prev_shingles) / max(1, len(shingles))) * 100.0
            if overlap > session_overlap_pct:
                session_overlap_pct = round(overlap, 1)
            if overlap >= 45.0:
                label = entry["label"]
                if label and label not in matched_sources:
                    matched_sources.append(label)

    existing = _article_history.get(text_hash)
    if existing and existing.get("label") and not source_label:
        label = existing["label"]
    else:
        label = source_label if source_label else f"Previously processed article (#{text_hash[:6]})"
    _cache_set(
        _article_history,
        text_hash,
        {"shingles": shingles, "label": label},
        _ARTICLE_HISTORY_MAX,
    )

    # 4. Live web exact-phrase match (Wikipedia public API)
    web_pct, web_urls, web_checked = _check_wikipedia_web_overlap(prose_no_urls)
    for u in web_urls:
        if u not in matched_sources:
            matched_sources.append(u)

    # Include embedded external URLs as referenced sources (don't count source_label itself)
    external_ref_urls = [u for u in embedded_urls if u != source_label]
    embedded_ref_pct = min(45.0, len(external_ref_urls) * 10.0) if len(external_ref_urls) >= 2 else 0.0
    for u in external_ref_urls[:6]:
        if u not in matched_sources:
            matched_sources.append(u)

    plagiarism_score = round(
        max(web_pct, session_overlap_pct, internal_dup_pct, embedded_ref_pct), 1
    )

    # Combined originality accounts for BOTH web/source overlap AND AI generation likelihood
    combined_risk = max(plagiarism_score, ai_score * 0.90) + 0.10 * min(plagiarism_score, ai_score)
    originality_score = round(max(0.0, min(100.0, 100.0 - combined_risk)), 1)

    plagiarized = (
        web_pct >= 30.0
        or session_overlap_pct >= 45.0
        or internal_dup_pct >= 35.0
        or ai_score >= 60.0
        or embedded_ref_pct >= 30.0
    )

    detail_parts = []
    if web_pct >= 30.0:
        detail_parts.append(f"Web exact-phrase match detected ({web_pct}% of sampled phrases matched Wikipedia).")
    if session_overlap_pct >= 45.0:
        detail_parts.append(f"High overlap ({session_overlap_pct}%) with a previously submitted article.")
    if internal_dup_pct >= 35.0:
        detail_parts.append(f"High internal sentence repetition ({internal_dup_pct}% repeated sentences).")
    if len(external_ref_urls) >= 2:
        detail_parts.append(f"Contains {len(external_ref_urls)} embedded third-party web source URLs.")
    if ai_score >= 60.0:
        detail_parts.append(f"Strong AI-generated content signals detected ({ai_score}% likelihood).")
    elif ai_score >= 30.0:
        detail_parts.append(f"Moderate AI-assisted writing patterns detected ({ai_score}% likelihood).")

    if not detail_parts:
        detail_parts.append(f"Text appears original and human-written (Originality Score: {originality_score}%).")

    return {
        "plagiarized": plagiarized,
        "plagiarism_score": plagiarism_score,
        "ai_score": ai_score,
        "ai_verdict": ai_info.get("verdict", "Likely Human-Written"),
        "ai_signals": ai_info.get("signals", []),
        "sources": matched_sources,
        "originality_score": originality_score,
        "web_checked": web_checked,
        "details": " ".join(detail_parts),
    }


def process_news(text, target_language="fr", topic=None, translate_stage="after", source_url=None):
    """
    End-to-end context-aware news translation and topic-based summarization pipeline.
    Works reliably for short/long articles, any language, online or offline.
    """
    cleaned = clean_text(text)
    target_lang = normalize_language_code(target_language)
    stage = translate_stage if translate_stage in ("after", "before") else "after"

    if not cleaned:
        empty_ai = detect_ai_content("")
        return {
            "detected_topic": "general",
            "source_language": "en",
            "target_language": target_lang,
            "translate_stage": stage,
            "english_summary": "",
            "short_summary": "",
            "translated": "",
            "translated_summary": "",
            "keywords": [],
            "ai_detection": empty_ai,
            "plagiarism": check_plagiarism("", ai_detection=empty_ai),
            "translation_status": "empty",
            "stats": {"original_words": 0, "summary_words": 0, "compression_ratio": 0},
        }

    source_lang = detect_language(cleaned)

    # Cap full-text translation input to keep web requests snappy even for huge articles
    full_for_translation = cleaned
    full_truncated = False
    if len(full_for_translation) > 6000:
        sliced = full_for_translation[:6000]
        full_for_translation = sliced.rsplit(" ", 1)[0] if " " in sliced[100:] else sliced
        full_truncated = True

    # Prepare English working text when source is non-English
    english_text = cleaned
    en_status = "same_language"
    if source_lang != "en":
        en_candidate, en_status = translate_text_with_status(
            full_for_translation, target_language="en", source_language=source_lang
        )
        if en_status != "offline_fallback" and en_candidate:
            english_text = en_candidate

    # Topic detection (user-specified or auto-detected)
    requested_topic = None if (not topic or str(topic).strip().lower() == "auto") else str(topic).strip().lower()
    detected_topic = requested_topic or detect_topic(english_text)

    # Generate English topic-focused summary & short executive brief
    en_summary = summarize_text(english_text, topic=detected_topic)
    brief_summary = short_summary(english_text, topic=detected_topic)
    keywords = extract_keywords(en_summary or english_text, top_n=8)

    # Non-English -> English special case: reuse already-translated English copy & keep true status
    if target_lang == "en" and source_lang != "en":
        if en_status == "offline_fallback":
            translated_full, trans_status = translate_text_with_status(
                full_for_translation, target_language="en", source_language=source_lang
            )
            translated_summary = translated_full
        else:
            translated_full = english_text
            translated_summary = en_summary
            trans_status = en_status
    elif stage == "before":
        # Translate article FIRST, then summarize directly in the target language
        translated_full, trans_status = translate_text_with_status(
            full_for_translation, target_language=target_lang, source_language=source_lang
        )
        if trans_status == "offline_fallback":
            translated_summary = translated_full
        else:
            # Align English topic boosts onto translated sentences when counts match
            en_sents = tokenize_sentences(english_text)
            tr_sents = tokenize_sentences(translated_full)
            aligned_boosts = (
                _compute_topic_boosts(en_sents, topic=detected_topic)
                if len(en_sents) == len(tr_sents) and len(tr_sents) > 0
                else None
            )
            translated_summary = summarize_text(
                translated_full, topic=detected_topic, external_topic_boosts=aligned_boosts
            )
    else:
        # Default ('after'): Summarize first with topic focus, then translate
        translated_summary, trans_status = translate_text_with_status(
            en_summary,
            target_language=target_lang,
            source_language="en" if (source_lang == "en" or en_status != "offline_fallback") else source_lang,
        )
        # If the article is already short (same as summary), reuse translated_summary to save time
        if full_for_translation.strip() == en_summary.strip() and source_lang == "en":
            translated_full = translated_summary
        else:
            translated_full, full_status = translate_text_with_status(
                full_for_translation, target_language=target_lang, source_language=source_lang
            )
            if trans_status == "offline_fallback":
                trans_status = full_status

    if full_truncated and trans_status != "offline_fallback":
        translated_full = translated_full + " ..."

    # Run AI detection using BOTH raw formatting (bullets/citations/markdown) and English prose
    ai_detection = detect_ai_content(text, english_text=english_text)
    plagiarism = check_plagiarism(text, source_label=source_url, ai_detection=ai_detection)

    orig_words = _count_units(cleaned)
    sum_words = _count_units(en_summary)
    compression = round((1 - (sum_words / orig_words)) * 100) if orig_words > 0 else 0
    compression = max(0, min(99, compression))

    return {
        "detected_topic": detected_topic,
        "source_language": source_lang,
        "target_language": target_lang,
        "translate_stage": stage,
        "english_summary": en_summary,
        "short_summary": brief_summary,
        "translated": translated_full,
        "translated_summary": translated_summary,
        "keywords": keywords,
        "ai_detection": ai_detection,
        "plagiarism": plagiarism,
        "translation_status": trans_status,
        "stats": {
            "original_words": orig_words,
            "summary_words": sum_words,
            "compression_ratio": compression,
        },
    }
