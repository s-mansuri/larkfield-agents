# The search backend behind the research tools. MockBackend searches the local fictional corpus,
# so the desk runs with no web access. To run against real search later, give the web_search
# subagent the built-in WebSearch and WebFetch tools instead of these MCP tools (see agents.py);
# the findings contract, the coordinator and the hooks do not change.
import json
import os
import re
from pathlib import Path

CORPUS = Path(__file__).parent / "corpus"
STOP = set("a an and are as at be by for from has have how in is it its of on or that the this to was what "
           "were which who will with ai".split())


def _tokens(text):
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]


class SourceUnavailable(Exception):
    """A simulated access failure (timeout), distinct from 'searched and found nothing'."""


class MockBackend:
    def __init__(self, corpus_dir=CORPUS, fail=None):
        self.web = json.loads((corpus_dir / "web.json").read_text())
        self.docs = json.loads((corpus_dir / "docs.json").read_text())
        # RESEARCH_FAIL=search_web makes that tool time out (lesson 4.7 builds on this)
        self.fail = set(filter(None, (fail if fail is not None else os.environ.get("RESEARCH_FAIL", "")).split(",")))

    @staticmethod
    def _score(query, text):
        q = set(_tokens(query))
        return len(q & set(_tokens(text)))

    def search_web(self, query, max_results=5):
        if "search_web" in self.fail:
            raise SourceUnavailable(f"web search timed out after 30s for query {query!r}")
        scored = sorted(((self._score(query, s["title"] + " " + s["text"]), s) for s in self.web),
                        key=lambda x: (-x[0], x[1]["id"]))
        return [{"url": s["url"], "title": s["title"], "publisher": s["publisher"],
                 "published": s["published"], "snippet": s["text"][:160]}
                for score, s in scored[:max_results] if score > 0]

    def fetch_page(self, url):
        for s in self.web:
            if s["url"] == url:
                return {k: s[k] for k in ("url", "title", "publisher", "published", "text")}
        return None

    def search_documents(self, query, max_results=5):
        if "search_documents" in self.fail:
            raise SourceUnavailable(f"document index unavailable for query {query!r}")
        hits = []
        for d in self.docs:
            for page, text in d["pages"].items():
                score = self._score(query, d["name"] + " " + text)
                if score > 0:
                    hits.append((score, d, page, text))
        hits.sort(key=lambda h: (-h[0], h[1]["id"], int(h[2])))
        return [{"doc_id": d["id"], "document": d["name"], "publisher": d["publisher"],
                 "published": d["published"], "page": int(page), "snippet": text[:160]}
                for _, d, page, text in hits[:max_results]]

    def read_document_page(self, doc_id, page):
        for d in self.docs:
            if d["id"] == doc_id and str(page) in d["pages"]:
                return {"doc_id": doc_id, "document": d["name"], "publisher": d["publisher"],
                        "published": d["published"], "page": int(page), "text": d["pages"][str(page)]}
        return None

    def known_source(self, source):
        """Does a finding's source exist? Used to reject invented citations."""
        if source.get("url"):
            return any(s["url"] == source["url"] for s in self.web)
        return any(d["name"] == source.get("document") and str(source.get("page")) in d["pages"]
                   for d in self.docs)

    def facets_of(self, source):
        """Answer key only (scoring and the offline simulation). No agent ever sees facet tags."""
        if source.get("url"):
            return next((s["facets"] for s in self.web if s["url"] == source["url"]), [])
        return next((d["facets"] for d in self.docs if d["name"] == source.get("document")), [])
