# 04-workflows-001: Intelligent Workflow Orchestration System

**Status**: 🔴 BLOCKED  
**Phase**: 04 - Workflows  
**Priority**: P2 - Advanced feature  
**Estimated Effort**: 20-24 hours

## Description

Implement an intelligent workflow orchestration system where gpt-oss-120b acts as the main coordinator, analyzing user requests and routing different types of tasks to specialized models and tools. This creates complex, multi-step workflows like "Analyze my website performance and create a report in Google Docs."

## Dependencies

- ✅ 00-backend-002: LiteLLM Integration
- ✅ 00-backend-003: Firecrawl MCP Server
- ✅ 01-memory-001: Memory Architecture
- ✅ 02-mcp-002: Google Cloud MCP Server
- ✅ 03-personality-001: Personality System

## Core Concepts

### Workflow Types

1. **Research Workflows**: Web search → Scraping → Analysis → Report generation
2. **Analytics Workflows**: Data fetching → Analysis → Visualization → Insights
3. **Content Workflows**: Research → Draft → Edit → Publish (to Google Docs, etc.)
4. **System Workflows**: File operations → Script execution → Result processing
5. **Creative Workflows**: Brainstorming → Drafting → Refinement → Output

### Orchestrator Pattern

gpt-oss-120b acts as the orchestrator that:
1. Analyzes user intent
2. Breaks down complex requests into steps
3. Routes each step to the appropriate specialist model
4. Aggregates results
5. Provides coherent final output

## Implementation Tasks

### 1. Workflow Definition Schema
```python
# app/services/workflows/schema.py
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from enum import Enum

class StepType(str, Enum):
    WEB_SEARCH = "web_search"
    DATA_ANALYSIS = "data_analysis"
    CODE_GENERATION = "code_generation"
    CREATIVE_WRITING = "creative_writing"
    TOOL_EXECUTION = "tool_execution"
    MODEL_INFERENCE = "model_inference"
    AGGREGATION = "aggregation"

class WorkflowStep(BaseModel):
    """Single step in a workflow"""
    step_id: str
    step_type: StepType
    description: str
    model: Optional[str] = None  # Model to use (if model_inference)
    tool: Optional[str] = None   # Tool to call (if tool_execution)
    inputs: Dict[str, Any] = {}
    depends_on: List[str] = []   # Step IDs this depends on
    output_key: str              # Where to store output
    retry_on_failure: bool = True
    timeout_seconds: int = 60

class Workflow(BaseModel):
    """Complete workflow definition"""
    workflow_id: str
    name: str
    description: str
    steps: List[WorkflowStep]
    metadata: Dict[str, Any] = {}

class WorkflowExecution(BaseModel):
    """Runtime workflow execution state"""
    workflow_id: str
    execution_id: str
    status: str  # "pending", "running", "completed", "failed"
    current_step: Optional[str] = None
    step_results: Dict[str, Any] = {}
    errors: List[Dict[str, str]] = []
    started_at: str
    completed_at: Optional[str] = None
```

