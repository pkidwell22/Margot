"""
Deep Research V2 - Report Merger

Merges Round 2 cross-reference results into final research reports.
"""

import logging
from typing import List, Optional
from pydantic import BaseModel

from app.services.deep_research_v2.models import ResearchReport, CrossReference
from app.services.deep_research_v2.cross_pollination import CrossReferenceResult

logger = logging.getLogger(__name__)


# =============================================================================
# REPORT MERGER
# =============================================================================

class ReportMerger:
    """
    Merge Round 2 cross-reference results into final reports.

    Takes the original Round 1 reports and the Round 2 cross-reference
    results, producing final merged reports with connections sections.
    """

    def merge(
        self,
        round1_report: ResearchReport,
        round2_result: CrossReferenceResult
    ) -> ResearchReport:
        """
        Merge cross-reference findings into the original report.

        Args:
            round1_report: The original Round 1 report
            round2_result: The Round 2 cross-reference result

        Returns:
            Merged report with cross-references added
        """
        if not round2_result.success:
            # Keep original report if Round 2 failed
            logger.warning(
                f"[MERGER] Agent {round1_report.agent_id} Round 2 failed: "
                f"{round2_result.error}"
            )
            round1_report.cross_references = []
            round1_report.round_2_additions = f"Round 2 failed: {round2_result.error}"
            return round1_report

        # Add cross-references to report
        round1_report.cross_references = round2_result.connections

        # Update search counts
        round2_searches = round2_result.searches_performed
        total_searches = round1_report.searches_performed + round2_searches

        # Generate connections text for display
        connections_text = self.format_cross_references_section(round2_result.connections)
        round1_report.round_2_additions = connections_text

        # Update word count
        round1_report.word_count += len(connections_text.split())

        logger.info(
            f"[MERGER] Agent {round1_report.agent_id}: "
            f"Added {len(round2_result.connections)} connections, "
            f"{round2_searches} Round 2 searches"
        )

        return round1_report

    def merge_all(
        self,
        round1_reports: List[ResearchReport],
        round2_results: List[CrossReferenceResult]
    ) -> List[ResearchReport]:
        """
        Merge all Round 1 reports with their Round 2 results.

        Args:
            round1_reports: All Round 1 reports
            round2_results: All Round 2 results

        Returns:
            List of merged reports
        """
        # Create lookup by agent_id
        results_by_agent = {r.agent_id: r for r in round2_results}

        merged = []
        for report in round1_reports:
            round2_result = results_by_agent.get(report.agent_id)
            if round2_result:
                merged.append(self.merge(report, round2_result))
            else:
                # No Round 2 result, keep original
                report.round_2_additions = "No Round 2 result available"
                merged.append(report)

        return merged

    def format_cross_references_section(
        self,
        connections: List[CrossReference]
    ) -> str:
        """
        Format cross-references for report display.

        Args:
            connections: List of cross-references found

        Returns:
            Markdown-formatted connections section
        """
        if not connections:
            return "## Connections to Other Angles\n\nNo cross-references generated."

        sections = ["## Connections to Other Angles\n"]

        # Group connections by other agent
        connections_by_agent = {}
        for conn in connections:
            agent_id = conn.other_agent_id
            if agent_id not in connections_by_agent:
                connections_by_agent[agent_id] = []
            connections_by_agent[agent_id].append(conn)

        for agent_id, agent_connections in connections_by_agent.items():
            for conn in agent_connections:
                sections.append(f"### Connection to Agent {agent_id}")
                sections.append(f"**Type**: {conn.connection_type.title()}")
                sections.append(f"\n{conn.description}\n")
                if conn.additional_evidence:
                    sections.append(f"**Evidence**: {conn.additional_evidence}\n")
                if conn.search_query:
                    sections.append(f"*Search used*: {conn.search_query}\n")

        return "\n".join(sections)

    def format_combined_report(
        self,
        report: ResearchReport
    ) -> str:
        """
        Format a complete merged report as markdown.

        Args:
            report: The merged report

        Returns:
            Complete markdown report including cross-references
        """
        sections = []

        # Original report content
        sections.append(report.raw_report)

        # Add connections section if present
        if report.round_2_additions and report.round_2_additions.strip():
            sections.append("\n---\n")
            sections.append(report.round_2_additions)

        # Add updated statistics
        sections.append("\n---\n")
        sections.append("**Updated Research Statistics**:")
        sections.append(f"- Total searches (Round 1 + 2): {report.searches_performed + len(report.cross_references)}")
        sections.append(f"- Cross-references found: {len(report.cross_references)}")
        sections.append(f"- Final word count: ~{report.word_count}")

        return "\n".join(sections)


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

def get_report_merger() -> ReportMerger:
    """Create a new ReportMerger instance."""
    return ReportMerger()


def merge_reports(
    round1_reports: List[ResearchReport],
    round2_results: List[CrossReferenceResult]
) -> List[ResearchReport]:
    """Quick function to merge all reports."""
    merger = ReportMerger()
    return merger.merge_all(round1_reports, round2_results)
