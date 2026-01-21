"""Light Research V2 - Research Agents"""
import asyncio, logging, re, json
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional
from urllib.parse import urlparse
from app.services.light_research.models_v2 import (
    ResearchPhase, ResearchPlan, ResearchState, ResearchEvent, Source, Subtopic, SubtopicFindings,
    create_planning_started_event, create_planning_complete_event, create_subtopic_started_event, create_subtopic_complete_event,
    create_subtopic_search_complete_event, create_subtopic_scrape_complete_event, create_subtopic_compress_complete_event,
)

logger = logging.getLogger(__name__)

@dataclass
class ResearchConfig:
    planner_model: str = "x-ai/grok-4.1-fast"
    researcher_model: str = "x-ai/grok-4.1-fast"
    max_subtopics: int = 4
    min_subtopics: int = 2
    search_results_per_subtopic: int = 5
    max_urls_to_scrape: int = 3
    max_content_length: int = 8000
    max_facts_per_subtopic: int = 8
    max_concurrent_researchers: int = 4
    search_timeout: float = 30.0
    scrape_timeout: float = 30.0
    llm_timeout: float = 60.0

class ResearchPlanner:
    PLANNER_PROMPT = """You are a research query planner. Decompose a query into {min_subtopics}-{max_subtopics} subtopics.
QUERY: {query}
Respond ONLY with JSON: {{"reasoning": "...", "subtopics": [{{"id": "subtopic_1", "title": "...", "description": "...", "search_queries": ["..."], "priority": 1}}]}}"""

    def __init__(self, llm_service, config: ResearchConfig):
        self.llm = llm_service
        self.config = config

    async def create_plan(self, query: str) -> ResearchPlan:
        prompt = self.PLANNER_PROMPT.format(query=query, min_subtopics=self.config.min_subtopics, max_subtopics=self.config.max_subtopics)
        try:
            response = await self.llm.get_completion(messages=[{"role": "user", "content": prompt}], model=self.config.planner_model, temperature=0.3, max_tokens=2000)
            plan_data = self._parse_json(response.get("content", ""))
            subtopics = [Subtopic(id=s.get("id", f"st_{i}"), title=s.get("title", "Topic"), description=s.get("description", ""), search_queries=s.get("search_queries", [query]), priority=s.get("priority", i+1)) for i, s in enumerate(plan_data.get("subtopics", []))]
            if len(subtopics) < self.config.min_subtopics:
                subtopics.append(Subtopic(id="fallback", title="General", description=query, search_queries=[query], priority=99))
            return ResearchPlan(query=query, subtopics=subtopics[:self.config.max_subtopics], reasoning=plan_data.get("reasoning", ""))
        except Exception as e:
            return ResearchPlan(query=query, subtopics=[Subtopic(id="fallback", title="General", description=query, search_queries=[query], priority=1)], reasoning=f"Error: {e}")

    def _parse_json(self, content: str) -> dict:
        try: return json.loads(content)
        except: pass
        m = re.search(r'\{.*\}', content, re.DOTALL)
        if m:
            try: return json.loads(m.group(0))
            except: pass
        return {}

