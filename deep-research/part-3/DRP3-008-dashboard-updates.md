# DRP3-008: Dashboard Updates

## Overview

Update the deep research dashboard to display the new Part 3 architecture: assigned angles, complete independent reports from each agent, Round 2 cross-references, and Margot's final synthesis.

## Motivation

The dashboard needs to reflect the new research structure:
- Show which angle each agent researched
- Display complete reports (not just findings/sources)
- Show Round 2 cross-references
- Display Margot's synthesis below the 4 reports

## Requirements

### 1. Updated Dashboard Layout

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         Deep Research Dashboard                              │
│  Query: "Research the decline of the Roman Empire"                          │
│  Status: Complete | Time: 2m 34s | Sources: 47                              │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│                           Research Angles                                    │
│                                                                              │
│  Margot identified 4 angles for this research:                              │
│                                                                              │
│  1. Primary Sources & Archaeological Evidence (Gemini 2.5 Flash)            │
│  2. Economic & Administrative Factors (MiniMax M2)                          │
│  3. Military & External Pressures (GLM-4.6)                                 │
│  4. Cultural & Religious Transformation (DeepSeek V3.2)                     │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────┬─────────────────┬─────────────────┬─────────────────┐
│    Agent 1      │    Agent 2      │    Agent 3      │    Agent 4      │
│  Gemini 2.5     │   MiniMax M2    │    GLM-4.6      │  DeepSeek V3.2  │
├─────────────────┼─────────────────┼─────────────────┼─────────────────┤
│                 │                 │                 │                 │
│ ANGLE:          │ ANGLE:          │ ANGLE:          │ ANGLE:          │
│ Primary Sources │ Economic        │ Military        │ Cultural        │
│                 │                 │                 │                 │
│ ─────────────── │ ─────────────── │ ─────────────── │ ─────────────── │
│                 │                 │                 │                 │
│ [Full Report]   │ [Full Report]   │ [Full Report]   │ [Full Report]   │
│                 │                 │                 │                 │
│ • Exec Summary  │ • Exec Summary  │ • Exec Summary  │ • Exec Summary  │
│ • Findings (3)  │ • Findings (4)  │ • Findings (3)  │ • Findings (3)  │
│ • Contradictions│ • Contradictions│ • Contradictions│ • Contradictions│
│ • Gaps          │ • Gaps          │ • Gaps          │ • Gaps          │
│ • Insights      │ • Insights      │ • Insights      │ • Insights      │
│ • Sources (12)  │ • Sources (11)  │ • Sources (13)  │ • Sources (11)  │
│                 │                 │                 │                 │
│ ─────────────── │ ─────────────── │ ─────────────── │ ─────────────── │
│                 │                 │                 │                 │
│ CONNECTIONS:    │ CONNECTIONS:    │ CONNECTIONS:    │ CONNECTIONS:    │
│ → Agent 2:      │ → Agent 1:      │ → Agent 4:      │ → Agent 1:      │
│   Supports      │   Extends       │   Questions     │   Supports      │
│ → Agent 3:      │ → Agent 3:      │ → Agent 2:      │ → Agent 2:      │
│   Contradicts   │   Supports      │   Supports      │   Extends       │
│                 │                 │                 │                 │
│ ─────────────── │ ─────────────── │ ─────────────── │ ─────────────── │
│                 │                 │                 │                 │
│ Searches: 8     │ Searches: 9     │ Searches: 7     │ Searches: 8     │
│ Time: 67s       │ Time: 72s       │ Time: 58s       │ Time: 63s       │
│ Words: 847      │ Words: 1,203    │ Words: 956      │ Words: 1,089    │
│                 │                 │                 │                 │
└─────────────────┴─────────────────┴─────────────────┴─────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│                         Margot's Synthesis                                   │
│                                                                              │
│  ## Executive Summary                                                        │
│  [100-150 word summary]                                                      │
│                                                                              │
│  ## Consensus Findings                                                       │
│  [Points where multiple agents agree]                                        │
│                                                                              │
│  ## Disagreements & Tensions                                                 │
│  [Points of conflict between agents]                                         │
│                                                                              │
│  ## Cross-Cutting Insights                                                   │
│  [Novel insights from combining all perspectives]                            │
│                                                                              │
│  ## Remaining Questions                                                      │
│  [What still needs investigation]                                            │
│                                                                              │
│  ## Actionable Conclusions                                                   │
│  [Recommendations if applicable]                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 2. Component Structure