### 2. Workflow Orchestrator
```python
# app/services/workflows/orchestrator.py
from typing import Dict, Any, List
from .schema import Workflow, WorkflowStep, WorkflowExecution, StepType
from app.services.llm_service import LLMService
from app.services.mcp_manager import MCPManager
import asyncio
from datetime import datetime
import uuid

class WorkflowOrchestrator:
    """
    Orchestrates complex multi-step workflows with model routing
    
    Uses gpt-oss-120b as coordinator to plan and execute workflows
    """
    
    def __init__(self):
        self.llm_service = LLMService()
        self.mcp_manager = MCPManager()
        
        # Model specialization mapping
        self.specialist_models = {
            "web_search": "gpt-4o",  # Fast model for web tasks
            "data_analysis": "gpt-oss-120b",  # Coordinator excels at analysis
            "code_generation": "gpt-oss-120b",  # Strong coding model
            "creative_writing": "kimi",  # Specialized for creative content
            "aggregation": "claude-3-5-sonnet-20241022",  # Excellent at synthesis
        }
    
    async def plan_workflow(
        self,
        user_request: str,
        context: Dict[str, Any] = None
    ) -> Workflow:
        """
        Use gpt-oss-120b to analyze request and plan workflow
        
        Args:
            user_request: User's natural language request
            context: Additional context (memory, user preferences, etc.)
            
        Returns:
            Workflow definition
        """
        planning_prompt = f"""You are an intelligent workflow planner. Analyze this request and create a step-by-step workflow.

User Request: {user_request}

Available capabilities:
- Web search and scraping (Firecrawl)
- Google Analytics data analysis
- Google Search Console SEO analysis
- Google Docs report generation
- Code generation and execution
- Data analysis and visualization
- Creative content writing

Break down the request into specific steps. For each step, specify:
1. Type (web_search, data_analysis, code_generation, creative_writing, tool_execution)
2. Which model should handle it
3. What inputs it needs
4. Dependencies on other steps

Return a JSON workflow definition following this schema:
{{
    "name": "workflow name",
    "description": "what this workflow does",
    "steps": [
        {{
            "step_id": "step_1",
            "step_type": "web_search",
            "description": "Search for X",
            "tool": "search_web",
            "inputs": {{"query": "..."}},
            "output_key": "search_results"
        }},
        ...
    ]
}}"""
        
        # Use gpt-oss-120b as coordinator
        result = await self.llm_service.get_completion(
            messages=[
                {"role": "system", "content": "You are a workflow planning expert."},
                {"role": "user", "content": planning_prompt}
            ],
            model="gpt-oss-120b",
            temperature=0.3,  # Lower for structured planning
        )
        
        # Parse workflow definition
        import json
        workflow_def = json.loads(result["content"])
        
        # Create Workflow object
        workflow = Workflow(
            workflow_id=str(uuid.uuid4()),
            name=workflow_def["name"],
            description=workflow_def["description"],
            steps=[WorkflowStep(**step) for step in workflow_def["steps"]]
        )
        
        return workflow
    
    async def execute_workflow(
        self,
        workflow: Workflow,
        initial_inputs: Dict[str, Any] = None
    ) -> WorkflowExecution:
        """
        Execute a workflow with dependency resolution
        
        Args:
            workflow: Workflow definition
            initial_inputs: Initial input values
            
        Returns:
            WorkflowExecution with results
        """
        execution = WorkflowExecution(
            workflow_id=workflow.workflow_id,
            execution_id=str(uuid.uuid4()),
            status="running",
            started_at=datetime.utcnow().isoformat(),
        )
        
        # Initialize with any provided inputs
        if initial_inputs:
            execution.step_results.update(initial_inputs)
        
        try:
            # Execute steps in dependency order
            executed_steps = set()
            
            while len(executed_steps) < len(workflow.steps):
                # Find next executable steps (dependencies met)
                ready_steps = [
                    step for step in workflow.steps
                    if step.step_id not in executed_steps
                    and all(dep in executed_steps for dep in step.depends_on)
                ]
                
                if not ready_steps:
                    raise Exception("Workflow has circular dependencies or unresolvable steps")
                
                # Execute ready steps in parallel
                tasks = [
                    self._execute_step(step, execution.step_results)
                    for step in ready_steps
                ]
                
                results = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Process results
                for step, result in zip(ready_steps, results):
                    execution.current_step = step.step_id
                    
                    if isinstance(result, Exception):
                        execution.errors.append({
                            "step_id": step.step_id,
                            "error": str(result)
                        })
                        
                        if not step.retry_on_failure:
                            raise result
                    else:
                        execution.step_results[step.output_key] = result
                    
                    executed_steps.add(step.step_id)
            
            execution.status = "completed"
            
        except Exception as e:
            execution.status = "failed"
            execution.errors.append({
                "step_id": execution.current_step or "unknown",
                "error": str(e)
            })
        
        execution.completed_at = datetime.utcnow().isoformat()
        return execution
    
    async def _execute_step(
        self,
        step: WorkflowStep,
        context: Dict[str, Any]
    ) -> Any:
        """Execute a single workflow step"""
        
        # Resolve input values from context
        resolved_inputs = {}
        for key, value in step.inputs.items():
            if isinstance(value, str) and value.startswith("$"):
                # Reference to previous step output
                context_key = value[1:]  # Remove $
                resolved_inputs[key] = context.get(context_key)
            else:
                resolved_inputs[key] = value
        
        # Route to appropriate execution method
        if step.step_type == StepType.TOOL_EXECUTION:
            return await self._execute_tool(step.tool, resolved_inputs)
        
        elif step.step_type == StepType.MODEL_INFERENCE:
            return await self._execute_model(
                step.model or self.specialist_models.get(step.step_type.value),
                step.description,
                resolved_inputs
            )
        
        elif step.step_type == StepType.AGGREGATION:
            return await self._aggregate_results(resolved_inputs)
        
        else:
            raise ValueError(f"Unknown step type: {step.step_type}")
    
    async def _execute_tool(
        self,
        tool_name: str,
        inputs: Dict[str, Any]
    ) -> Any:
        """Execute MCP tool"""
        # Determine which MCP server has this tool
        server = self._find_tool_server(tool_name)
        
        result = await self.mcp_manager.call_tool(
            server=server,
            tool=tool_name,
            arguments=inputs
        )
        
        return result
    
    async def _execute_model(
        self,
        model: str,
        task_description: str,
        inputs: Dict[str, Any]
    ) -> Any:
        """Execute model inference"""
        # Build prompt from task description and inputs
        prompt = f"{task_description}\n\nInputs:\n"
        for key, value in inputs.items():
            prompt += f"- {key}: {value}\n"
        
        result = await self.llm_service.get_completion(
            messages=[{"role": "user", "content": prompt}],
            model=model,
            temperature=0.7,
        )
        
        return result["content"]
    
    async def _aggregate_results(
        self,
        inputs: Dict[str, Any]
    ) -> str:
        """Aggregate multiple results into coherent output"""
        # Use Claude for synthesis (excellent at aggregation)
        aggregation_prompt = f"""Synthesize these results into a coherent summary:

{chr(10).join(f"- {key}: {value}" for key, value in inputs.items())}

Provide a clear, well-structured summary."""
        
        result = await self.llm_service.get_completion(
            messages=[{"role": "user", "content": aggregation_prompt}],
            model="claude-3-5-sonnet-20241022",
            temperature=0.5,
        )
        
        return result["content"]
    
    def _find_tool_server(self, tool_name: str) -> str:
        """Find which MCP server provides a tool"""
        tool_map = {
            "search_web": "firecrawl",
            "scrape_url": "firecrawl",
            "analyze_website_traffic": "google_cloud",
            "check_search_rankings": "google_cloud",
        }
        return tool_map.get(tool_name, "unknown")
```

