"""Light Research V2 - Synthesis"""
import json, logging, re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional
from app.services.light_research.models_v2 import (Citation, FinalReport, ResearchEvent, ResearchState, Source, SubtopicFindings, create_synthesis_started_event, create_research_complete_event)

logger = logging.getLogger(__name__)

@dataclass
class SynthesisConfig:
    synthesis_model: str = "x-ai/grok-4.1-fast"
    max_key_findings: int = 7
    max_sections: int = 5
    max_tokens: int = 4000
    temperature: float = 0.4

class ReportSynthesizer:
    PROMPT = """Synthesize these findings into a report. Respond ONLY with JSON:
{{"executive_summary": "...", "key_findings": ["Finding [1]", ...], "sections": [{{"title": "...", "content": "..."}}], "methodology": "...", "limitations": "..."}}
QUERY: {query}
FINDINGS: {findings}
SOURCES: {sources}"""

    def __init__(self, llm_service, config: SynthesisConfig):
        self.llm, self.config = llm_service, config

    async def synthesize(self, findings: List[SubtopicFindings], query: str, state: ResearchState, emit_event: Optional[Callable[[ResearchEvent], Awaitable[None]]] = None) -> FinalReport:
        if emit_event: await emit_event(create_synthesis_started_event(state.total_sources, state.total_facts))
        state.start_synthesis()
        
        all_sources, url_to_idx = [], {}
        for f in findings:
            for s in f.sources:
                if s.url and s.url not in url_to_idx:
                    all_sources.append(s)
                    url_to_idx[s.url] = len(all_sources)
        
        formatted = []
        for f in findings:
            if not f.key_facts and not f.summary: continue
            src_map = {i+1: url_to_idx.get(s.url, i+1) for i, s in enumerate(f.sources)}
            facts = list(f.key_facts)
            summary = f.summary
            for local, glob in sorted(src_map.items(), reverse=True):  # REVERSE ORDER
                summary = summary.replace(f"[{local}]", f"[{glob}]")
                facts = [fact.replace(f"[{local}]", f"[{glob}]") for fact in facts]
            formatted.append(f"## {f.subtopic.title}\n{summary}\n" + "\n".join(f"- {fact}" for fact in facts))
        
        sources_str = "\n".join(f"[{i}] {s.title} - {s.domain}" for i, s in enumerate(all_sources, 1))
        
        try:
            resp = await self.llm.get_completion(messages=[{"role": "user", "content": self.PROMPT.format(query=query, findings="\n\n".join(formatted), sources=sources_str)}], model=self.config.synthesis_model, temperature=self.config.temperature, max_tokens=self.config.max_tokens)
            data = self._parse_json(resp.get("content", ""))
            citations = [Citation(index=i+1, url=s.url, title=s.title, domain=s.domain) for i, s in enumerate(all_sources)]
            report = FinalReport(query=query, executive_summary=data.get("executive_summary", ""), sections=data.get("sections", [])[:self.config.max_sections], key_findings=data.get("key_findings", [])[:self.config.max_key_findings], citations=citations, methodology=data.get("methodology", ""), limitations=data.get("limitations", ""))
        except Exception as e:
            report = FinalReport(query=query, executive_summary=f"Synthesis failed: {e}", citations=[Citation(index=i+1, url=s.url, title=s.title, domain=s.domain) for i, s in enumerate(all_sources)])
        
        if emit_event: await emit_event(create_research_complete_event(report, len(all_sources), state.total_facts, state.duration_seconds))
        return report

    def _parse_json(self, content: str) -> dict:
        try: return json.loads(content)
        except: pass
        m = re.search(r'\{.*\}', content, re.DOTALL)
        if m:
            try: return json.loads(m.group(0))
            except: pass
        return {}

def create_synthesizer(llm_service, config: SynthesisConfig) -> ReportSynthesizer:
    return ReportSynthesizer(llm_service, config)