```typescript
// DeepResearchDashboard.tsx
interface DeepResearchDashboardProps {
  researchId: string;
  state: ResearchState;
  onClose: () => void;
}

const DeepResearchDashboard: React.FC<DeepResearchDashboardProps> = ({
  researchId,
  state,
  onClose
}) => {
  return (
    <div className="deep-research-dashboard">
      {/* Header with query and status */}
      <DashboardHeader 
        query={state.originalQuery}
        status={state.currentPhase}
        totalTime={state.elapsedTime}
        totalSources={state.totalSources}
      />
      
      {/* Angles overview */}
      <AnglesOverview angles={state.angles} />
      
      {/* Four-column agent reports */}
      <AgentReportsGrid 
        reports={state.finalReports}
        angles={state.angles}
      />
      
      {/* Margot's synthesis */}
      <SynthesisSection synthesis={state.synthesis} />
    </div>
  );
};
```

### 3. Angles Overview Component

```typescript
// AnglesOverview.tsx
interface AnglesOverviewProps {
  angles: AngleAssignment[];
}

const AnglesOverview: React.FC<AnglesOverviewProps> = ({ angles }) => {
  return (
    <div className="angles-overview">
      <h3>Research Angles</h3>
      <p className="angles-intro">
        Margot identified 4 angles for this research:
      </p>
      <div className="angles-list">
        {angles.map((angle, index) => (
          <div key={angle.angleId} className="angle-item">
            <span className="angle-number">{index + 1}.</span>
            <span className="angle-title">{angle.title}</span>
            <span className="angle-model">({getModelDisplayName(angle.assignedAgent)})</span>
          </div>
        ))}
      </div>
    </div>
  );
};
```

### 4. Agent Report Card Component

```typescript
// AgentReportCard.tsx
interface AgentReportCardProps {
  report: ResearchReport;
  angle: AngleAssignment;
  isExpanded: boolean;
  onToggleExpand: () => void;
}

const AgentReportCard: React.FC<AgentReportCardProps> = ({
  report,
  angle,
  isExpanded,
  onToggleExpand
}) => {
  return (
    <div className={`agent-report-card ${isExpanded ? 'expanded' : ''}`}>
      {/* Header */}
      <div className="report-header">
        <div className="agent-info">
          <span className="agent-name">{getModelDisplayName(report.agentModel)}</span>
          <span className="agent-model-id">{report.agentModel}</span>
        </div>
        <div className="agent-status">
          <StatusIndicator status="complete" />
        </div>
      </div>
      
      {/* Angle Assignment */}
      <div className="angle-assignment">
        <h4>Angle: {angle.title}</h4>
        <p className="angle-description">{angle.description}</p>
      </div>
      
      <div className="report-divider" />
      
      {/* Report Content */}
      <div className="report-content">
        {/* Executive Summary */}
        <section className="report-section">
          <h5>Executive Summary</h5>
          <p>{report.executiveSummary}</p>
        </section>
        
        {/* Findings */}
        <section className="report-section">
          <h5>Key Findings ({report.findings.length})</h5>
          {isExpanded ? (
            <FindingsList findings={report.findings} />
          ) : (
            <FindingsPreview findings={report.findings.slice(0, 2)} />
          )}
        </section>
        
        {/* Contradictions & Gaps (collapsed by default) */}
        {isExpanded && (
          <>
            <section className="report-section">
              <h5>Contradictions & Debates</h5>
              <ul>
                {report.contradictions.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </section>
            
            <section className="report-section">
              <h5>Information Gaps</h5>
              <ul>
                {report.informationGaps.map((g, i) => (
                  <li key={i}>{g}</li>
                ))}
              </ul>
            </section>
            
            <section className="report-section">
              <h5>Novel Insights</h5>
              <ul>
                {report.novelInsights.map((n, i) => (
                  <li key={i}>{n}</li>
                ))}
              </ul>
            </section>
          </>
        )}
        
        {/* Sources */}
        <section className="report-section">
          <h5>Sources ({report.sources.length})</h5>
          {isExpanded ? (
            <SourcesList sources={report.sources} />
          ) : (
            <SourcesPreview count={report.sources.length} />
          )}
        </section>
      </div>
      
      <div className="report-divider" />
      
      {/* Cross-References (Round 2) */}
      {report.crossReferences && report.crossReferences.length > 0 && (
        <div className="cross-references">
          <h5>Connections to Other Angles</h5>
          {report.crossReferences.map((cr, i) => (
            <CrossReferenceItem key={i} crossRef={cr} />
          ))}
        </div>
      )}
      
      <div className="report-divider" />
      
      {/* Metrics */}
      <div className="report-metrics">
        <MetricBadge label="Searches" value={report.searchesPerformed} />
        <MetricBadge label="Time" value={`${report.executionTimeSeconds.toFixed(0)}s`} />
        <MetricBadge label="Words" value={report.wordCount.toLocaleString()} />
      </div>
      
      {/* Expand/Collapse */}
      <button 
        className="expand-toggle"
        onClick={onToggleExpand}
      >
        {isExpanded ? 'Show Less' : 'Show More'}
      </button>
    </div>
  );
};
```