### 3. Common Workflow Templates
```python
# app/services/workflows/templates.py
from .schema import Workflow, WorkflowStep, StepType

class WorkflowTemplates:
    """Pre-built workflow templates for common tasks"""
    
    @staticmethod
    def research_and_report(topic: str) -> Workflow:
        """Research a topic and create a report"""
        return Workflow(
            workflow_id="research_report",
            name="Research and Report",
            description=f"Research {topic} and create a comprehensive report",
            steps=[
                WorkflowStep(
                    step_id="search",
                    step_type=StepType.TOOL_EXECUTION,
                    description=f"Search for information about {topic}",
                    tool="search_web",
                    inputs={"query": topic, "num_results": 10},
                    output_key="search_results"
                ),
                WorkflowStep(
                    step_id="analyze",
                    step_type=StepType.MODEL_INFERENCE,
                    description="Analyze search results and extract key insights",
                    model="gpt-oss-120b",
                    inputs={"results": "$search_results"},
                    depends_on=["search"],
                    output_key="analysis"
                ),
                WorkflowStep(
                    step_id="report",
                    step_type=StepType.MODEL_INFERENCE,
                    description="Create a comprehensive report",
                    model="claude-3-5-sonnet-20241022",
                    inputs={"analysis": "$analysis", "topic": topic},
                    depends_on=["analyze"],
                    output_key="final_report"
                )
            ]
        )
    
    @staticmethod
    def website_performance_analysis(property_id: str) -> Workflow:
        """Analyze website performance comprehensively"""
        return Workflow(
            workflow_id="website_analysis",
            name="Website Performance Analysis",
            description="Comprehensive website performance analysis",
            steps=[
                WorkflowStep(
                    step_id="traffic",
                    step_type=StepType.TOOL_EXECUTION,
                    description="Get traffic data from Google Analytics",
                    tool="analyze_website_traffic",
                    inputs={"property_id": property_id, "start_date": "30daysAgo"},
                    output_key="traffic_data"
                ),
                WorkflowStep(
                    step_id="seo",
                    step_type=StepType.TOOL_EXECUTION,
                    description="Get SEO data from Search Console",
                    tool="check_search_rankings",
                    inputs={"site_url": f"properties/{property_id}"},
                    output_key="seo_data"
                ),
                WorkflowStep(
                    step_id="insights",
                    step_type=StepType.MODEL_INFERENCE,
                    description="Generate insights from analytics and SEO data",
                    model="gpt-oss-120b",
                    inputs={
                        "traffic": "$traffic_data",
                        "seo": "$seo_data"
                    },
                    depends_on=["traffic", "seo"],
                    output_key="insights"
                ),
                WorkflowStep(
                    step_id="recommendations",
                    step_type=StepType.MODEL_INFERENCE,
                    description="Generate actionable recommendations",
                    model="gpt-oss-120b",
                    inputs={"insights": "$insights"},
                    depends_on=["insights"],
                    output_key="recommendations"
                ),
                WorkflowStep(
                    step_id="final_report",
                    step_type=StepType.AGGREGATION,
                    description="Create final report",
                    inputs={
                        "traffic": "$traffic_data",
                        "seo": "$seo_data",
                        "insights": "$insights",
                        "recommendations": "$recommendations"
                    },
                    depends_on=["recommendations"],
                    output_key="report"
                )
            ]
        )
```

