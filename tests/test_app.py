import io
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import app as app_module
import nlp_utils as legacy_nlp_utils
from src import nlp_utils


SAMPLE_TECH = (
    "Global semiconductor manufacturers announced a breakthrough in energy-efficient artificial intelligence chips. "
    "Researchers revealed that the new 2-nanometer processor architecture cuts data center power usage by 40 percent "
    "while doubling neural network inference speed. Cloud computing providers across Silicon Valley will deploy the "
    "hardware in next-generation servers next quarter. Industry analysts expect the innovation to accelerate "
    "open-source AI software development for startups worldwide. Cybersecurity engineers also built hardware-level "
    "encryption directly into the chips."
)

SAMPLE_FINANCE = (
    "Global stock markets rallied on Wednesday after the central bank signaled that interest rates could decline "
    "later this year as inflation slows. The benchmark index jumped 2.4 percent following strong quarterly earnings "
    "from major banks. Economists reported steady GDP growth and resilient consumer spending, easing recession fears. "
    "Bond yields slipped as investors moved capital back into equities."
)


class TestNLPNewsApp(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()
        self._old_offline = os.environ.get("NLP_OFFLINE_MODE")
        # Force deterministic offline mode for unit tests (network translation tested separately)
        os.environ["NLP_OFFLINE_MODE"] = "1"
        nlp_utils._article_history.clear()
        nlp_utils._translation_cache.clear()

    def tearDown(self):
        if self._old_offline is None:
            os.environ.pop("NLP_OFFLINE_MODE", None)
        else:
            os.environ["NLP_OFFLINE_MODE"] = self._old_offline

    def test_home_route(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"NLP News App", resp.data)

    def test_about_route(self):
        resp = self.client.get("/about")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"About NLP News App", resp.data)

    def test_health_route(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["status"], "ok")

    def test_legacy_nlp_utils_import_and_functions(self):
        self.assertEqual(legacy_nlp_utils.detect_topic(SAMPLE_TECH), "technology")
        sents = legacy_nlp_utils.tokenize_sentences(SAMPLE_TECH)
        self.assertGreaterEqual(len(sents), 4)
        filtered = legacy_nlp_utils.filter_sentences_by_topic(sents, "technology")
        self.assertTrue(len(filtered) >= 1)
        translated = legacy_nlp_utils.translate_text("Hello world.", "en", "en")
        self.assertEqual(translated, "Hello world.")

    def test_empty_post_redirects_safely(self):
        resp = self.client.post("/", data={"text": "   ", "url": ""}, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Please provide", resp.data)

    def test_standard_text_post_offline_fallback(self):
        resp = self.client.post(
            "/",
            data={
                "text": SAMPLE_TECH,
                "target_lang": "fr",
                "topic": "auto",
                "translate_stage": "after",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Technology", resp.data)
        self.assertIn(b"Offline Fallback Active", resp.data)

    def test_same_language_and_translate_before(self):
        resp = self.client.post(
            "/",
            data={
                "text": SAMPLE_FINANCE,
                "target_lang": "en",
                "topic": "auto",
                "translate_stage": "before",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Finance", resp.data)
        self.assertIn(b"already in", resp.data)

    def test_short_numeric_and_unicode_edge_cases(self):
        for edge_text in [
            "Breaking news",
            "12345 67890 !!! ???",
            "सरकार ने आज नई शिक्षा नीति की घोषणा की। छात्रों को बेहतर डिजिटल सुविधाएं मिलेंगी।",
            "政府今天宣布了一项新的科技政策。研究人员表示人工智能芯片效率提高了40%。",
            "Le gouvernement a annoncé une nouvelle politique économique aujourd'hui.",
        ]:
            result = nlp_utils.process_news(edge_text, target_language="fr")
            self.assertIn("english_summary", result)
            self.assertIn("translated_summary", result)
            self.assertIn("detected_topic", result)
            self.assertIn("plagiarism", result)

    def test_long_article_performance_and_bounds(self):
        long_text = " ".join([SAMPLE_TECH, SAMPLE_FINANCE] * 40)
        result = nlp_utils.process_news(long_text, target_language="en", topic="technology")
        self.assertEqual(result["detected_topic"], "technology")
        self.assertGreater(len(result["english_summary"]), 20)
        self.assertLess(len(result["english_summary"].split()), 220)
        self.assertGreater(len(result["keywords"]), 0)
        # Ensure common stopwords are not in keywords
        for sw in ("about", "their", "which", "would", "could", "after"):
            self.assertNotIn(sw, result["keywords"])

    def test_plagiarism_and_repetition_detection(self):
        repeated = "The central bank announced lower interest rates today. " * 6
        res_rep = nlp_utils.check_plagiarism(repeated)
        self.assertTrue(res_rep["plagiarized"])
        self.assertLess(res_rep["originality_score"], 70.0)

        # Identical re-submission (e.g. re-translating the same article to another language)
        # must NOT falsely self-plagiarize.
        first = nlp_utils.check_plagiarism(SAMPLE_TECH, source_label="https://news.test/tech-1")
        self.assertFalse(first["plagiarized"])
        same_again = nlp_utils.check_plagiarism(SAMPLE_TECH)
        self.assertFalse(same_again["plagiarized"])

        # A distinct article that heavily copies from the previous article MUST trigger overlap.
        copied_variant = SAMPLE_TECH + " Additional closing note added by another author."
        variant_check = nlp_utils.check_plagiarism(copied_variant)
        self.assertTrue(variant_check["plagiarized"])
        self.assertIn("https://news.test/tech-1", variant_check["sources"])

    def test_file_uploads_various_encodings_and_types(self):
        # Windows-1252 encoded file with smart quotes and em-dash
        win_bytes = "The coach said \x93our football team played well\x94 \x97 winning the championship trophy.".encode("latin-1")
        resp = self.client.post(
            "/",
            data={
                "file": (io.BytesIO(win_bytes), "sports_news.txt"),
                "target_lang": "en",
                "topic": "auto",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Sports", resp.data)

        # HTML file upload
        html_bytes = b"<html><body><nav>Menu</nav><article><p>NASA launched a new telescope to study distant planets and galaxies in space.</p></article></body></html>"
        resp_html = self.client.post(
            "/",
            data={"file": (io.BytesIO(html_bytes), "science.html"), "target_lang": "en"},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp_html.status_code, 200)
        self.assertIn(b"Science", resp_html.data)

        # Disallowed file extension
        resp_bad = self.client.post(
            "/",
            data={"file": (io.BytesIO(b"binary"), "malware.exe"), "target_lang": "fr"},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(resp_bad.status_code, 200)
        self.assertIn(b"Unsupported file type", resp_bad.data)

    def test_url_normalization_and_mocked_fetch(self):
        norm, err = app_module.normalize_url("example.com/news")
        self.assertIsNone(err)
        self.assertEqual(norm, "https://example.com/news")

        _, err_bad = app_module.normalize_url("ftp://example.com/file")
        self.assertIsNotNone(err_bad)

        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.headers = {"Content-Type": "text/html; charset=utf-8"}
        fake_resp.encoding = "utf-8"
        fake_resp.text = (
            "<html><head><title>Chip Breakthrough</title></head>"
            "<body><nav>Home Login</nav><article><p>" + SAMPLE_TECH + "</p></article></body></html>"
        )
        fake_resp.raise_for_status = MagicMock()

        with patch("app.requests.get", return_value=fake_resp):
            resp = self.client.post("/", data={"url": "example.com/tech", "target_lang": "en"})
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"Chip Breakthrough", resp.data)
            self.assertIn(b"Technology", resp.data)

    def test_process_json_api(self):
        bad = self.client.post("/process", json={})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.get_json()["status"], "error")

        good = self.client.post(
            "/process",
            json={"text": SAMPLE_TECH, "target_lang": "en", "topic": "auto", "translate_stage": "after"},
        )
        self.assertEqual(good.status_code, 200)
        payload = good.get_json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["detected_topic"], "technology")
        self.assertTrue(len(payload["english_summary"]) > 0)
        self.assertTrue(len(payload["short_summary"]) > 0)
        self.assertTrue(len(payload["keywords"]) > 0)

    def test_mocked_online_translation_pipeline(self):
        os.environ["NLP_OFFLINE_MODE"] = "0"
        with patch("src.nlp_utils._translate_via_googletrans", return_value="Résumé traduit en français."), \
             patch("src.nlp_utils._check_wikipedia_web_overlap", return_value=(0.0, [], True)):
            result = nlp_utils.process_news(SAMPLE_TECH, target_language="fr", translate_stage="after")
            self.assertEqual(result["translation_status"], "ok")
            self.assertEqual(result["translated_summary"], "Résumé traduit en français.")
            self.assertEqual(result["translated"], "Résumé traduit en français.")

    def test_non_english_to_english_status_not_same_language(self):
        os.environ["NLP_OFFLINE_MODE"] = "0"
        hindi_article = "भारत की अर्थव्यवस्था ने इस तिमाही में मजबूत वृद्धि दर्ज की है। केंद्रीय बैंक ने ब्याज दरें स्थिर रखी हैं।"
        with patch(
            "src.nlp_utils._translate_via_googletrans",
            return_value="India's economy recorded strong growth this quarter. The central bank kept interest rates steady.",
        ), patch("src.nlp_utils._check_wikipedia_web_overlap", return_value=(0.0, [], True)):
            result = nlp_utils.process_news(hindi_article, target_language="en", translate_stage="after")
            self.assertEqual(result["source_language"], "hi")
            self.assertEqual(result["target_language"], "en")
            self.assertEqual(result["translation_status"], "ok")
            self.assertIn("economy", result["translated_summary"].lower())

    def test_cjk_summarization_stats_and_keywords(self):
        zh_article = (
            "全球半导体制造商周二宣布在节能人工智能芯片方面取得重大突破。"
            "研究人员表示新型两纳米处理器可以将数据中心功耗降低百分之四十。"
            "同时神经网络推理速度比上一代硬件提高了一倍以上。"
            "多家云计算公司计划在下一季度开始大规模部署这种新服务器。"
            "行业分析师预计这一创新将显著降低初创企业的模型训练成本。"
            "网络安全工程师还在芯片底层内置了全新的硬件级加密防护机制。"
        )
        summary = nlp_utils.summarize_text(zh_article, max_length=60)
        self.assertGreater(len(summary), 10)
        self.assertLess(len(summary), len(zh_article))
        self.assertGreater(nlp_utils._count_units(zh_article), 40)
        kws = nlp_utils.extract_keywords(zh_article, top_n=6)
        self.assertGreater(len(kws), 0)
        self.assertTrue(all(len(k) <= 10 for k in kws))

    def test_two_sentence_short_summary_is_shorter(self):
        two_sents = (
            "The central bank cut interest rates by 25 basis points after inflation eased to two percent. "
            "Regional stock markets climbed modestly in afternoon trading."
        )
        full_sum = nlp_utils.summarize_text(two_sents, topic="finance")
        brief = nlp_utils.short_summary(two_sents, topic="finance")
        self.assertLess(len(brief), len(full_sum))

    def test_url_open_source_link_is_normalized(self):
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.headers = {"Content-Type": "text/html; charset=utf-8"}
        fake_resp.encoding = "utf-8"
        fake_resp.text = "<html><head><title>Tech News</title></head><body><article><p>" + SAMPLE_TECH + "</p></article></body></html>"
        fake_resp.raise_for_status = MagicMock()

        with patch("app.requests.get", return_value=fake_resp):
            resp = self.client.post("/", data={"url": "example.com/tech", "target_lang": "en"})
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b'href="https://example.com/tech"', resp.data)

    def test_ai_detection_catches_chatgpt_with_citations_and_closing(self):
        chatgpt_digest = (
            "Here are some notable articles on artificial intelligence:\n"
            "• MIT Sloan Management Review — Top AI Articles focusing on workflow redesign, hidden coding costs, and predictive models. "
            "[1](https://www.ibm.com/think/topics/artificial-intelligence), [2](https://spectrum.ieee.org/topic/artificial-intelligence/)\n"
            "• Brookings Institution — How artificial intelligence is transforming the world through policy and national security frameworks. "
            "[1](https://www.brookings.edu/articles/how-artificial-intelligence-is-transforming-the-world/)\n"
            "• UNESCO — Global governance frameworks, ethical implications, and policy initiatives for artificial intelligence. "
            "[1](https://www.unesco.org/en/artificial-intelligence)\n"
            "If you tell me your reading level (student, casual, technical, executive) and preferred angle, I can provide more targeted reading materials and summaries."
        )
        res = nlp_utils.process_news(chatgpt_digest, target_language="en")
        self.assertGreaterEqual(res["ai_detection"]["ai_score"], 65.0)
        self.assertEqual(res["ai_detection"]["verdict"], "Likely AI-Generated")
        self.assertTrue(res["plagiarism"]["plagiarized"])
        self.assertLess(res["plagiarism"]["originality_score"], 45.0)
        self.assertGreaterEqual(len(res["plagiarism"]["sources"]), 3)

    def test_ai_detection_catches_clean_chatgpt_prose(self):
        chatgpt_article = (
            "In today's rapidly evolving technological landscape, artificial intelligence plays a pivotal role in reshaping global industries. "
            "Furthermore, it is important to note that generative models are not only streamlining complex workflows, but also fostering innovation across healthcare, finance, and education. "
            "Additionally, researchers highlight the transformative impact of cutting-edge algorithms on data analysis, decision-making, and productivity. "
            "Moreover, organizations are increasingly leveraging holistic approaches to navigate the multifaceted ethical implications of automation. "
            "Ultimately, this paradigm shift underscores the growing importance of comprehensive governance frameworks. "
            "In conclusion, harnessing the power of artificial intelligence remains a testament to human ingenuity while posing significant challenges for policymakers."
        )
        ai_info = nlp_utils.detect_ai_content(chatgpt_article)
        plag_info = nlp_utils.check_plagiarism(chatgpt_article, ai_detection=ai_info)
        self.assertGreaterEqual(ai_info["ai_score"], 60.0)
        self.assertEqual(ai_info["verdict"], "Likely AI-Generated")
        self.assertLess(plag_info["originality_score"], 50.0)

    def test_human_news_stays_low_ai_and_high_originality(self):
        human_news = (
            "Rain delayed the start of Sunday's final by forty minutes. Fans huddled under ponchos while ground crews worked frantically to clear standing water from the outfield. "
            "Once play resumed, captain Maya Patel wasted no time. She smashed two boundaries in the opening over, lifting a quiet crowd straight to its feet. "
            "\"We didn't want to let the weather rattle us,\" Patel told reporters afterward. "
            "Her side held on by eleven runs after a tense last over that saw two wickets fall in three balls."
        )
        ai_info = nlp_utils.detect_ai_content(human_news)
        plag_info = nlp_utils.check_plagiarism(human_news, ai_detection=ai_info)
        self.assertLess(ai_info["ai_score"], 30.0)
        self.assertEqual(ai_info["verdict"], "Likely Human-Written")
        self.assertFalse(plag_info["plagiarized"])
        self.assertGreaterEqual(plag_info["originality_score"], 75.0)

    def test_web_plagiarism_detection_mocked(self):
        os.environ["NLP_OFFLINE_MODE"] = "0"
        wiki_sample = (
            "Artificial intelligence is intelligence exhibited by machines or software in computer science. "
            "It is also the name of the scientific field which studies how to create intelligent computers."
        )
        with patch(
            "src.nlp_utils._check_wikipedia_web_overlap",
            return_value=(100.0, ["https://en.wikipedia.org/wiki/Outline_of_artificial_intelligence"], True),
        ):
            plag = nlp_utils.check_plagiarism(wiki_sample)
            self.assertTrue(plag["plagiarized"])
            self.assertTrue(plag["web_checked"])
            self.assertEqual(plag["plagiarism_score"], 100.0)
            self.assertEqual(plag["originality_score"], 0.0)
            self.assertIn("https://en.wikipedia.org/wiki/Outline_of_artificial_intelligence", plag["sources"])


if __name__ == "__main__":
    unittest.main()