### 5. Cross-Reference Component

```typescript
// CrossReferenceItem.tsx
interface CrossReferenceItemProps {
  crossRef: CrossReference;
}

const CrossReferenceItem: React.FC<CrossReferenceItemProps> = ({ crossRef }) => {
  const connectionTypeColors = {
    supports: 'green',
    contradicts: 'red',
    extends: 'blue',
    questions: 'orange'
  };
  
  return (
    <div className="cross-reference-item">
      <div className="cr-header">
        <span className="cr-arrow">→</span>
        <span className="cr-target">Agent {crossRef.otherAgentId}: {crossRef.otherAngleTitle}</span>
        <span 
          className={`cr-type cr-type-${crossRef.connectionType}`}
          style={{ color: connectionTypeColors[crossRef.connectionType] }}
        >
          {crossRef.connectionType}
        </span>
      </div>
      <p className="cr-description">{crossRef.description}</p>
      {crossRef.evidence && (
        <p className="cr-evidence">
          <em>Evidence: {crossRef.evidence}</em>
        </p>
      )}
    </div>
  );
};
```

### 6. Synthesis Section Component

```typescript
// SynthesisSection.tsx
interface SynthesisSectionProps {
  synthesis: string;
}

const SynthesisSection: React.FC<SynthesisSectionProps> = ({ synthesis }) => {
  return (
    <div className="synthesis-section">
      <div className="synthesis-header">
        <h3>Margot's Synthesis</h3>
        <p className="synthesis-subtitle">
          Combined analysis from all 4 research perspectives
        </p>
      </div>
      
      <div className="synthesis-content">
        <ReactMarkdown>{synthesis}</ReactMarkdown>
      </div>
    </div>
  );
};
```

### 7. Progress Indicators During Research

```typescript
// ResearchProgress.tsx
interface ResearchProgressProps {
  state: ResearchState;
}

const ResearchProgress: React.FC<ResearchProgressProps> = ({ state }) => {
  const phases = [
    { key: 'qualifying', label: 'Understanding Query' },
    { key: 'angles_generated', label: 'Generating Angles' },
    { key: 'round_1_running', label: 'Round 1: Independent Research' },
    { key: 'round_2_running', label: 'Round 2: Cross-Pollination' },
    { key: 'synthesizing', label: 'Final Synthesis' },
    { key: 'complete', label: 'Complete' },
  ];
  
  return (
    <div className="research-progress">
      {/* Phase timeline */}
      <div className="phase-timeline">
        {phases.map((phase, index) => (
          <PhaseIndicator
            key={phase.key}
            phase={phase}
            isActive={state.currentPhase === phase.key}
            isComplete={getPhaseOrder(state.currentPhase) > index}
          />
        ))}
      </div>
      
      {/* Current phase detail */}
      {state.currentPhase === 'round_1_running' && (
        <Round1Progress agents={state.agentProgress} />
      )}
      
      {state.currentPhase === 'round_2_running' && (
        <Round2Progress 
          agents={state.agentProgress}
          summariesExtracted={state.summariesExtracted}
        />
      )}
    </div>
  );
};
```

