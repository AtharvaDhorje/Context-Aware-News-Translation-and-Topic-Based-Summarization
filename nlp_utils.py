"""Backward-compatible wrapper around src.nlp_utils."""

from src.nlp_utils import (
    SUPPORTED_LANGUAGES,
    SUPPORTED_TRANSLATION_MODELS,
    TOPICS,
    check_plagiarism,
    chunk_text,
    clean_text,
    detect_ai_content,
    detect_language,
    detect_topic,
    extract_keywords,
    filter_sentences_by_topic,
    process_news,
    short_summary,
    summarize_text,
    tokenize_sentences,
    translate_text as _translate_text,
)


def translate_text(text, src_lang="auto", tgt_lang="fr"):
    """Compatible wrapper supporting both (text, src_lang, tgt_lang) and (text, tgt_lang)."""
    src = None if not src_lang or src_lang == "auto" else src_lang
    return _translate_text(text, target_language=tgt_lang, source_language=src)


__all__ = [
    "SUPPORTED_LANGUAGES",
    "SUPPORTED_TRANSLATION_MODELS",
    "TOPICS",
    "check_plagiarism",
    "chunk_text",
    "clean_text",
    "detect_ai_content",
    "detect_language",
    "detect_topic",
    "extract_keywords",
    "filter_sentences_by_topic",
    "process_news",
    "short_summary",
    "summarize_text",
    "tokenize_sentences",
    "translate_text",
]