class SubtopicResearcher:
    EXTRACT_PROMPT = """Extract key facts from this content about "{title}". Respond ONLY with JSON: {{"key_facts": ["Fact [1]", ...], "summary": "...", "analysis": "...", "confidence": 0.8}}
CONTENT: {content}"""

    def __init__(self, llm_service, firecrawl_service, config: ResearchConfig):
        self.llm, self.firecrawl, self.config = llm_service, firecrawl_service, config

    async def research_subtopic(
        self,
        subtopic: Subtopic,
        index: int = 0,
        total: int = 1,
        emit_event: Optional[Callable[[ResearchEvent], Awaitable[None]]] = None,
        cumulative_sources: int = 0,
        cumulative_facts: int = 0,
    ) -> SubtopicFindings:
        sources, urls = [], []
        for q in subtopic.search_queries[:2]:
            try:
                r = await self.firecrawl.search_web(query=q, num_results=self.config.search_results_per_subtopic)
                if r.get("success"):
                    for item in r.get("results", []):
                        url = item.get("url", "")
                        if url and url not in urls:
                            urls.append(url)
                            sources.append(Source(url=url, title=item.get("title", ""), snippet=item.get("snippet", ""), domain=urlparse(url).netloc.replace("www.", ""), confidence_score=item.get("metadata", {}).get("confidence_score", 0.5)))
            except: pass

        # Emit search complete event
        if emit_event:
            await emit_event(create_subtopic_search_complete_event(
                subtopic=subtopic, index=index, total=total,
                urls_found=len(urls),
                cumulative_sources=cumulative_sources + len(sources),
                cumulative_facts=cumulative_facts,
            ))

        if not sources:
            return SubtopicFindings(subtopic=subtopic, error="No sources")

        scraped = []
        for i, url in enumerate(urls[:self.config.max_urls_to_scrape]):
            try:
                r = await asyncio.wait_for(self.firecrawl.scrape_url(url), timeout=self.config.scrape_timeout)
                if r.get("success") and r.get("markdown"):
                    scraped.append(f"[{i+1}] {r.get('title', url)}\n{r['markdown'][:2000]}")
                    if i < len(sources): sources[i].content = r['markdown'][:self.config.max_content_length]
            except: pass

        # Emit scrape complete event
        if emit_event:
            await emit_event(create_subtopic_scrape_complete_event(
                subtopic=subtopic, index=index, total=total,
                urls_scraped=len(scraped),
                cumulative_sources=cumulative_sources + len(sources),
                cumulative_facts=cumulative_facts,
            ))

        if not scraped:
            scraped = [f"[{i+1}] {s.title}\n{s.snippet}" for i, s in enumerate(sources) if s.snippet]

        try:
            response = await self.llm.get_completion(messages=[{"role": "user", "content": self.EXTRACT_PROMPT.format(title=subtopic.title, content="\n---\n".join(scraped))}], model=self.config.researcher_model, temperature=0.3, max_tokens=2000)
            data = self._parse_json(response.get("content", ""))
            facts_count = len(data.get("key_facts", []))

            # Emit compress complete event
            if emit_event:
                await emit_event(create_subtopic_compress_complete_event(
                    subtopic=subtopic, index=index, total=total,
                    facts_extracted=facts_count,
                    cumulative_sources=cumulative_sources + len(sources),
                    cumulative_facts=cumulative_facts + facts_count,
                ))

            return SubtopicFindings(subtopic=subtopic, sources=sources, key_facts=data.get("key_facts", [])[:self.config.max_facts_per_subtopic], summary=data.get("summary", ""), analysis=data.get("analysis", ""), confidence=data.get("confidence", 0.5))
        except Exception as e:
            return SubtopicFindings(subtopic=subtopic, sources=sources, error=str(e))

    def _parse_json(self, content: str) -> dict:
        try: return json.loads(content)
        except: pass
        m = re.search(r'\{.*\}', content, re.DOTALL)
        if m:
            try: return json.loads(m.group(0))
            except: pass
        return {}

class ResearchCoordinator:
    def __init__(self, llm_service, firecrawl_service, config: ResearchConfig):
        self.llm, self.firecrawl, self.config = llm_service, firecrawl_service, config
        self.planner = ResearchPlanner(llm_service, config)

    async def plan_and_research(self, query: str, state: ResearchState, emit_event: Optional[Callable[[ResearchEvent], Awaitable[None]]] = None) -> List[SubtopicFindings]:
        async def emit(e): 
            if emit_event: await emit_event(e)
        
        cumulative_sources, cumulative_facts = 0, 0
        await emit(create_planning_started_event())
        state.start_planning()
        plan = await self.planner.create_plan(query)
        state.set_plan(plan)
        await emit(create_planning_complete_event(plan))
        
        semaphore = asyncio.Semaphore(self.config.max_concurrent_researchers)
        async def do_research(st: Subtopic, idx: int) -> SubtopicFindings:
            nonlocal cumulative_sources, cumulative_facts
            async with semaphore:
                await emit(create_subtopic_started_event(st, idx, len(plan.subtopics), cumulative_sources, cumulative_facts))
                finding = await SubtopicResearcher(self.llm, self.firecrawl, self.config).research_subtopic(
                    subtopic=st,
                    index=idx,
                    total=len(plan.subtopics),
                    emit_event=emit,
                    cumulative_sources=cumulative_sources,
                    cumulative_facts=cumulative_facts,
                )
                cumulative_sources += finding.source_count
                cumulative_facts += finding.fact_count
                await emit(create_subtopic_complete_event(finding, idx, len(plan.subtopics), cumulative_sources, cumulative_facts))
                return finding
        
        results = await asyncio.gather(*[do_research(st, i) for i, st in enumerate(plan.subtopics)], return_exceptions=True)
        findings = []
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                findings.append(SubtopicFindings(subtopic=plan.subtopics[i], error=str(r)))
            else:
                findings.append(r)
                state.add_finding(r)
        return findings

def create_research_coordinator(llm_service, firecrawl_service, config: ResearchConfig) -> ResearchCoordinator:
    return ResearchCoordinator(llm_service, firecrawl_service, config)