### 8. Updated CSS

```css
/* deep-research-dashboard.css */

.deep-research-dashboard {
  display: flex;
  flex-direction: column;
  gap: var(--space-lg);
  padding: var(--space-lg);
  background: var(--bg-primary);
  min-height: 100vh;
}

/* Header */
.dashboard-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-md);
  background: rgba(255, 255, 255, 0.05);
  border-radius: var(--radius-md);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.dashboard-query {
  font-size: 1.25rem;
  font-weight: 500;
  color: var(--text-primary);
}

.dashboard-metrics {
  display: flex;
  gap: var(--space-md);
}

/* Angles Overview */
.angles-overview {
  padding: var(--space-md);
  background: rgba(255, 255, 255, 0.03);
  border-radius: var(--radius-md);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.angles-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  margin-top: var(--space-md);
}

.angle-item {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-sm);
  background: rgba(255, 255, 255, 0.02);
  border-radius: var(--radius-sm);
}

.angle-number {
  color: rgb(34, 197, 94);
  font-weight: 600;
}

.angle-title {
  color: var(--text-primary);
}

.angle-model {
  color: var(--text-secondary);
  font-size: 0.85rem;
}

/* Agent Reports Grid */
.agent-reports-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-md);
}

@media (max-width: 1400px) {
  .agent-reports-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 768px) {
  .agent-reports-grid {
    grid-template-columns: 1fr;
  }
}

/* Agent Report Card */
.agent-report-card {
  display: flex;
  flex-direction: column;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: var(--radius-md);
  overflow: hidden;
  transition: border-color 0.2s ease;
}

.agent-report-card:hover {
  border-color: rgba(255, 255, 255, 0.15);
}

.report-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-md);
  background: rgba(255, 255, 255, 0.03);
}

.agent-name {
  font-weight: 600;
  color: var(--text-primary);
}

.agent-model-id {
  font-size: 0.75rem;
  color: var(--text-secondary);
  display: block;
}

.angle-assignment {
  padding: var(--space-md);
  background: rgba(34, 197, 94, 0.05);
  border-left: 3px solid rgb(34, 197, 94);
}

.angle-assignment h4 {
  color: rgb(34, 197, 94);
  margin: 0 0 var(--space-xs) 0;
}

.angle-description {
  color: var(--text-secondary);
  font-size: 0.9rem;
  margin: 0;
}

.report-divider {
  height: 1px;
  background: rgba(255, 255, 255, 0.08);
  margin: 0 var(--space-md);
}

.report-content {
  padding: var(--space-md);
  flex: 1;
}

.report-section {
  margin-bottom: var(--space-md);
}

.report-section h5 {
  color: var(--text-primary);
  font-size: 0.9rem;
  margin: 0 0 var(--space-sm) 0;
}

/* Cross References */
.cross-references {
  padding: var(--space-md);
  background: rgba(255, 255, 255, 0.02);
}

.cross-reference-item {
  padding: var(--space-sm);
  margin-bottom: var(--space-sm);
  background: rgba(255, 255, 255, 0.02);
  border-radius: var(--radius-sm);
}

.cr-header {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  margin-bottom: var(--space-xs);
}

.cr-arrow {
  color: var(--text-secondary);
}

.cr-target {
  color: var(--text-primary);
  font-weight: 500;
}

.cr-type {
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
  padding: 2px 6px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.05);
}

.cr-type-supports { color: rgb(34, 197, 94); }
.cr-type-contradicts { color: rgb(239, 68, 68); }
.cr-type-extends { color: rgb(59, 130, 246); }
.cr-type-questions { color: rgb(249, 115, 22); }

.cr-description {
  color: var(--text-secondary);
  font-size: 0.9rem;
  margin: 0;
}

/* Report Metrics */
.report-metrics {
  display: flex;
  justify-content: space-around;
  padding: var(--space-md);
  background: rgba(255, 255, 255, 0.02);
}

.metric-badge {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.metric-badge .label {
  font-size: 0.75rem;
  color: var(--text-secondary);
}

.metric-badge .value {
  font-size: 1rem;
  font-weight: 600;
  color: var(--text-primary);
}

/* Synthesis Section */
.synthesis-section {
  padding: var(--space-lg);
  background: rgba(255, 255, 255, 0.03);
  border-radius: var(--radius-md);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-top: 3px solid rgb(34, 197, 94);
}

.synthesis-header {
  margin-bottom: var(--space-lg);
}

.synthesis-header h3 {
  color: var(--text-primary);
  margin: 0 0 var(--space-xs) 0;
}

.synthesis-subtitle {
  color: var(--text-secondary);
  margin: 0;
}

.synthesis-content {
  color: var(--text-primary);
  line-height: 1.7;
}

.synthesis-content h2 {
  color: rgb(34, 197, 94);
  font-size: 1.25rem;
  margin-top: var(--space-lg);
  margin-bottom: var(--space-md);
}

.synthesis-content h3 {
  color: var(--text-primary);
  font-size: 1.1rem;
  margin-top: var(--space-md);
  margin-bottom: var(--space-sm);
}

/* Expand Toggle */
.expand-toggle {
  width: 100%;
  padding: var(--space-sm);
  background: transparent;
  border: none;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  color: var(--text-secondary);
  cursor: pointer;
  transition: color 0.2s ease;
}

.expand-toggle:hover {
  color: var(--text-primary);
}
```