### 4. API Integration
```python
# app/routers/workflows.py
from fastapi import APIRouter
from app.services.workflows.orchestrator import WorkflowOrchestrator
from app.services.workflows.templates import WorkflowTemplates
from pydantic import BaseModel

router = APIRouter(prefix="/api/workflows", tags=["workflows"])
orchestrator = WorkflowOrchestrator()

class WorkflowRequest(BaseModel):
    request: str
    context: dict = {}

@router.post("/execute")
async def execute_workflow_from_request(req: WorkflowRequest):
    """Plan and execute workflow from natural language request"""
    
    # Plan workflow using gpt-oss-120b
    workflow = await orchestrator.plan_workflow(
        user_request=req.request,
        context=req.context
    )
    
    # Execute workflow
    execution = await orchestrator.execute_workflow(workflow)
    
    return {
        "workflow": workflow.dict(),
        "execution": execution.dict(),
        "result": execution.step_results.get("final_report") or execution.step_results
    }

@router.post("/template/{template_name}")
async def execute_template(template_name: str, params: dict):
    """Execute a pre-built workflow template"""
    
    templates = {
        "research_report": WorkflowTemplates.research_and_report,
        "website_analysis": WorkflowTemplates.website_performance_analysis,
    }
    
    if template_name not in templates:
        return {"error": "Template not found"}
    
    # Get template
    workflow = templates[template_name](**params)
    
    # Execute
    execution = await orchestrator.execute_workflow(workflow)
    
    return execution.dict()
```

## Example Workflows

### 1. Research Workflow
```
User: "Research the latest developments in Model Context Protocol and create a summary"

Workflow:
1. search_web(query="Model Context Protocol latest developments")
2. scrape_url for top 3 results
3. gpt-oss-120b analyzes content
4. claude-3-5-sonnet synthesizes summary
```

### 2. Analytics Workflow  
```
User: "Analyze my website performance and identify areas for improvement"

Workflow:
1. analyze_website_traffic (GA4)
2. check_search_rankings (GSC)
3. gpt-oss-120b identifies trends and issues
4. gpt-oss-120b generates recommendations
5. claude-3-5-sonnet creates formatted report
```

### 3. Content Creation Workflow
```
User: "Create a blog post about AI assistants and publish to Google Docs"

Workflow:
1. search_web("AI assistants trends 2024")
2. kimi generates creative draft
3. gpt-oss-120b edits and refines
4. google_docs_create (publish)
```

## Success Criteria

- [ ] Workflow orchestrator can plan multi-step workflows
- [ ] Dependency resolution works correctly
- [ ] Parallel step execution implemented
- [ ] Model routing to specialists functional
- [ ] Error handling and retries working
- [ ] Workflow templates for common tasks
- [ ] Integration with all MCP servers
- [ ] Workflow execution persisted to database
- [ ] API endpoints for workflow execution
- [ ] End-to-end tests for sample workflows

## Performance Targets

- Workflow planning: \u003c5 seconds
- Step execution: Based on complexity
- Parallel steps: Run concurrently
- Total workflow: \u003c2 minutes for typical workflows

## Dependencies

- 00-backend-002: LiteLLM Integration ✅
- 00-backend-003: Firecrawl MCP Server ✅
- 02-mcp-002: Google Cloud MCP Server ✅
- 01-memory-001: Memory Architecture (for context)
- 03-personality-001: Personality System (for consistent output)

## References

- Architectural guide: "Model routing and orchestration"
- ReAct pattern for multi-step reasoning
- LangGraph for complex workflows
- Semantic Kernel patterns

## Notes

**Key Innovation**: Using gpt-oss-120b as intelligent coordinator that understands when to delegate to specialist models (Claude for writing, Kimi for creative content, etc.) instead of trying to do everything itself.

**Workflow Persistence**: Store workflows and executions in database for:
- User can see workflow progress
- Workflow history for learning
- Re-execute successful workflows
- Debug failed workflows
