"""Çevrimdışı testler: backend klasöründe python -m unittest test_case_index"""
import json
import tempfile
import unittest
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import Mock, patch

from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage, messages_from_dict, messages_to_dict

from case_index import build_index, candidates, case_counts, focused_query
from config import settings
from retrieval import docs_to_citations, format_docs, search


class CaseIndexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for key, val in (("chroma_persist_dir", root / "chroma"), ("case_index_enabled", True)):
            original = getattr(settings, key)
            setattr(settings, key, val)
            self.addCleanup(setattr, settings, key, original)
        self.data = root / "input.jsonl"
        self.record = {
            "premise": "Kıdem tazminatı talebi. mail@example.org 12345678901",
            "hypothesis": "Uydurma hüküm",
            "label": "contradiction",
        }
        self.data.write_text(json.dumps(self.record) + "\n", encoding="utf8")
        self.store = Mock()
        self.store.similarity_search_with_relevance_scores.return_value = []
        model = Mock()
        model.embed_query.return_value = [1.0, 0.0]
        model.embed_documents.side_effect = lambda texts: [[0.8, 0.6] for _ in texts]
        for func, result in (("get_embeddings", model), ("get_vectorstore", self.store)):
            mock = patch("retrieval." + func, return_value=result)
            mock.start()
            self.addCleanup(mock.stop)

    def test_dedup_redaction_and_no_hypothesis(self):
        self.assertEqual(build_index((self.data, self.data)), (1, 1))
        self.assertEqual(case_counts(), (1, 1))
        docs = [doc for doc, _ in search("KIDEM TAZMINATI", score_threshold=0.45)]
        self.assertEqual(len(docs), 1)
        context = format_docs(docs)
        self.assertIn("Kıdem tazminatı", context)
        for value in ("Uydurma", "contradiction", "12345678901", "mail@example.org"):
            self.assertNotIn(value, context)
        self.assertFalse(candidates("uydurma", 5))
        cards = docs_to_citations(docs)
        self.assertIn("kesiti", cards[0]["law_article_ref"])
        self.assertIn(docs[0].metadata["metin_kimligi"], cards[0]["article_title"])

    def test_dry_run_and_failed_rebuild(self):
        self.assertEqual(build_index((self.data,), dry_run=True), (1, 1))
        self.assertFalse(settings.case_index_path.exists())
        build_index((self.data,))
        original = settings.case_index_path.read_bytes()
        self.data.write_text('{"hypothesis":"hata"}\n', encoding="utf8")
        with self.assertRaises(ValueError):
            build_index((self.data,))
        self.assertEqual(original, settings.case_index_path.read_bytes())

    def test_filters_threshold_and_fallback(self):
        self.assertEqual(search("kıdem tazminatı"), [])
        build_index((self.data,))
        self.assertEqual(search("kıdem tazminatı", source="Anayasa"), [])
        self.assertEqual(search("kıdem tazminatı", score_threshold=0.99), [])
        self.assertEqual(search('""" OR *'), [])
        self.assertEqual(search("TCK 81"), [])
        settings.case_index_enabled = False
        original = [(Document(page_content="Metin", metadata={"source": "Anayasa"}), 0.9)]
        self.store.similarity_search_with_relevance_scores.return_value = original
        self.assertEqual(search("kıdem tazminatı", score_threshold=0.45), original)

    def test_article_filter(self):
        doc = Document(page_content="Madde 36", metadata={"source": "Anayasa", "madde_no": "Madde 36"})
        self.store.similarity_search_with_relevance_scores.return_value = [(doc, 0.2)]
        self.assertEqual(search("Anayasa m.36 nedir?"), [(doc, 1.0)])
        filters = self.store.similarity_search_with_relevance_scores.call_args.kwargs["filter"]
        self.assertIn({"madde_no": "Madde 36"}, filters["$and"])

    def test_supplemental_section_is_separate(self):
        meta = {"source": "Anayasa", "madde_no": "Madde 10"}
        main = Document(page_content="Ana metin", metadata=meta)
        extra = Document(page_content="Ek metin", metadata={**meta, "kisim": "Ek ve Geçici Hükümler"})
        self.store.similarity_search_with_relevance_scores.return_value = [(extra, 0.9), (main, 0.5)]
        self.assertEqual(search("Anayasanın 10. maddesi nedir?", k=1), [(main, 1.0)])
        self.assertEqual(search("Anayasa geçici madde 10", k=1), [(extra, 1.0)])
        self.assertIn("Ek ve Geçici", docs_to_citations([extra])[0]["law_article_ref"])

    def test_truncated_stream_warning(self):
        import asyncio
        import chat_service
        from langchain_core.messages import AIMessageChunk

        async def chunks(messages):
            yield AIMessageChunk(content="Kısa yanıt")
            yield AIMessageChunk(content="", response_metadata={"finish_reason": "length"})

        async def collect():
            return "".join([token async for token in chat_service.stream_tokens([])])

        with patch.object(chat_service, "get_llm") as llm:
            llm.return_value.astream = chunks
            self.assertIn("tamamlanmadan kesildi", asyncio.run(collect()))

    def test_long_question_keeps_subject_and_original(self):
        build_index((self.data,))
        question = "Kıdem tazminatı hangi şartlarda alınır? Karar kesitlerinde iddia ile hükmü ayır, üç cümleyi geçme."
        unrelated = Document(page_content="Hüküm ve iddia", metadata={"source": "Anayasa"})
        self.store.similarity_search_with_relevance_scores.return_value = [(unrelated, 0.95)]
        docs = search(question, score_threshold=0.45)
        self.assertEqual(len(docs), 1)
        self.assertIn("Kıdem tazminatı", docs[0][0].page_content)
        queries = self.store.similarity_search_with_relevance_scores.call_args_list
        self.assertEqual([call.args[0] for call in queries], ["Kıdem tazminatı", question])

    def test_contract_review_filters_unrelated_sources(self):
        from semantic_router import SemanticRouter, Intent, is_contract_review, CONTRACT_RULES
        from chat_service import build_messages

        heading = "YAZILIM GELİŞTİRME HİZMET SÖZLEŞMESİ"
        contract = heading + "\nMadde 1 - Taraflar\nMadde 2 - Ödeme\nBu sözleşmeyi analiz et."
        self.assertEqual(SemanticRouter.__new__(SemanticRouter).classify_intent(contract), Intent.CONTRACT_ANALYSIS)
        self.assertFalse(is_contract_review("İş sözleşmesinin feshinde ihbar süresi nedir?"))
        self.assertTrue(is_contract_review("İncele:\nKira sözleşmesi"))
        doc = Document(page_content="Yazılım bakım hizmet sözleşmesi", metadata={"source": "Yargı Kararları"})
        false_match = Document(page_content="Hizmet sözleşmesinde yazılı işlere ilişkin gelişen durum",
                               metadata={"source": "Yargı Kararları"})
        related = Document(page_content="Yazılım geliştirme hizmet sözleşmesi", metadata={"source": "Yargı Kararları"})
        self.store.similarity_search_with_relevance_scores.return_value = [
            (false_match, 0.95), (doc, 0.9), (related, 0.7)
        ]
        self.assertEqual(search(contract, contract_review=True, score_threshold=0.45), [(related, 0.7)])
        call = self.store.similarity_search_with_relevance_scores.call_args
        self.assertEqual(call.args[0], heading)
        self.assertEqual(call.kwargs["filter"], {"source": "Yargı Kararları"})
        messages = build_messages(contract, [], None, contract_review=True)
        self.assertIn(CONTRACT_RULES, messages[0].content)
        self.assertEqual(messages[-1].content, contract)
        self.assertNotIn(CONTRACT_RULES, build_messages("Merhaba", [], None)[0].content)

    def test_focus_preserves_numbers_and_meaning(self):
        self.assertEqual(
            focused_query("Kira bedelinin tespiti için sunulan kesitlerde hangi ölçütler geçiyor? İki cümleyle özetle."),
            "Kira bedelinin tespiti",
        )
        self.assertIn("36", focused_query("Anayasa m. 36 ne diyor? Kısaca açıkla."))
        self.assertIn("Fazla mesai", focused_query("Fazla mesai ücreti nedir?"))

    def test_history_round_trip(self):
        import server
        from fastapi.testclient import TestClient

        # PostgreSQL'in tuttuğu LangChain JSON biçimiyle eski ve yeni mesajları oku.
        history = messages_to_dict([HumanMessage(content="Eski soru"), AIMessage(content="Eski yanıt")])
        def append(pool, session_id, messages):
            history.extend(messages_to_dict(messages))

        async def tokens(messages):
            self.assertEqual(messages[-1].content, "Kıdem tazminatı nedir?")
            yield "Test yanıtı [Kaynak 1]"

        build_index((self.data,))
        with ExitStack() as stack:
            stack.enter_context(patch.dict(server.app.dependency_overrides, {server.get_db: lambda: None}))
            stack.enter_context(patch.object(server, "get_pool", return_value=object()))
            stack.enter_context(patch.object(server, "get_or_create_session"))
            stack.enter_context(patch.object(server, "history_messages", side_effect=lambda *_: messages_from_dict(history)))
            stack.enter_context(patch.object(server, "history_append", side_effect=append))
            stack.enter_context(patch.object(server.chat_service, "stream_tokens", tokens))
            client = stack.enter_context(closing(TestClient(server.app)))
            response = client.post("/chat", json={"user_message": "Kıdem tazminatı nedir?"})
            events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
            self.assertEqual([e["type"] for e in events], ["sources", "token", "done"])
            saved = client.get("/sessions/" + events[-1]["session_id"] + "/history").json()
            self.assertEqual([msg["citations"] for msg in saved[:3]], [[], [], []])
            self.assertEqual(saved[3]["citations"], events[0]["citations"])