## Files to Create/Modify

### New Files
- `margot-ui/src/components/research/AnglesOverview.tsx`
- `margot-ui/src/components/research/AgentReportCard.tsx`
- `margot-ui/src/components/research/CrossReferenceItem.tsx`
- `margot-ui/src/components/research/SynthesisSection.tsx`
- `margot-ui/src/components/research/ResearchProgress.tsx`
- `margot-ui/src/styles/deep-research-dashboard.css`

### Modified Files
- `margot-ui/src/components/DeepResearchDashboard.tsx` (major update)
- `margot-ui/src/components/DeepResearchProgress.tsx` (update for new phases)
- `margot-ui/src/types.ts` (add new types)

## Acceptance Criteria

- [ ] Dashboard shows angles overview with agent assignments
- [ ] Four-column grid displays complete agent reports
- [ ] Reports are expandable/collapsible
- [ ] Cross-references displayed with connection types
- [ ] Synthesis section renders markdown properly
- [ ] Progress indicators show all phases
- [ ] Responsive design (4 cols → 2 cols → 1 col)
- [ ] Metrics displayed (searches, time, words, sources)
- [ ] Dark theme consistent with app

## Testing

```typescript
// Visual testing checklist
// [ ] Header shows query and total metrics
// [ ] Angles overview lists all 4 angles with models
// [ ] All 4 agent cards render
// [ ] Expand/collapse works on reports
// [ ] Cross-reference types color-coded correctly
// [ ] Synthesis section renders markdown
// [ ] Responsive breakpoints work
// [ ] Progress indicators update in real-time
```

## Effort Estimate

**2 hours**
- Component structure: 30 minutes
- AgentReportCard: 30 minutes
- CrossReferenceItem: 15 minutes
- SynthesisSection: 15 minutes
- CSS styling: 20 minutes
- Integration: 10 minutes

## Dependencies

- DRP3-006 (State management)
- DRP3-007 (Synthesis structure)

## Rollback Plan

Keep Part 2 dashboard components, add v3 flag to switch between versions.
